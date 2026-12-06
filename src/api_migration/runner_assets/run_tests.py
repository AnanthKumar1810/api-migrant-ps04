"""Repository unittest adapter with explicit case identities; never accepts printed success."""
import json
import sys
import unittest
sys.path.insert(0, "/harness")
from restrict import restrict
job = json.load(open("/job.json"))
restrict(job["memory_mib"], job["cpu_seconds"])
sys.path[:0] = ["/prepared", "/source/src", "/source"]
rows = []
class Result(unittest.TestResult):
    def startTest(self, test):
        super().startTest(test)
        rows.append({"id": test.id(), "status": "passed"})
    def addFailure(self, test, error):
        super().addFailure(test, error)
        rows[-1]["status"] = "failed"
    def addError(self, test, error):
        super().addError(test, error)
        rows[-1]["status"] = "failed"
    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        rows[-1]["status"] = "skipped"
    def addExpectedFailure(self, test, error):
        super().addExpectedFailure(test, error)
        rows[-1]["status"] = "skipped"
    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        rows[-1]["status"] = "failed"
    def addSubTest(self, test, subtest, error):
        super().addSubTest(test, subtest, error)
        if error:
            rows[-1]["status"] = "failed"
suite = unittest.defaultTestLoader.discover("/source/tests", pattern="test_*.py")
result = Result()
suite.run(result)
print(json.dumps({"kind": "unittest_results", "cases": rows}), flush=True)
raise SystemExit(0 if result.wasSuccessful() and rows else 1)
