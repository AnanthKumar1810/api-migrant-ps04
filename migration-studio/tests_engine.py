import copy
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.value = engine.sample_input()

    def finding(self, value=None):
        return engine.analyze(value or self.value)["findings"][0]

    def test_sample_analysis_and_constrained_patch(self):
        original = copy.deepcopy(self.value)
        finding = self.finding()
        self.assertTrue(finding["repair_supported"])
        self.assertTrue(finding["inferred"])
        self.assertEqual(len(finding["usages"]), 1)
        candidate = engine.build_candidate(self.value, finding["id"])
        self.assertEqual(candidate["files"][0]["content"], original["files"][0]["content"].replace('{"user_id": user_id}', '{"customer_id": user_id}'))
        self.assertEqual(self.value, original)
        self.assertIn('-        json={"user_id": user_id}', candidate["diff"])

    def test_real_http_behavior_comparison(self):
        candidate = engine.build_candidate(self.value, self.finding()["id"])
        result = engine.verify(self.value, candidate)
        self.assertTrue(result["executed"])
        self.assertEqual(result["status"], "passed")
        self.assertEqual([row["passed"] for row in result["matrix"]], [4, 0, 4])

    def test_arbitrary_source_never_executes(self):
        candidate = engine.build_candidate(self.value, self.finding()["id"])
        candidate["files"][0]["content"] += '\nraise RuntimeError("must not run")\n'
        self.assertFalse(engine.verify(self.value, candidate)["executed"])

    def test_custom_source_verification_unsupported(self):
        self.value["files"][0]["content"] += '\n# custom source\n'
        candidate = engine.build_candidate(self.value, self.finding()["id"])
        self.assertEqual(engine.verify(self.value, candidate)["status"], "unsupported")

    def test_mapping_ambiguous(self):
        props = self.value["new_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]
        props["account_id"] = {"type": "string"}
        self.assertFalse(self.finding()["repair_supported"])

    def test_duplicate_and_dynamic_keys_blocked(self):
        for dictionary in ['{"user_id": user_id, "user_id": "duplicate"}', '{"user_id": user_id, **extra}', '{key: user_id}']:
            value = copy.deepcopy(self.value)
            value["files"][0]["content"] = value["files"][0]["content"].replace('{"user_id": user_id}', dictionary)
            self.assertFalse(self.finding(value)["repair_supported"])

    def test_collision_blocked(self):
        self.value["files"][0]["content"] = self.value["files"][0]["content"].replace('{"user_id": user_id}', '{"user_id": user_id, "customer_id": "existing"}')
        self.assertFalse(self.finding()["repair_supported"])

    def test_external_reference_rejected(self):
        self.value["old_spec"]["components"] = {"schemas": {"Bad": {"$ref": "file:///secret"}}}
        with self.assertRaises(engine.EngineError):
            engine.analyze(self.value)

    def test_invalid_source_rejected(self):
        self.value["files"][0]["content"] = 'def broken('
        with self.assertRaises(engine.EngineError):
            engine.analyze(self.value)

    def test_local_ref_and_unicode_crlf_preserved(self):
        schema = self.value["old_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]
        self.value["old_spec"]["components"] = {"schemas": {"Payload": schema["schema"]}}
        schema["schema"] = {"$ref": "#/components/schemas/Payload"}
        source = '# unicode \u03bb\n' + self.value["files"][0]["content"]
        self.value["files"][0]["content"] = source.replace('\n', '\r\n')
        candidate = engine.build_candidate(self.value, self.finding()["id"])
        self.assertEqual(candidate["files"][0]["content"], self.value["files"][0]["content"].replace('"user_id": user_id', '"customer_id": user_id'))

    def test_malformed_contracts_are_actionable_errors(self):
        changes = [
            lambda v: v["old_spec"].update(openapi="3.0garbage"),
            lambda v: v["old_spec"]["paths"]["/customers"].update(post=[]),
            lambda v: v["old_spec"]["paths"]["/customers"]["post"].update(parameters={}),
            lambda v: v["old_spec"]["paths"]["/customers"]["post"].update(responses=[]),
            lambda v: v["old_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"].update(properties=[]),
            lambda v: v["old_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"].update(type=[]),
        ]
        for change in changes:
            value = copy.deepcopy(self.value)
            change(value)
            with self.assertRaises(engine.EngineError):
                engine.analyze(value)

    def test_rebound_or_shadowed_http_imports_are_not_patchable(self):
        original = self.value["files"][0]["content"]
        variants = [
            original.replace("def create_customer(user_id):", "def create_customer(user_id, httpx):"),
            original + "\nhttpx = custom_client\n",
            original.replace("def create_customer(user_id):", "def create_customer(user_id):\n    httpx = custom_client"),
            original + "\nhttpx.post = custom_sender\n",
            original + "\nsetattr(httpx, 'post', custom_sender)\n",
            original.replace("import httpx", "import httpx\nfrom unknown import *"),
        ]
        for source in variants:
            value = copy.deepcopy(self.value)
            value["files"][0]["content"] = source
            finding = self.finding(value)
            self.assertFalse(finding["repair_supported"], source)
            self.assertTrue(engine.analyze(value)["coverage"]["unresolved"])

    def test_valid_import_alias_and_function_import_are_patchable(self):
        original = self.value["files"][0]["content"]
        variants = [
            original.replace("import httpx", "import httpx as transport").replace("httpx.post", "transport.post"),
            original.replace("import httpx", "from requests import post as send").replace("httpx.post", "send"),
            original + "\ndef unrelated(httpx):\n    return httpx\n",
        ]
        for source in variants:
            value = copy.deepcopy(self.value)
            value["files"][0]["content"] = source
            self.assertTrue(self.finding(value)["repair_supported"], source)

    def test_changed_primitive_constraints_block_mapping(self):
        for changed in ({"type": "string", "format": "uuid"}, {"type": "string", "enum": ["restricted"]}, {"type": "string", "minLength": 4}):
            value = copy.deepcopy(self.value)
            value["new_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["customer_id"] = changed
            self.assertFalse(self.finding(value)["repair_supported"])

    def test_requiredness_change_is_not_simple_rename(self):
        self.value["new_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]["required"] = []
        self.assertFalse(self.finding()["repair_supported"])

    def test_added_required_field_is_reported_without_invented_value(self):
        for side in ("old_spec", "new_spec"):
            schema = self.value[side]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]
            schema["properties"] = {"user_id": {"type": "string"}}
            schema["required"] = ["user_id"]
        schema["properties"]["tenant_id"] = {"type": "string"}
        schema["required"].append("tenant_id")
        finding = self.finding()
        self.assertEqual(finding["kind"], "required_field_added")
        self.assertFalse(finding["repair_supported"])

    def test_contract_size_and_source_path_limits(self):
        value = copy.deepcopy(self.value)
        value["old_spec"]["info"]["description"] = "x" * engine.MAX_CONTRACT_BYTES
        with self.assertRaises(engine.EngineError):
            engine.analyze(value)
        for path in ["a//client.py", "a/./client.py", "line\nbreak.py", "trailing /client.py"]:
            value = copy.deepcopy(self.value)
            value["files"][0]["path"] = path
            with self.assertRaises(engine.EngineError):
                engine.analyze(value)

    def test_exact_local_ref_property_evidence(self):
        media = self.value["old_spec"]["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]
        self.value["old_spec"]["components"] = {"schemas": {"Alias": {"$ref": "#/components/schemas/Payload"}, "Payload": media["schema"]}}
        media["schema"] = {"$ref": "#/components/schemas/Alias"}
        self.assertEqual(self.finding()["evidence"]["old"], "/components/schemas/Payload/properties/user_id")

    def test_auth_change_is_unresolved_finding(self):
        self.value["new_spec"]["security"] = [{"bearerAuth": []}]
        findings = engine.analyze(self.value)["findings"]
        self.assertTrue(any(f["kind"] == "authentication_changed" and not f["repair_supported"] for f in findings))

    def test_realistic_review_only_examples(self):
        import json
        examples = Path(__file__).parent / "examples"
        query = json.loads((examples / "query-client.json").read_text(encoding="utf-8"))
        report = engine.analyze(query)
        supported = next(f for f in report["findings"] if f["repair_supported"])
        self.assertEqual(supported["kind"], "query_parameter_mapping")
        patch = engine.build_candidate(query, supported["id"])
        self.assertIn('"customer_id": customer_id', patch["files"][0]["content"])
        self.assertFalse(engine.verify(query, patch)["executed"])
        wrapped = json.loads((examples / "request-wrapper-review.json").read_text(encoding="utf-8"))
        report = engine.analyze(wrapped)
        self.assertTrue(report["coverage"]["unresolved"])
        self.assertEqual(report["summary"]["supported_repairs"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
