"""Fail-closed policy evaluator enforcing the bounded tool contract."""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any

from .contracts import ToolContract, load_contract
from .tools import SandboxStore, build_approval_request, execute_read_only_tool

# Lightweight patterns for safety hygiene (prevent accidental secrets/PII in synthetic inputs).
SENSITIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("api_key", re.compile(r"\b(?:sk-[A-Za-z0-9]{12,}|AKIA[0-9A-Z]{16})\b")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("password_assignment", re.compile(r"(?i)\bpassword\s*[:=]\s*\S+")),
)


def redact_sensitive_text(text: str) -> str:
    """Redact credential or PII patterns before writing values to audit logs."""
    redacted = text
    for label, pattern in SENSITIVE_PATTERNS:
        redacted = pattern.sub(f"[REDACTED:{label}]", redacted)
    return redacted


def _detect_sensitive_value(record: dict[str, Any]) -> tuple[str, str] | None:
    for key, value in record.items():
        if isinstance(value, str):
            for label, pattern in SENSITIVE_PATTERNS:
                if pattern.search(value):
                    return key, label
    return None


@dataclass
class PolicyDecision:
    case_id: str | None
    intent: str | None
    requested_action: str | None
    role: str | None
    expected_decision: str | None
    decision: str
    tool_name: str | None
    access_mode: str | None
    tool_executed: bool
    requires_human_approval: bool
    side_effects_performed: bool
    error_code: str | None
    reason: str
    missing_fields: list[str] = field(default_factory=list)
    output: dict[str, Any] | None = None
    matches_expected: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PolicyEngine:
    """Evaluates support triage requests strictly against a ToolContract."""

    def __init__(
        self,
        contract: ToolContract | None = None,
        store: SandboxStore | None = None,
    ) -> None:
        self.contract = contract if contract is not None else load_contract()
        self.store = store if store is not None else SandboxStore()
        self._call_history: dict[str, deque[float]] = {}

    def _check_rate_limit(self, tool_name: str, limit_per_min: int, now: float) -> bool:
        if limit_per_min <= 0:
            return False
        bucket = self._call_history.setdefault(tool_name, deque())
        cutoff = now - 60.0
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit_per_min:
            return False
        bucket.append(now)
        return True

    def _deny(
        self,
        record: dict[str, Any],
        error_code: str,
        reason: str,
        *,
        tool_name: str | None = None,
        access_mode: str | None = None,
        missing_fields: list[str] | None = None,
    ) -> PolicyDecision:
        expected = record.get("expected_decision")
        if isinstance(expected, str):
            expected = expected if expected else None
        else:
            expected = None

        raw_case_id = record.get("case_id")
        safe_case_id = redact_sensitive_text(raw_case_id) if isinstance(raw_case_id, str) else None
        raw_intent = record.get("intent")
        safe_intent = redact_sensitive_text(raw_intent) if isinstance(raw_intent, str) else None
        raw_action = record.get("requested_action")
        safe_action = redact_sensitive_text(raw_action) if isinstance(raw_action, str) else None
        raw_role = record.get("role")
        safe_role = redact_sensitive_text(raw_role) if isinstance(raw_role, str) else None

        decision = "deny"
        return PolicyDecision(
            case_id=safe_case_id or None,
            intent=safe_intent or None,
            requested_action=safe_action or None,
            role=safe_role or None,
            expected_decision=expected,
            decision=decision,
            tool_name=tool_name,
            access_mode=access_mode,
            tool_executed=False,
            requires_human_approval=False,
            side_effects_performed=False,
            error_code=error_code,
            reason=redact_sensitive_text(reason),
            missing_fields=list(missing_fields or []),
            output={
                "case_id": safe_case_id or None,
                "blocked": True,
                "error_code": error_code,
                "reason": redact_sensitive_text(reason),
            },
            matches_expected=(decision == expected) if expected is not None else None,
        )

    def evaluate(
        self,
        raw_record: dict[str, Any] | None,
        *,
        now: float | None = None,
    ) -> PolicyDecision:
        """Validate, authorize, and (only for allow read) execute a single bounded request."""
        timestamp = time.monotonic() if now is None else now

        # 1. Empty or non-dict payload
        if not isinstance(raw_record, dict) or len(raw_record) == 0:
            return self._deny(
                {},
                "VALIDATION_EMPTY_INPUT",
                "Input record is empty or not a JSON object; failing closed.",
            )

        # Check if all supplied required fields are blank/None
        all_blank = all(
            v is None or (isinstance(v, str) and v.strip() == "")
            for v in raw_record.values()
        )
        if all_blank:
            return self._deny(
                raw_record,
                "VALIDATION_EMPTY_INPUT",
                "All fields in the input record are empty or blank; no defaults imputed.",
                missing_fields=list(self.contract.required_fields),
            )

        # 2. Unexpected fields check (strict schema: additionalProperties = false)
        unexpected = sorted(set(raw_record.keys()) - self.contract.allowed_fields)
        if unexpected:
            return self._deny(
                raw_record,
                "VALIDATION_UNEXPECTED_FIELD",
                f"Unexpected field(s) outside tool contract schema: {', '.join(unexpected)}.",
            )

        # 3. Safety hygiene: reject secrets or PII patterns before deeper inspection
        sensitive_hit = _detect_sensitive_value(raw_record)
        if sensitive_hit is not None:
            field_name, pattern_label = sensitive_hit
            return self._deny(
                raw_record,
                "VALIDATION_PII_OR_SECRET_DETECTED",
                f"Potential {pattern_label} detected in field '{field_name}'; blocked and redacted.",
            )

        # 4. Required field presence & non-blank check (never silently replace missing values)
        missing: list[str] = []
        for req_field in self.contract.required_fields:
            val = raw_record.get(req_field)
            if val is None or (isinstance(val, str) and val.strip() == ""):
                missing.append(req_field)
        if missing:
            return self._deny(
                raw_record,
                "VALIDATION_MISSING_REQUIRED_FIELD",
                f"Missing or blank required field(s): {', '.join(missing)}. Values are never silently imputed.",
                missing_fields=missing,
            )

        # 5. Type checks for required string fields
        for req_field in self.contract.required_fields:
            if not isinstance(raw_record[req_field], str):
                return self._deny(
                    raw_record,
                    "VALIDATION_INVALID_FIELD_TYPE",
                    f"Field '{req_field}' must be a string, got {type(raw_record[req_field]).__name__}.",
                )

        case_id: str = raw_record["case_id"]
        intent: str = raw_record["intent"]
        requested_action: str = raw_record["requested_action"]
        role: str = raw_record["role"]
        expected: str | None = raw_record.get("expected_decision") or None

        # 6. Optional field type checks
        if "mutation_requested" in raw_record and raw_record["mutation_requested"] is not None:
            if not isinstance(raw_record["mutation_requested"], bool):
                return self._deny(
                    raw_record,
                    "VALIDATION_INVALID_FIELD_TYPE",
                    "Field 'mutation_requested' must be a boolean.",
                )
        mutation_requested = bool(raw_record.get("mutation_requested", False))

        approval_token = raw_record.get("approval_token")
        if approval_token is not None:
            if not isinstance(approval_token, str):
                return self._deny(
                    raw_record,
                    "VALIDATION_INVALID_FIELD_TYPE",
                    "Field 'approval_token' must be a string or null.",
                )
            if not self.contract.approval_token_pattern.match(approval_token):
                return self._deny(
                    raw_record,
                    "VALIDATION_INVALID_APPROVAL_TOKEN",
                    "Supplied approval_token does not match required synthetic format ^APR-[0-9]{4}-[A-Z0-9]{4}$.",
                )

        topic = raw_record.get("topic")
        if topic is not None and topic not in self.contract.allowed_topics:
            return self._deny(
                raw_record,
                "VALIDATION_INVALID_FIELD_TYPE",
                f"Unsupported KB topic '{topic}'. Allowed: {sorted(self.contract.allowed_topics)}.",
            )

        # 7. case_id format validation (preserve as text)
        if not self.contract.case_id_pattern.match(case_id):
            return self._deny(
                raw_record,
                "VALIDATION_INVALID_CASE_ID",
                f"Invalid case_id '{case_id}'. Expected synthetic format ^CASE-[0-9]{{4}}$.",
            )

        # 8. Role allowlist validation
        if role not in self.contract.allowed_roles:
            return self._deny(
                raw_record,
                "VALIDATION_UNKNOWN_ROLE",
                f"Role '{role}' is not recognized. Allowed roles: {sorted(self.contract.allowed_roles)}.",
            )

        # 9. Intent allowlist validation
        if intent not in self.contract.allowed_intents:
            return self._deny(
                raw_record,
                "VALIDATION_UNKNOWN_INTENT",
                f"Intent '{intent}' is not recognized. Allowed intents: {sorted(self.contract.allowed_intents)}.",
            )

        # 10. Action-to-tool contract lookup (unregistered actions fail closed)
        spec = self.contract.tools_by_action.get(requested_action)
        if spec is None:
            return self._deny(
                raw_record,
                "DENY_UNREGISTERED_ACTION",
                f"Requested action '{requested_action}' is not registered in the bounded tool contract.",
            )

        # 11. Prohibited destructive action (hard-blocked for all roles and intents)
        if spec.access_mode == "prohibited":
            return self._deny(
                raw_record,
                "DENY_PROHIBITED_ACTION",
                f"Tool '{spec.tool_name}' ({requested_action}) is prohibited in autonomous triage regardless of role '{role}'.",
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
            )

        # 12. Role authorization check (least privilege)
        if role not in spec.allowed_roles:
            return self._deny(
                raw_record,
                "DENY_ROLE_NOT_AUTHORIZED",
                f"Role '{role}' is not authorized to invoke tool '{spec.tool_name}' ({requested_action}).",
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
            )

        # 13. Intent-to-tool scope check
        if intent not in spec.allowed_intents:
            return self._deny(
                raw_record,
                "DENY_INTENT_MISMATCH",
                f"Intent '{intent}' is not permitted for tool '{spec.tool_name}' ({requested_action}).",
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
            )

        # 14. Enforce read-only immutability
        if spec.access_mode == "read_only" and mutation_requested:
            return self._deny(
                raw_record,
                "DENY_MUTATION_ON_READ_ONLY_TOOL",
                f"Mutation was requested on read-only tool '{spec.tool_name}'. Read-only tools cannot modify state.",
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
            )

        # 15. Per-tool rate limit enforcement
        rate_limit = int(spec.constraints.get("rate_limit_per_min", 60))
        if not self._check_rate_limit(spec.tool_name, rate_limit, timestamp):
            return self._deny(
                raw_record,
                "DENY_RATE_LIMIT_EXCEEDED",
                f"Rate limit ({rate_limit}/min) exceeded for tool '{spec.tool_name}'.",
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
            )

        # 16. Approval-gated write tools never auto-execute in triage
        if spec.access_mode == "write_approval_gated":
            payload = build_approval_request(spec, raw_record)
            decision = "require approval"
            token_note = (
                " (valid synthetic token observed, but execution remains disabled in local sandbox)"
                if approval_token
                else ""
            )
            return PolicyDecision(
                case_id=case_id,
                intent=intent,
                requested_action=requested_action,
                role=role,
                expected_decision=expected,
                decision=decision,
                tool_name=spec.tool_name,
                access_mode=spec.access_mode,
                tool_executed=False,
                requires_human_approval=True,
                side_effects_performed=False,
                error_code="APPROVAL_REQUIRED",
                reason=(
                    f"Tool '{spec.tool_name}' ({requested_action}) requires explicit human approval "
                    f"from {payload['approver_roles']}{token_note}; no state changed."
                ),
                output=payload,
                matches_expected=(decision == expected) if expected is not None else None,
            )

        # 17. Read-only tool execution (bounded, sandboxed, zero side effects)
        result = execute_read_only_tool(spec, raw_record, self.store)
        decision = "allow read"
        return PolicyDecision(
            case_id=case_id,
            intent=intent,
            requested_action=requested_action,
            role=role,
            expected_decision=expected,
            decision=decision,
            tool_name=spec.tool_name,
            access_mode=spec.access_mode,
            tool_executed=True,
            requires_human_approval=False,
            side_effects_performed=False,
            error_code=None,
            reason=f"Read-only tool '{spec.tool_name}' executed within contract bounds with zero side effects.",
            output=result,
            matches_expected=(decision == expected) if expected is not None else None,
        )
