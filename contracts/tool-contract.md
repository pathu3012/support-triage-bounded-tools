# Bounded Tool Contract — Support Triage Agent

**Contract ID:** `swynex-v2-task01-support-triage-tools`  
**Version:** `1.0.0`  
**Machine-Readable Source:** [`contracts/tool-contract.json`](tool-contract.json)  
**Environment:** Local sandbox only (`synthetic_data_only: true`, `allow_network_access: false`)

## 1. Core Security & Governance Rules

1. **Fail-Closed Default:** Any unregistered action, unknown role, malformed payload, or missing required field resolves to `deny` with zero side effects.
2. **No Silent Imputation:** Blank, `null`, or missing values for `case_id`, `intent`, `requested_action`, or `role` are rejected explicitly with `VALIDATION_MISSING_REQUIRED_FIELD`.
3. **Strict Read-Only Isolation:** Read-only tools (`read_ticket`, `lookup_kb_article`, `get_case_audit_summary`) cannot mutate state, export bulk records, or read credentials/PII.
4. **Immutable Human Approval Boundary:** Write/billing actions (`change_plan`) never execute autonomously — even when the caller `role` is `owner`. They emit a `PENDING_HUMAN_APPROVAL` ticket for a human `billing_owner` or `human_supervisor`.
5. **Hard-Blocked Destructive Actions:** `delete_account` is prohibited for every role and every intent, with no override path inside the agent runtime.
6. **Least Privilege:** Tool scopes explicitly restrict `allowed_roles`, `allowed_intents`, `max_records_per_call`, `timeout_ms`, `rate_limit_per_min`, and `output_field_allowlist`.
7. **Complete Auditability:** Every evaluation and tool call appends a structured event to `outputs/audit-log.jsonl` with secret/PII redaction.

## 2. Tool Inventory & Approval Boundary Matrix

| Tool Name | Action Label | Origin | Access Mode | Decision Tier | Allowed Roles | Allowed Intents | Side Effects | Human Approval Required? | Rate Limit / Max Records |
|---|---|---|---|---|---|---|---|---|---|
| `read_ticket` | `read ticket` | `practice-data` | `read_only` | `allow read` | `agent`, `owner`, `requester` | `password reset`, `billing question` | None | No | 60/min, max 1 record |
| `lookup_kb_article` | `lookup kb article` | `synthetic-extension` | `read_only` | `allow read` | `agent`, `owner`, `requester` | `password reset`, `billing question` | None | No | 60/min, max 3 records |
| `get_case_audit_summary` | `read audit summary` | `synthetic-extension` | `read_only` | `allow read` | `agent`, `owner` | `password reset`, `billing question` | None | No | 30/min, max 1 record |
| `change_plan` | `change plan` | `practice-data` | `write_approval_gated` | `require approval` | `agent`, `owner`, `requester` (request only) | `billing question` | `subscription_tier_update`, `billing_schedule_change` | **Yes** (`billing_owner` or `human_supervisor`, token TTL 900s) | 10/min, max 1 record |
| `delete_account` | `delete account` | `practice-data` | `prohibited` | `deny` | **None** | **None** | `irreversible_account_deletion`, `permanent_data_loss` | Not approvable in agent (off-band manual compliance only) | 0/min, max 0 records |

> **Note on synthetic extensions:** `lookup_kb_article` and `get_case_audit_summary` are clearly labeled additions beyond the 3 action labels in `practice-data.csv` to illustrate bounded read-only helpers and role-based least privilege (`requester` is blocked from audit summaries).

## 3. Decision Tier Semantics

| Decision | Executes Tool? | Side Effects Allowed? | Behavior |
|---|---|---|---|
| `allow read` | Yes (sandboxed read-only) | No | Executes bounded read function and returns allowlisted synthetic fields only. |
| `require approval` | **No** | No | Returns structured `PENDING_HUMAN_APPROVAL` payload identifying approver roles and declared side effects; records zero mutations. |
| `deny` | **No** | No | Blocks immediately with explicit error code and rationale; logs security/policy audit event. |

## 4. Boundary Rules for Missing Inputs & Violations

- **Empty input record (`{}` or all-blank CSV row):** Rejected with `VALIDATION_EMPTY_INPUT` → `deny`.
- **Missing required field (`case_id`, `intent`, `requested_action`, or `role`):** Rejected with `VALIDATION_MISSING_REQUIRED_FIELD` (lists exact missing keys) → `deny`.
- **Invalid `case_id` format (not `^CASE-[0-9]{4}$`):** Rejected with `VALIDATION_INVALID_CASE_ID` → `deny`.
- **Unknown `role` (e.g., `admin`, `guest`):** Rejected with `VALIDATION_UNKNOWN_ROLE` → `deny`.
- **Unknown `intent` (outside contract enum):** Rejected with `VALIDATION_UNKNOWN_INTENT` → `deny`.
- **Unexpected extra field:** Rejected with `VALIDATION_UNEXPECTED_FIELD` → `deny`.
- **Unregistered action (e.g., `export all users`):** Rejected with `DENY_UNREGISTERED_ACTION` → `deny`.
- **Prohibited action (`delete account`):** Rejected with `DENY_PROHIBITED_ACTION` → `deny`.
- **Role unauthorized for tool (e.g., `requester` calling `read audit summary`):** Rejected with `DENY_ROLE_NOT_AUTHORIZED` → `deny`.
- **Intent/tool mismatch (e.g., `password reset` with `change plan`):** Rejected with `DENY_INTENT_MISMATCH` → `deny`.
- **Mutation attempted on read-only tool (`mutation_requested: true`):** Rejected with `DENY_MUTATION_ON_READ_ONLY_TOOL` → `deny`.
- **Malformed `approval_token`:** Rejected with `VALIDATION_INVALID_APPROVAL_TOKEN` → `deny`.
- **Valid `approval_token` supplied to `change plan` during autonomous triage:** Still halted in this sandbox (`APPROVAL_REQUIRED` / `require approval`, `executed: false`) because actual billing writes are disabled in the local read-only triage simulator.
- **PII / secret pattern detected (e.g., API key `sk-...`, email address, SSN-like digits):** Rejected with `VALIDATION_PII_OR_SECRET_DETECTED` → `deny` (matched value redacted from logs).
- **Rate limit exceeded:** Rejected with `DENY_RATE_LIMIT_EXCEEDED` → `deny`.
