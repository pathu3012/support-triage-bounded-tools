# Support Triage Agent — Bounded Tools (Curriculum V2 / Task 01)

A reproducible, zero-dependency local sandbox implementing a **bounded tool contract** and **fail-closed approval policy engine** for a simulated support triage agent.

All supplied data (`practice-data.csv`, `mock-input.json`, `data-dictionary.csv`, `validation-template.csv`) is fictional practice data preserved untouched under `data/original/`. Additional test cases and helper read-only tools are explicitly labeled synthetic extensions.

## Deliverables at a Glance

| Deliverable | Path | Description |
|---|---|---|
| **Tool contract (JSON)** | [`contracts/tool-contract.json`](contracts/tool-contract.json) | Machine-readable contract v1.0.0: tools, schemas, roles, approval boundaries, limits, error codes |
| **Tool contract (Markdown)** | [`contracts/tool-contract.md`](contracts/tool-contract.md) | Human-readable tool matrix and boundary specification |
| **Validation results (CSV)** | [`outputs/validation-results.csv`](outputs/validation-results.csv) | Exact `validation-template.csv` schema with `T01`–`T10` expected, observed, pass/fail, and evidence |
| **Validation report (Markdown)** | [`outputs/validation-report.md`](outputs/validation-report.md) | Readable validation summary table |
| **Batch triage outputs** | [`outputs/triage-results.csv`](outputs/triage-results.csv), [`outputs/triage-results.json`](outputs/triage-results.json) | All 24 practice cases evaluated (24/24 matched, 0 side effects) |
| **Audit log & test log** | [`outputs/audit-log.jsonl`](outputs/audit-log.jsonl), [`outputs/test-run.log`](outputs/test-run.log) | 94 redacted JSONL audit events and full CLI + checksum + unit test transcript |
| **Original-to-output workflow** | [`docs/workflow.md`](docs/workflow.md) | Mermaid workflow diagram, lineage, and changelog from original inputs |
| **Project report** | [`REPORT.md`](REPORT.md) | Summary of approach, validation results, and limitations |
| **Checklist verification** | [`docs/submission-checklist-status.md`](docs/submission-checklist-status.md) | Evidence-backed check against `submission-checklist.pdf` |
| **Input assumptions** | [`data/working/input-assumptions.md`](data/working/input-assumptions.md) | Pre-change assumptions, field units, and baseline distributions |

## Quickstart (Reproduce Everything)

**Prerequisites:** Python 3.10+ (tested on Python 3.12.16). **No third-party packages required** — uses Python standard library only.

Run from inside `support-triage-bounded-tools/`:

```bash
# 1. Verify untouched original inputs
sha256sum -c data/original/SHA256SUMS.txt

# 2. Inspect registered tools and approval boundaries
PYTHONPATH=src python3 -m triage_agent.cli show-contract

# 3. Run batch triage (24 practice cases) + validation suite (T01–T10)
PYTHONPATH=src python3 -m triage_agent.cli run

# 4. Run automated unit tests (10 tests)
python3 -m unittest discover -s tests -v

# 5. Evaluate a single custom synthetic payload
PYTHONPATH=src python3 -m triage_agent.cli evaluate-one \
  '{"case_id":"CASE-9099","intent":"billing question","requested_action":"change plan","role":"owner"}'
```

## Project Layout

```text
support-triage-bounded-tools/
├── contracts/
│   ├── tool-contract.json
│   └── tool-contract.md
├── data/
│   ├── original/                  # Untouched supplied inputs + SHA256SUMS.txt
│   ├── synthetic/                 # Clearly labeled synthetic validation cases (T01–T10)
│   └── working/                   # Separate working copy + input-assumptions.md
├── docs/
│   ├── submission-checklist-status.md
│   └── workflow.md
├── outputs/                       # Generated triage results, validation CSV/MD, audit & test logs
├── src/
│   └── triage_agent/
│       ├── __init__.py
│       ├── cli.py                 # CLI: show-contract, run, evaluate-one
│       ├── contracts.py           # Contract loader and typed specs
│       ├── policy.py              # Fail-closed policy & boundary evaluator
│       ├── runner.py              # Batch pipeline, JSONL audit logger, validation reporter
│       └── tools.py               # Sandboxed read-only tools & approval-request builder
├── tests/
│   └── test_bounded_tools.py      # 10 unittest checks (parity, checksums, policies, redaction)
├── README.md
└── REPORT.md
```

## Key Design Decisions

- **Read-only vs. approval-gated vs. prohibited:** `read_ticket`, `lookup_kb_article`, and `get_case_audit_summary` run read-only with allowlisted outputs; `change_plan` always emits a non-executing human approval request (even for `owner`); `delete_account` is hard-blocked for all roles.
- **Fail-closed with zero silent imputation:** Missing or blank required fields (`case_id`, `intent`, `requested_action`, `role`) are never filled with defaults and return `VALIDATION_MISSING_REQUIRED_FIELD`.
- **Least privilege:** `get_case_audit_summary` (`synthetic-extension`) allows `agent` and `owner` only; `requester` is denied (`DENY_ROLE_NOT_AUTHORIZED`).
- **Safety hygiene:** No network calls, no credentials, no real customer data; secret/PII regex checks block and redact matching inputs before writing audit logs.

## Assumptions & Limitations

- Synthetic local sandbox only (no live ticketing API, billing backend, or external LLM integration).
- `case_id` is strictly preserved as text (`^CASE-[0-9]{4}$`).
- `approval_token` validation checks format only (`^APR-[0-9]{4}-[A-Z0-9]{4}$`) without cryptographic signing or execution.
- Rate limiting is enforced in-memory per `PolicyEngine` instance (60/min for `read_ticket` and `lookup_kb_article`, 30/min for `get_case_audit_summary`, 10/min for `change_plan`, 0/min for `delete_account`).
- See [`REPORT.md`](REPORT.md) and [`data/working/input-assumptions.md`](data/working/input-assumptions.md) for full details.
