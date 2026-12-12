"""Bounded OpenAPI/Python migration engine. Python 3.12+, standard library only.

Analysis never executes supplied source. Execution is restricted to the exact
first-party fixture and its independently reconstructed, single-key patch.
"""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
MAX_SOURCE_BYTES = 256_000
MAX_FILES = 30
MAX_CONTRACT_BYTES = 512_000
MAX_CONTRACT_NODES = 30_000
MAX_OPERATIONS = 300
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


class EngineError(ValueError):
    pass


def digest(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sample_input():
    return json.loads((ROOT / "fixtures" / "sample.json").read_text(encoding="utf-8"))


def validate_input(value):
    if not isinstance(value, dict):
        raise EngineError("Supply an input object.")
    for side in ("old_spec", "new_spec"):
        spec = value.get(side)
        if not isinstance(spec, dict) or not re.fullmatch(r"3\.0\.\d+", str(spec.get("openapi", ""))):
            raise EngineError(f"{side}: this release supports OpenAPI 3.0 JSON documents.")
        if not isinstance(spec.get("paths"), dict):
            raise EngineError(f"{side}: paths must be an object.")
        _validate_contract(spec, side)
    files = value.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise EngineError(f"Provide between 1 and {MAX_FILES} Python source files.")
    seen = set()
    total = 0
    for file in files:
        if not isinstance(file, dict):
            raise EngineError("Each source file needs path and content fields.")
        path, content = file.get("path"), file.get("content")
        if not isinstance(path, str) or not isinstance(content, str):
            raise EngineError("Each source file needs text path and content fields.")
        parts = PurePosixPath(path)
        if (not path.endswith(".py") or parts.is_absolute() or ".." in parts.parts
                or "\\" in path or ":" in path or str(parts) != path
                or any(ord(char) < 32 for char in path)
                or any(part.endswith((".", " ")) for part in parts.parts)):
            raise EngineError("Use relative .py file paths without traversal or drive names.")
        if path.casefold() in seen:
            raise EngineError("Source paths must be unique, including case.")
        seen.add(path.casefold())
        total += len(content.encode("utf-8"))
        if total > MAX_SOURCE_BYTES:
            raise EngineError("Source input exceeds the 256 KB analysis limit.")
        try:
            ast.parse(content, filename=path)
        except SyntaxError as error:
            raise EngineError(f"{path}:{error.lineno}: Python syntax error: {error.msg}") from error
    return value


def _validate_contract(spec, side):
    try:
        encoded = json.dumps(spec, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise EngineError(f"{side}: contract must contain finite JSON values without cycles.") from None
    if len(encoded) > MAX_CONTRACT_BYTES:
        raise EngineError(f"{side}: contract exceeds the 512 KB analysis limit.")
    _check_refs(spec, budget=[MAX_CONTRACT_NODES])
    count = 0
    for path, item in spec["paths"].items():
        if not isinstance(path, str) or not path.startswith("/"):
            raise EngineError(f"{side}: each API path must start with /.")
        if not isinstance(item, dict):
            raise EngineError(f"{side}: path item {path} must be an object.")
        resolved = _resolve(item, spec)
        _validate_parameters(resolved.get("parameters", []), spec, f"{side}: {path}")
        for method, operation in resolved.items():
            if method not in HTTP_METHODS:
                continue
            count += 1
            if count > MAX_OPERATIONS:
                raise EngineError(f"{side}: more than {MAX_OPERATIONS} operations are outside this analysis profile.")
            if not isinstance(operation, dict):
                raise EngineError(f"{side}: {method.upper()} {path} must be an operation object.")
            operation = _resolve(operation, spec)
            label = f"{side}: {method.upper()} {path}"
            _validate_parameters(operation.get("parameters", []), spec, label)
            if "requestBody" in operation:
                body = operation["requestBody"]
                if not isinstance(body, dict):
                    raise EngineError(f"{label}: requestBody must be an object.")
                body = _resolve(body, spec)
                content = body.get("content", {})
                if not isinstance(content, dict):
                    raise EngineError(f"{label}: requestBody.content must be an object.")
                media = content.get("application/json", {})
                if not isinstance(media, dict):
                    raise EngineError(f"{label}: application/json must be an object.")
                _validate_schema(media.get("schema", {}), spec, label)
            if not isinstance(operation.get("responses", {}), dict):
                raise EngineError(f"{label}: responses must be an object.")


def _validate_schema(schema, spec, label, depth=0):
    if depth > 30:
        raise EngineError(f"{label}: schema nesting exceeds supported depth.")
    if not isinstance(schema, dict):
        raise EngineError(f"{label}: schema must be an object.")
    schema = _resolve(schema, spec)
    if "type" in schema and (not isinstance(schema["type"], str) or schema["type"] not in {"string", "number", "integer", "boolean", "array", "object"}):
        raise EngineError(f"{label}: schema.type must be a supported OpenAPI 3.0 type name.")
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        raise EngineError(f"{label}: schema.properties must be an object.")
    if "required" in schema and (not isinstance(schema["required"], list) or any(not isinstance(x, str) for x in schema["required"])):
        raise EngineError(f"{label}: schema.required must be a list of field names.")
    if "enum" in schema and not isinstance(schema["enum"], list):
        raise EngineError(f"{label}: schema.enum must be a list.")
    for name, child in properties.items():
        if not isinstance(name, str):
            raise EngineError(f"{label}: property names must be strings.")
        _validate_schema(child, spec, label, depth + 1)
    # Nested schemas are validated structurally, but remain outside repair.
    for combinator in ("allOf", "oneOf", "anyOf"):
        if combinator in schema:
            if not isinstance(schema[combinator], list):
                raise EngineError(f"{label}: {combinator} must be a list of schemas.")
            for child in schema[combinator]:
                _validate_schema(child, spec, label, depth + 1)
    if "items" in schema:
        _validate_schema(schema["items"], spec, label, depth + 1)


def _validate_parameters(parameters, spec, label):
    if not isinstance(parameters, list):
        raise EngineError(f"{label}: parameters must be a list.")
    seen = set()
    for parameter in parameters:
        if not isinstance(parameter, dict):
            raise EngineError(f"{label}: each parameter must be an object.")
        parameter = _resolve(parameter, spec)
        if not isinstance(parameter.get("name"), str) or parameter.get("in") not in {"query", "header", "path", "cookie"}:
            raise EngineError(f"{label}: each parameter needs a name and supported in location.")
        identity = (parameter["name"], parameter["in"])
        if identity in seen:
            raise EngineError(f"{label}: duplicate parameter {parameter['name']}.")
        seen.add(identity)
        _validate_schema(parameter.get("schema", {}), spec, label)


def _check_refs(value, depth=0, budget=None):
    budget = budget if budget is not None else [MAX_CONTRACT_NODES]
    budget[0] -= 1
    if budget[0] < 0:
        raise EngineError("Contract contains too many nodes for bounded analysis.")
    if depth > 80:
        raise EngineError("Contract nesting exceeds supported depth.")
    if isinstance(value, dict):
        if "$ref" in value:
            ref = value["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                raise EngineError("Only local #/ contract references are supported; external references are not fetched.")
        for child in value.values():
            _check_refs(child, depth + 1, budget)
    elif isinstance(value, list):
        for child in value:
            _check_refs(child, depth + 1, budget)


def _resolve(obj, spec, chain=()):
    if not isinstance(obj, dict):
        return {}
    if "$ref" not in obj:
        return obj
    ref = obj["$ref"]
    if ref in chain or len(chain) >= 20:
        raise EngineError("Cyclic contract references are outside this release's supported profile.")
    current = spec
    try:
        for part in ref[2:].split("/"):
            current = current[part.replace("~1", "/").replace("~0", "~")]
    except (KeyError, TypeError):
        raise EngineError(f"Unresolved local contract reference: {ref}") from None
    if not isinstance(current, dict):
        raise EngineError(f"Contract reference {ref} must resolve to an object.")
    return _resolve(current, spec, chain + (ref,))


def _ptr(text):
    return text.replace("~", "~0").replace("/", "~1")


def _request_fields(op, spec):
    body = _resolve(op.get("requestBody", {}), spec)
    schema = _resolve(body.get("content", {}).get("application/json", {}).get("schema", {}), spec)
    if any(k in schema for k in ("allOf", "oneOf", "anyOf")):
        return None
    return {key: _resolve(val, spec) for key, val in schema.get("properties", {}).items()}


def _query_fields(op, path_item, spec):
    fields = {}
    for p in path_item.get("parameters", []) + op.get("parameters", []):
        p = _resolve(p, spec)
        if p.get("in") == "query":
            fields[p.get("name", "")] = _resolve(p.get("schema", {}), spec)
    return fields


def _resolved_pointer(obj, spec, pointer):
    seen = set()
    while "$ref" in obj:
        ref = obj["$ref"]
        if ref in seen or len(seen) >= 20:
            raise EngineError("Cyclic contract reference cannot produce field evidence.")
        seen.add(ref)
        pointer = ref[1:]
        current = spec
        try:
            for part in ref[2:].split("/"):
                current = current[part.replace("~1", "/").replace("~0", "~")]
        except (KeyError, TypeError):
            raise EngineError(f"Unresolved local contract reference: {ref}") from None
        if not isinstance(current, dict):
            raise EngineError(f"Contract reference {ref} must resolve to an object.")
        obj = current
    return obj, pointer


def _field_pointer(spec, operation, path_item, method, path, keyword, field):
    base = f"/paths/{_ptr(path)}/{method}"
    if keyword == "json":
        body, body_pointer = _resolved_pointer(operation.get("requestBody", {}), spec, base + "/requestBody")
        schema = body.get("content", {}).get("application/json", {}).get("schema", {})
        _, schema_pointer = _resolved_pointer(schema, spec, body_pointer + "/content/application~1json/schema")
        return schema_pointer + "/properties/" + _ptr(field)
    # Operation-level parameters override a path-level declaration of the same
    # identity. Return the actual declaration pointer, including array index.
    for parameters, pointer in ((operation.get("parameters", []), base + "/parameters"),
                                (path_item.get("parameters", []), f"/paths/{_ptr(path)}/parameters")):
        for index, parameter in enumerate(parameters):
            parameter, resolved_pointer = _resolved_pointer(parameter, spec, pointer + f"/{index}")
            if parameter.get("in") == "query" and parameter.get("name") == field:
                return resolved_pointer
    return base + "/parameters"


def _required_fields(operation, spec, path_item, keyword):
    if keyword == "json":
        body = _resolve(operation.get("requestBody", {}), spec)
        schema = _resolve(body.get("content", {}).get("application/json", {}).get("schema", {}), spec)
        return set(schema.get("required", []))
    fields = {}
    for parameter in path_item.get("parameters", []) + operation.get("parameters", []):
        parameter = _resolve(parameter, spec)
        if parameter.get("in") == "query":
            fields[parameter["name"]] = parameter.get("required", False)
    return {name for name, required in fields.items() if required}


def _primitive_compatible(old, new):
    primitive = {"string", "number", "integer", "boolean"}
    if not isinstance(old.get("type"), str) or old.get("type") not in primitive or old.get("type") != new.get("type"):
        return False
    annotations = {"title", "description", "deprecated", "example", "examples", "externalDocs"}
    constraints = lambda schema: {k: v for k, v in schema.items() if k not in annotations}
    # Same primitive type alone does not establish compatible enum/format/
    # bounds/pattern/nullability. Changed constraints require manual review.
    return constraints(old) == constraints(new)


def _operations(spec):
    result = {}
    for path, item in spec["paths"].items():
        item = _resolve(item, spec)
        for method, op in item.items():
            if method in HTTP_METHODS and isinstance(op, dict):
                result[(method, path)] = (_resolve(op, spec), item)
    return result


def _literal_url(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return urlsplit(node.value).path
    if isinstance(node, ast.JoinedStr):
        # A base URL variable followed by a literal path is permitted. Dynamic
        # path segments cannot be bound reliably and are reported separately.
        chunks = [x.value for x in node.values if isinstance(x, ast.Constant) and isinstance(x.value, str)]
        suffix = chunks[-1] if chunks else ""
        if suffix.startswith("/") and len(node.values) == 2 and isinstance(node.values[0], ast.FormattedValue):
            return suffix
    return None


class _Scope:
    def __init__(self, kind, parent=None):
        self.kind, self.parent, self.bindings = kind, parent, {}

    def bind(self, name, kind="unknown", method=None, line=0):
        self.bindings.setdefault(name, []).append((kind, method, line))


class _Bindings(ast.NodeVisitor):
    """Conservative lexical binding analysis, not whole-program data flow.

    A local binding shadows outer imports even when the assignment occurs
    later. Rebinding or import ambiguity blocks automation rather than guessing
    which object receives the call.
    """
    def __init__(self, tree):
        self.scope = _Scope("module")
        self.calls, self.imported_names, self.tainted = {}, set(), set()
        self.visit(tree)

    def visit_Call(self, node):
        self.calls[node] = self.scope
        # Obvious monkeypatching also invalidates imported bindings. General
        # dynamic mutation cannot be established by this bounded scanner.
        if isinstance(node.func, ast.Name) and node.func.id in {"setattr", "delattr"} and node.args and isinstance(node.args[0], ast.Name):
            self.tainted.add(node.args[0].id)
        self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.scope.bind(node.id, line=node.lineno)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)) and isinstance(node.value, ast.Name):
            self.tainted.add(node.value.id)
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            kind = "module" if alias.name in {"httpx", "requests"} else "unknown"
            self.scope.bind(name, kind, line=node.lineno)
            if kind != "unknown":
                self.imported_names.add(name)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            name = alias.asname or alias.name
            kind = "function" if node.level == 0 and node.module in {"httpx", "requests"} and alias.name in HTTP_METHODS else "unknown"
            self.scope.bind(name, kind, alias.name, node.lineno)
            if kind != "unknown":
                self.imported_names.add(name)
            if alias.name == "*":
                self.tainted.add("*")

    def _function(self, node):
        if not isinstance(node, ast.Lambda):
            self.scope.bind(node.name, line=node.lineno)
            for decorator in node.decorator_list:
                self.visit(decorator)
        for default in node.args.defaults + node.args.kw_defaults:
            if default:
                self.visit(default)
        outer = self.scope
        self.scope = _Scope("function", outer)
        arguments = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        if node.args.vararg:
            arguments.append(node.args.vararg)
        if node.args.kwarg:
            arguments.append(node.args.kwarg)
        for arg in arguments:
            self.scope.bind(arg.arg, line=arg.lineno)
        if isinstance(node, ast.Lambda):
            self.visit(node.body)
        else:
            for child in node.body:
                self.visit(child)
        self.scope = outer

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function
    visit_Lambda = _function

    def visit_ClassDef(self, node):
        self.scope.bind(node.name, line=node.lineno)
        outer = self.scope
        for child in node.bases + node.decorator_list:
            self.visit(child)
        self.scope = _Scope("class", outer)
        for child in node.body:
            self.visit(child)
        self.scope = outer

    def _comprehension(self, node):
        outer = self.scope
        self.scope = _Scope("comprehension", outer)
        self.generic_visit(node)
        self.scope = outer

    visit_ListComp = _comprehension
    visit_SetComp = _comprehension
    visit_DictComp = _comprehension
    visit_GeneratorExp = _comprehension

    def visit_ExceptHandler(self, node):
        if node.name:
            self.scope.bind(node.name, line=node.lineno)
        self.generic_visit(node)

    def visit_Global(self, node):
        for name in node.names:
            self.scope.bind(name, line=node.lineno)

    visit_Nonlocal = visit_Global

    def resolved(self, call, name):
        if name in self.tainted or "*" in self.tainted:
            return None
        scope = self.calls[call]
        nearest = scope
        while scope:
            # Methods resolve unqualified names through globals, not class
            # body attributes. Skipping a class is safe for lexical lookup.
            if scope.kind == "class" and scope is not nearest:
                scope = scope.parent
                continue
            bindings = scope.bindings.get(name, [])
            if bindings:
                if len(bindings) != 1 or bindings[0][0] == "unknown":
                    return None
                binding = bindings[0]
                if scope is nearest and binding[2] >= call.lineno:
                    return None
                return binding
            scope = scope.parent
        return None


def _locate(files, method, path, old_field, keyword):
    usages, unresolved = [], []
    for file in files:
        source = file["content"]
        tree = ast.parse(source)
        bindings = _Bindings(tree)
        for node in bindings.calls:
            name = None
            attribute = isinstance(node.func, ast.Attribute) and node.func.attr == method and isinstance(node.func.value, ast.Name)
            if attribute:
                name = node.func.value.id
            elif isinstance(node.func, ast.Name):
                name = node.func.id
            resolved = bindings.resolved(node, name) if name else None
            direct = bool(resolved and ((attribute and resolved[0] == "module") or (not attribute and resolved[:2] == ("function", method))))
            if not direct:
                if name in bindings.imported_names:
                    unresolved.append({"path": file["path"], "line": node.lineno, "reason": "HTTP import binding is shadowed, reassigned or ambiguous; review this call manually."})
                continue
            url = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "url"), None)
            detected_path = _literal_url(url)
            if detected_path != path:
                if detected_path is None:
                    unresolved.append({"path": file["path"], "line": node.lineno, "reason": "Dynamic URL could not be associated with this operation."})
                continue
            payload = next((k.value for k in node.keywords if k.arg == keyword), None)
            if not isinstance(payload, ast.Dict):
                unresolved.append({"path": file["path"], "line": node.lineno, "reason": f"{keyword} is not a direct literal dictionary; aliases and wrappers need manual review."})
                continue
            keys = [k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None for k in payload.keys]
            if None in keys or len(keys) != len(set(keys)):
                unresolved.append({"path": file["path"], "line": node.lineno, "reason": "Dynamic, expanded or duplicate dictionary keys require manual review."})
                continue
            if old_field not in keys:
                continue
            key = payload.keys[keys.index(old_field)]
            if key.lineno != key.end_lineno:
                unresolved.append({"path": file["path"], "line": key.lineno, "reason": "Multiline dictionary key literals require manual review."})
                continue
            usages.append({"path": file["path"], "line": key.lineno, "column": key.col_offset + 1,
                           "end_line": key.end_lineno, "end_column": key.end_col_offset,
                           "keys": keys, "context": source.splitlines()[key.lineno - 1].strip(),
                           "match_basis": "HTTP method and path only; API host/origin binding is not established. Review the complete call context."})
    return usages, unresolved


