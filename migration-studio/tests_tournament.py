"""Use python -m unittest tests_tournament or python -m pytest tests_tournament.py."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tournament
from strategy_generator import generate


def shipping():
    # Independent contract, helper, arguments, caller and test vectors.
    def contract(field):
        schema = {"type": "object", "required": [field], "properties": {
            field: {"type": "string"}, "boxes": {"type": "integer"}}}
        operation = {"requestBody": {"required": True, "content": {"application/json": {"schema": schema}}},
                     "responses": {"201": {"description": "Created"}}}
        return {"openapi": "3.0.3", "info": {"title": "Shipping", "version": "1"},
                "servers": [{"url": "https://shipping.example"}], "paths": {"/ship": {"post": operation}}}

    return dict(old_spec=contract("port"), new_spec=contract("destination"),
                workspace_files=[{"path": "dispatch.py", "content": """import requests
from packing import package

def send(place, count):
    return requests.post("https://shipping.example/ship", json=package(place, count))

def preview(place, count):
    return package(place, count)
"""}, {"path": "packing.py", "content": """def package(city, number):
    return {'port': city, 'boxes': number}
"""}],
                mapping=dict(operation="POST /ship", old_field="port", new_field="destination", confirmed=True),
                sibling="preview", inputs=[["Mumbai", 1], ["Kochi", 3]])


class TournamentTests(unittest.TestCase):
    def test_failed_blocked_strategy_retains_both_results(self):
        rows = [dict(strategy="adapter", failed=1, policy="policy_blocked_for_export")]
        report = tournament.ledger({}, {}, {"id": "example"}, [], "preview", {}, rows)
        self.assertNotIn("decision", rows[0])
        item = report["strategies"][0]
        self.assertEqual(item["decision"], "rejected_counterexample")
        self.assertEqual(item["policy"], "policy_blocked_for_export")
        self.assertIsNone(report["recommendation"])

    def test_unsupported_probe_shapes_are_refused(self):
        import ast
        import counterexample_engine as probes
        for text in ("{x: 1}", "{**x}", "{'x': 1, 'x': 2}", "{'x': y}", "{'x': x['k']}"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                probes._dictionary(ast.parse(text, mode="eval").body, {"x": 1})
        for body in ("pass", "x = 1; return {'x': x}", "return x"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                probes.helper_payload([dict(path="a.py", content="def f(x): " + body)],
                                      dict(helper_path="a.py", helper_name="f"), [1])
        for expr in ("x", "obj.f(x)", "f(3)", "f(y)", "_migrant_wire_payload()"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                probes._request([dict(path="a.py", content=f"post(json={expr})")],
                                dict(path="a.py", call_line=1, column=11), {"x": 1}, "f")

    def setUp(self):
        self.data = tournament.example()

    def test_blindness_and_positive_control(self):
        audit = tournament.compare(**self.data)["test_audit"]
        self.assertTrue(audit["baseline_passed"])
        self.assertEqual(audit["mutations"], [
            {"mutation": "helper_key_rename", "detected": False},
            {"mutation": "amount_plus_one", "detected": True}])

    def test_witness_and_policy_are_independent(self):
        report = tournament.compare(**self.data)
        helper, scoped, adapter = report["strategies"]
        self.assertEqual(helper["decision"], "rejected_counterexample")
        self.assertEqual(helper["failed"], 3)
        self.assertEqual(helper["counterexample"], {
            "check": "create_legacy_quote", "arguments": ["Ada", 42],
            "expected": {"customer_name": "Ada", "amount": 42},
            "observed": {"customer_display_name": "Ada", "amount": 42}})
        self.assertEqual(scoped["behavior"], "passed")
        self.assertEqual(scoped["probes"], 6)
        self.assertEqual(report["recommendation"], "call_site")
        self.assertFalse(report["export_authorized"])
        self.assertEqual(adapter["behavior"], "passed")
        self.assertEqual(adapter["policy"], "policy_blocked_for_export")
        self.assertIn("function/class", adapter["policy_reason"])
        self.assertIn("def _migrant_wire_payload", adapter["diff"])

    def test_bundled_ledgers_match_both_independent_examples(self):
        import build_replay
        bundle = build_replay.bundle()
        start = bundle.index('{"invoice":')
        data, _ = json.JSONDecoder().raw_decode(bundle[start:])
        self.assertEqual(data["invoice"], tournament.compare(**self.data))
        self.assertEqual(data["shipping"], tournament.compare(**shipping()))
        self.assertEqual(data["shipping"]["test_audit"]["status"], "not_run")
        self.assertEqual(data["shipping"]["sibling"], "preview")
        self.assertEqual([row["probes"] for row in data["shipping"]["strategies"]], [4, 4, 4])

    def test_second_domain(self):
        report = tournament.compare(**shipping())
        helper, scoped, adapter = report["strategies"]
        self.assertEqual(helper["counterexample"]["observed"], {"destination": "Mumbai", "boxes": 1})
        self.assertIn("destination", scoped["diff"])
        self.assertEqual(scoped["behavior"], "passed")
        self.assertEqual(adapter["policy"], "policy_blocked_for_export")
        self.assertEqual(report["test_audit"]["status"], "not_run")

    def test_determinism_and_no_mutation(self):
        saved = copy.deepcopy(self.data)
        first = tournament.compare(**self.data)
        self.assertEqual(saved, self.data)
        self.assertEqual(first, json.loads(json.dumps(tournament.compare(**self.data))))

    def test_no_implicit_confirmation_or_mismatched_mapping(self):
        for update in [{"confirmed": False}, {"confirmed": 1}, {"operation": "POST /wrong"},
                       {"new_field": "unconfirmed"}]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                tournament.compare(**dict(self.data, mapping={**self.data["mapping"], **update}))

    def test_missing_evidence(self):
        for update in [dict(sibling="absent"), dict(inputs=[]), dict(inputs=[[1]]),
                       dict(inputs=[["a", 2]] * 33)]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                tournament.compare(**dict(self.data, **update))

    def test_untrusted_test_rejected(self):
        with self.assertRaisesRegex(ValueError, "registered"):
            tournament.compare(**dict(self.data, test_source="raise AssertionError()"))

    def test_workspace_not_imported(self):
        self.data["workspace_files"].append({"path": "extra.py", "content": "raise RuntimeError('imported')"})
        self.assertEqual(tournament.compare(**self.data)["recommendation"], "call_site")

    def test_registered_invoice_behavior_matches_ledger(self):
        """Cross-check the replay against real compiled fixture code and a stubbed HTTP transport."""
        from types import ModuleType
        from unittest.mock import patch
        import engine

        # Only this exact, checked-in example is executable in this test.
        self.assertEqual(engine.digest(self.data),
                         "da34ad91600a3734a500f24d736dee512915e70348988b241da429fdbfc6e0f7")
        root = Path(__file__).resolve().parent
        fixture = json.loads((root / "fixtures/shared-helper-project.json").read_text(encoding="utf-8"))
        checks = fixture["plan"]["files"][1]["content"]
        self.assertEqual(engine.digest(checks),
                         "9385ad1a5cc3342ff58c66c05bd63dd101d3acc09e1d2ec46a52c1fe63fbdffb")
        data = self.data
        _, candidates = generate(data["old_spec"], data["new_spec"], data["workspace_files"], data["mapping"])
        report = tournament.compare(**data)
        for candidate, row in zip(candidates, report["strategies"], strict=True):
            with self.subTest(strategy=row["strategy"]):
                client, payloads = ModuleType("client"), ModuleType("payloads")
                sources = {f["path"]: f["content"] for f in candidate["files"]}
                with patch.object(sys, "path", [str(root / "vendor"), *sys.path]), \
                        patch.dict(sys.modules, client=client, payloads=payloads):
                    exec(sources["payloads.py"], vars(payloads))
                    exec(sources["client.py"], vars(client))
                    ns = {}
                    exec(checks, ns)
                    result = unittest.TestResult()
                    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ns["SharedHelperMigrationTests"])
                    suite.run(result)
                    self.assertEqual(result.testsRun, 3)
                    self.assertEqual(result.errors, [])
                    self.assertEqual(len(result.failures), row["failed"])
                    for name, amount in data["inputs"]:
                        quote = client.create_legacy_quote(name, amount)
                        self.assertEqual(quote == {"customer_name": name, "amount": amount},
                                         row["behavior"] == "passed")
                    self.assertEqual(payloads.unrelated_metadata(), {"customer_name": "internal label"})

    def test_executable_synthetic_strategies(self):
        # Execute only strategies generated here from the fixed, in-test shipping fixture.
        # No CLI input, external test files or submitted workspace code enter this test.
        from types import ModuleType
        from unittest.mock import patch
        data = shipping()
        _, candidates = generate(data["old_spec"], data["new_spec"], data["workspace_files"], data["mapping"])
        for candidate in candidates:
            sources = {f["path"]: f["content"] for f in candidate["files"]}
            requests, packing = ModuleType("requests"), ModuleType("packing")
            requests.post = lambda url, *, json: (url, json)
            exec(sources["packing.py"], vars(packing))
            client = {}
            with patch.dict(sys.modules, requests=requests, packing=packing):
                exec(sources["dispatch.py"], client)
                self.assertEqual(client["send"]("Vizag", 7),
                                 ("https://shipping.example/ship", {"destination": "Vizag", "boxes": 7}))
                self.assertEqual(client["preview"]("Vizag", 7) == {"port": "Vizag", "boxes": 7},
                                 candidate["strategy"] != "helper_edit")


if __name__ == "__main__":
    unittest.main()
