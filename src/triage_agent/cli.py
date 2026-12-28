"""Command-line interface for the bounded support triage tool contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .contracts import load_contract
from .policy import PolicyEngine
from .runner import run_batch_triage, run_validation_suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="triage-agent",
        description="Run the simulated support triage bounded tool contract and validation suite.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run batch triage and validation suite, writing outputs/.")
    run_p.add_argument("--input-csv", type=Path, default=None)
    run_p.add_argument("--synthetic-json", type=Path, default=None)
    run_p.add_argument("--output-dir", type=Path, default=None)
    run_p.add_argument("--contract", type=Path, default=None)

    eval_p = sub.add_parser("evaluate-one", help="Evaluate a single JSON payload against the contract.")
    eval_p.add_argument("payload", help="JSON string describing a single support triage request.")
    eval_p.add_argument("--contract", type=Path, default=None)

    show_p = sub.add_parser("show-contract", help="Print a summary of registered bounded tools.")
    show_p.add_argument("--contract", type=Path, default=None)

    args = parser.parse_args(argv)

    if args.command == "show-contract":
        contract = load_contract(args.contract)
        print(f"Contract: {contract.contract_id} v{contract.contract_version} ({contract.environment})")
        print(f"Default decision: {contract.global_policies['default_decision']} (fail_closed={contract.global_policies['fail_closed']})")
        print("Registered tools:")
        for spec in contract.tools_by_name.values():
            print(
                f"  - {spec.tool_name:24s} action={spec.action_label!r:22s} "
                f"mode={spec.access_mode:22s} tier={spec.decision_tier!r:18s} "
                f"roles={sorted(spec.allowed_roles)}"
            )
        return 0

    if args.command == "evaluate-one":
        try:
            payload = json.loads(args.payload)
        except json.JSONDecodeError as exc:
            print(json.dumps({"decision": "deny", "error_code": "VALIDATION_INVALID_JSON", "reason": str(exc)}, indent=2))
            return 2
        engine = PolicyEngine(contract=load_contract(args.contract))
        decision = engine.evaluate(payload)
        print(json.dumps(decision.to_dict(), indent=2))
        return 0

    if args.command == "run":
        summary = run_batch_triage(
            input_csv=args.input_csv,
            output_dir=args.output_dir,
            contract_path=args.contract,
        )
        val_results = run_validation_suite(
            synthetic_cases_path=args.synthetic_json,
            output_dir=args.output_dir,
            contract_path=args.contract,
            input_csv=args.input_csv,
        )
        passed = sum(1 for r in val_results if r["pass_fail"] == "PASS")
        print(f"Practice triage: {summary['matched_expected']}/{summary['total_records']} matched expected ({summary['accuracy_pct']}%)")
        print(f"Decision counts: {summary['decision_counts']}")
        print(f"Side effects performed: {summary['side_effects_performed_count']}")
        print(f"Validation suite: {passed}/{len(val_results)} PASSED")
        if summary["mismatched_expected"] > 0 or passed != len(val_results):
            return 1
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
