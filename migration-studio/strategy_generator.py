"""Comparison-only strategies for one confirmed, direct shared-helper request."""
import ast
import copy
import json

import engine
from candidate_validation import ValidationError, validate_candidate


def source(files, path):
    return next(f["content"] for f in files if f["path"] == path)


def function(files, path, name):
    tree = ast.parse(source(files, path))
    matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    if len(matches) != 1:
        raise ValueError("Expected a unique top-level function")
    return matches[0]


def replace(files, path, text):
    return [dict(f, content=text) if f["path"] == path else f for f in files]


def literal_return(fn):
    if (fn.decorator_list or len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return)
            or not isinstance(fn.body[0].value, ast.Dict)):
        raise ValueError("Expected one direct dictionary return")
    return fn.body[0].value


def literal_keys(node):
    if not all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in node.keys):
        raise ValueError("Payload keys must be literal strings")
    keys = {k.value: k for k in node.keys}
    if len(keys) != len(node.keys):
        raise ValueError("Duplicate payload key")
    return keys


def generate(old_spec, new_spec, workspace_files, mapping):
    """Mapping is a semantic confirmation, never authorization to execute or export."""
    if mapping.get("confirmed") is not True:
        raise ValueError("Confirm the field meaning before comparison")
    value = dict(old_spec=old_spec, new_spec=new_spec, files=workspace_files)
    matches = [f for f in engine.analyze(value)["findings"]
               if f["kind"] == "request_field_mapping" and f["repair_supported"]
               and all(f[k] == mapping.get(k) for k in ("operation", "old_field", "new_field"))]
    if len(matches) != 1 or len(matches[0]["usages"]) != 1:
        raise ValueError("Expected one supported operation and one request site")
    finding = matches[0]
    usage = finding["usages"][0]
    prov = usage.get("provenance") or {}
    if prov.get("kind") != "shared_helper_callsite":
        raise ValueError("Expected a proven shared helper")
    hp, hn = prov["helper_path"], prov["helper_name"]
    helper = function(workspace_files, hp, hn)
    body = literal_return(helper)
    old, new = finding["old_field"], finding["new_field"]
    keys = literal_keys(body)
    if old not in keys or new in keys:
        raise ValueError("Ambiguous key rename")
    key = keys[old]
    scoped = engine.build_candidate(value, finding["id"])
    site = scoped["edits"][0]
    call = ast.parse(site["before"], mode="eval").body
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        raise ValueError("Expected a direct payload call")
    if call.keywords or not all(isinstance(a, ast.Name) for a in call.args):
        raise ValueError("Tournament needs named arguments for reproducible probes")
    if len(set(a.id for a in call.args)) != len(call.args):
        raise ValueError("Repeated arguments are outside this probe profile")

    # Reuse the exact evidence spans and validation policy. Never write the inputs.
    edit = dict(site, path=hp, line=key.lineno, column=key.col_offset + 1,
                end_line=key.end_lineno, end_column=key.end_col_offset,
                before=ast.get_source_segment(source(workspace_files, hp), key),
                after=json.dumps(new))
    changed = engine._apply_edit(source(workspace_files, hp), edit)
    helper_files = replace(workspace_files, hp, changed)

    cp = site["path"]
    adapter = "_migrant_wire_payload"
    original = source(workspace_files, cp)
    if adapter in original:
        raise ValueError("Adapter name collision")
    adapter_edit = dict(site, after=f"{adapter}({site['before']})")
    wrapped = engine._apply_edit(original, adapter_edit)
    fields = ", ".join(f"{(new if k.value == old else k.value)!r}: payload[{k.value!r}]"
                       for k in body.keys)
    wrapped += f"\n\ndef {adapter}(payload):\n    return {{{fields}}}\n"
    adapter_files = replace(workspace_files, cp, wrapped)

    def candidate(strategy, files, edits):
        reason = None
        try:
            validate_candidate(workspace_files, files, edits)
        except ValidationError as exc:
            reason = str(exc)
        return {"strategy": strategy, "files": files, "diff": engine.unified_patch(workspace_files, files),
                "candidate_hash": engine.digest(files), "policy_reason": reason,
                "policy": "policy_blocked_for_export" if reason else "requires_studio_review"}

    return copy.deepcopy(finding), [
        candidate("helper_edit", helper_files, [edit]),
        candidate("call_site", scoped["files"], scoped["edits"]),
        candidate("adapter", adapter_files, [adapter_edit]),
    ]
