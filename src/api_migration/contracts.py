"""JSON Schemas are authoritative. This runtime adds semantic validation."""
from __future__ import annotations
import copy
from datetime import datetime
from pathlib import Path
try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None
from .jsonio import ContractError, read_json

DATA = Path(__file__).parent / "data"
SCHEMAS = DATA / "schemas"
PROTECTED = {"tests", "fixtures", "contracts", ".github", ".git", "schemas", "tools"}


def validate(value, schema_name):
    schema = read_json(SCHEMAS / f"{schema_name}.schema.json")
    if Draft202012Validator is None:
        from .schema_validation import powershell_validate
        powershell_validate(value, SCHEMAS / f"{schema_name}.schema.json")
        return value
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        # Never echo input values: malformed config can contain accidental credentials.
        locations = ["/" + "/".join(map(str, e.path)) + ": " + e.validator for e in errors[:10]]
        raise ContractError("Schema rejected input at " + "; ".join(locations))
    return value


def within(value, root):
    return value == root or value.startswith(root + "/")


def config_errors(c):
    errors = []
    for root in c["repair"]["editable_roots"]:
        if not any(within(root, r) for r in c["repository"]["source_roots"]):
            errors.append("EDIT_OUTSIDE_SOURCE")
        if any(within(root, r) or within(r, root) for r in PROTECTED | set(c["repair"]["protected_roots"])):
            errors.append("EDIT_PROTECTED_OVERLAP")
    checks = c["verification"]["checks"]
    if not any(v["kind"] == "behavior" for v in checks):
        errors.append("BEHAVIOR_CHECK_REQUIRED")
    if len({v["id"] for v in checks}) != len(checks):
        errors.append("DUPLICATE_CHECK_ID")
    prep, model = c["preparation"], c["model"]
    if not prep["allow_network"] and prep["allowed_hosts"]:
        errors.append("PREPARATION_NETWORK_CONFLICT")
    if prep["allow_network"] and not prep["allowed_hosts"]:
        errors.append("PREPARATION_ALLOWLIST_REQUIRED")
    if model["enabled"] and model["source_egress"] != "explicitly_approved":
        errors.append("MODEL_EGRESS_NOT_APPROVED")
    if c["repair"]["enabled"] and not model["enabled"]:
        errors.append("REPAIR_MODEL_REQUIRED")
    if c["retention"]["raw_source_days"] > c["retention"]["run_days"]:
        errors.append("SOURCE_RETENTION_EXCEEDS_RUN")
    if c["integration"]["old_contract"] == c["integration"]["new_contract"]:
        errors.append("CONTRACT_VERSIONS_SAME_PATH")
    for check in checks:
        if any(any(x in arg for x in ("\n", "\r", "\0")) for arg in check["command"]):
            errors.append("COMMAND_CONTROL_CHARACTER")
        executable = check["command"][0].replace("\\", "/").rsplit("/", 1)[-1].lower()
        if executable in {"sh", "bash", "cmd", "cmd.exe", "powershell", "pwsh", "powershell.exe", "pwsh.exe"}:
            errors.append("SHELL_COMMAND_FORBIDDEN")
    return list(dict.fromkeys(errors))


def load_config(path):
    result = validate(read_json(Path(path)), "project")
    errors = config_errors(result)
    if errors:
        raise ContractError(", ".join(errors))
    return result


