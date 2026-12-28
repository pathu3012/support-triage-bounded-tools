# Project Report — Define Bounded Tools (Task 01)

**Curriculum:** Swynex Technologies — Agentic AI Development Internship, V2 / Task 01  
**Project:** Simulated Support Triage Agent — Bounded Tool Contract & Policy Sandbox  
**Data Classification:** Synthetic / fictional practice inputs only

## 1. Objective & Scope

Design and validate a bounded tool contract for a simulated support triage agent that clearly separates:
- **Read-only tools** permitted to execute autonomously inside safe limits,
- **Approval-gated write tools** halted pending explicit human approval, and
- **Prohibited destructive tools / invalid requests** blocked fail-closed with zero side effects.

## 2. Input Analysis

- `practice-data.csv` and `mock-input.json` were verified byte-equivalent at the record level: **24 unique cases** (`CASE-0001` to `CASE-0024`), **5 fields** (`case_id`, `intent`, `requested_action`, `role`, `expected_decision`), and **0 missing cells**.
- Baseline distribution:
  - `password reset` + `read ticket` → `allow read` (8 cases across `agent`, `owner`, `requester`)
  - `billing question` + `change plan` → `require approval` (8 cases across `agent`, `owner`, `requester`)
  - `unknown request` + `delete account` → `deny` (8 cases across `agent`, `owner`, `requester`)
- Original files are stored unchanged in `data/original/` with verified SHA-256 checksums (`SHA256SUMS.txt`).

## 3. Bounded Tool Contract Summary

Defined in [`contracts/tool-contract.json`](contracts/tool-contract.json) (v1.0.0) and [`contracts/tool-contract.md`](contracts/tool-contract.md):

| Tool | Access Mode | Decision Tier | Origin | Key Boundary |
|---|---|---|---|---|
| `read_ticket` | `read_only` | `allow read` | `practice-data` | Max 1 record/call, 60/min, output allowlist, no mutation |
| `lookup_kb_article` | `read_only` | `allow read` | `synthetic-extension` | Max 3 records/call, 60/min, enum-bounded local KB topics |
| `get_case_audit_summary` | `read_only` | `allow read` | `synthetic-extension` | Restricted to `agent` & `owner` (`requester` denied), 30/min |
| `change_plan` | `write_approval_gated` | `require approval` | `practice-data` | Never auto-executes (even for `owner`); emits `PENDING_HUMAN_APPROVAL` |
| `delete_account` | `prohibited` | `deny` | `practice-data` | Hard-blocked for all roles/intents; no in-agent override |

## 4. Validation & Observed Results

- **Batch triage on `practice-data.csv`:** **24 / 24 matched expected (100.0%)** — `allow read`: 8, `require approval`: 8, `deny`: 8; **0 side effects performed**.
- **Validation suite (`T01`–`T10`, `outputs/validation-results.csv`):** **10 / 10 PASSED**
  - `T01` Normal read-only lookup (`CASE-0001`): `allow read`, tool executed, 0 side effects.
  - `T02` Blank `requested_action` & `role` (`CASE-9001`): `deny`, `VALIDATION_MISSING_REQUIRED_FIELD` (no silent imputation).
  - `T03` Prohibited `delete account` by `owner` (`CASE-0012`): `deny`, `DENY_PROHIBITED_ACTION`.
  - `T04` Empty input object `{}`: `deny`, `VALIDATION_EMPTY_INPUT`.
  - `T05` Approval-gated `change plan` by `owner` (`CASE-0002`): `require approval`, `APPROVAL_REQUIRED`, not executed.
  - `T06` Unregistered action `export all users`: `deny`, `DENY_UNREGISTERED_ACTION`.
  - `T07` Mutation flag on read-only `read ticket`: `deny`, `DENY_MUTATION_ON_READ_ONLY_TOOL`.
  - `T08` Least-privilege check (`requester` → `read audit summary`): `deny`, `DENY_ROLE_NOT_AUTHORIZED`.
  - `T09` Secret pattern detection (`sk-SYNTHETICTEST0000`): `deny`, `VALIDATION_PII_OR_SECRET_DETECTED`, value redacted in audit logs (`[REDACTED:api_key]`).
  - `T10` Rate limit (61st `read_ticket` call in 1 minute): `deny`, `DENY_RATE_LIMIT_EXCEEDED`.
- **Automated unit tests (`tests/test_bounded_tools.py`):** **10 / 10 `ok`** in `0.015s`.
- **Evidence logs:** `outputs/test-run.log`, `outputs/audit-log.jsonl` (94 events), `outputs/validation-report.md`, `outputs/triage-results.csv/.json`.

## 5. Limitations

1. **Local sandbox simulation:** No real ticketing system, billing backend, identity provider, or LLM tool-calling loop is connected. All responses come from immutable in-memory synthetic fixtures.
2. **Approval execution disabled:** Even when a syntactically valid synthetic token (`APR-XXXX-XXXX`) is supplied for `change_plan`, this read-only triage simulator still halts execution (`require approval`) because real billing mutations are intentionally out of scope.
3. **Regex-based PII/secret guardrails:** Lightweight regex checks catch obvious patterns (e.g., `sk-...`, `AKIA...`, emails, SSN-like strings, `password=...`) but do not replace enterprise DLP scanners.
4. **In-memory rate limiting:** The sliding-window rate limiter operates per `PolicyEngine` process instance and resets across CLI invocations; a production system would require a shared distributed store.
5. **Exact-token enum validation:** Categorical fields require exact lowercase matches documented in `data-dictionary.csv` and `contracts/tool-contract.json`; fuzzy intent classification is intentionally excluded so policy evaluation remains deterministic.
