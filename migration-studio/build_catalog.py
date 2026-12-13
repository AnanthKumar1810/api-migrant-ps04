"""Generate preview artifacts from the canonical engine without executing clients."""
import json
from pathlib import Path
import engine

ROOT = Path(__file__).resolve().parent
FIXTURES = dict(customer="fixtures/sample", alias="examples/local-json-alias",
                orders="examples/unique-endpoint-method-transport", region="examples/new-required-field-without-value")


def build():
    entries = {}
    for key, filename in FIXTURES.items():
        sample = json.loads((ROOT / (filename + ".json")).read_text(encoding="utf8"))
        report = engine.analyze(sample)
        choices = [f for f in report["findings"] if f["repair_supported"]]
        if key == "region":
            if choices or not any(f.get("new_field") == "region" for f in report["findings"]):
                raise ValueError("Missing-value scenario changed.")
            entries[key] = {"blocked": True}
            continue
        if len(choices) != 1 or report["coverage"]["unresolved"]:
            raise ValueError("Unexpected migration scope for " + key)
        c = engine.build_candidate(sample, choices[0]["id"])
        entries[key] = {"source": c["files"][0]["content"], "diff": c["diff"],
                        "hash": c["candidate_hash"], "impact": c["blast_radius"],
                        "lines": sorted({e["call_line"] for e in c["edits"]}),
                        "finding": c["finding_id"]}
    return entries


if __name__ == "__main__":
    (ROOT / "agent/catalog.js").write_text("const catalog = " + json.dumps(build()) + ";\n", encoding="utf8")
