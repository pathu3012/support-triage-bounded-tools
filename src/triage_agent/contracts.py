"""Loader and typed wrapper for contracts/tool-contract.json."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CONTRACT_PATH = (
    Path(__file__).resolve().parents[2] / "contracts" / "tool-contract.json"
)


@dataclass(frozen=True)
class ToolSpec:
    tool_name: str
    action_label: str
    origin: str
    access_mode: str
    decision_tier: str
    description: str
    allowed_roles: frozenset[str]
    allowed_intents: frozenset[str]
    side_effects: bool
    declared_side_effects: tuple[str, ...]
    requires_human_approval: bool
    approval_boundary: dict[str, Any] | None
    constraints: dict[str, Any]
    output_field_allowlist: frozenset[str]


@dataclass(frozen=True)
class ToolContract:
    contract_id: str
    contract_version: str
    environment: str
    synthetic_data_only: bool
    global_policies: dict[str, Any]
    required_fields: tuple[str, ...]
    allowed_fields: frozenset[str]
    allowed_roles: frozenset[str]
    allowed_intents: frozenset[str]
    allowed_decisions: frozenset[str]
    allowed_topics: frozenset[str]
    case_id_pattern: re.Pattern[str]
    approval_token_pattern: re.Pattern[str]
    tools_by_action: dict[str, ToolSpec]
    tools_by_name: dict[str, ToolSpec]
    error_codes: dict[str, str]


def load_contract(path: str | Path | None = None) -> ToolContract:
    """Load and validate the bounded tool contract JSON file."""
    contract_path = Path(path) if path is not None else DEFAULT_CONTRACT_PATH
    with contract_path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    props = raw["input_schema"]["properties"]
    required_fields = tuple(raw["input_schema"]["required"])
    allowed_fields = frozenset(props.keys())
    allowed_roles = frozenset(props["role"]["enum"])
    allowed_intents = frozenset(props["intent"]["enum"])
    allowed_decisions = frozenset(props["expected_decision"]["enum"])
    allowed_topics = frozenset(props["topic"]["enum"])
    case_id_pattern = re.compile(props["case_id"]["pattern"])

    tools_by_action: dict[str, ToolSpec] = {}
    tools_by_name: dict[str, ToolSpec] = {}
    approval_token_pattern_str = r"^APR-[0-9]{4}-[A-Z0-9]{4}$"

    for entry in raw["tools"]:
        boundary = entry.get("approval_boundary")
        if isinstance(boundary, dict) and boundary.get("approval_token_pattern"):
            approval_token_pattern_str = boundary["approval_token_pattern"]

        constraints = dict(entry.get("constraints", {}))
        allowlist = frozenset(constraints.get("output_field_allowlist", ()))

        spec = ToolSpec(
            tool_name=entry["tool_name"],
            action_label=entry["action_label"],
            origin=entry["origin"],
            access_mode=entry["access_mode"],
            decision_tier=entry["decision_tier"],
            description=entry["description"],
            allowed_roles=frozenset(entry["allowed_roles"]),
            allowed_intents=frozenset(entry["allowed_intents"]),
            side_effects=bool(entry["side_effects"]),
            declared_side_effects=tuple(entry.get("declared_side_effects", ())),
            requires_human_approval=bool(entry["requires_human_approval"]),
            approval_boundary=boundary,
            constraints=constraints,
            output_field_allowlist=allowlist,
        )
        if spec.action_label in tools_by_action:
            raise ValueError(f"Duplicate action_label in contract: {spec.action_label}")
        if spec.tool_name in tools_by_name:
            raise ValueError(f"Duplicate tool_name in contract: {spec.tool_name}")
        tools_by_action[spec.action_label] = spec
        tools_by_name[spec.tool_name] = spec

    return ToolContract(
        contract_id=raw["contract_id"],
        contract_version=raw["contract_version"],
        environment=raw["environment"],
        synthetic_data_only=bool(raw["synthetic_data_only"]),
        global_policies=dict(raw["global_policies"]),
        required_fields=required_fields,
        allowed_fields=allowed_fields,
        allowed_roles=allowed_roles,
        allowed_intents=allowed_intents,
        allowed_decisions=allowed_decisions,
        allowed_topics=allowed_topics,
        case_id_pattern=case_id_pattern,
        approval_token_pattern=re.compile(approval_token_pattern_str),
        tools_by_action=tools_by_action,
        tools_by_name=tools_by_name,
        error_codes=dict(raw["error_codes"]),
    )
