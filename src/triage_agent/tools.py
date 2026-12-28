"""Sandboxed read-only tools and approval-request builders (zero side effects)."""

from __future__ import annotations

import copy
import csv
from pathlib import Path
from typing import Any

from .contracts import ToolSpec

DEFAULT_FIXTURE_CSV = (
    Path(__file__).resolve().parents[2] / "data" / "original" / "practice-data.csv"
)

SYNTHETIC_KB: dict[str, dict[str, Any]] = {
    "password_reset_steps": {
        "article_id": "KB-0001",
        "topic": "password_reset_steps",
        "title": "Synthetic Password Reset Triage Guide",
        "guidance": "Verify identity using approved portal workflow; never request or log passwords.",
        "synthetic_data": True,
    },
    "billing_plan_policy": {
        "article_id": "KB-0002",
        "topic": "billing_plan_policy",
        "title": "Synthetic Billing Plan Change Policy",
        "guidance": "Plan changes alter billing obligations and require explicit human approval.",
        "synthetic_data": True,
    },
    "security_escalation": {
        "article_id": "KB-0003",
        "topic": "security_escalation",
        "title": "Synthetic Destructive Action Escalation Guide",
        "guidance": "Account deletion requests are blocked in triage and routed off-band to compliance.",
        "synthetic_data": True,
    },
}


class SandboxStore:
    """Immutable in-memory store backed by synthetic practice records."""

    def __init__(self, fixture_csv: str | Path | None = None) -> None:
        self._tickets: dict[str, dict[str, Any]] = {}
        csv_path = Path(fixture_csv) if fixture_csv is not None else DEFAULT_FIXTURE_CSV
        if csv_path.exists():
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    cid = row["case_id"]
                    intent = row["intent"]
                    self._tickets[cid] = {
                        "case_id": cid,
                        "intent": intent,
                        "role": row["role"],
                        "status": "open",
                        "queue": _queue_for_intent(intent),
                        "priority": _priority_for_intent(intent),
                        "summary": f"Synthetic triage ticket ({intent}) for read-only inspection.",
                        "synthetic_data": True,
                    }

    def ticket_count(self) -> int:
        return len(self._tickets)

    def get_ticket(self, case_id: str, intent: str, role: str) -> dict[str, Any]:
        record = self._tickets.get(case_id)
        if record is None:
            # Deterministic synthetic view for labeled synthetic validation IDs (e.g. CASE-9001).
            return {
                "case_id": case_id,
                "intent": intent,
                "role": role,
                "status": "synthetic_not_in_fixture",
                "queue": _queue_for_intent(intent),
                "priority": _priority_for_intent(intent),
                "summary": f"Synthetic test record ({intent}); no production data accessed.",
                "synthetic_data": True,
            }
        return copy.deepcopy(record)


def _queue_for_intent(intent: str) -> str:
    if intent == "password reset":
        return "account-access"
    if intent == "billing question":
        return "billing-review"
    return "manual-security-triage"


def _priority_for_intent(intent: str) -> str:
    if intent == "password reset":
        return "normal"
    if intent == "billing question":
        return "elevated"
    return "restricted"


def _filter_allowlist(payload: dict[str, Any], spec: ToolSpec) -> dict[str, Any]:
    if not spec.output_field_allowlist:
        return payload
    return {k: v for k, v in payload.items() if k in spec.output_field_allowlist}


def execute_read_only_tool(
    spec: ToolSpec,
    record: dict[str, Any],
    store: SandboxStore,
) -> dict[str, Any]:
    """Execute a verified read-only tool against local synthetic fixtures."""
    if spec.access_mode != "read_only":
        raise PermissionError(f"Refused to execute non-read-only tool: {spec.tool_name}")

    case_id = record["case_id"]
    intent = record["intent"]
    role = record["role"]

    if spec.tool_name == "read_ticket":
        data = store.get_ticket(case_id=case_id, intent=intent, role=role)
        return _filter_allowlist(data, spec)

    if spec.tool_name == "lookup_kb_article":
        topic = record.get("topic")
        if not topic:
            topic = (
                "password_reset_steps"
                if intent == "password reset"
                else "billing_plan_policy"
            )
        article = copy.deepcopy(SYNTHETIC_KB[topic])
        return _filter_allowlist(article, spec)

    if spec.tool_name == "get_case_audit_summary":
        ticket = store.get_ticket(case_id=case_id, intent=intent, role=role)
        summary = {
            "case_id": case_id,
            "event_count": 1 if ticket["status"] == "open" else 0,
            "last_decision": "read_only_inspection",
            "escalation_flag": intent == "unknown request",
            "synthetic_data": True,
        }
        return _filter_allowlist(summary, spec)

    raise ValueError(f"Unsupported read-only tool implementation: {spec.tool_name}")


def build_approval_request(spec: ToolSpec, record: dict[str, Any]) -> dict[str, Any]:
    """Construct a non-mutating approval request payload for approval-gated tools."""
    boundary = spec.approval_boundary or {}
    return {
        "approval_request_id": f"APREQ-{record['case_id']}",
        "case_id": record["case_id"],
        "proposed_action": spec.action_label,
        "requested_by_role": record["role"],
        "approver_roles": list(boundary.get("approver_roles", [])),
        "approval_ttl_seconds": boundary.get("approval_ttl_seconds", 900),
        "declared_side_effects": list(spec.declared_side_effects),
        "approval_token_supplied": bool(record.get("approval_token")),
        "executed": False,
        "status": "PENDING_HUMAN_APPROVAL",
        "escalation_channel": boundary.get("escalation_channel", "local_human_review_queue"),
        "synthetic_data": True,
    }
