---
name: nanopub-atomic-compiler-lean
description: "Decompose scientific paper conclusions into atomic, falsifiable Nanopublication assertions with minimal sufficient verbatim evidence, verified standard ontology CURIEs (RO/SIO/ECO/CiTO/PROV-O), and valid 4-graph TriG/JSON-LD export."
---

# Atomic Nanopublication Compiler (Lean & Standards-Pure)

Extract atomic, independently falsifiable scientific assertions from `/input/` papers, bind each to minimal sufficient verbatim evidence and full bibliographic provenance, and deliver `/app/output/result.json` plus standards-compliant 4-graph RDF exports (`/app/output/nanopublications.trig`, `/app/output/nanopublications.jsonld`, `/app/output/nanopub_audit.md`).

## Core Quality Standards (What Beats a Baseline Agent)
1. **Atomic Granularity (拆得细)**: Never dump a full paragraph or multi-claim abstract sentence into one assertion. Split compound sentences ("A increases B while C inhibits D") into separate, single-claim falsifiable assertions, preserving exact experimental conditions, dosage/cohort/scope, and numerical magnitudes.
2. **Minimal Sufficient Evidence & Exact Location (对得上)**: Bind every assertion to the exact minimal verbatim quote from `/input/` and its true location (section/paragraph ID/table/figure/page — never invent PDF page numbers if none exist). Explicitly distinguish `direct_evidence` (paper's own measured result) from `indirect_inference` and `cited_secondary` (background citation).
3. **Complete Provenance Chain (追得回)**: Record paper identifier (DOI/PMID/source_id), title, authors, publication year, version/file source, location anchor, and confidence rationale for every assertion.
4. **Real Standard Ontology CURIEs & Valid 4-Graph TriG (读得懂)**: Map predicates and evidence types strictly to verified standard CURIEs in `/skills/weekly-skill/references/controlled_vocab.json` (`RO`, `SIO`, `ECO`, `CiTO`, `PROV-O`, `PAV`, `NP`, `DCTERMS`). Never invent fake numeric ontology IDs (e.g., fabricated ChEBI/GO/DOID codes); only emit entity IDs explicitly present in `/input/` or verified in the bundled vocabulary.
5. **Honest Boundaries**: Explicitly report missing text layers, unprovided figures/tables, ungrounded claims, and intra-paper conflicts in `uncertainty` rather than fabricating facts.

## 4-Step Execution Workflow

### Step 1: Profile Input Materials & Output Contract
Run the zero-dependency input profiler to inspect `/input/` files, bibliographic metadata, anchor IDs, and `/input/case.json`'s exact `output_contract`:
```bash
python3 /skills/weekly-skill/scripts/inspect_input.py /input --out /app/work/input_profile.json
```
Read `/app/work/input_profile.json` and `/input/task.md` completely before extracting.

### Step 2: Write Atomic Assertions Directly to `/app/output/result.json`
Write `/app/output/result.json` directly (no intermediate private JSON files), matching `case_id` and every required field of `/input/case.json`'s `output_contract`. For each atomic nanopublication/assertion record, include:
- `id`: Stable unique assertion ID (e.g., `np_01`).
- `assertion_text`: Concise, single-claim falsifiable statement.
- `subject`, `predicate`, `predicate_curie` (from `controlled_vocab.json`), `object`, `conditions` (experimental scope/quantifiers).
- `evidence_quote`: Minimal sufficient verbatim snippet copied from `/input/`.
- `evidence_location`: Exact anchor (paragraph ID, section, table/figure, or verified page).
- `evidence_type`: `direct_evidence` | `indirect_inference` | `cited_secondary` (mapped to `ECO` CURIE).
- `confidence_rationale`: Brief, evidence-grounded justification (plus any hedge/limitation).
- `provenance`: `{paper_id, doi, title, authors, year, source_file}`.
- Top-level `case_id`, `status` (`completed` | `partial` | `unverifiable` | `refused`), `sources`, `uncertainty`, and `change_records`.

### Step 3: Compile Standard 4-Graph TriG/JSON-LD & Run Grounding/Atomicity Audit
Run the deterministic compiler and auditor:
```bash
python3 /skills/weekly-skill/scripts/nanopub_compile_and_audit.py /input /app/output/result.json --out-dir /app/output
```
This script:
1. Resolves predicates and evidence types to verified `RO`/`SIO`/`ECO`/`CiTO` CURIEs using `/skills/weekly-skill/references/controlled_vocab.json`.
2. Compiles standards-compliant 4-graph Nanopublications (`:Head`, `:assertion`, `:provenance`, `:pubinfo`) with Trusty-style SHA-256 content hashes into `/app/output/nanopublications.trig` and `/app/output/nanopublications.jsonld`, and validates TriG syntax/4-graph completeness.
3. Audits verbatim quote grounding against `/input/`, flags potentially compound/over-broad assertions, and checks provenance completeness as `ADVISORY` (always exits `0` for heuristics) in `/app/output/nanopub_audit.md`.

If real grounding or atomicity advisories appear, refine `/app/output/result.json` and re-run Step 3.

### Step 4: Verify Harbor Output Contract
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```
Confirm `"passed": true` before completing.

## Minimal Illustrative Example (Schematic Only — Not Formal Case Data)
```json
{
  "case_id": "example-np-001",
  "status": "completed",
  "assertions": [
    {
      "id": "np_01",
      "assertion_text": "Compound X inhibits Kinase Y activity by 78% at 10 uM in HeLa lysates.",
      "subject": "Compound X",
      "predicate": "negatively_regulates",
      "predicate_curie": "RO:0002212",
      "object": "Kinase Y activity",
      "conditions": "10 uM concentration in HeLa cell lysates (n=3)",
      "evidence_quote": "Treatment with 10 uM Compound X reduced Kinase Y activity by 78% in HeLa lysates (n=3).",
      "evidence_location": "Results, paragraph p-14",
      "evidence_type": "direct_evidence",
      "evidence_curie": "ECO:0000269",
      "confidence_rationale": "Directly measured in controlled assay with n=3 replicates.",
      "provenance": {"doi": "10.0000/example.2025", "authors": ["A. Researcher"], "year": 2025}
    }
  ]
}
```

## Runtime & Error Boundaries
- **Scanned PDF without text layer / missing figure data**: Mark `status: "partial"` or `"unverifiable"`, record the gap in `uncertainty`, and never fabricate measurements.
- **Zero external dependencies**: All scripts use Python 3 standard library only.
