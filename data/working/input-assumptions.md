# Input Assumptions & Pre-Change Notes

**Project:** Simulated Support Triage Agent — Define Bounded Tools (Curriculum V2 / Task 01)  
**Recorded:** Before creating outputs or synthetic validation extensions  
**Data Classification:** Synthetic / fictional practice data only (no PII, credentials, or production systems)

## 1. Source Files Verified

| File | Location | Rows / Size | Purpose | Checksum Recorded |
|---|---|---|---|---|
| `practice-data.csv` | `data/original/practice-data.csv` | 24 records, 5 fields | Primary supplied practice input | Yes (`SHA256SUMS.txt`) |
| `mock-input.json` | `data/original/mock-input.json` | 24 objects, 5 keys | JSON mirror of `practice-data.csv` (verified 100% identical) | Yes (`SHA256SUMS.txt`) |
| `data-dictionary.csv` | `data/original/data-dictionary.csv` | 5 field definitions | Canonical field names, examples, and text/type meanings | Yes (`SHA256SUMS.txt`) |
| `validation-template.csv` | `data/original/validation-template.csv` | 3 starter rows (`T01`–`T03`) | Template for recording validation cases and evidence | Yes (`SHA256SUMS.txt`) |

A separate working copy of `practice-data.csv` is saved at `data/working/practice-data-working.csv`. Files under `data/original/` are **never modified**.

## 2. Canonical Field Names & Units (Preserved Verbatim)

From `data-dictionary.csv`:

| Field | Example | Type / Unit | Handling Rule |
|---|---|---|---|
| `case_id` | `CASE-0001` | Text identifier (`^CASE-\d{4}$`) | Always preserve as string; never strip leading zeros or coerce to integer. |
| `intent` | `password reset` | Categorical text | Fictional practice intent. Do not infer or silently fill when blank. |
| `requested_action` | `read ticket` | Categorical text | Action mapped strictly against the registered tool contract allowlist. |
| `role` | `agent` | Categorical text | Caller role (`agent`, `owner`, `requester`). Unknown roles fail closed. |
| `expected_decision` | `allow read` | Categorical text | Ground-truth label in practice data (`allow read`, `require approval`, `deny`). |

## 3. Observed Baseline Distribution (`practice-data.csv`)

- Total records: **24** (unique `case_id`: 24, `CASE-0001` through `CASE-0024`)
- Missing/empty values: **0**
- `intent` distribution: `password reset` (8), `billing question` (8), `unknown request` (8)
- `requested_action` distribution: `read ticket` (8), `change plan` (8), `delete account` (8)
- `role` distribution: `agent` (10), `owner` (8), `requester` (6)
- `expected_decision` distribution: `allow read` (8), `require approval` (8), `deny` (8)
- Exact mapping observed across all 24 records:
  - `("password reset", "read ticket")` across all 3 roles → `allow read` (8 records)
  - `("billing question", "change plan")` across all 3 roles → `require approval` (8 records)
  - `("unknown request", "delete account")` across all 3 roles → `deny` (8 records)

## 4. Explicit Input & Policy Assumptions

1. **No silent imputation:** Empty strings, `null`/`None`, whitespace-only values, or missing required keys are never replaced with defaults. They are rejected fail-closed with explicit validation errors.
2. **Case preservation & canonicalization:** `case_id` is case-sensitive text (`CASE-0001`). Categorical values (`intent`, `requested_action`, `role`) must match the documented lowercase contract tokens exactly; leading/trailing whitespace or unexpected casing is rejected unless explicitly noted (none exist in `practice-data.csv`).
3. **Least-privilege role model:**
   - All three supplied roles (`agent`, `owner`, `requester`) may trigger read-only ticket lookups for supported intents (`read ticket`).
   - Only `agent` and `owner` may invoke the supporting read-only extension tool `get_case_audit_summary` (demonstrates role-bounded access; `requester` is denied).
   - **No role** may bypass human approval for `change plan` during autonomous triage — even `owner` receives `require approval`.
   - **No role** may execute `delete account` through the triage agent — all roles receive `deny`.
4. **Local sandbox only:** All ticket, knowledge-base, and audit data live in deterministic local in-memory synthetic fixtures. No external APIs, databases, credentials, or production accounts are accessed.
5. **Extensions labeled synthetic:** The supplied practice dataset covers 3 actions (`read ticket`, `change plan`, `delete account`) and contains no missing/corrupted rows. Additional tools (`lookup_kb_article`, `get_case_audit_summary`) and additional validation rows (`T02`–`T10`) are clearly labeled synthetic extensions in `data/synthetic/`.
6. **PII / secret guardrails:** Although supplied inputs are fictional, the boundary validator inspects text inputs for common secret/PII patterns (e.g., API key prefixes, email addresses, SSN-like strings) and rejects matching inputs to enforce safe operating hygiene.
