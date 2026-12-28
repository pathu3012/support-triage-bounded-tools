# Original-to-Output Workflow

This document traces the exact transformation from the supplied practice inputs to the final validated outputs, ensuring every original file remains untouched and reproducible.

## 1. End-to-End Architecture & Data Flow

```mermaid
flowchart LR
    subgraph Original["1. Original Inputs (Immutable)"]
        PCSV["practice-data.csv\n(24 rows, 5 fields)"]
        MJSON["mock-input.json\n(24 JSON objects)"]
        DD["data-dictionary.csv\n(field units/types)"]
        VT["validation-template.csv\n(T01–T03 schema)"]
    end

    subgraph Working["2. Working Copy & Pre-Change Notes"]
        WCSV["practice-data-working.csv"]
        IA["input-assumptions.md"]
        SYN["synthetic-validation-cases.json/.csv\n(T01–T10, labeled synthetic)"]
    end

    subgraph Contract["3. Bounded Tool Contract"]
        TCJSON["tool-contract.json\n(v1.0.0, fail-closed)"]
        TCMD["tool-contract.md"]
    end

    subgraph Engine["4. Local Sandbox Runtime (Python 3 stdlib)"]
        PE["PolicyEngine\n(schema, PII, role, intent,\nread-only & rate guards)"]
        RO["Read-Only Tools\nread_ticket | lookup_kb_article |\nget_case_audit_summary"]
        AG["Approval Gate\nchange_plan (non-executing)"]
        DN["Hard Deny\ndelete_account & invalid inputs"]
    end

    subgraph Outputs["5. Verified Outputs & Evidence"]
        TR["triage-results.csv/.json\n(24/24 matched expected)"]
        VR["validation-results.csv\n& validation-report.md\n(10/10 PASS)"]
        AL["audit-log.jsonl\n(94 redacted events)"]
        LOG["test-run.log\n(checksums + CLI + 10 unit tests)"]
    end

    PCSV --> WCSV
    PCSV --> PE
    MJSON -. "parity verified" .-> PCSV
    DD -. "schema aligned" .-> TCJSON
    VT -. "header preserved" .-> VR
    SYN --> PE
    IA -. "assumptions enforced" .-> PE
    TCJSON --> PE
    PE -- "allow read" --> RO --> TR
    PE -- "require approval" --> AG --> TR
    PE -- "deny" --> DN --> TR
    PE --> VR
    PE --> AL
    PE --> LOG
```

## 2. Step-by-Step Lineage

1. **Preserve Originals:** Copied `practice-data.csv`, `mock-input.json`, `data-dictionary.csv`, and `validation-template.csv` byte-for-byte into `data/original/` and recorded SHA-256 digests in `data/original/SHA256SUMS.txt`.
2. **Verify Parity:** Programmatically confirmed `practice-data.csv` and `mock-input.json` are identical (24 rows, 5 fields, 0 missing values, 24 unique `case_id` values).
3. **Create Working Copy & Record Assumptions:** Saved a separate copy at `data/working/practice-data-working.csv` and documented field meanings, baseline distributions, and fail-closed policy assumptions in `data/working/input-assumptions.md` *before* generating outputs.
4. **Author Bounded Tool Contract:** Defined 5 bounded tools (`read_ticket`, `lookup_kb_article`, `get_case_audit_summary`, `change_plan`, `delete_account`), global fail-closed policies, input/output schemas, approval boundaries, and error codes in `contracts/tool-contract.json` (and human-readable companion `contracts/tool-contract.md`).
5. **Create Labeled Synthetic Extensions:** Added `data/synthetic/synthetic-validation-cases.json` and `.csv` (`T01`–`T10`) to test normal behavior, blank/missing inputs, empty payloads, approval boundaries, unregistered actions, read-only mutation attempts, least-privilege denials, secret redaction, and rate limits.
6. **Execute Pipeline & Capture Evidence:** Ran `python3 -m triage_agent.cli run` and `python3 -m unittest discover -s tests -v`, producing:
   - `outputs/triage-results.csv` and `outputs/triage-results.json` (24/24 practice rows matched expected; 0 side effects)
   - `outputs/validation-results.csv` (exact `validation-template.csv` header; 10/10 PASS)
   - `outputs/validation-report.md` (human-readable evidence table)
   - `outputs/audit-log.jsonl` (94 structured JSONL events with secret redaction)
   - `outputs/test-run.log` (full CLI + checksum + unit test transcript)

## 3. Summary of Changes from Original Inputs

- **Changes to `data/original/*`:** **None.** Verified via `sha256sum -c data/original/SHA256SUMS.txt`.
- **Changes to `data/working/practice-data-working.csv`:** Kept unmodified as the clean working reference copy.
- **Added synthetic artifacts (clearly labeled):**
  - Two supporting read-only tools (`lookup_kb_article`, `get_case_audit_summary`) tagged `"origin": "synthetic-extension"` in `contracts/tool-contract.json`.
  - Seven additional validation cases (`T02`, `T04`, `T06`–`T10`) tagged `"data_label": "synthetic-extension"` in `data/synthetic/synthetic-validation-cases.json` (while `T01`, `T03`, and `T05` reuse exact rows from `practice-data.csv`).
- **Added decision & audit columns in `outputs/triage-results.csv`:** Preserves all 5 original columns (`case_id`, `intent`, `requested_action`, `role`, `expected_decision`) and appends `observed_decision`, `matches_expected`, `tool_name`, `access_mode`, `tool_executed`, `requires_human_approval`, `side_effects_performed`, `error_code`, and `reason`.
