"""Run only the pinned, first-party test_values method with an injected payload builder."""
import ast
import hashlib
import unittest

from counterexample_engine import helper_payload

# b128300, fixtures/shared-helper-project.json, plan.files[0].content
_EXISTING = "7230d930f466f8b5ba16ff96d2766bcd2a12ee5ae50017e340c06c1d3145dde2"


def _exercise(source, build):
    if hashlib.sha256(source.encode("utf-8")).hexdigest() != _EXISTING:
        raise ValueError("Only the registered test is supported. Use isolated verification for custom tests.")
    # Drop the two imports in this exact trusted test. Never import a workspace module.
    tree = ast.parse(source)
    tree.body = [tree.body[-1]]
    ns = {"unittest": unittest, "build_payload": build}
    exec(compile(tree, "<registered-test-values>", "exec"), ns)
    result = unittest.TestResult()
    ns["PayloadTests"]("test_values").run(result)
    if result.errors or result.testsRun != 1:
        raise ValueError("Registered test could not be evaluated")
    return result.wasSuccessful()


def audit(files, finding, candidates, test_source=None):
    if test_source is None:
        return {"status": "not_run", "reason": "No registered test for this workspace"}
    prov = finding["usages"][0]["provenance"]

    def builder(snapshot):
        return lambda *args: helper_payload(snapshot, prov, args)

    original = builder(files)
    if not _exercise(test_source, original):
        raise ValueError("Baseline test fails before mutation")
    changed = next(c["files"] for c in candidates if c["strategy"] == "helper_edit")

    def corrupt_amount(*args):
        data = original(*args)
        data["amount"] += 1
        return data

    rows = []
    for label, build in [("helper_key_rename", builder(changed)), ("amount_plus_one", corrupt_amount)]:
        survived = _exercise(test_source, build)
        rows.append({"mutation": label, "detected": not survived})
    return {"status": "completed", "test": "PayloadTests.test_values", "test_sha256": _EXISTING,
            "baseline_passed": True, "mutations": rows}
