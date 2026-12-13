"""Unique-operationId GET-query to POST-JSON proposal, review/export only."""
import ast
import json
from urllib.parse import urlsplit
from alias_analysis import resolve_payload
from candidate_validation import protected_path


def transport_finding(value, old_key, old_ops, new_ops, index):
    import engine as e
    old_op, old_item = old_ops[old_key]
    operation_id = old_op.get("operationId")
    if not isinstance(operation_id, str) or not operation_id:
        return None
    old_matches = [key for key, (op, _) in old_ops.items() if op.get("operationId") == operation_id]
    new_matches = [key for key, (op, _) in new_ops.items() if op.get("operationId") == operation_id]
    if not new_matches:
        return None
    target = new_matches[0]
    new_op, new_item = new_ops[target]
    old_method, old_path = old_key
    new_method, new_path = target
    old_pointer, new_pointer = f"/paths/{e._ptr(old_path)}/{old_method}", f"/paths/{e._ptr(new_path)}/{new_method}"
    finding = {"id": e.digest([operation_id, old_key, target, "transport"])[:16], "kind": "operation_transport_mapping",
               "operation": f"{old_method.upper()} {old_path}", "target_operation": f"{new_method.upper()} {new_path}",
               "operation_id": operation_id, "old_field": f"{old_method.upper()} {old_path} [params]",
               "new_field": f"{new_method.upper()} {new_path} [json]", "inferred": True, "repair_supported": False,
               "evidence": {"old": old_pointer, "new": new_pointer}, "usages": [], "transport_edits": [],
               "reason": "Unique operation identity and exact field compatibility must be reviewed before changing request transport."}
    def blocked(reason):
        finding["reason"] = reason
        return finding
    if len(old_matches) != 1 or len(new_matches) != 1:
        return blocked("operationId is not unique in both contracts; endpoint mapping is ambiguous.")
    if old_method != "get" or new_method != "post" or "{" in old_path + new_path:
        return blocked("Transport proposals support only GET-to-POST mappings without path parameters.")
    if old_op.get("security", value["old_spec"].get("security", [])) != new_op.get("security", value["new_spec"].get("security", [])):
        return blocked("Authentication changes require manual migration.")
    try:
        responses_changed = e._response_snapshot(old_op, value['old_spec']) != e._response_snapshot(new_op, value['new_spec'])
    except e.EngineError:
        return blocked('Response reference expansion needs manual review; endpoint conversion is unavailable.')
    if responses_changed:
        return blocked("Response changes cannot be bundled into this request-transport proposal.")
    old_parameters = old_item.get("parameters", []) + old_op.get("parameters", [])
    new_parameters = new_item.get("parameters", []) + new_op.get("parameters", [])
    if any(e._resolve(p, value["old_spec"]).get("in") != "query" for p in old_parameters) or new_parameters or old_op.get("requestBody"):
        return blocked("Headers, path/cookie parameters or additional request bodies require manual review.")
    old_fields = e._query_fields(old_op, old_item, value["old_spec"])
    new_fields = e._request_fields(new_op, value["new_spec"])
    if not old_fields or new_fields is None or set(old_fields) != set(new_fields) or any(not e._primitive_compatible(old_fields[name], new_fields[name]) for name in old_fields):
        return blocked("Query and JSON fields must have exactly equal names and compatible primitive constraints; no field/value conversions are inferred.")
    if e._required_fields(old_op, value["old_spec"], old_item, "params") != e._required_fields(new_op, value["new_spec"], new_item, "json"):
        return blocked("Query and body required fields differ; automatic request conversion is unavailable.")
    origins = [e._origin_policy(value[side], op, item) for side, op, item in [("old_spec", old_op, old_item), ("new_spec", new_op, new_item)]]
    if any(not p["declared"] or p["reason"] or len(p["origins"]) != 1 for p in origins):
        return blocked("Endpoint conversion requires one explicit absolute server origin in each contract.")
    for side, op, item in [("old_spec", old_op, old_item), ("new_spec", new_op, new_item)]:
        servers = op.get("servers", item.get("servers", value[side].get("servers", [])))
        if any(urlsplit(server["url"]).path not in {"", "/"} for server in servers):
            return blocked("Server URL path prefixes require manual endpoint mapping.")
    new_url = "://".join(origins[1]["origins"][0]) + new_path
    gaps = []
    for file in value["files"]:
        if protected_path(file["path"]):
            continue
        tree = index.trees[file["path"]]
        bindings = index.bindings_for(file["path"])
        for call in bindings.calls:
            func = call.func
            if isinstance(func, ast.Name):
                resolved = bindings.resolved(call, func.id)
                url_node = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == 'url'), None)
                if resolved and resolved[:2] == ('function', old_method) and e._literal_url(url_node) == old_path:
                    gaps.append({'path': file['path'], 'line': call.lineno, 'reason': 'Imported HTTP functions require manual endpoint conversion; only module attributes are supported.'})
            if not isinstance(func, ast.Attribute) or func.attr != old_method or not isinstance(func.value, ast.Name):
                continue
            binding = bindings.resolved(call, func.value.id)
            if not binding or binding[0] != "module":
                if func.value.id in bindings.imported_names:
                    gaps.append({'path': file['path'], 'line': call.lineno, 'reason': 'HTTP module binding is shadowed or reassigned.'})
                continue
            url = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == "url"), None)
            if e._literal_url(url) != old_path:
                continue
            error = e._origin_check(url, tree, origins[0])
            if error:
                gaps.append({"path": file["path"], "line": call.lineno, "reason": error})
                continue
            if not isinstance(url, ast.Constant) or not isinstance(url.value, str) or url.lineno != url.end_lineno or urlsplit(url.value).query or urlsplit(url.value).fragment:
                gaps.append({"path": file["path"], "line": call.lineno, "reason": "Endpoint conversion requires a single-line literal URL without query/fragment."})
                continue
            allowed = {"url", "params", "timeout"}
            if len(call.args) > 1 or any(k.arg not in allowed for k in call.keywords) or sum(k.arg == "params" for k in call.keywords) != 1:
                gaps.append({"path": file["path"], "line": call.lineno, "reason": "Request uses unsupported, duplicate or expanded arguments."})
                continue
            parameter = next(k for k in call.keywords if k.arg == "params")
            payload, provenance, error = resolve_payload(tree, call, parameter.value)
            keys = [key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else None for key in payload.keys] if payload else []
            if error or None in keys or len(keys) != len(set(keys)) or set(keys) != set(old_fields):
                gaps.append({"path": file["path"], "line": call.lineno, "reason": error or "Payload must contain exactly the contract's primitive field keys."})
                continue
            usage = {"path": file["path"], "line": call.lineno, "column": call.col_offset + 1, "call_line": call.lineno,
                     "context": file["content"].splitlines()[call.lineno - 1].strip(), "provenance": provenance,
                     "match_basis": "Unique operationId, declared server origin, literal URL and exactly compatible field contracts."}
            finding["usages"].append(usage)
            specs = {"old": old_pointer, "new": new_pointer}
            for kind, line, start, end, replacement in [
                ("http_method", func.end_lineno, func.end_col_offset - len(old_method), func.end_col_offset, new_method),
                ("endpoint_url", url.lineno, url.col_offset, url.end_col_offset, json.dumps(new_url)),
                ("payload_transport", parameter.lineno, parameter.col_offset, parameter.col_offset + len("params"), "json")]:
                token = file["content"].splitlines(keepends=True)[line - 1].encode("utf-8")[start:end].decode("utf-8")
                finding["transport_edits"].append({"path": file["path"], "line": line, "column": start + 1, "end_line": line,
                    "end_column": end, "before": token, "after": replacement, "kind": kind, "finding_id": finding["id"],
                    "spec_sources": specs, "call_line": call.lineno, "provenance": provenance})
    finding["unresolved"] = gaps
    finding["repair_supported"] = bool(finding["usages"]) and not gaps
    finding["reason"] = ("Review the stable operationId mapping: change the method and literal endpoint, and move the same compatible fields from params to json. No values or response parsing are changed."
                         if finding["repair_supported"] else "No complete unambiguous supported call-site mapping was found; inspect unresolved evidence manually.")
    return finding
