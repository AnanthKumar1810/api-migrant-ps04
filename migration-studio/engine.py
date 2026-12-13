"""Bounded OpenAPI/Python migration engine. Python 3.12+, standard library only.

Analysis never executes supplied source. Custom verification is delegated to the qualified Linux worker; this module
executes only exact first-party profiles and their reconstructed declared edits.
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
from alias_analysis import resolve_payload
from candidate_validation import protected_path, validate_candidate, ValidationError
from transport_migration import transport_finding
import response_mappings
import response_verification
import shared_payloads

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


def verification_profile(value):
    if response_verification.registered(value):
        return 'registered-invoice-response-v1'
    sample = sample_input()
    if all(value.get(k) == sample[k] for k in ('old_spec', 'new_spec', 'files')):
        return 'registered-customer-request-v1'
    return None


def validate_input(value):
    _validated_trees(value)
    return value


def _validated_trees(value):
    trees = {}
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
            trees[path] = ast.parse(content, filename=path)
        except SyntaxError as error:
            raise EngineError(f"{path}:{error.lineno}: Python syntax error: {error.msg}") from error
    return trees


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


def _other_parameters(spec, operation, path_item, base):
    result = {}
    for owner, pointer in ((path_item, base.rsplit('/', 1)[0]), (operation, base)):
        for index, parameter in enumerate(owner.get('parameters', [])):
            parameter, declaration = _resolved_pointer(parameter, spec, pointer + '/parameters/' + str(index))
            if parameter.get('in') != 'query':
                result[(parameter.get('in'), parameter.get('name'))] = (parameter, declaration)
    return result


def _response_snapshot(operation, spec):
    """Compare referenced response declarations, with a bounded expansion.

    Recursive or excessively shared schemas require manual review rather than
    being assumed equal merely because their $ref strings are unchanged.
    """
    budget = [MAX_CONTRACT_NODES]
    def expand(value, depth=0, refs=()):
        budget[0] -= 1
        if depth > 35 or budget[0] < 0:
            raise EngineError('Response schema expansion exceeds the supported bound.')
        if isinstance(value, dict):
            if '$ref' in value:
                ref = value['$ref']
                if ref in refs:
                    raise EngineError('Recursive response schemas require manual review.')
                return expand(_resolve(value, spec), depth + 1, refs + (ref,))
            return {key: expand(child, depth + 1, refs) for key, child in value.items()}
        if isinstance(value, list):
            return [expand(child, depth + 1, refs) for child in value]
        return value
    return expand(operation.get('responses', {}))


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

    def visit_MatchAs(self, node):
        if node.name:
            self.scope.bind(node.name, line=node.lineno)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.scope.bind(node.rest, line=node.lineno)
        self.generic_visit(node)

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


def _origin_policy(spec, operation, path_item):
    servers = operation.get("servers", path_item.get("servers", spec.get("servers")))
    if servers is None:
        return {"declared": False, "origins": [], "reason": None}
    if not isinstance(servers, list) or not servers:
        return {"declared": True, "origins": [], "reason": "Declared API server origins are empty or invalid; manual provider binding is required."}
    origins = []
    for server in servers:
        url = server.get("url") if isinstance(server, dict) else None
        try:
            parsed = urlsplit(url) if isinstance(url, str) else None
        except ValueError:
            parsed = None
        if not parsed or "{" in url or parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            return {"declared": True, "origins": [], "reason": "Relative or variable API server origins cannot be established automatically."}
        origins.append((parsed.scheme.lower(), parsed.netloc.lower()))
    return {"declared": True, "origins": origins, "reason": None}


def _absolute_url(node, tree):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and len(node.values) == 2 and isinstance(node.values[0], ast.FormattedValue) and isinstance(node.values[0].value, ast.Name) and isinstance(node.values[1], ast.Constant):
        name = node.values[0].value.id
        assignments = [s for s in tree.body if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and s.targets[0].id == name]
        stores = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))]
        shadow = any(isinstance(n, ast.arg) and n.arg == name for n in ast.walk(tree))
        if len(assignments) == len(stores) == 1 and not shadow and isinstance(assignments[0].value, ast.Constant) and isinstance(assignments[0].value.value, str):
            return assignments[0].value.value + str(node.values[1].value)
    return None


def _origin_check(node, tree, policy):
    if not policy or not policy["declared"]:
        return None
    if policy["reason"]:
        return policy["reason"]
    url = _absolute_url(node, tree)
    parsed = urlsplit(url) if url else None
    if not parsed or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return "Call origin is unresolved; cannot establish that this is the declared API provider."
    if (parsed.scheme.lower(), parsed.netloc.lower()) not in policy["origins"]:
        return "Call targets a different origin from the declared API servers; it is excluded from automatic edits."
    return None


class _SourceIndex:
    """One analysis snapshot. No source or binding cache survives an analysis."""
    def __init__(self, value):
        self.trees = _validated_trees(value)
        self.sources = {f["path"]: f["content"] for f in value["files"] if not protected_path(f["path"])}
        self.bindings = {}
        self.by_method = {}

    def bindings_for(self, path):
        if path not in self.bindings:
            self.bindings[path] = _Bindings(self.trees[path])
        return self.bindings[path]

    def calls_for(self, method, path, origin_policy):
        # Keep dynamic and ambiguous calls visible even without a literal path.
        declared = bool(origin_policy and origin_policy["declared"])
        key = (method, declared)
        if key not in self.by_method:
            self.by_method[key] = self._index_calls(method, declared)
        calls, gaps = self.by_method[key]
        return calls.get(path, ()), list(gaps)

    def _index_calls(self, method, declared):
        calls, gaps = {}, []
        for filename in self.sources:
            tree = self.trees[filename]
            bindings = self.bindings_for(filename)
            for node in bindings.calls:
                func = node.func
                if isinstance(func, ast.Attribute) and func.attr == method and isinstance(func.value, ast.Name):
                    name = func.value.id
                elif isinstance(func, ast.Name):
                    name = func.id
                else:
                    continue
                resolved = bindings.resolved(node, name)
                direct = resolved and (resolved[0] == "module" if isinstance(func, ast.Attribute)
                                       else resolved[:2] == ("function", method))
                if direct:
                    url = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "url"), None)
                else:
                    url = shared_payloads.client_url(tree, bindings, node, method)
                    if url is None:
                        if name in bindings.imported_names:
                            gaps.append({"path": filename, "line": node.lineno, "reason": "HTTP import binding is shadowed, reassigned or ambiguous; review this call manually."})
                        continue
                    if not declared:
                        gaps.append({"path": filename, "line": node.lineno, "reason": "HTTPX Client instance support requires an explicit declared API origin."})
                        continue
                route = _literal_url(url)
                if route is None:
                    gaps.append({"path": filename, "line": node.lineno, "reason": "Dynamic URL could not be associated with this operation."})
                else:
                    calls.setdefault(route, []).append((filename, node, url))
        return calls, gaps


def _locate(index, method, path, removed, keyword, origin_policy):
    usages = {field: [] for field in removed}
    calls, unresolved = index.calls_for(method, path, origin_policy)
    for filename, node, url in calls:
        tree = index.trees[filename]
        source = index.sources[filename]
        origin_error = _origin_check(url, tree, origin_policy)
        if origin_error:
            unresolved.append({"path": filename, "line": node.lineno, "reason": origin_error})
            continue
        original_payload = next((k.value for k in node.keywords if k.arg == keyword), None)
        payload, provenance, alias_error = resolve_payload(tree, node, original_payload)
        helper_expression = None
        if alias_error and isinstance(original_payload, ast.Call):
            payload, provenance, alias_error = shared_payloads.expand(index.trees, filename, tree, original_payload)
            if not alias_error:
                helper_expression = ast.unparse(payload)
        if alias_error:
            unresolved.append({"path": filename, "line": node.lineno, "reason": alias_error})
            continue
        keys = [k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None for k in payload.keys]
        if None in keys or len(keys) != len(set(keys)):
            unresolved.append({"path": filename, "line": node.lineno, "reason": "Dynamic, expanded or duplicate dictionary keys require manual review."})
            continue
        for old_field, key in zip(keys, payload.keys):
            if old_field not in usages:
                continue
            if helper_expression:
                key = original_payload
            if key.lineno != key.end_lineno:
                unresolved.append({"path": filename, "line": key.lineno, "reason": "Multiline dictionary key literals require manual review."})
                continue
            usages[old_field].append({"path": filename, "line": key.lineno, "column": key.col_offset + 1,
                           "end_line": key.end_lineno, "end_column": key.end_col_offset,
                           "keys": keys, "context": source.splitlines()[key.lineno - 1].strip(),
                           "provenance": provenance, "call_line": node.lineno, "helper_expression": helper_expression,
                           "match_basis": "HTTP method/path and declared origin matched." if origin_policy and origin_policy["declared"] else "HTTP method and path only; API host/origin binding is not established. Review the complete call context."})
    return usages, unresolved


def _contract_context(spec, op, item):
    body = _resolve(op.get("requestBody", {}), spec)
    content = body.get("content", {})
    schema = _resolve(content.get("application/json", {}).get("schema", {}), spec)
    components = spec.get("components", {})
    if not isinstance(components, dict) or not isinstance(components.get("securitySchemes", {}), dict):
        raise EngineError("Expected object-valued components and security schemes.")
    schemes = components.get("securitySchemes", {})
    requirements = op.get("security", spec.get("security", []))
    if not isinstance(requirements, list) or any(not isinstance(r, dict) for r in requirements):
        raise EngineError("Invalid operation security requirements.")
    active = {name: _resolve(schemes.get(name, {}), spec)
              for group in requirements if isinstance(group, dict) for name in group}
    return {
        "server_changed": op.get("servers", item.get("servers", spec.get("servers", []))),
        "security_scheme_changed": active,
        "body_requirement_changed": ("requestBody" in op, body.get("required", False)),
        "media_types_changed": sorted(content),
        "object_constraints_changed": {k: v for k, v in schema.items()
                                       if k not in {"properties", "required", "description", "example"}},
    }


def analyze(value):
    index = _SourceIndex(value)
    old_ops, new_ops = _operations(value["old_spec"]), _operations(value["new_spec"])
    findings, unresolved = [], []
    for method, path in sorted(old_ops):
        old_op, old_path = old_ops[(method, path)]
        operation = f"{method.upper()} {path}"
        pointer = f"/paths/{_ptr(path)}/{method}"
        if (method, path) not in new_ops:
            transport = transport_finding(value, (method, path), old_ops, new_ops, index)
            if transport is not None:
                findings.append(transport)
                unresolved.extend(transport.get("unresolved", []))
                continue
            findings.append({"id": digest([operation, "operation_removed"])[:16], "operation": operation,
                             "kind": "operation_removed", "old_field": None, "new_field": None,
                             "evidence": {"old": pointer, "new": "/paths"}, "usages": [],
                             "repair_supported": False, "inferred": False, "reason": "Removed operations require a reviewed replacement and manual migration."})
            continue
        new_op, new_path = new_ops[(method, path)]
        before = _contract_context(value["old_spec"], old_op, old_path)
        after = _contract_context(value["new_spec"], new_op, new_path)
        for kind in before:
            if before[kind] == after[kind]:
                continue
            findings.append(dict(id=digest([operation, kind])[:16], operation=operation, kind=kind,
                                 old_field=None, new_field=None, usages=[], inferred=False,
                                 evidence=dict(old=pointer, new=pointer, previous=before[kind], current=after[kind]),
                                 repair_supported=False,
                                 reason=kind.replace("_", " ").capitalize() +
                                 ". Review separately. A field patch alone is incomplete."))
        old_other = _other_parameters(value['old_spec'], old_op, old_path, pointer)
        new_other = _other_parameters(value['new_spec'], new_op, new_path, pointer)
        for identity in sorted(old_other.keys() | new_other.keys()):
            old_parameter, old_pointer = old_other.get(identity, ({}, pointer + '/parameters'))
            new_parameter, new_pointer = new_other.get(identity, ({}, pointer + '/parameters'))
            if old_parameter != new_parameter:
                findings.append({'id': digest([operation, identity, 'parameter_requirement'])[:16],
                    'operation': operation, 'kind': 'parameter_requirement_changed',
                    'old_field': old_parameter.get('name'), 'new_field': new_parameter.get('name'),
                    'evidence': {'old': old_pointer, 'new': new_pointer, 'location': identity[0],
                                 'old_parameter': old_parameter, 'new_parameter': new_parameter},
                    'usages': [], 'repair_supported': False, 'inferred': False,
                    'reason': 'Header/path/cookie requirements changed. Review descriptions and supply business or credential values explicitly; no values are invented.'})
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
            if removed:
                locations, gaps = _locate(index, method, path, removed, keyword, _origin_policy(value["old_spec"], old_op, old_path))
                unresolved.extend(gaps)
            for old_name in removed:
                new_name = added[0] if len(removed) == len(added) == 1 else None
                usages = locations[old_name]
                compatible = bool(new_name and _primitive_compatible(old_fields[old_name], new_fields[new_name])
                                  and (old_name in old_required) == (new_name in new_required))
                collision = new_name and any(new_name in u["keys"] for u in usages)
                supported = (compatible and bool(usages) and not gaps and not collision
                             and before == after and old_security == new_security
                             and {k:v[0] for k,v in old_other.items()} == {k:v[0] for k,v in new_other.items()})
                reason = ("A removal and addition may be a rename. Confirm the meaning before preparing the candidate."
                          if supported else "Manual review required: replacement is ambiguous, incompatible, unlocated, dynamic or collides with an existing key.")
                if not supported and gaps:
                    reason = "No automatic edit. " + gaps[0].get("reason", "Cannot establish one request target.")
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
        response_note = None
        try:
            response_changed = _response_snapshot(old_op, value['old_spec']) != _response_snapshot(new_op, value['new_spec'])
        except EngineError as error:
            response_changed, response_note = True, str(error)
        if response_changed:
            findings.append({"id": digest([operation, "responses"])[:16], "operation": operation,
                             "kind": "response_changed", "old_field": None, "new_field": None,
                             "evidence": {"old": pointer + "/responses", "new": pointer + "/responses"}, "usages": [],
                             "repair_supported": False, "inferred": False,
                             "reason": (response_note or "Response contract changed, including referenced schemas. Review the response consumers and save an explicit semantic mapping before preparing a supported patch.")})
    for finding in findings:
        if finding['kind'] == 'response_changed':
            finding['response_mapping_options'] = response_mappings.options(value, finding)
    return {"findings": findings, "coverage": {"files_scanned": sum(not protected_path(f["path"]) for f in value["files"]), "unresolved": unresolved,
            "protected_test_files": [f["path"] for f in value["files"] if protected_path(f["path"])],
            "limitations": ["Direct requests/httpx calls with literal json/params dictionaries or sole-use straight-line local dictionary aliases up to two assignments are matched.",
                            "Declared absolute API origins are checked. When no API servers are declared, matches remain method/path candidates requiring provider review.",
                            "Only literal-base with httpx.Client blocks and pure literal-dictionary shared helpers are additionally supported for request/query renames. General client instances, computed helpers, escaping or mutated aliases, dynamic paths, auth and deployment require manual review.",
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


def _span(source, usage):
    lines = source.splitlines(keepends=True)
    if usage["line"] != usage["end_line"]:
        raise EngineError("Only single-line edit spans are supported.")
    return lines[usage["line"] - 1].encode("utf-8")[usage["column"] - 1:usage["end_column"]].decode("utf-8")


def _apply_edit(source, edit):
    if _span(source, edit) != edit["before"]:
        raise EngineError("Source edit span no longer matches its analyzed evidence.")
    lines = source.splitlines(keepends=True)
    raw = lines[edit["line"] - 1].encode("utf-8")
    lines[edit["line"] - 1] = (raw[:edit["column"] - 1] + edit["after"].encode("utf-8") + raw[edit["end_column"]:]).decode("utf-8")
    return "".join(lines)


def unified_patch(original, candidate):
    """Preserve missing final newlines, including unchanged context at EOF."""
    parts = []
    for old, new in zip(original, candidate, strict=True):
        if old["content"] == new["content"]:
            continue
        lines = difflib.unified_diff(old["content"].splitlines(keepends=True),
                                     new["content"].splitlines(keepends=True),
                                     fromfile="a/" + old["path"], tofile="b/" + new["path"])
        for line in lines:
            parts.append(line)
            if not line.endswith("\n"):
                parts.append("\n\\ No newline at end of file\n")
    return "".join(parts)


def build_candidate(value, finding_id, semantic_mapping=None):
    report = analyze(value)
    finding = next((f for f in report["findings"] if f["id"] == finding_id), None)
    if finding and finding['kind'] == 'response_changed' and semantic_mapping is not None:
        return response_mappings.build_candidate(value, finding, semantic_mapping)
    if semantic_mapping is not None:
        raise EngineError('Explicit response mappings must reference a response-change finding.')
    if not finding or not finding["repair_supported"]:
        raise EngineError("This finding has no supported automatic patch. Review its evidence manually.")
    files = copy.deepcopy(value["files"])
    edits = copy.deepcopy(finding.get("transport_edits", []))
    for file in files:
        usages = [] if finding["kind"] == "operation_transport_mapping" else [u for u in finding["usages"] if u["path"] == file["path"]]
        for usage in usages:
            before = _span(file["content"], usage)
            # The changed token's length can differ; derive it from the same
            # quote-preserving rule, not from the old endpoint column.
            after = "'" + finding["new_field"] + "'" if before.startswith("'") and all(c not in finding["new_field"] for c in "'\\\r\n\t") else json.dumps(finding["new_field"], ensure_ascii=False)
            if usage.get('helper_expression'):
                after = shared_payloads.renamed(usage['helper_expression'], finding['old_field'], finding['new_field'])
            edits.append({"path": file["path"], "line": usage["line"], "column": usage["column"],
                          "end_line": usage["end_line"], "end_column": usage["end_column"],
                          "before": before, "after": after, "kind": "request_key_rename",
                          "finding_id": finding_id, "spec_sources": {"old": finding["evidence"]["old"], "new": finding["evidence"]["new"]},
                          "call_line": usage.get("call_line", usage["line"]), "provenance": usage.get("provenance")})
        for edit in sorted((e for e in edits if e["path"] == file["path"]), key=lambda e: (e["line"], e["column"]), reverse=True):
            file["content"] = _apply_edit(file["content"], edit)
        ast.parse(file["content"], filename=file["path"])
    diff = unified_patch(value["files"], files)
    if not diff:
        raise EngineError("The candidate made no source changes.")
    try:
        checks = validate_candidate(value["files"], files, edits)
    except ValidationError as error:
        raise EngineError(str(error)) from error
    return {"files": files, "diff": diff, "finding_id": finding_id, "source_hash": digest(value),
            "candidate_hash": digest(files), "checks": checks + [
            {"name": "Edits constrained to selected contract-linked spans", "status": "passed"},
            {"name": "Behavioral verification", "status": "not_run"}],
            "edits": sorted(edits, key=lambda edit: (edit["path"], edit["line"], edit["column"])),
            "blast_radius": {"files": len({e["path"] for e in edits}),
                             "call_sites": len({(e["path"], e["call_line"]) for e in edits}), "edits": len(edits)},
            "rationale": finding["reason"] if finding["kind"] == "operation_transport_mapping" else f"Replace the {finding['keyword']} key {finding['old_field']} with {finding['new_field']} at {len(finding['usages'])} located call site(s), preserving each value. Mapping meaning requires developer confirmation. Pure shared helpers, when used, are expanded only at the selected HTTP call site; their definitions and other callers are preserved.",
            "mode": "deterministic", "model_used": False}


REQUEST_VALUES = ["customer-001", "customer-002", "unicode-λ", "space value"]


def _comparison_passed(rows, names, mismatch):
    """All three runs must contain exactly the expected cases and outcomes."""
    if len(rows) != 3 or not names or not all(isinstance(row, dict) for row in rows):
        return False
    for row, expected_exit in zip(rows, (0, 1, 0)):
        cases = row.get("cases")
        if ("error" in row or not isinstance(cases, list) or len(cases) != len(names)
                or not all(isinstance(case, dict) for case in cases)
                or [case.get("name") for case in cases] != names):
            return False
        expected = dict(total=len(names), failed=len(names) if expected_exit else 0,
                        passed=0 if expected_exit else len(names), exit_code=expected_exit)
        if any(type(row.get(k)) is not int or row[k] != count for k, count in expected.items()):
            return False
        for case in cases:
            if expected_exit:
                if case.get("status") != "failed" or case.get("failure_kind") != mismatch:
                    return False
            elif case.get("status") != "passed" or "error" in case or "failure_kind" in case:
                return False
    return True


def _incomplete_fixture(message, status="error"):
    return dict(status=status, error=message, cases=[], passed=0, failed=0, total=0)


def verify(value, candidate):
    """Actually execute the immutable registered fixture in three combinations.

    Arbitrary user inputs and arbitrary proposed code never enter this runner.
    This is a controlled first-party demonstration, not a general code sandbox.
    """
    if candidate.get('semantic_mapping'):
        return response_verification.verify(value, candidate)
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
    success = _comparison_passed(records, ["create_customer:" + v for v in REQUEST_VALUES], "old_request_key")
    return {"status": "passed" if success else "failed", "executed": any(bool(r.get("cases")) for r in records), "matrix": records,
            "reason": "The approved candidate restored all four declared request/response behavior cases." if success else "Incomplete checks or unexpected behavior. Inspect all three runs for errors and expected contract failures.",
            "environment": {"python": sys.version.split()[0], "platform": sys.platform,
                            "httpx": records[0].get("httpx_version", "unavailable"),
                            "runner": "Registered first-party fixture subprocess using real vendored HTTPX; loopback HTTP server"},
            "limits": ["This is a first-party fixture demonstration, not isolated execution of customer code.",
                       "Four behavior cases do not establish production correctness, webhook compatibility or complete migration coverage.",
                       "Custom source execution requires a separate approved test plan and qualified isolation."],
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
            completed = subprocess.run([sys.executable, "-B", "run_checks.py", f"http://127.0.0.1:{server.server_port}", str(ROOT / "vendor"), json.dumps(REQUEST_VALUES)],
                                       cwd=directory, capture_output=True, encoding="utf-8", errors="replace", timeout=15,
                                       env={"SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"})
            try:
                results = json.loads(completed.stdout)
                if not isinstance(results, dict) or not isinstance(results.get("cases"), list) or len(results["cases"]) != len(REQUEST_VALUES):
                    raise ValueError()
            except ValueError:
                results = _incomplete_fixture("Fixture runner output was invalid or incomplete.")
            results.update({"label": label, "exit_code": completed.returncode, "log": (completed.stdout + completed.stderr)[-12000:]})
            return results
    except subprocess.TimeoutExpired:
        return dict(_incomplete_fixture("Registered fixture timed out.", "timeout"), label=label, exit_code=-1)
    except OSError as error:
        return dict(_incomplete_fixture(str(error)), label=label, exit_code=-1)
    finally:
        server.shutdown()
        server.server_close()

