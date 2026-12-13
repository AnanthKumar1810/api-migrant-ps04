"""Distinguish test failures, discovery errors and incomplete comparisons."""
import hashlib
import json
import unittest


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_ids = []
        self.successes = 0
        self.discovery_errors = 0
        self.failed_reads = []
        self.assertion_sites = set()
        self.current_lines = None

    def startTest(self, test):
        super().startTest(test)
        self.test_ids.append(test.id())
        self.current_lines = set()

    def stopTest(self, test):
        self.current_lines = None
        super().stopTest(test)

    def observe(self, path, line):
        if self.current_lines is not None:
            self.current_lines.add((path, line))

    def addSuccess(self, test):
        self.successes += 1
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.assertion_sites.add(frozenset(self.current_lines or ()))
        super().addFailure(test, err)

    def addSubTest(self, test, subtest, err):
        if err and issubclass(err[0], test.failureException):
            self.assertion_sites.add(frozenset(self.current_lines or ()))
        super().addSubTest(test, subtest, err)

    def addError(self, test, err):
        if isinstance(test, unittest.loader._FailedTest):
            self.discovery_errors += 1
        elif err[0] is KeyError and len(err[1].args) == 1 and isinstance(err[1].args[0], str):
            tb = err[2]
            while tb.tb_next:
                tb = tb.tb_next
            filename = tb.tb_frame.f_code.co_filename
            if filename.startswith('/source/'):
                self.failed_reads.append([filename.removeprefix('/source/'), tb.tb_lineno, err[1].args[0]])
        super().addError(test, err)

    def summary(self):
        # Subtest failures can outnumber top-level cases. Never infer a success
        # count by subtracting those events from the number of started tests.
        failed = len(self.failures) + len(self.errors) + len(self.unexpectedSuccesses)
        complete = (self.testsRun > 0 and not failed and not self.skipped and
                    not self.expectedFailures and self.successes == self.testsRun)
        ids = json.dumps(sorted(self.test_ids), separators=(',', ':')).encode()
        return dict(status='passed' if complete else 'failed', tests=self.testsRun,
                    passed=self.successes, failed=failed, skipped=len(self.skipped),
                    assertion_failures=len(self.failures),
                    execution_errors=len(self.errors) - self.discovery_errors,
                    discovery_errors=self.discovery_errors, expected_failures=len(self.expectedFailures),
                    unexpected_successes=len(self.unexpectedSuccesses),
                    test_ids_sha256=hashlib.sha256(ids).hexdigest(),
                    assertion_sites=sorted(sorted(map(list, group)) for group in self.assertion_sites),
                    failed_reads=self.failed_reads)
