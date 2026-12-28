# Submission Checklist Verification

Mapped directly against `submission-checklist.pdf` (Curriculum V2 / Task 01 — Define bounded tools). Every checked item is supported by observed files and execution evidence in this repository.

## Required Submission

- [x] **Tool contract:** Present in both machine-readable ([`contracts/tool-contract.json`](../contracts/tool-contract.json)) and human-readable ([`contracts/tool-contract.md`](../contracts/tool-contract.md)) formats.
- [x] **Working files open successfully; input and output files are identifiable:** Originals preserved under `data/original/`, working copy under `data/working/`, synthetic extensions under `data/synthetic/`, and generated outputs under `outputs/`. Verified via `outputs/test-run.log`.
- [x] **README/report describes tools, steps, assumptions and limitations:** Covered in [`README.md`](../README.md), [`REPORT.md`](../REPORT.md), and [`data/working/input-assumptions.md`](../data/working/input-assumptions.md).

## Task-Specific Verification

- [x] **Demonstrates defining read-only tools and approval boundaries:** Defines 3 read-only tools (`read_ticket`, `lookup_kb_article`, `get_case_audit_summary`), 1 human-approval-gated write tool (`change_plan`), and 1 hard-blocked destructive tool (`delete_account`), enforced by `PolicyEngine` in `src/triage_agent/policy.py`.
- [x] **Required output is present (Tool contract):** `contracts/tool-contract.json` v1.0.0 & `contracts/tool-contract.md`.
- [x] **At least three validation cases include expected result, observed result and evidence:** **10 validation cases** (`T01`–`T10`, all `PASS`) recorded in [`outputs/validation-results.csv`](../outputs/validation-results.csv) (matching `validation-template.csv` columns verbatim) and [`outputs/validation-report.md`](../outputs/validation-report.md), backed by 94 events in `outputs/audit-log.jsonl`.
- [x] **Inputs, assumptions, setup and limitations are documented so a reviewer can reproduce the work:** Documented in `README.md`, `REPORT.md`, `data/working/input-assumptions.md`, and `docs/workflow.md`. Zero external Python dependencies required (Python 3 stdlib only).

## Submission Hygiene

- [x] **No passwords, API keys, real student/customer records or confidential files:** Only fictional practice records and synthetic test fixtures are present. Test `T09` uses an obviously fake placeholder (`sk-SYNTHETICTEST0000`) solely to verify secret detection/redaction, and output/log scans confirmed it is never emitted unredacted in `outputs/`.
- [x] **Repository/file links work and contain relevant deliverables:** All internal relative links point to existing local files inside `support-triage-bounded-tools/`.
- [x] **Screenshots or test logs are readable; sample data is labeled synthetic:** Complete readable transcript captured in [`outputs/test-run.log`](../outputs/test-run.log). All synthetic extensions are explicitly labeled `synthetic-extension` / `synthetic_data: true`.

## Before Submitting Verification

- [x] Every `PASS` in `outputs/validation-results.csv` was produced by actually running `python3 -m triage_agent.cli run` and verified by `python3 -m unittest discover -s tests -v` (10/10 tests `ok` in 0.015s).
