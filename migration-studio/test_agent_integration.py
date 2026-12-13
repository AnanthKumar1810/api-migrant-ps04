"""Run with Python 3.12+ from migration-studio. Uses only shipped samples."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError

import engine
import server


class AgentIntegration(unittest.TestCase):
    def test_same_request_as_engine(self):
        for sample, text in json.loads(Path("agent/expected.json").read_text(encoding="utf8")).items():
            with self.subTest(sample=sample):
                value = json.loads(Path(sample+".json").read_text(encoding="utf8"))
                findings = [f for f in engine.analyze(value)["findings"] if f["repair_supported"]]
                if text is None:
                    self.assertFalse(findings)
                    continue
                self.assertEqual(len(findings), 1)
                candidate = engine.build_candidate(value, findings[0]["id"])
                self.assertEqual(candidate["files"][0]["content"], text)

    def test_contract_changes_block_rename(self):
        for change in ("body_requirement_changed", "server_changed",
                       "object_constraints_changed", "security_scheme_changed", "media_types_changed"):
            with self.subTest(change=change):
                value = engine.sample_input()
                old, new = value["old_spec"], value["new_spec"]
                body = new["paths"]["/customers"]["post"]["requestBody"]
                if change == "body_requirement_changed":
                    body["required"] = False
                elif change == "server_changed":
                    new["servers"] = [{"url": "https://other.example.test"}]
                elif change == "security_scheme_changed":
                    for spec, header in ((old, "X-One"), (new, "X-Two")):
                        spec["security"] = [{"token": []}]
                        spec["components"] = {"securitySchemes": {"token": {"type": "apiKey", "in": "header", "name": header}}}
                elif change == "media_types_changed":
                    body["content"]["text/plain"] = {"schema": {"type": "string"}}
                else:
                    body["content"]["application/json"]["schema"]["additionalProperties"] = False
                report = engine.analyze(value)
                self.assertIn(change, {f["kind"] for f in report["findings"]})
                self.assertEqual(report["summary"]["supported_repairs"], 0)

    def test_capture_does_not_resolve_to_import(self):
        value = engine.sample_input()
        value["files"][0]["content"] = (
            'import httpx\ndef create(obj, user_id):\n'
            '    match obj:\n        case {"adapter": httpx}:\n'
            '            return httpx.post("https://api.example.test/customers", json={"user_id": user_id})\n'
        )
        self.assertEqual(engine.analyze(value)["summary"]["supported_repairs"], 0)

    def test_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            workflow = server.Workflow(tmp)
            try:
                with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as app:
                    app.workflow = workflow
                    worker = threading.Thread(target=app.serve_forever, daemon=True)
                    worker.start()
                    url = f"http://127.0.0.1:{app.server_port}/agent/"
                    try:
                        for name in ("index.html", "agent.js", "samples.js", "style.css", "ui.js"):
                            with urlopen(url+name, timeout=5) as response:
                                data = response.read()
                                self.assertTrue(data)
                                if name == "index.html":
                                    self.assertIn(b'data-studio="yes"', data)
                        with self.assertRaises(HTTPError) as error:
                            urlopen(url+"expected.json", timeout=5)
                        self.assertEqual(error.exception.code, 404)
                    finally:
                        app.shutdown()
                        worker.join()
            finally:
                workflow.lock_file.close()


if __name__ == "__main__":
    unittest.main()
