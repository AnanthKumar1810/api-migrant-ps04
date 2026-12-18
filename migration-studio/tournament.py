"""Offline comparison only. Run python tournament.py to replay the registered scenario."""
import argparse
import json
from pathlib import Path

from counterexample_engine import probe
from strategy_generator import generate
from test_blindness import audit
from verification_ledger import ledger

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def compare(old_spec, new_spec, workspace_files, mapping, *, sibling, inputs, test_source=None):
    """Compare a confirmed request rename. Never approve, apply or run a user patch."""
    finding, candidates = generate(old_spec, new_spec, workspace_files, mapping)
    baseline = audit(workspace_files, finding, candidates, test_source)
    results = probe(workspace_files, finding, candidates, sibling, inputs)
    value = dict(old_spec=old_spec, new_spec=new_spec, files=workspace_files)
    return ledger(value, mapping, finding, inputs, sibling, baseline, results)


def example():
    config = json.loads((FIXTURES / "tournament-shared-helper.json").read_text(encoding="utf-8"))
    fixture = json.loads((FIXTURES / "shared-helper-project.json").read_text(encoding="utf-8"))
    value = fixture["input"]
    caller = config["additional_caller"]
    next(f for f in value["files"] if f["path"] == caller["path"])["content"] += caller["source"]
    return dict(old_spec=value["old_spec"], new_spec=value["new_spec"], workspace_files=value["files"],
                mapping=config["mapping"], sibling=config["sibling"], inputs=config["inputs"],
                test_source=fixture["plan"]["files"][0]["content"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Local JSON with compare() arguments (data only)")
    args = parser.parse_args()
    data = example() if args.input is None else json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(compare(**data), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
