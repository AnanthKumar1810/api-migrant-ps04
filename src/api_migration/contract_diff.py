"""Bounded OpenAPI JSON comparison. Structural differences are not semantic renames.

No external reference loading, source execution, or network access takes place.
This adapter intentionally reports constructs it cannot faithfully compare.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from .jsonio import ContractError, canonical, digest

METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
ANNOTATIONS = {"title", "description", "example", "examples", "externalDocs", "xml"}
UNSUPPORTED = {"allOf", "anyOf", "oneOf", "not", "if", "then", "else", "$dynamicRef",
               "$dynamicAnchor", "patternProperties", "unevaluatedProperties", "prefixItems",
               "contains", "dependentSchemas", "discriminator"}


def pointer(parts):
    return "".join("/" + str(v).replace("~", "~0").replace("/", "~1") for v in parts)


def unpointer(value):
    return tuple(p.replace("~1", "/").replace("~0", "~") for p in value.lstrip("/").split("/")) if value else ()


def stable_id(prefix, value):
    return prefix + "-" + digest(canonical(value))[:20]


@dataclass
class Operation:
    method: str
    path: str
    operation_id: str | None
    pointer: str
    request: dict
    responses: dict
    parameters: dict
    servers: list
    security: Any
    issues: list

    @property
    def key(self):
        return self.method.upper() + " " + self.path


class Document:
    def __init__(self, data, label):
        self.data, self.label, self.issues = data, label, []
        if not isinstance(data, dict) or not isinstance(data.get("openapi"), str):
            raise ContractError("OpenAPI document must be an object with an explicit version")
        self.version = data["openapi"]
        if not (self.version.startswith("3.0.") or self.version.startswith("3.1.")):
            raise ContractError("Only the OpenAPI 3.0/3.1 JSON profiles are supported")
        if not isinstance(data.get("paths"), dict) or not isinstance(data.get("info"), dict):
            raise ContractError("OpenAPI paths and info objects are required")
        self._audit_references(data, (), 0)
        self.operations = self._operations()

    def _audit_references(self, node, path, depth):
        if depth > 80:
            raise ContractError("OpenAPI nesting limit exceeded")
        if isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"]
                if not isinstance(ref, str) or not ref.startswith("#/components/"):
                    raise ContractError("Only local component references are accepted; no external loading")
                self._target(ref)
            for key, value in node.items():
                self._audit_references(value, path + (key,), depth + 1)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                self._audit_references(value, path + (index,), depth + 1)

    def _target(self, ref):
        node = self.data
        try:
            for part in ref[2:].split("/"):
                if "~" in part.replace("~0", "").replace("~1", ""):
                    raise KeyError(part)
                node = node[part.replace("~1", "/").replace("~0", "~")]
        except (KeyError, TypeError, IndexError) as error:
            raise ContractError("Unresolved local OpenAPI reference") from error
        if not isinstance(node, dict):
            raise ContractError("Referenced OpenAPI object must be an object")
        return node

    def resolve(self, node, path, active=()):
        if not isinstance(node, dict):
            return node, pointer(path), []
        if "$ref" not in node:
            return node, pointer(path), []
        ref = node["$ref"]
        if ref in active:
            return {}, ref[1:], [{"code": "RECURSIVE_REFERENCE", "pointer": pointer(path)}]
        issues = []
        if set(node) - {"$ref", "description", "summary"}:
            issues.append({"code": "REFERENCE_SIBLINGS_NOT_COMPARED", "pointer": pointer(path)})
        target, target_pointer, nested = self.resolve(self._target(ref), unpointer(ref[1:]), active + (ref,))
        return target, target_pointer, issues + nested

    def fields(self, schema, path, active=(), field_path=()):
        schema, origin, issues = self.resolve(schema, path, active)
        if not isinstance(schema, dict):
            return {}, issues + [{"code": "UNSUPPORTED_SCHEMA", "pointer": pointer(path)}]
        if any(key in schema for key in UNSUPPORTED):
            return {}, issues + [{"code": "UNSUPPORTED_SCHEMA_COMPOSITION", "pointer": origin}]
        if 'items' in schema:
            issues.append({'code':'ARRAY_ITEM_DATAFLOW_NOT_SUPPORTED','pointer':origin+'/items'})
        if schema.get('type') not in (None, 'object') and not isinstance(schema.get('type'),list):
            issues.append({'code':'NONOBJECT_SCHEMA_ROOT','pointer':origin})
        # References are tracked through recursive property descent, not just a ref chain.
        ref = self._ref_at(path)
        if ref:
            if ref in active:
                return {}, issues + [{"code": "RECURSIVE_REFERENCE", "pointer": pointer(path)}]
            active = active + (ref,)
        path = unpointer(origin)
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            raise ContractError("Schema properties must be an object")
        required = schema.get("required", [])
        if not isinstance(required, list) or any(not isinstance(v, str) for v in required):
            raise ContractError("Schema required must be a string array")
        types = schema.get("type")
        if isinstance(types, list):
            if not self.version.startswith("3.1.") or set(types) - {"string", "number", "integer", "boolean", "object", "array", "null"}:
                issues.append({"code": "UNSUPPORTED_TYPE_UNION", "pointer": origin})
            nonnull = [t for t in types if t != "null"]
            if len(nonnull) != 1:
                issues.append({"code": "UNSUPPORTED_TYPE_UNION", "pointer": origin})
        if self.version.startswith("3.1.") and "nullable" in schema:
            issues.append({"code": "OAS31_NULLABLE_KEYWORD", "pointer": origin})
        fields = {}
        for name, value in sorted(properties.items()):
            if not isinstance(value, dict):
                issues.append({"code": "BOOLEAN_OR_NONOBJECT_SCHEMA", "pointer": origin + "/properties/" + name})
                continue
            child, child_origin, child_issues = self.resolve(value, path + ("properties", name), active)
            issues += child_issues
            normalized = {k: v for k, v in child.items() if k not in ANNOTATIONS and k not in ("properties", "required", "$ref")}
            typ = normalized.get("type")
            nullable = bool(normalized.pop("nullable", False)) if self.version.startswith("3.0.") else False
            if isinstance(typ, list):
                nullable = "null" in typ
                normalized["type"] = sorted(t for t in typ if t != "null")
            elif typ:
                normalized["type"] = [typ]
            normalized["nullable"] = nullable
            fp = field_path + (name,)
            fields[fp] = {"path": list(fp), "pointer": child_origin, "required": name in required,
                          "schema": normalized, "leaf": not bool(child.get("properties"))}
            if child.get("properties") or ("$ref" in value and not child):
                nested, nested_issues = self.fields(value, path + ("properties", name), active, fp)
                fields.update(nested)
                issues += nested_issues
            if "items" in child:
                issues.append({"code": "ARRAY_ITEM_DATAFLOW_NOT_SUPPORTED", "pointer": child_origin + "/items"})
            if any(k in child for k in UNSUPPORTED):
                issues.append({"code": "UNSUPPORTED_SCHEMA_COMPOSITION", "pointer": child_origin})
        return fields, issues

    def _ref_at(self, path):
        node = self.data
        try:
            for part in path:
                node = node[part]
            return node.get("$ref") if isinstance(node, dict) else None
        except (KeyError, TypeError):
            return None

    def _operations(self):
        result, operation_ids = {}, set()
        for path, item in sorted(self.data["paths"].items()):
            if not isinstance(path, str) or not path.startswith("/") or not isinstance(item, dict):
                raise ContractError("Invalid OpenAPI path item")
            if "$ref" in item:
                self.issues.append({"code": "PATH_ITEM_REFERENCE_UNSUPPORTED", "pointer": pointer(("paths", path))})
                continue
            for method in sorted(METHODS & set(item)):
                op = item[method]
                if not isinstance(op, dict) or not isinstance(op.get("responses"), dict):
                    raise ContractError("Operation and responses must be objects")
                oid = op.get("operationId")
                if oid is not None:
                    if not isinstance(oid, str) or not oid or oid in operation_ids:
                        raise ContractError("operationId must be a unique nonempty string")
                    operation_ids.add(oid)
                base = ("paths", path, method)
                issues, request, responses = [], {}, {}
                if "requestBody" in op:
                    body, body_origin, body_issues = self.resolve(op["requestBody"], base + ("requestBody",))
                    issues += body_issues
                    if not isinstance(body, dict) or not isinstance(body.get("content", {}), dict):
                        raise ContractError("Request body content must be an object")
                    content = body.get("content", {})
                    if "application/json" in content:
                        request, found = self.fields(content["application/json"].get("schema", {}), unpointer(body_origin) + ("content", "application/json", "schema"))
                        issues += found
                    else:
                        issues.append({"code": "NON_JSON_REQUEST", "pointer": pointer(base)})
                for status, response in sorted(op["responses"].items()):
                    response, response_origin, found = self.resolve(response, base + ("responses", status))
                    issues += found
                    if not isinstance(response, dict) or not isinstance(response.get("content", {}), dict):
                        raise ContractError("Response content must be an object")
                    content = response.get("content", {})
                    if "application/json" in content:
                        fields, found = self.fields(content["application/json"].get("schema", {}), unpointer(response_origin) + ("content", "application/json", "schema"))
                        responses[str(status)] = fields
                        issues += found
                parameters = {}
                for location, rows in ((('paths', path, 'parameters'), item.get('parameters', [])), (base + ('parameters',), op.get('parameters', []))):
                    if not isinstance(rows, list):
                        raise ContractError('Parameters must be arrays')
                    for index, row in enumerate(rows):
                        value, origin, found = self.resolve(row, location + (index,))
                        issues += found
                        if not isinstance(value.get('name'), str) or value.get('in') not in ('path','query','header','cookie'):
                            raise ContractError('Invalid parameter')
                        parameters[(value['in'],value['name'])] = {'required': value.get('required',False), 'schema':value.get('schema',{}), 'pointer':origin}
                servers = op.get("servers", item.get("servers", self.data.get("servers", [])))
                result[(method.upper(), path)] = Operation(method.upper(), path, oid, pointer(base), request,
                    responses, parameters, servers, op.get('security', self.data.get('security', [])), issues)
        return result


def compare(old_data, new_data):
    old, new = Document(old_data, "old"), Document(new_data, "new")
    changes, mappings, pairs = [], [], []
    used = set()
    by_id = {o.operation_id: o for o in new.operations.values() if o.operation_id}
    def add(kind, before, after, area, old_field=None, new_field=None, **extra):
        identity = [kind, before.key if before else None, after.key if after else None, area,
                    old_field.get('path') if old_field else None, new_field.get('path') if new_field else None, extra]
        change = {"id":stable_id('change',identity),"kind":kind,"area":area,
                  "old_operation":before.key if before else None,"new_operation":after.key if after else None,
                  "operation_id":before.operation_id if before else after.operation_id,
                  "old_pointer":old_field['pointer'] if old_field else before.pointer if before else None,
                  "new_pointer":new_field['pointer'] if new_field else after.pointer if after else None,
                  "old_field":old_field['path'] if old_field else None,"new_field":new_field['path'] if new_field else None,
                  "old_schema":old_field["schema"] if old_field else None,
                  "new_schema":new_field["schema"] if new_field else None,
                  "new_required":new_field["required"] if new_field else None,
                  "potentially_breaking":bool(kind == "request_field_added" and new_field and new_field["required"]) or kind in ('operation_removed','endpoint_path_changed','request_field_removed','response_field_removed','request_required_added','parameter_required_added','request_schema_changed','response_schema_changed','response_required_removed','operation_metadata_changed','security_changed','servers_changed'),
                  **extra}
        changes.append(change)
        return change
    for key, before in sorted(old.operations.items()):
        after = new.operations.get(key)
        pairing = 'same_method_path'
        if after is None and before.operation_id in by_id:
            candidate=by_id[before.operation_id]
            if candidate.method==before.method:
                after=candidate
                pairing='unique_operation_id'
        if after is None:
            add('operation_removed',before,None,'operation')
            continue
        if after.key in used:
            raise ContractError('Ambiguous operation pairing')
        used.add(after.key)
        pairs.append({'old':before.key,'new':after.key,'basis':pairing})
        if before.path!=after.path:
            add('endpoint_path_changed',before,after,'operation')
        if before.security != after.security:
            add('security_changed',before,after,'security',requires_review=True)
        if before.servers != after.servers:
            add('servers_changed',before,after,'operation',requires_review=True)
        def metadata(document, operation):
            node = document.data
            for part in unpointer(operation.pointer):
                node = node[part]
            def strip(value):
                if isinstance(value, dict):
                    return {k:strip(v) for k,v in value.items()
                        if k not in ANNOTATIONS | {'properties','operationId','servers','security'}
                        and not (k == 'required' and isinstance(v,list))}
                if isinstance(value, list):
                    return [strip(v) for v in value]
                return value
            return strip(node)
        if metadata(old,before) != metadata(new,after):
            add('operation_metadata_changed',before,after,'operation',requires_review=True)
        groups=[('request',before.request,after.request)]
        for status in sorted(set(before.responses)|set(after.responses)):
            groups.append(('response:'+status,before.responses.get(status,{}),after.responses.get(status,{})))
        for area, left, right in groups:
            direction='request' if area=='request' else 'response'
            removed,added=[],[]
            for field in sorted(set(left)-set(right)):
                removed.append((left[field],add(direction+'_field_removed',before,after,area,left[field],None)))
            for field in sorted(set(right)-set(left)):
                added.append((right[field],add(direction+'_field_added',before,after,area,None,right[field])))
            for field in sorted(set(left)&set(right)):
                if left[field]['schema']!=right[field]['schema']:
                    add(direction+'_schema_changed',before,after,area,left[field],right[field],requires_review=True)
                if left[field]['required']!=right[field]['required']:
                    add(direction+('_required_added' if right[field]['required'] else '_required_removed'),before,after,area,left[field],right[field])
            for left_field,left_change in removed:
                if not left_field['leaf']:
                    continue
                candidates=[(f,c) for f,c in added if f['leaf'] and f['schema']==left_field['schema']]
                for right_field,right_change in candidates:
                    mappings.append({'id':stable_id('mapping',[left_change['id'],right_change['id']]),
                        'kind':'request_field' if direction=='request' else 'response_field','area':area,
                        'old_operation':before.key,'new_operation':after.key,'old_field':left_field['path'],
                        'new_field':right_field['path'],'old_pointer':left_field['pointer'],'new_pointer':right_field['pointer'],
                        'change_ids':[left_change['id'],right_change['id']], 'status':'proposed',
                        'basis':'matching_structural_shape_not_semantic_proof','ambiguous':len(candidates)!=1 or sum(1 for f,c in removed if f['leaf'] and f['schema']==right_field['schema'])!=1})
        for parameter in sorted(set(before.parameters)|set(after.parameters)):
            a,b=before.parameters.get(parameter),after.parameters.get(parameter)
            if a!=b:
                # Source pointers themselves do not constitute a parameter change.
                if a and b and {k:v for k,v in a.items() if k!='pointer'}=={k:v for k,v in b.items() if k!='pointer'}:
                    continue
                add('parameter_required_added' if b and b['required'] and (not a or not a['required']) else 'parameter_changed',before,after,'parameter',
                    parameter_location=parameter[0],parameter_name=parameter[1],requires_review=True)
    for after in new.operations.values():
        if after.key not in used:
            add('operation_added',None,after,'operation')
    issues=old.issues+new.issues
    for doc in (old,new):
        for op in doc.operations.values():
            issues += [dict(v,document=doc.label,operation=op.key) for v in op.issues]
    return {'changes':changes,'mapping_candidates':mappings,'operation_pairs':pairs,'contract_issues':issues}, old, new
