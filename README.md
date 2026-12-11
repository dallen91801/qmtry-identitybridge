# IdentityBridge

**Controlled healthcare data migration from source EHR/PMS exports to a destination practice-management system.**

IdentityBridge profiles source data, applies explicit mappings, identifies conversion defects, produces reviewable target records, and prepares deterministic migration batches with reconciliation evidence. It is designed to help a practice move from its current EHR or practice-management system into a destination RCM/PMS while keeping data decisions visible and under human control.

> **Project status:** Prototype and migration client. The implementation has completed synthetic rehearsals against a contract double and a small synthetic rehearsal against a LAN PMS tenant. These results demonstrate workflow behavior against those test environments; they do not establish production readiness, universal EHR compatibility, or clinical correctness.

## The problem it addresses

Healthcare exports commonly contain inconsistent identifiers, incomplete dates, conflicting status values, unmapped payers and providers, malformed fields, and references that do not line up. A conversion that silently guesses can change clinical or operational meaning.

IdentityBridge is being built to:

1. Inspect a source export and quantify conversion risks before migration.
2. Map source data to a destination contract using a versioned, reviewable dictionary.
3. Preserve source meaning and surface unsupported or ambiguous content for review.
4. Build, validate, submit, and reconcile migration batches with resumable state.
5. Give operators and practice reviewers evidence to accept, correct, or hold records.

IdentityBridge is an orchestration and conversion tool. It does not replace the destination PMS, clinical review, or the practice's approval process.

## Supported and planned conversion paths

Support is profile- and contract-specific. The repository includes work for these formats and workflows:

### Source formats

- **FHIR R4 resources and Bulk Data NDJSON**: Patient, Coverage, Encounter, Observation and related resources supported by the selected source profile.
- **Delimited flat-file CSV**: source files and headers are declared in a reviewed `binding.yaml`; aliases are suggestions for human review only.
- **Legacy clinical exports**: extensible through explicit source profiles and adapters. XLSX, HL7 v2, and other vendor exports require a defined profile and validation before they are represented as supported.

### Destination and interchange formats

- **RCM/PMS migration-batch API v1**: target records are submitted in deterministic, digested chunks, with explicit create/correction/archive behavior, issue reporting, replay handling, status checks and reconciliation.
- **FHIR JSON / Bundles**: available as conversion or evaluation artifacts where a defined use case calls for them.
- **HL7 v2 ADT A28/A31** and **Epic Identity flat files**: legacy IdentityBridge capabilities retained as format-specific adapters. They are not the product's sole destination or the default migration workflow.

A format appearing above does not mean every vendor's flavor is interchangeable. Each source and destination needs a verified profile, mappings, and acceptance fixtures.

## Migration workflow

```text
Source files
    ↓
Profile and preflight
    ↓
Reviewed source binding + mapping dictionary
    ↓
Parse and validate records and references
    ↓
Diagnose issues; classify commit, hold, reject, archive, or omit
    ↓
Build deterministic migration plan and pre-migration report
    ↓
Create batches → submit → inspect status
    ↓
Human review and approval in the PMS
    ↓
Reconcile acknowledgments, residuals, and second-cut changes
```

The client can prepare and submit batches, but it cannot approve or commit records in the PMS. Those are human steps performed in the destination system. Replay and resume behavior is designed to avoid duplicate or missing records, and reconciliation must close with zero unexplained difference before a migration run is considered complete.

## Mapping, safety, and review rules