def analyze(value):
    validate_input(value)
    old_ops, new_ops = _operations(value["old_spec"]), _operations(value["new_spec"])
    findings, unresolved = [], []
    for method, path in sorted(old_ops):
        old_op, old_path = old_ops[(method, path)]
        operation = f"{method.upper()} {path}"
        pointer = f"/paths/{_ptr(path)}/{method}"
        if (method, path) not in new_ops:
            findings.append({"id": digest([operation, "operation_removed"])[:16], "operation": operation,
                             "kind": "operation_removed", "old_field": None, "new_field": None,
                             "evidence": {"old": pointer, "new": "/paths"}, "usages": [],
                             "repair_supported": False, "inferred": False, "reason": "Removed operations require a reviewed replacement and manual migration."})
            continue
        new_op, new_path = new_ops[(method, path)]
        old_security = old_op.get("security", value["old_spec"].get("security", []))
        new_security = new_op.get("security", value["new_spec"].get("security", []))
        if old_security != new_security:
            findings.append({"id": digest([operation, "security"])[:16], "operation": operation,
                             "kind": "authentication_changed", "old_field": None, "new_field": None,
                             "evidence": {"old": pointer + "/security", "new": pointer + "/security"}, "usages": [],
                             "repair_supported": False, "inferred": False,
                             "reason": "Authentication requirements changed. Credentials and deployment configuration require manual review."})
        for scope, keyword, old_fields, new_fields in (
            ("request_field", "json", _request_fields(old_op, value["old_spec"]), _request_fields(new_op, value["new_spec"])),
            ("query_parameter", "params", _query_fields(old_op, old_path, value["old_spec"]), _query_fields(new_op, new_path, value["new_spec"]))):
            if old_fields is None or new_fields is None:
                unresolved.append({"operation": operation, "reason": "Composed request schemas are outside this repair profile."})
                continue
            removed, added = sorted(old_fields.keys() - new_fields.keys()), sorted(new_fields.keys() - old_fields.keys())
            old_required = _required_fields(old_op, value["old_spec"], old_path, keyword)
            new_required = _required_fields(new_op, value["new_spec"], new_path, keyword)
            for old_name in removed:
                new_name = added[0] if len(removed) == len(added) == 1 else None
                usages, gaps = _locate(value["files"], method, path, old_name, keyword)
                unresolved.extend(gaps)
                compatible = bool(new_name and _primitive_compatible(old_fields[old_name], new_fields[new_name])
                                  and (old_name in old_required) == (new_name in new_required))
                collision = new_name and any(new_name in u["keys"] for u in usages)
                supported = compatible and bool(usages) and not gaps and not collision
                reason = ("A removal and addition may be a rename. Confirm the meaning before preparing the candidate."
                          if supported else "Manual review required: replacement is ambiguous, incompatible, unlocated, dynamic or collides with an existing key.")
                findings.append({"id": digest([operation, scope, old_name, new_name])[:16], "operation": operation,
                                 "kind": f"{scope}_mapping" if new_name else f"{scope}_removed", "old_field": old_name,
                                 "new_field": new_name, "evidence": {"old": _field_pointer(value["old_spec"], old_op, old_path, method, path, keyword, old_name),
                                 "new": _field_pointer(value["new_spec"], new_op, new_path, method, path, keyword, new_name) if new_name else pointer,
                                 "old_schema": old_fields[old_name], "new_schema": new_fields.get(new_name)},
                                 "usages": usages, "repair_supported": bool(supported), "inferred": bool(new_name), "reason": reason,
                                 "keyword": keyword, "method": method, "path": path})
            if not (len(removed) == len(added) == 1):
                for field in added:
                    findings.append({"id": digest([operation, scope, field, "added"])[:16], "operation": operation,
                                     "kind": "required_field_added" if field in new_required else "optional_field_added",
                                     "old_field": None, "new_field": field,
                                     "evidence": {"old": pointer, "new": _field_pointer(value["new_spec"], new_op, new_path, method, path, keyword, field)},
                                     "usages": [], "repair_supported": False, "inferred": False,
                                     "reason": "Added field needs a reviewed value; this release cannot infer new business data."})
            for field in sorted(old_fields.keys() & new_fields.keys()):
                if old_fields[field] != new_fields[field] or (field in old_required) != (field in new_required):
                    findings.append({"id": digest([operation, scope, field, "schema_changed"])[:16], "operation": operation,
                                     "kind": "field_schema_changed", "old_field": field, "new_field": field,
                                     "evidence": {"old": _field_pointer(value["old_spec"], old_op, old_path, method, path, keyword, field),
                                                  "new": _field_pointer(value["new_spec"], new_op, new_path, method, path, keyword, field)},
                                     "usages": [], "repair_supported": False,
                                     "inferred": False, "reason": "Field schema or requiredness changed; automatic repair is not supported."})
        if old_op.get("responses", {}) != new_op.get("responses", {}):
            findings.append({"id": digest([operation, "responses"])[:16], "operation": operation,
                             "kind": "response_changed", "old_field": None, "new_field": None,
                             "evidence": {"old": pointer + "/responses", "new": pointer + "/responses"}, "usages": [],
                             "repair_supported": False, "inferred": False,
                             "reason": "Response contract changed; inspect downstream parsing manually. This release does not repair responses."})
    return {"findings": findings, "coverage": {"files_scanned": len(value["files"]), "unresolved": unresolved,
            "limitations": ["Only direct requests/httpx module calls and imported HTTP functions with literal json/params dictionaries are matched.",
                            "Call-site matching uses HTTP method and path, not a proved API host/origin. Review whether each call belongs to the intended provider.",
                            "Client instances, wrappers, aliases of payloads, dynamic paths, response data flow, auth and deployment behavior are not analyzed completely.",
                            "Contract comparison covers top-level request/query fields and raw response changes; it is not a complete OpenAPI breaking-change detector. Auth, requiredness, nested schemas and SDK behavior need separate review.",
                            "Analysis findings do not establish that the entire application is unaffected or migrated."]},
            "summary": {"contract_changes": len(findings), "candidate_call_sites": sum(len(f["usages"]) for f in findings),
                        "supported_repairs": sum(bool(f["repair_supported"]) for f in findings), "unresolved": len(unresolved)},
            "source_hash": digest(value), "mode": "deterministic", "model_used": False}


