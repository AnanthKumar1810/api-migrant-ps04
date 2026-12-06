"""Approval validation; malformed schemas cannot pass on validator absence."""

import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api_migration.approvals import MappingApproval, load_reviewed_report
from api_migration.jsonio import ContractError, digest


class MappingApprovalTests(unittest.TestCase):
    def valid_values(self):
        return {
            "analysis_sha256": "a" * 64,
            "mapping_id": "mapping-" + "b" * 20,
            "usage_id": "usage-" + "c" * 20,
        }

    def example_report_bytes(self):
        return (ROOT / "phase3-evidence/example-report/analysis.json").read_bytes()

    def approval_for(self, report_bytes):
        values = self.valid_values()
        values["analysis_sha256"] = digest(report_bytes)
        return MappingApproval(**values)

    def test_valid_record(self):
        approval = MappingApproval(**self.valid_values())
        self.assertEqual(approval.mapping_id, "mapping-" + "b" * 20)

    def test_invalid_fields_are_rejected(self):
        cases = [
            ("analysis_sha256", "a" * 63),
            ("analysis_sha256", "g" * 64),
            ("mapping_id", "mapping-wrong"),
            ("usage_id", "usage-" + "c" * 20 + "\n"),
            ("usage_id", None),
        ]
        for field_name, value in cases:
            with self.subTest(field=field_name, value=value):
                values = self.valid_values()
                values[field_name] = value
                with self.assertRaises(ContractError):
                    MappingApproval(**values)

    def test_record_cannot_be_reassigned(self):
        approval = MappingApproval(**self.valid_values())
        with self.assertRaises(FrozenInstanceError):
            approval.usage_id = "usage-" + "d" * 20

    def test_reviewed_report_is_accepted(self):
        original = self.example_report_bytes()
        report = load_reviewed_report(original, self.approval_for(original))
        self.assertEqual(report["schema_version"], "0.3")

    def test_changed_report_is_rejected(self):
        original = self.example_report_bytes()
        with self.assertRaisesRegex(ContractError, "differs from approved report"):
            load_reviewed_report(original + b"\n", self.approval_for(original))

    def test_matching_hash_does_not_replace_schema_validation(self):
        invalid = b'{"schema_version":"0.3"}'
        with self.assertRaisesRegex(
            ContractError, r"Schema rejected input|JSON Schema validation failed"
        ):
            load_reviewed_report(invalid, self.approval_for(invalid))

    def test_missing_validator_is_explicit_not_schema_rejection(self):
        original = self.example_report_bytes()
        with patch("api_migration.contracts.Draft202012Validator", None):
            with patch("api_migration.schema_validation.shutil.which", return_value=None):
                with self.assertRaisesRegex(ContractError, "Install the pinned jsonschema"):
                    load_reviewed_report(original, self.approval_for(original))

    def test_nonbytes_are_rejected(self):
        with self.assertRaisesRegex(ContractError, "must be supplied as bytes"):
            load_reviewed_report("{}", MappingApproval(**self.valid_values()))

    def test_invalid_utf8_is_rejected(self):
        invalid = b"\xff"
        with self.assertRaisesRegex(ContractError, "must be UTF-8"):
            load_reviewed_report(invalid, self.approval_for(invalid))

    def test_duplicate_json_keys_are_rejected(self):
        invalid = b'{"schema_version":"0.3","schema_version":"0.3"}'
        with self.assertRaisesRegex(ContractError, "Duplicate JSON key"):
            load_reviewed_report(invalid, self.approval_for(invalid))

    def test_oversized_report_is_rejected(self):
        oversized = b" " * (16 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ContractError, "exceeds 16 MiB"):
            load_reviewed_report(oversized, self.approval_for(oversized))


if __name__ == "__main__":
    unittest.main(verbosity=2)
