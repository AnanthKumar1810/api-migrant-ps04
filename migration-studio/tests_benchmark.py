"""Checks the benchmark oracle and measurement mechanics, not engine internals."""
import ast
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_architecture as benchmark
from benchmarks.architecture_cases import cases


class BenchmarkTests(unittest.TestCase):
    def test_oracles_have_unique_ids_and_valid_source(self):
        suite = cases()
        self.assertEqual(len(suite), len({c["id"] for c in suite}))
        self.assertTrue({"request_key", "endpoint_method", "response_shape", "new_required_field"}.issubset({c["category"] for c in suite}))
        for case in suite:
            for file in case["input"]["files"] + case["expected_files"]:
                ast.parse(file["content"])
            if case["expected_decision"] == "manual":
                self.assertEqual(case["expected_files"], case["input"]["files"])

    def test_exact_expected_edit_has_no_unrelated_segments(self):
        case = cases()[0]
        record = benchmark.measure(case, {"files": case["expected_files"], "proposed": True})
        self.assertTrue(record["auto_exact_match"])
        self.assertEqual(record["unrelated_edit_segments"], 0)

    def test_global_replacement_records_unrelated_identifier_edits(self):
        case = next(c for c in cases() if c["id"] == "unrelated_symbols_and_comments")
        record = benchmark.measure(case, benchmark.naive(case))
        self.assertFalse(record["auto_exact_match"])
        self.assertGreater(record["unrelated_edit_segments"], 0)

    def test_manual_no_edit_and_review_signal_are_separate(self):
        case = next(c for c in cases() if c["id"] == "new_required_field_without_value")
        record = benchmark.measure(case, benchmark.naive(case))
        self.assertTrue(record["manual_safe_no_edit"])
        self.assertFalse(record["manual_review_signaled"])

    def test_naive_does_not_mutate_shared_fixtures(self):
        case = cases()[0]
        before = copy.deepcopy(case)
        benchmark.naive(case)
        self.assertEqual(case, before)

    def test_worker_parses_but_never_executes_source(self):
        case = cases()[0]
        case["input"]["files"][0]["content"] += '\nraise RuntimeError("BENCHMARK_SOURCE_WAS_EXECUTED")\n'
        result = benchmark.engine_outcomes(benchmark.ROOT, [case])
        self.assertEqual(len(result), 1)
        self.assertNotIn("BENCHMARK_SOURCE_WAS_EXECUTED", result[0].get("error", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