def _replace_key(source, usage, new_name):
    lines = source.splitlines(keepends=True)
    index = usage["line"] - 1
    raw = lines[index].encode("utf-8")
    start, end = usage["column"] - 1, usage["end_column"]
    token = raw[start:end].decode("utf-8")
    # Preserve a simple literal's quote style; other Python string syntax is
    # valid but a JSON escaped string is a safe source replacement.
    if token.startswith("'") and all(c not in new_name for c in "'\\\r\n\t"):
        replacement = "'" + new_name + "'"
    else:
        replacement = json.dumps(new_name, ensure_ascii=False)
    lines[index] = (raw[:start] + replacement.encode("utf-8") + raw[end:]).decode("utf-8")
    return "".join(lines)


def build_candidate(value, finding_id):
    report = analyze(value)
    finding = next((f for f in report["findings"] if f["id"] == finding_id), None)
    if not finding or not finding["repair_supported"]:
        raise EngineError("This finding has no supported automatic patch. Review its evidence manually.")
    files = copy.deepcopy(value["files"])
    for file in files:
        for usage in sorted((u for u in finding["usages"] if u["path"] == file["path"]), key=lambda u: (u["line"], u["column"]), reverse=True):
            file["content"] = _replace_key(file["content"], usage, finding["new_field"])
        ast.parse(file["content"], filename=file["path"])
    diffs = []
    for old, new in zip(value["files"], files):
        if old["content"] != new["content"]:
            diffs.append("".join(difflib.unified_diff(old["content"].splitlines(keepends=True), new["content"].splitlines(keepends=True),
                                                    fromfile="a/" + old["path"], tofile="b/" + new["path"])))
    diff = "".join(diffs)
    if not diff:
        raise EngineError("The candidate made no source changes.")
    return {"files": files, "diff": diff, "finding_id": finding_id, "source_hash": digest(value),
            "candidate_hash": digest(files), "checks": [{"name": "Python AST parsing", "status": "passed"},
            {"name": "Edits constrained to selected literal dictionary keys", "status": "passed"},
            {"name": "Behavioral verification", "status": "not_run"}],
            "rationale": f"Replace the {finding['keyword']} key {finding['old_field']} with {finding['new_field']} at {len(finding['usages'])} located call site(s), preserving each value. Mapping meaning requires developer confirmation.",
            "mode": "deterministic", "model_used": False}


