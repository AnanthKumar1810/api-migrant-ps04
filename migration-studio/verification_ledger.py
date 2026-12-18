"""Separate payload observations from source policy and approval."""
import engine


def ledger(value, mapping, finding, inputs, sibling, audit, results):
    recommended = None
    strategies = []
    for result in results:
        row = dict(result)
        if row["failed"]:
            row["decision"] = "rejected_counterexample"
        elif row["policy"] == "policy_blocked_for_export":
            row["decision"] = row["policy"]
        elif row["strategy"] == "call_site":
            row["decision"] = "recommend_for_review"
            recommended = row["strategy"]
        else:
            row["decision"] = "comparison_only"
        strategies.append(row)
    return {
        "format": "migration-studio-tournament/1",
        "input_hash": engine.digest(value),
        "finding_id": finding["id"],
        "mapping": dict(mapping),
        "profile": "shared-helper payload expression replay",
        "sibling": sibling,
        "arguments": inputs,
        "test_audit": audit,
        "strategies": strategies,
        "recommendation": recommended,
        "export_authorized": False,
        "unverified": ["HTTP execution", "other callers", "response parsing", "unprobed inputs"],
    }
