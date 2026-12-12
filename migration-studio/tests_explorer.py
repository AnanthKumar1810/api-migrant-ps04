import copy
import json
import unittest
from unittest.mock import patch
from pathlib import Path

import engine
import explorer
import isolated_verification as verifier

BASE = json.loads(
    (Path(__file__).parent / "fixtures/shared-helper-project.json").read_text()
)


class ExplorerTests(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(BASE["input"])
        self.files = self.data["files"]

    def kinds(self):
        return [f["kind"] for f in engine.analyze(self.data)["findings"]]

    def supported(self):
        return engine.analyze(self.data)["summary"]["supported_repairs"]

    def test_edges(self):
        result = explorer.graph(self.files, BASE["plan"]["files"])
        self.assertTrue(any(e["kind"] == "test" for e in result["edges"]))
        self.assertTrue(
            any(
                e["label"] == "build_payload" and e["kind"] == "value"
                for e in result["edges"]
            )
        )

    def test_relative_imports(self):
        g = explorer.graph(
            [
                dict(path="pkg/a.py", content="from .b import B\nclass A(B): pass"),
                dict(path="pkg/b.py", content="class B: pass"),
            ]
        )
        self.assertEqual([e["kind"] for e in g["edges"]], ["import", "inherit"])

    def test_cycles_no_import_execution(self):
        files = [
            dict(path="a.py", content="import b\nraise SystemExit"),
            dict(path="b.py", content="import a"),
        ]
        self.assertEqual(len(explorer.graph(files)["edges"]), 2)

    def test_invalid_path(self):
        with self.assertRaises(engine.EngineError):
            explorer.graph([dict(path="../outside.py", content="")])

    def test_body(self):
        self.data["old_spec"] = copy.deepcopy(self.data["new_spec"])
        self.assertFalse(self.kinds())
        self.data["old_spec"]["paths"]["/invoices"]["post"]["requestBody"][
            "required"
        ] = False
        self.assertEqual(self.kinds(), ["body_requirement_changed"])

    def test_scheme(self):
        for side in ["old_spec", "new_spec"]:
            self.data[side].update(
                security=[dict(Key=[])],
                components={
                    "securitySchemes": {
                        "Key": {"type": "apiKey", "name": side, "in": "header"}
                    }
                },
            )
        self.assertIn("security_scheme_changed", self.kinds())
        for side in ["old_spec", "new_spec"]:
            self.data[side]["paths"]["/invoices"]["post"]["security"] = []
        self.assertNotIn("security_scheme_changed", self.kinds())

    def test_minimum(self):
        body = self.data["new_spec"]["paths"]["/invoices"]["post"]["requestBody"]
        body["content"]["application/json"]["schema"]["minProperties"] = 3
        self.assertIn("object_constraints_changed", self.kinds())

    def test_server(self):
        self.data["new_spec"]["servers"][0]["url"] = "https://example.org"
        self.assertIn("server_changed", self.kinds())
        self.assertIn("request_field_mapping", self.kinds())

    def test_pattern(self):
        self.files[0]["content"] = self.files[0]["content"].replace(
            "    with", "    match name:\n        case build_payload: pass\n    with"
        )
        self.assertEqual(self.supported(), 0)

    def test_rebind(self):
        self.files[0]["content"] = self.files[0]["content"].replace(
            "        response", "        import alternate as client\n        response"
        )
        self.assertEqual(self.supported(), 0)

    def test_disconnected(self):
        self.files.append(dict(path="other.py", content="def f(): return globals()"))
        self.assertEqual(self.supported(), 1)
        self.files[1]["content"] += "\nname = globals()"
        self.assertEqual(self.supported(), 0)

    def test_call_line_gate_with_simulated_worker(self):
        candidate = engine.build_candidate(
            self.data, engine.analyze(self.data)["findings"][0]["id"]
        )
        prepared = verifier.plan(BASE["plan"], self.files)
        row = dict(
            status="passed",
            tests=1,
            failed=0,
            skipped=0,
            passed=1,
            executed_source_files=["client.py"],
            executed_lines={"client.py": [1]},
        )
        with patch.object(
            verifier, "invoke", return_value=dict(matrix=[row, row], qualification={})
        ):
            self.assertEqual(
                verifier.verify(self.data, candidate, prepared)["status"], "failed"
            )
            row["executed_lines"]["client.py"].append(
                candidate["edits"][0]["call_line"]
            )
            self.assertEqual(
                verifier.verify(self.data, candidate, prepared)["status"], "passed"
            )

    def test_local_summary_requires_consent(self):
        with patch.dict("os.environ", {"MIGRATION_EXPLORER_OLLAMA": "local"}):
            with self.assertRaises(ValueError):
                explorer.summarize({"file": self.files[0]})

    def test_summary_off_by_default(self):
        with patch.dict("os.environ", {"MIGRATION_EXPLORER_OLLAMA": ""}):
            with self.assertRaises(ValueError):
                explorer.summarize({"file": self.files[0], "consent": True})

    def test_summary_cache_with_mocked_provider(self):
        explorer._summary.cache_clear()
        with patch.dict(
            "os.environ", {"MIGRATION_EXPLORER_OLLAMA": "local"}
        ), patch.object(explorer, "build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = (
                b'{"response":"summary"}'
            )
            for i in range(2):
                self.assertEqual(
                    explorer.summarize({"file": self.files[0], "consent": True}),
                    {"text": "summary"},
                )
            self.assertEqual(opener.call_count, 1)
