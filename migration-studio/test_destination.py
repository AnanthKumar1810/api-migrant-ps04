"""Regression suite for same-host destinations. Never executes uploaded source."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import engine

ORIGIN = "https://api.example.test"
SOURCE = '''import httpx

def submit(user_id):
    httpx.post("https://api.example.test/billing", json={"user_id": user_id})
    httpx.post("https://api.example.test/reporting", json={"user_id": user_id})
'''
EXPECTED = SOURCE.replace('"user_id": user_id', '"customer_id": user_id', 1)


def fixture():
    value = engine.sample_input()
    report = copy.deepcopy(value["old_spec"]["paths"]["/customers"])
    report["post"]["operationId"] = "report"
    for spec in (value["old_spec"], value["new_spec"]):
        spec["servers"] = [{"url": ORIGIN}]
        spec["paths"]["/billing"] = spec["paths"].pop("/customers")
        spec["paths"]["/reporting"] = copy.deepcopy(report)
    value["files"][0]["content"] = SOURCE
    return value


class DestinationTests(unittest.TestCase):
    def test_real_httpx_requests(self):
        value = fixture()
        finding, = [f for f in engine.analyze(value)["findings"] if f["repair_supported"]]
        self.assertEqual(finding["operation"], "POST /billing")
        candidate = engine.build_candidate(value, finding["id"])
        code = candidate["files"][0]["content"]
        self.assertEqual(code, EXPECTED)
        # Execute only after exact equality with the fixed synthetic source.
        with patch.object(sys, "path", [str(Path(__file__).parent / "vendor"), *sys.path]):
            import httpx
        captured = []

        def receive(request):
            captured.append((request.method, str(request.url), json.loads(request.content)))
            return httpx.Response(200, json={"ok": True})

        with httpx.Client(transport=httpx.MockTransport(receive), trust_env=False) as client:
            with patch.object(httpx, "post", client.post):
                for source, key in [(SOURCE, "user_id"), (code, "customer_id")]:
                    captured.clear()
                    namespace = {}
                    exec(source, namespace)
                    namespace["submit"]("cust-42")
                    self.assertEqual(captured, [
                        ("POST", ORIGIN + "/billing", {key: "cust-42"}),
                        ("POST", ORIGIN + "/reporting", {"user_id": "cust-42"}),
                    ])

    def test_ambiguous_helper(self):
        value = fixture()
        value["files"][0]["content"] = '''import httpx

def send(destination, user_id):
    return httpx.post(destination, json={"user_id": user_id})

def submit(user_id):
    send("https://api.example.test/billing", user_id)
    send("https://api.example.test/reporting", user_id)
'''
        original = copy.deepcopy(value)
        report = engine.analyze(value)
        self.assertFalse(any(f["repair_supported"] for f in report["findings"]))
        finding = next(f for f in report["findings"] if f["operation"] == "POST /billing")
        self.assertIn("Dynamic URL", finding["reason"])
        with self.assertRaises(engine.EngineError):
            engine.build_candidate(value, finding["id"])
        self.assertEqual(value, original)


if __name__ == "__main__":
    unittest.main()