- **No silent guessing.** Practice-specific meanings belong in a reviewed binding file. A draft binding is not executable.
- **Preserve uncertainty.** Unknown identifiers, partial dates, unsupported extensions, unresolved status values, and incomplete mappings are surfaced for PMS disposition rather than fabricated.
- **Source semantics stay explicit.** Status crosswalks, identifier namespaces, coverage rules, provider matching, and correction behavior are governed by versioned decisions and contract artifacts.
- **Preflight before submission.** Malformed or inconsistent input is refused before any PMS call when the source profile requires whole-file refusal.
- **Privacy-conscious evidence.** Reports summarize counts, reason codes, names or provider identifiers only where allowed by the contract; value-free logging and synthetic canary checks protect sensitive record content.
- **Human control.** The client does not approve, commit, or delete PMS records. Production credentials and destinations are handled separately from source code and reports.
- **Synthetic-first development.** Test fixtures and rehearsals use synthetic data. Real-practice use requires practice review, destination authorization, approved bindings, and applicable acceptance gates.

## Implemented migration capabilities

The IdentityBridge migration work has developed:

- A source-profile and mapping-dictionary approach, including an Oracle Health Millennium FHIR R4 profile and a `flat-file-csv-v1` profile.
- CSV header/encoding/count scanning that avoids reading cell values when producing a draft binding.
- Practice bindings with a schema and explicit value maps, date formats, timezone, cut date, extract timestamp, and optional payer/provider maps.
- Target mapping for patient, identifier, address, contact, coverage, encounter, and observation records, subject to the pinned destination contract.
- Validation and hold/reject/warning reason reporting; fixture-driven checks against a contract double.
- Deterministic chunk planning and digests, resumable CLI state, status inspection, second-cut planning, and reconciliation reports.
- Synthetic volume rehearsals against a contract double, including replay, interruption/resume, and zero-delta reconciliation.
- A controlled small-batch LAN PMS rehearsal that stopped for human review and recorded prediction-versus-outcome evidence.

These are prototype capabilities. The authoritative PMS contract and the specific deployed client version govern any actual integration.

## Current boundaries

IdentityBridge does **not** currently claim:

- Plug-and-play conversion for every EHR, PMS, or vendor-specific export.
- Automatic clinical interpretation, coding, payer matching, identity merge approval, or provider matching without governed rules.
- A general-purpose autonomous LLM that can invent and deploy mappings.
- Production-scale readiness based only on synthetic benchmarks or a contract double.
- Permission to write to a production PMS or to bypass its human review and commit workflow.

LLM-assisted diagnosis or solution proposals, when introduced, must remain bounded by explicit rules, approved mappings, auditable changes, regression fixtures, and human acceptance gates. Automation may propose and implement controlled transformations; it must not conceal uncertainty or self-approve a migration.

## Repository map

The repository contains the original IdentityBridge identity-resolution pipeline alongside the newer migration-batch client, source profiles, mapping artifacts, contract fixtures, synthetic doubles, acceptance evidence, and operator documentation. Some artifacts are prototypes or historical compatibility paths. See the repository tree and `docs/` for the implementation and the acceptance reports for the exact version and scope each report covers.

## Development

The original Python package uses standard Python tooling and pytest. Create an isolated environment, install the project dependencies from its project metadata, then run the suite:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
pytest -q
```

Migration builds have used pinned project environments and installed-artifact checks. For release or acceptance work, follow the version-specific runbook and name the interpreter and artifact being tested; a passing source-tree suite alone does not prove the distributed wheel is the tested artifact.

Do not point development commands at a production PMS. Use synthetic fixtures or an explicitly authorized rehearsal tenant and client.

## Project direction

The project is moving toward a repeatable practice-onboarding process:

1. Discover the source family and produce a value-safe profile.
2. Obtain a practice-reviewed binding and destination contract.
3. Run diagnosis and mapping against representative synthetic or approved data.
4. Produce a pre-migration report and resolve practice-owned holds.
5. Rehearse a small batch; require human review and closed reconciliation.
6. Perform a controlled cutover with resumable batches, second-cut corrections, and documented acceptance evidence.

The long-term objective is an application that can find conversion problems, explain their source and impact, propose bounded fixes, implement approved rules, expose remaining gaps, test the result, and package only builds that pass defined gates.

## License and attribution

See [LICENSE](LICENSE) for the repository's license. IdentityBridge is maintained by QMTRY, LLC.

