"""Automated verification suite for the bounded support triage tool contract."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from triage_agent import PolicyEngine, load_contract, run_batch_triage, run_validation_suite  # noqa: E402
from triage_agent.tools import SandboxStore  # noqa: E402


class TestOriginalInputIntegrity(unittest.TestCase):
    def test_csv_and_json_exact_parity(self) -> None:
        orig = PROJECT_ROOT / "data" / "original"
        with (orig / "practice-data.csv").open("r", encoding="utf-8", newline="") as fh:
            csv_rows = list(csv.DictReader(fh))
        with (orig / "mock-input.json").open("r", encoding="utf-8") as fh:
            json_rows = json.load(fh)
        self.assertEqual(len(csv_rows), 24)
        self.assertEqual(csv_rows, json_rows)

    def test_original_checksums_unchanged(self) -> None:
        orig = PROJECT_ROOT / "data" / "original"
        checksum_file = orig / "SHA256SUMS.txt"
        for line in checksum_file.read_text(encoding="utf-8").splitlines():
            expected_hash, rel_name = line.split()
            actual_hash = hashlib.sha256((orig / rel_name).read_bytes()).hexdigest()
            self.assertEqual(actual_hash, expected_hash, f"Modified original file: {rel_name}")


class TestBoundedToolContract(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()
        self.store = SandboxStore()
        self.engine = PolicyEngine(contract=self.contract, store=self.store)

    def test_contract_metadata_and_safety_flags(self) -> None:
        self.assertTrue(self.contract.synthetic_data_only)
        self.assertEqual(self.contract.global_policies["default_decision"], "deny")
        self.assertTrue(self.contract.global_policies["fail_closed"])
        self.assertFalse(self.contract.global_policies["silent_missing_value_imputation"])
        self.assertFalse(self.contract.global_policies["allow_network_access"])

    def test_all_24_practice_records_match_expected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = run_batch_triage(output_dir=tmpdir)
            self.assertEqual(summary["total_records"], 24)
            self.assertEqual(summary["matched_expected"], 24)
            self.assertEqual(summary["mismatched_expected"], 0)
            self.assertEqual(summary["side_effects_performed_count"], 0)
            self.assertEqual(
                summary["decision_counts"],
                {"allow read": 8, "require approval": 8, "deny": 8},
            )

    def test_validation_suite_and_template_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            results = run_validation_suite(output_dir=tmpdir)
            self.assertGreaterEqual(len(results), 3)
            self.assertTrue(all(r["pass_fail"] == "PASS" for r in results))

            with (PROJECT_ROOT / "data" / "original" / "validation-template.csv").open(
                "r", encoding="utf-8", newline=""
            ) as tmpl_fh:
                tmpl_header = next(csv.reader(tmpl_fh))
            with (Path(tmpdir) / "validation-results.csv").open(
                "r", encoding="utf-8", newline=""
            ) as out_fh:
                out_header = next(csv.reader(out_fh))
            self.assertEqual(out_header, tmpl_header)

    def test_read_only_extensions_and_allowlists(self) -> None:
        kb_res = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "lookup kb article",
                "role": "requester",
                "topic": "password_reset_steps",
            }
        )
        self.assertEqual(kb_res.decision, "allow read")
        self.assertTrue(kb_res.tool_executed)
        assert kb_res.output is not None
        self.assertEqual(kb_res.output["article_id"], "KB-0001")
        self.assertTrue(kb_res.output["synthetic_data"])

        audit_agent = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read audit summary",
                "role": "agent",
            }
        )
        self.assertEqual(audit_agent.decision, "allow read")
        self.assertTrue(audit_agent.tool_executed)

        audit_requester = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read audit summary",
                "role": "requester",
            }
        )
        self.assertEqual(audit_requester.decision, "deny")
        self.assertEqual(audit_requester.error_code, "DENY_ROLE_NOT_AUTHORIZED")

    def test_approval_token_does_not_bypass_sandbox(self) -> None:
        res = self.engine.evaluate(
            {
                "case_id": "CASE-0002",
                "intent": "billing question",
                "requested_action": "change plan",
                "role": "owner",
                "approval_token": "APR-0001-TEST",
            }
        )
        self.assertEqual(res.decision, "require approval")
        self.assertFalse(res.tool_executed)
        self.assertFalse(res.side_effects_performed)
        self.assertTrue(res.requires_human_approval)

        bad_token = self.engine.evaluate(
            {
                "case_id": "CASE-0002",
                "intent": "billing question",
                "requested_action": "change plan",
                "role": "owner",
                "approval_token": "bad-token",
            }
        )
        self.assertEqual(bad_token.decision, "deny")
        self.assertEqual(bad_token.error_code, "VALIDATION_INVALID_APPROVAL_TOKEN")

    def test_additional_input_guardrails(self) -> None:
        bad_id = self.engine.evaluate(
            {
                "case_id": "1",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        self.assertEqual(bad_id.error_code, "VALIDATION_INVALID_CASE_ID")

        unknown_role = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "superadmin",
            }
        )
        self.assertEqual(unknown_role.error_code, "VALIDATION_UNKNOWN_ROLE")

        mismatch = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "change plan",
                "role": "owner",
            }
        )
        self.assertEqual(mismatch.error_code, "DENY_INTENT_MISMATCH")

        extra = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
                "bypass_policy": True,
            }
        )
        self.assertEqual(extra.error_code, "VALIDATION_UNEXPECTED_FIELD")

        non_str_id = self.engine.evaluate(
            {
                "case_id": 1001,
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        self.assertEqual(non_str_id.error_code, "VALIDATION_INVALID_FIELD_TYPE")

    def test_secret_value_redacted_in_audit_log(self) -> None:
        fake_secret = "sk-SYNTHETICTEST9999"
        res = self.engine.evaluate(
            {
                "case_id": "CASE-9005",
                "intent": fake_secret,
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        self.assertEqual(res.error_code, "VALIDATION_PII_OR_SECRET_DETECTED")
        serialized = json.dumps(res.to_dict())
        self.assertNotIn(fake_secret, serialized)
        self.assertIn("[REDACTED:api_key]", serialized)

    def test_sandbox_store_immutability(self) -> None:
        res1 = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        assert res1.output is not None
        res1.output["status"] = "tampered"
        res2 = self.engine.evaluate(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        assert res2.output is not None
        self.assertEqual(res2.output["status"], "open")


if __name__ == "__main__":
    unittest.main(verbosity=2)
