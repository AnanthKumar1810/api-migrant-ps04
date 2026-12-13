"""Regenerate synthetic review examples with the sibling Studio producer."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "migration-studio"))
from server import Workflow, engine


def bundle(workflow, run):
    return {
        "review": json.dumps(workflow.export(run["id"]), ensure_ascii=False),
        "activity": "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in run["events"]),
        "patch": run["candidate"]["diff"],
    }


def generate():
    with tempfile.TemporaryDirectory() as directory:
        workflow = Workflow(directory)
        try:
            run = workflow.analyze(engine.sample_input())

            def act(action, **params):
                return workflow.act(run["id"], action, dict(revision=run["revision"], **params))

            run = act("candidate", finding_id=run["analysis"]["findings"][0]["id"], mapping_confirmed=True)
            waiting = bundle(workflow, run)
            run = act("approve", reviewed=True, candidate_hash=run["candidate"]["candidate_hash"])
            run = act("verify", execute_confirmed=True)
            assert run["verification"]["status"] == "passed"
            return {"verified": bundle(workflow, run), "waiting": waiting}
        finally:
            workflow.lock_file.close()


if __name__ == "__main__":
    target = HERE / "examples.json"
    target.write_text(json.dumps(generate(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
