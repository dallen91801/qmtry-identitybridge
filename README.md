# QMTRY IdentityBridge ⚡

GPU-aware patient identity resolution & Epic Identity flat-file generator

Designed for real-world migrations: messy legacy feeds, multiple source systems, conflicting MRNs, and strict compliance requirements.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org)
[![cuDF/RAPIDS](https://img.shields.io/badge/GPU-cuDF%2FRAPIDS-green?logo=nvidia)](https://rapids.ai)
[![RapidFuzz](https://img.shields.io/badge/fuzzy-RapidFuzz-ff69b4)](https://github.com/maxbachmann/RapidFuzz)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-red?logo=streamlit)](https://streamlit.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests](https://github.com/dallen91801/qmtry-identitybridge/actions/workflows/tests.yml/badge.svg)](https://github.com/dallen91801/qmtry-identitybridge/actions/workflows/tests.yml)

---

## Why this exists

Most health systems do not have a clean, governed way to:

- Ingest decades of legacy patient data (CSV/XLSX today; HL7v2 & FHIR tomorrow)
- Standardize demographics at scale with GPU acceleration
- Combine blocking, deterministic rules, and fuzzy matching into a single pipeline
- Export high-quality Epic Identity flat files, HL7 ADT (A28/A31), or FHIR Patient Bundles
- Keep every decision transparent, auditable, and defensible to governance and compliance

IdentityBridge provides that pipeline.

---

## High-level architecture

    Legacy Source (CSV/XLSX → HL7/FHIR)
               │
               ▼
         [ Ingestion ]      load_file()
               │
               ▼
         [ Profiling ]      profile_dataset()
               │
               ▼
    [ Standardization ]     standardize_gpu()   ← cuDF when GPU present
               │                                  (pandas CPU fallback)
               ▼
         [ Blocking ]       create_blocks()
               │
               ▼
    [ Deterministic Matching ]
               │
               ▼
       [ Fuzzy Scoring ]    fuzzy_score_pairs() ← RapidFuzz
               │
               ▼
         [ Resolution ]     resolve_duplicates()
               │
               ▼
       [ Epic Mapping ]     map_to_epic() + Jinja2 templates
               │
               ▼
            [ Export ]
       Epic flat-file  |  HL7 ADT  |  FHIR Bundle

All core logic lives under:

    src/identitybridge/

Modules are deliberately small and composable so they can be tested and tuned independently.

---

## GPU story

- Runs entirely on CPU by default (no GPU required).
- When cuDF/RAPIDS is available, standardization and blocking can run on the GPU.
- Designed and tested on an ARM64 “Sparky” node attached to a local server over SMB.
- Safe to run in conservative CPU-only mode in regulated environments; GPU is an acceleration path, not a requirement.

---

## Quickstart (local development)

Clone and create a virtual environment:

    git clone https://github.com/dallen91801/qmtry-identitybridge.git
    cd qmtry-identitybridge

Linux / macOS:

    python3 -m venv .venv
    source .venv/bin/activate

Windows PowerShell:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Install dependencies in editable mode:

    pip install --upgrade pip
    pip install -e .

---

## Smoke test the pipeline

Run the CLI end-to-end on the sample Dentrix data:

    identitybridge tests/sample_data/dentrix_sample.csv -o epic_identity_test.txt
    head -n 5 epic_identity_test.txt

Compare with the committed sample output in `examples/sample_output_epic_identity.txt`.

Expected result:

- Epic-style pipe-delimited header
- Three sample patients
- `composite_score = 100` and `confidence = HIGH` for each

This verifies ingestion, profiling, standardization, blocking, deterministic + fuzzy matching, resolution, mapping, and Epic export.

---

## Streamlit review UI (work in progress)

The Streamlit app wraps the pipeline with a guided UX:

- Step 1 – Upload legacy file and run data profiling
- Step 2 – Configure field mapping to the Epic Identity schema
- Step 3 – Run pipeline and review medium-confidence matches
- Step 4 – Review QA summary and distributions
- Step 5 – Export to Epic (flat file, HL7 batch, or FHIR Bundle)

Start the app from the project root:

    streamlit run Config/streamlit_app/app.py

This is intended for data governance, HIM, and migration SMEs who prefer a visual review workflow.

---

## Matching & confidence logic

All thresholds and weights live in:

    Config/thresholds.yaml

Key concepts:

- Deterministic anchors: MRN, SSN, subscriber ID, external ID
- Fuzzy scoring via RapidFuzz:
  - Name (full and partial) similarity
  - Address similarity after normalization
  - Optional phone and email similarity
- Composite confidence score:
  - Weighted blend of name, DOB, address, phone, email
  - Deterministic anchor bonus
- Confidence buckets:
  - HIGH   (score ≥ 90)   → eligible for auto-merge
  - MEDIUM (80–89)        → manual review queue
  - LOW    (< 80)         → no automatic match

Each resolved record includes:

- `composite_score` (0–100)
- `confidence` (HIGH / MEDIUM / LOW)
- `auto_merge` and `needs_review` flags
- Rule metadata suitable for QA and governance review

---

## Tests

From the project root, run:

    pip install -e ".[dev]"
    pytest -q

Tests also run automatically on every push and pull request (GitHub Actions, CPU-only).

The tests exercise:

- Ingestion and profiling
- Deterministic and fuzzy matching
- Resolution and EID generation
- Epic Identity flat-file export on sample Dentrix / Allscripts-like input

---

## Data privacy

All sample data in this repository (`tests/sample_data/`, `examples/`) is synthetic. Names, dates of birth, addresses and SSN-format values such as `111-22-3333` are made up for testing and do not belong to real people. No PHI is stored in this repository.

A sample of the Epic identity flat-file output is in [`examples/sample_output_epic_identity.txt`](examples/sample_output_epic_identity.txt).

---

## Roadmap

Status overview:

- Done
    - CPU-first pipeline with deterministic + fuzzy matching
    - Epic Identity flat-file export
    - ARM64 + NAS workflow (Sparky + Synology)
- In progress
    - cuDF/RAPIDS-backed GPU acceleration for large datasets
    - HL7 v2 ADT A28/A31 batch export
    - FHIR Patient and RelatedPerson transaction Bundles
    - Streamlit QA dashboards and drift monitoring
    - Per-client Epic configuration profiles

---

## Contact

Built and maintained by **QMTRY, LLC** – healthcare data quality, identity management, and compliance.

For collaboration, services, or implementation support:

daniel@qmtry.com

