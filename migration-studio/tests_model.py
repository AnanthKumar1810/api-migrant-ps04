"""Mocked provider-contract checks. Never reads or prints actual credentials."""
import copy
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import model


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.inputs = engine.sample_input()
        self.finding = next(f for f in engine.analyze(self.inputs)["findings"] if f["repair_supported"])
        self.expected = engine.build_candidate(self.inputs, self.finding["id"])
        originals = {f["path"]: f["content"] for f in self.inputs["files"]}
        self.changed = {f["path"]: f["content"] for f in self.expected["files"] if f["content"] != originals[f["path"]]}

    def environment(self, provider):
        return {"MIGRATION_PROVIDER": provider,
                "GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY": "synthetic-unit-test-key"}

    def response(self, provider, message):
        content = json.dumps(message) if not isinstance(message, str) else message
        if provider == "gemini":
            value = {"candidates": [{"content": {"parts": [{"text": content}]}}], "modelVersion": "synthetic-gemini", "usageMetadata": {"totalTokenCount": 30}}
        else:
            value = {"choices": [{"message": {"content": content}}], "model": "synthetic-openai", "usage": {"total_tokens": 30}}
        return io.BytesIO(json.dumps(value).encode())

    def test_exact_supported_edit_for_each_provider(self):
        original = copy.deepcopy(self.inputs)
        for provider in ("openai", "gemini"):
            with self.subTest(provider=provider), patch.dict(os.environ, self.environment(provider), clear=True), patch("urllib.request.urlopen") as call:
                call.return_value = self.response(provider, {"explanation": "Renamed the confirmed key and preserved the value.", "files": self.changed})
                result = model.propose(self.inputs, self.finding, self.expected)
                self.assertEqual(result["mode"], "ai_assisted")
                self.assertEqual(len(result["response_sha256"]), 64)
                self.assertIn("exactly matched", result["validation"])
                self.assertNotIn("synthetic-unit-test-key", json.dumps(result))
                request = call.call_args.args[0]
                self.assertEqual(request.full_url.startswith("https://generativelanguage.googleapis.com/"), provider == "gemini")
                sent = json.loads(request.data)
                self.assertNotIn("synthetic-unit-test-key", json.dumps(sent))
                self.assertEqual(call.call_args.kwargs["timeout"], 45)
        self.assertEqual(self.inputs, original)

    def test_malformed_envelopes_are_rejected(self):
        for provider in ("openai", "gemini"):
            for raw in (b"not JSON", b"{}"):
                with self.subTest(provider=provider, raw=raw), patch.dict(os.environ, self.environment(provider), clear=True), patch("urllib.request.urlopen", return_value=io.BytesIO(raw)):
                    with self.assertRaisesRegex(ValueError, "invalid JSON"):
                        model.propose(self.inputs, self.finding, self.expected)

    def test_malformed_message_is_rejected_for_each_provider(self):
        for provider in ("openai", "gemini"):
            with self.subTest(provider=provider), patch.dict(os.environ, self.environment(provider), clear=True), patch("urllib.request.urlopen", return_value=self.response(provider, "not JSON")):
                with self.assertRaisesRegex(ValueError, "invalid JSON"):
                    model.propose(self.inputs, self.finding, self.expected)

    def test_out_of_scope_source_changes_are_rejected(self):
        for provider in ("openai", "gemini"):
            changed = copy.deepcopy(self.changed)
            first = next(iter(changed))
            changed[first] += "\n# unsolicited change\n"
            with self.subTest(provider=provider), patch.dict(os.environ, self.environment(provider), clear=True), patch("urllib.request.urlopen", return_value=self.response(provider, {"explanation": "Edited code", "files": changed})):
                with self.assertRaisesRegex(ValueError, "exceeded or differed"):
                    model.propose(self.inputs, self.finding, self.expected)

    def test_extra_files_are_rejected(self):
        files = {**self.changed, "tests.py": "assert True\n"}
        with patch.dict(os.environ, self.environment("openai"), clear=True), patch("urllib.request.urlopen", return_value=self.response("openai", {"explanation": "Also changed tests", "files": files})):
            with self.assertRaisesRegex(ValueError, "exceeded or differed"):
                model.propose(self.inputs, self.finding, self.expected)

    def test_provider_failures_are_actionable_and_do_not_leak_credentials(self):
        errors = [HTTPError("https://example.test", 429, "quota", {}, None), URLError("synthetic-unit-test-key"), TimeoutError()]
        for provider in ("openai", "gemini"):
            for error in errors:
                with self.subTest(provider=provider, kind=type(error).__name__), patch.dict(os.environ, self.environment(provider), clear=True), patch("urllib.request.urlopen", side_effect=error):
                    with self.assertRaises(ValueError) as raised:
                        model.propose(self.inputs, self.finding, self.expected)
                    self.assertNotIn("synthetic-unit-test-key", str(raised.exception))
                    self.assertTrue("provider" in str(raised.exception).lower())

    def test_no_credential_causes_no_network(self):
        for provider in ("openai", "gemini"):
            with self.subTest(provider=provider), patch.dict(os.environ, {"MIGRATION_PROVIDER": provider}, clear=True), patch("urllib.request.urlopen") as call:
                self.assertFalse(model.status()["configured"])
                with self.assertRaisesRegex(ValueError, "credential"):
                    model.propose(self.inputs, self.finding, self.expected)
                call.assert_not_called()

    def test_explanation_must_be_present_and_bounded(self):
        for explanation in ("", 12, "a" * 4001):
            with self.subTest(kind=type(explanation).__name__), patch.dict(os.environ, self.environment("gemini"), clear=True), patch("urllib.request.urlopen", return_value=self.response("gemini", {"explanation": explanation, "files": self.changed})):
                with self.assertRaisesRegex(ValueError, "bounded explanation"):
                    model.propose(self.inputs, self.finding, self.expected)

    def test_oversized_response_is_rejected(self):
        with patch.dict(os.environ, self.environment("openai"), clear=True), patch("urllib.request.urlopen", return_value=io.BytesIO(b" " * 250001)):
            with self.assertRaisesRegex(ValueError, "allowed size"):
                model.propose(self.inputs, self.finding, self.expected)



    def test_compact_replacements_both_providers(self):
        after = [edit['after'] for edit in self.expected['edits']]
        for provider in ['openai','gemini']:
            reply = self.response(provider, dict(explanation='Confirmed',replacements=after))
            with self.subTest(provider=provider), patch.dict(os.environ,self.environment(provider),clear=True), patch('urllib.request.urlopen',return_value=reply):
                result = model.propose(self.inputs,self.finding,self.expected)
                self.assertEqual(result['attempts'][0]['format'],'ordered_replacements')

    def test_compact_rejects_extra_or_wrong_edits(self):
        for reply in [dict(replacements=[]),dict(replacements=['unrelated']),dict(replacements=[e['after'] for e in self.expected['edits']],files=self.changed)]:
            reply['explanation']='Attempt'
            with patch.dict(os.environ,self.environment('openai'),clear=True), patch('urllib.request.urlopen',return_value=self.response('openai',reply)):
                with self.assertRaises(model.ProposalError):
                    model.propose(self.inputs,self.finding,self.expected)

    def test_compact_skips_distant_source(self):
        for f in self.inputs['files']:
            if f['path'] in self.changed:
                f['content']+='\n'+('# irrelevant source line for size comparison\n'*2000)
        expected=engine.build_candidate(self.inputs,self.finding['id'])
        after=[e['after'] for e in expected['edits']]
        with patch.dict(os.environ,self.environment('openai'),clear=True), patch('urllib.request.urlopen',return_value=self.response('openai',dict(explanation='Review',replacements=after))) as call:
            model.propose(self.inputs,self.finding,expected)
            self.assertNotIn(b'irrelevant source line',call.call_args.args[0].data)
            self.assertLess(len(call.call_args.args[0].data),3000)

    def test_non_object_provider_response(self):
        for raw in (b'[]',b'null',b'\xff'):
            with patch.dict(os.environ,self.environment('gemini'),clear=True), patch('urllib.request.urlopen',return_value=io.BytesIO(raw)):
                with self.assertRaises(model.ProposalError):
                    model.propose(self.inputs,self.finding,self.expected)

if __name__ == "__main__":
    unittest.main(verbosity=2)