def verify(value, candidate):
    """Actually execute the immutable registered fixture in three combinations.

    Arbitrary user inputs and arbitrary proposed code never enter this runner.
    This is a controlled first-party demonstration, not a general code sandbox.
    """
    registered = sample_input()
    expected = build_candidate(registered, analyze(registered)["findings"][0]["id"])
    relevant = lambda obj: {k: obj.get(k) for k in ("old_spec", "new_spec", "files")}
    if relevant(value) != relevant(registered) or candidate.get("files") != expected["files"]:
        return {"status": "unsupported", "executed": False, "matrix": [],
                "reason": "This runner executes only the exact registered sample and its reconstructed patch. Custom source is available for analysis/review/export only.",
                "limits": ["No arbitrary source or test commands execute on the host."]}
    if not (ROOT / "vendor" / "httpx" / "__init__.py").is_file():
        raise EngineError("The registered runner needs the bundled real HTTPX dependency. Restore vendor/ from the release; no adapter fallback is used.")
    records = []
    for label, files, key in (("Original / old API", registered["files"], "user_id"),
                              ("Original / new API", registered["files"], "customer_id"),
                              ("Candidate / new API", expected["files"], "customer_id")):
        records.append(_run_fixture(label, files[0]["content"], key))
    success = records[0]["passed"] == records[0]["total"] == 4 and records[1]["failed"] == 4 and records[2]["passed"] == records[2]["total"] == 4
    return {"status": "passed" if success else "failed", "executed": True, "matrix": records,
            "reason": "The approved candidate restored all four declared request/response behavior cases." if success else "The controlled comparison did not meet the expected behavior matrix.",
            "environment": {"python": sys.version.split()[0], "platform": sys.platform,
                            "httpx": records[0].get("httpx_version", "unavailable"),
                            "runner": "Registered first-party fixture subprocess using real vendored HTTPX; loopback HTTP server"},
            "limits": ["This is a first-party fixture demonstration, not isolated execution of customer code.",
                       "Four behavior cases do not establish production correctness, webhook compatibility or complete migration coverage.",
                       "Custom source behavioral verification is unsupported in this release."],
            "candidate_hash": digest(expected["files"]), "test_profile": "registered-customer-request-v1"}