def evidence_errors(b, c, manifest):
    errors = []
    ctx = b["run"]["context"]
    if b["snapshot"]["context"] != ctx:
        errors.append("SNAPSHOT_CONTEXT_MISMATCH")
    if manifest["fixture_hash"] != ctx["fixture_hash"] or manifest["fixture_id"] != c["verification"]["fixture_id"]:
        errors.append("FIXTURE_MANIFEST_MISMATCH")
    sets = {}
    for row in manifest["case_sets"]:
        if row["check_id"] in sets:
            errors.append("DUPLICATE_MANIFEST_CHECK")
        sets[row["check_id"]] = row["case_ids"]
    if len(manifest["case_sets"]) != len(c["verification"]["checks"]) or any(v["id"] not in sets for v in c["verification"]["checks"]):
        errors.append("MANIFEST_CHECK_SET_MISMATCH")
    for row in c["verification"]["checks"]:
        if len(sets.get(row["id"], [])) < row["expected_min_cases"]:
            errors.append("FIXTURE_BELOW_MINIMUM_CASES")
    ids, pairs = set(), set()
    for row in b["checks"]:
        if row["id"] in ids:
            errors.append("DUPLICATE_RESULT_ID")
        ids.add(row["id"])
        pair = (row["phase"], row["check_id"])
        if pair in pairs:
            errors.append("DUPLICATE_PHASE_CHECK")
        pairs.add(pair)
        if row["run_id"] != b["run"]["id"] or row["context"] != ctx:
            errors.append("CHECK_CONTEXT_MISMATCH")
        expected_source = (b["candidate"] or {}).get("sha256") if row["phase"] == "new_candidate" else ctx["source_hash"]
        if row["source_hash"] != expected_source:
            errors.append("CHECK_SOURCE_MISMATCH")
        expected = sets.get(row["check_id"])
        if expected is None:
            errors.append("UNREGISTERED_CHECK")
        elif sorted(row["expected_case_ids"]) != sorted(expected):
            errors.append("EXPECTED_CASE_SET_MISMATCH")
        if any(v not in (expected or []) for v in row["observed_case_ids"]):
            errors.append("UNEXPECTED_CASE_ID")
        n = row["counts"]
        if n["collected"] != len(row["observed_case_ids"]):
            errors.append("OBSERVED_CASE_COUNT_MISMATCH")
        if n["collected"] != n["passed"] + n["failed"] + n["skipped"]:
            errors.append("CASE_COUNTS_INCONSISTENT")
        if row["status"] == "passed" and (row["exit_code"] != 0 or n["failed"] or n["skipped"] or not n["collected"]):
            errors.append("FALSE_PASSED_STATUS")
        if row["status"] == "failed" and (not n["failed"] or row["exit_code"] in (0, None)):
            errors.append("FAILURE_NOT_ATTRIBUTED_TO_CASE")
    candidate = b["candidate"]
    if candidate:
        if candidate["run_id"] != b["run"]["id"] or candidate["base_source_hash"] != ctx["source_hash"] or candidate["context"] != ctx:
            errors.append("CANDIDATE_CONTEXT_MISMATCH")
        for file in candidate["changed_files"]:
            if not any(within(file, r) for r in c["repair"]["editable_roots"]) or any(within(file, r) for r in PROTECTED | set(c["repair"]["protected_roots"])):
                errors.append("CANDIDATE_PATH_FORBIDDEN")
            if not file.endswith(".py") or any(p in PROTECTED for p in file.split("/")) or not any(f["path"] == file for f in b["snapshot"]["files"]):
                errors.append("CANDIDATE_FILE_UNSUPPORTED")
    approval = b["approval"]
    if approval and (not candidate or approval["candidate_hash"] != candidate["sha256"] or approval["context"] != ctx):
        errors.append("STALE_APPROVAL")
    change_ids = {v["id"] for v in b["changes"]}
    if len(change_ids) != len(b["changes"]):
        errors.append("DUPLICATE_CHANGE_ID")
    for change in b["changes"]:
        if change["mapping"] == "confirmed" and not change["guidance_reference"]:
            errors.append("CONFIRMATION_WITHOUT_PROVENANCE")
    for usage in b["usages"]:
        if usage["change_id"] not in change_ids:
            errors.append("USAGE_UNKNOWN_CHANGE")
        if usage["start_line"] > usage["end_line"]:
            errors.append("USAGE_LINE_ORDER")
        if not any(v["path"] == usage["path"] for v in b["snapshot"]["files"]):
            errors.append("USAGE_UNKNOWN_FILE")
    sequence = 0
    for event in b["events"]:
        if event["run_id"] != b["run"]["id"] or event["sequence"] <= sequence:
            errors.append("EVENT_ORDER_OR_RUN")
        sequence = event["sequence"]
    try:
        if datetime.fromisoformat(b["run"]["updated_at"]) < datetime.fromisoformat(b["run"]["created_at"]):
            errors.append("TIMESTAMP_ORDER")
    except ValueError:
        errors.append("TIMESTAMP_INVALID")
    return list(dict.fromkeys(errors))


