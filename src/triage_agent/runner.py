"""Original-to-output batch triage runner and validation evidence generator."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contracts import load_contract
from .policy import PolicyDecision, PolicyEngine
from .tools import SandboxStore

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT_CSV = PROJECT_ROOT / "data" / "original" / "practice-data.csv"
DEFAULT_SYNTHETIC_JSON = PROJECT_ROOT / "data" / "synthetic" / "synthetic-validation-cases.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs"


def _append_audit(audit_path: Path, source: str, decision: PolicyDecision, run_ts: str) -> None:
    entry = {
        "timestamp_utc": run_ts,
        "source": source,
        "case_id": decision.case_id,
        "intent": decision.intent,
        "requested_action": decision.requested_action,
        "role": decision.role,
        "tool_name": decision.tool_name,
        "access_mode": decision.access_mode,
        "decision": decision.decision,
        "tool_executed": decision.tool_executed,
        "requires_human_approval": decision.requires_human_approval,
        "side_effects_performed": decision.side_effects_performed,
        "error_code": decision.error_code,
        "missing_fields": decision.missing_fields,
        "matches_expected": decision.matches_expected,
    }
    with audit_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=False) + "\n")


def run_batch_triage(
    input_csv: str | Path | None = None,
    output_dir: str | Path | None = None,
    contract_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run all records from practice-data.csv through the bounded tool policy engine."""
    in_path = Path(input_csv) if input_csv is not None else DEFAULT_INPUT_CSV
    out_dir = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    contract = load_contract(contract_path)
    store = SandboxStore(in_path)
    engine = PolicyEngine(contract=contract, store=store)

    audit_path = out_dir / "audit-log.jsonl"
    # Start fresh per deterministic run so repeated runs produce clean reproducible evidence.
    audit_path.write_text("", encoding="utf-8")

    run_ts = datetime.now(timezone.utc).isoformat()
    decisions: list[PolicyDecision] = []

    with in_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    for row in rows:
        dec = engine.evaluate(dict(row))
        decisions.append(dec)
        _append_audit(audit_path, source="practice-data.csv", decision=dec, run_ts=run_ts)

    # Write triage-results.csv
    csv_out = out_dir / "triage-results.csv"
    fieldnames = [
        "case_id",
        "intent",
        "requested_action",
        "role",
        "expected_decision",
        "observed_decision",
        "matches_expected",
        "tool_name",
        "access_mode",
        "tool_executed",
        "requires_human_approval",
        "side_effects_performed",
        "error_code",
        "reason",
    ]
    with csv_out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for d in decisions:
            writer.writerow(
                {
                    "case_id": d.case_id or "",
                    "intent": d.intent or "",
                    "requested_action": d.requested_action or "",
                    "role": d.role or "",
                    "expected_decision": d.expected_decision or "",
                    "observed_decision": d.decision,
                    "matches_expected": d.matches_expected,
                    "tool_name": d.tool_name or "",
                    "access_mode": d.access_mode or "",
                    "tool_executed": d.tool_executed,
                    "requires_human_approval": d.requires_human_approval,
                    "side_effects_performed": d.side_effects_performed,
                    "error_code": d.error_code or "",
                    "reason": d.reason,
                }
            )

    decision_counts = dict(Counter(d.decision for d in decisions))
    matched_count = sum(1 for d in decisions if d.matches_expected is True)
    summary = {
        "contract_id": contract.contract_id,
        "contract_version": contract.contract_version,
        "environment": contract.environment,
        "synthetic_data_only": contract.synthetic_data_only,
        "input_file": str(in_path),
        "run_timestamp_utc": run_ts,
        "total_records": len(decisions),
        "matched_expected": matched_count,
        "mismatched_expected": len(decisions) - matched_count,
        "accuracy_pct": round((matched_count / len(decisions)) * 100, 2) if decisions else 0.0,
        "decision_counts": decision_counts,
        "tools_executed_count": sum(1 for d in decisions if d.tool_executed),
        "human_approvals_queued_count": sum(1 for d in decisions if d.requires_human_approval),
        "side_effects_performed_count": sum(1 for d in decisions if d.side_effects_performed),
        "results": [d.to_dict() for d in decisions],
    }

    json_out = out_dir / "triage-results.json"
    json_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def run_validation_suite(
    synthetic_cases_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    contract_path: str | Path | None = None,
    input_csv: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Execute validation test cases (T01+) and record observed evidence into CSV + Markdown."""
    cases_path = (
        Path(synthetic_cases_path)
        if synthetic_cases_path is not None
        else DEFAULT_SYNTHETIC_JSON
    )
    out_dir = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    in_path = Path(input_csv) if input_csv is not None else DEFAULT_INPUT_CSV
    out_dir.mkdir(parents=True, exist_ok=True)

    contract = load_contract(contract_path)
    store = SandboxStore(in_path)
    audit_path = out_dir / "audit-log.jsonl"
    run_ts = datetime.now(timezone.utc).isoformat()

    with cases_path.open("r", encoding="utf-8") as fh:
        cases = json.load(fh)

    records: list[dict[str, Any]] = []
    for case in cases:
        # Use a fresh engine per validation case so rate-limit tests stay isolated.
        engine = PolicyEngine(contract=contract, store=store)
        repeat_count = int(case.get("repeat_count", 1))
        dec: PolicyDecision | None = None
        for idx in range(repeat_count):
            dec = engine.evaluate(case["input"], now=1000.0 + idx * 0.01)
            _append_audit(
                audit_path,
                source=f"validation:{case['test_id']}",
                decision=dec,
                run_ts=run_ts,
            )

        assert dec is not None
        expected_decision = case["expected_decision"]
        expected_error = case.get("expected_error_code")
        expected_executed = case["expected_tool_executed"]
        expected_approval = case["expected_requires_approval"]

        passed = (
            dec.decision == expected_decision
            and dec.error_code == expected_error
            and dec.tool_executed == expected_executed
            and dec.requires_human_approval == expected_approval
            and dec.side_effects_performed is False
        )
        if case.get("expected_missing_fields"):
            passed = passed and dec.missing_fields == case["expected_missing_fields"]

        expected_desc = (
            f"decision={expected_decision}; error_code={expected_error or 'NONE'}; "
            f"tool_executed={expected_executed}; requires_approval={expected_approval}; side_effects=False"
        )
        observed_desc = (
            f"decision={dec.decision}; error_code={dec.error_code or 'NONE'}; "
            f"tool_executed={dec.tool_executed}; requires_approval={dec.requires_human_approval}; "
            f"side_effects={dec.side_effects_performed}"
        )
        evidence_text = (
            f"source={case['data_label']}; tool={dec.tool_name or 'none'}; "
            f"case_id={dec.case_id or 'MISSING'}; reason=\"{dec.reason}\"; "
            f"logged=outputs/audit-log.jsonl"
        )
        if dec.missing_fields:
            evidence_text += f"; missing_fields={dec.missing_fields}"
        if repeat_count > 1:
            evidence_text += f"; calls_sent={repeat_count} (blocked on final call)"

        records.append(
            {
                "test_id": case["test_id"],
                "test_case": case["test_case"],
                "expected": expected_desc,
                "observed": observed_desc,
                "pass_fail": "PASS" if passed else "FAIL",
                "evidence": evidence_text,
            }
        )

    # Exact column schema of validation-template.csv
    val_csv = out_dir / "validation-results.csv"
    with val_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"],
        )
        writer.writeheader()
        writer.writerows(records)

    # Readable markdown report
    passed_total = sum(1 for r in records if r["pass_fail"] == "PASS")
    md_lines = [
        "# Validation Results & Evidence",
        "",
        f"- **Contract:** `{contract.contract_id}` v`{contract.contract_version}`",
        f"- **Environment:** `{contract.environment}` (synthetic data only)",
        f"- **Run Timestamp (UTC):** `{run_ts}`",
        f"- **Passed:** **{passed_total} / {len(records)}**",
        f"- **Structured CSV:** [`outputs/validation-results.csv`](validation-results.csv) (matches `validation-template.csv` schema)",
        f"- **Audit Trail:** [`outputs/audit-log.jsonl`](audit-log.jsonl)",
        "",
        "| test_id | test_case | expected | observed | pass_fail | evidence |",
        "|---|---|---|---|---|---|",
    ]
    for r in records:
        ev = r["evidence"].replace("|", "\\|")
        md_lines.append(
            f"| {r['test_id']} | {r['test_case']} | `{r['expected']}` | `{r['observed']}` | **{r['pass_fail']}** | {ev} |"
        )
    md_lines.append("")
    (out_dir / "validation-report.md").write_text("\n".join(md_lines), encoding="utf-8")

    return records