def _run_fixture(label, source, key):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            try:
                payload = json.loads(self.rfile.read(min(length, 4096)))
                valid = self.path == "/customers" and set(payload) == {key} and isinstance(payload[key], str)
                code, body = (200, {"customer_id": payload[key], "status": "active"}) if valid else (422, {"error": f"Expected exactly {key}"})
            except (ValueError, TypeError, KeyError):
                code, body = 400, {"error": "Invalid request"}
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="migration-registered-") as folder:
            directory = Path(folder)
            (directory / "client.py").write_text(source, encoding="utf-8")
            (directory / "run_checks.py").write_bytes((ROOT / "fixtures" / "run_checks.py").read_bytes())
            completed = subprocess.run([sys.executable, "-B", "run_checks.py", f"http://127.0.0.1:{server.server_port}", str(ROOT / "vendor")],
                                       cwd=directory, capture_output=True, text=True, timeout=15,
                                       env={"SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"})
            try:
                results = json.loads(completed.stdout)
            except ValueError:
                results = {"passed": 0, "failed": 4, "total": 4, "cases": [], "error": "Fixture runner output was invalid."}
            results.update({"label": label, "exit_code": completed.returncode, "log": (completed.stdout + completed.stderr)[-12000:]})
            return results
    except subprocess.TimeoutExpired:
        return {"label": label, "passed": 0, "failed": 4, "total": 4, "cases": [], "error": "Registered fixture timed out.", "log": "Timed out", "exit_code": -1}
    finally:
        server.shutdown()
        server.server_close()