def assess(b, c, manifest):
    """Phase 1 reference semantics port. Structural validation precedes this call."""
    def result(outcome, reason):
        return {"outcome": outcome, "reason_codes": [reason] if isinstance(reason, str) else reason}
    errors = list(dict.fromkeys(config_errors(c) + evidence_errors(b, c, manifest)))
    if errors:
        return result("VERIFICATION_INCOMPLETE", errors)
    run = b["run"]
    if run["evidence_origin"] != "executed":
        return result("VERIFICATION_INCOMPLETE", "ILLUSTRATIVE_EVIDENCE")
    if run["stage"] != "completed":
        return result("VERIFICATION_INCOMPLETE", "RUN_NOT_COMPLETED")
    if run["stop_reason"] == "user_cancel":
        return result("CANCELLED", "USER_CANCELLED")
    if run["stop_reason"] == "provider_error":
        return result("PROVIDER_ERROR", "MODEL_PROVIDER_FAILED")
    if run["stop_reason"] == "unsupported_input" or run["coverage"] == "unsupported":
        return result("UNSUPPORTED", "UNSUPPORTED_SCOPE")
    if any(v["kind"] == "unsupported_change" for v in b["changes"]):
        return result("NEEDS_REVIEW", "UNSUPPORTED_CHANGE_REQUIRES_TRIAGE")
    sets = {v["check_id"]: v["case_ids"] for v in manifest["case_sets"]}
    def phase(name):
        rows = [next((r for r in b["checks"] if r["phase"] == name and r["check_id"] == check["id"]), None) for check in c["verification"]["checks"]]
        complete = all(r and r["fixture_ready"] and r["status"] in ("passed", "failed") and r["counts"]["collected"] >= check["expected_min_cases"] and r["counts"]["skipped"] == 0 and sorted(r["observed_case_ids"]) == sorted(sets.get(r["check_id"], [])) for r, check in zip(rows, c["verification"]["checks"]))
        return complete, complete and all(r["status"] == "passed" for r in rows)
    complete, passed = phase("old_baseline")
    if not complete:
        return result("VERIFICATION_INCOMPLETE", "OLD_BASELINE_INCOMPLETE")
    if not passed:
        return result("BASELINE_INVALID", "OLD_BASELINE_FAILED")
    if run["coverage"] == "unresolved_affected_usage" or run["unresolved_mapping_ids"] or any(v["mapping"] == "proposed" for v in b["changes"]) or any(v["status"] != "confirmed" for v in b["usages"]):
        return result("NEEDS_REVIEW", "UNRESOLVED_IMPACT_OR_MAPPING")
    complete, passed = phase("new_original")
    if not complete:
        return result("VERIFICATION_INCOMPLETE", "NEW_ORIGINAL_INCOMPLETE")
    candidate = b["candidate"]
    if not candidate:
        return result("NO_CHANGE_OBSERVED", "DECLARED_CASES_UNCHANGED") if passed else result("PATCH_FAILED", "NO_CANDIDATE_FOR_OBSERVED_REGRESSION")
    if not c["repair"]["enabled"]:
        return result("NEEDS_REVIEW", "REPAIR_DISABLED")
    if candidate["policy_status"] != "accepted" or not candidate["changed_files"] or candidate["sha256"] == run["context"]["source_hash"]:
        return result("PATCH_FAILED", "EMPTY_OR_REJECTED_PATCH")
    if not b["approval"]:
        return result("NEEDS_REVIEW", "APPROVAL_REQUIRED")
    if passed:
        return result("NEEDS_REVIEW", "PATCH_WITHOUT_OBSERVED_REGRESSION")
    complete, passed = phase("new_candidate")
    if not complete:
        return result("VERIFICATION_INCOMPLETE", "CANDIDATE_CHECKS_INCOMPLETE")
    if not passed:
        return result("PATCH_FAILED", "CANDIDATE_BEHAVIOR_FAILED")
    return result("VERIFIED_PATCH", "DECLARED_BEHAVIOR_CHECKS_PASSED")
