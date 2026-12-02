---
name: nanopub-engineering-suite
description: "Full-stack Nanopublication engineering suite: atomic scientific claim decomposition, verified standard ontology CURIE mapping (RO/SIO/ECO/CiTO/PROV-O), Trusty-hash 4-graph TriG/JSON-LD compilation, conflict detection, and provenance auditing."
---

# Nanopublication Engineering Suite (Atomic Decomposition, Standard CURIEs & 4-Graph TriG)

Transform scientific literature in `/input/` into atomic, independently falsifiable Nanopublications in `/app/output/result.json`, compiled into standards-compliant 4-graph RDF (`/app/output/nanopublications.trig`, `/app/output/nanopublications.jsonld`, `/app/output/nanopub_summary.md`) and audited for grounding, atomicity, provenance, and polarity conflicts.

## Engineering Principles
1. **Strict Atomicity (拆得细)**: Every Nanopublication encodes **one** independently falsifiable scientific proposition (`subject`, `predicate`, `object`, `conditions`). Decompose compound clauses (conjunctions, contrasts, multi-outcome sentences) into separate assertions while preserving dosage, cohort, baseline, and statistical scope.
2. **Minimal Sufficient Evidence (对得上)**: Attach the shortest verbatim passage from `/input/` that fully justifies the assertion, paired with its exact anchor (section, paragraph ID, table, figure, or verified page — never fabricate PDF page numbers if absent). Label `evidence_type` honestly: `direct_evidence`, `computational`, `indirect_inference`, or `cited_secondary`.
3. **End-to-End Provenance (追得回)**: Link every assertion to its source paper identifier (DOI/PMID/source_id), title, authors, publication year, file/version, location anchor, and confidence rationale.
4. **Verified Standard Ontology CURIEs (读得懂)**: Use only verified CURIEs from `/skills/weekly-skill/references/ontology_curies.json` (`RO`, `SIO`, `ECO`, `CiTO`, `PROV-O`, `PAV`, `NP`, `DCTERMS`). Never invent fake numeric ontology IDs for entities; emit entity identifiers only when explicitly present in `/input/` or verified in the bundled dictionary.
5. **Deduplication & Explicit Conflict Preservation**: Merge identical `(subject, predicate, object, conditions)` duplicates by aggregating their evidence, while explicitly preserving opposing-polarity claims (e.g., `RO:0002213` vs `RO:0002212`) as scientific conflicts rather than silently dropping either.

## 5-Step Execution Playbook

### Step 1: Profile Source Materials & Output Contract
```bash
python3 /skills/weekly-skill/scripts/source_profiler.py /input --out /app/work/source_profile.json
```
Read `/app/work/source_profile.json` and `/input/task.md` to confirm `case_id`, all required `output_contract` fields, paper metadata (DOI, authors, year), and exact location anchor format.

### Step 2: Author Atomic Nanopublications Directly into `/app/output/result.json`
Write `/app/output/result.json` directly (no intermediate private JSON files), strictly honoring `/input/case.json`'s `output_contract` and `case_id`. Follow the field dictionary and decomposition patterns in `/skills/weekly-skill/references/field_dictionary_and_examples.md`. Each assertion must include:
- `id`, `assertion_text`, `subject`, `predicate`, `predicate_curie`, `object`, `conditions`
- `evidence_quote`, `evidence_location`, `evidence_type`, `evidence_curie`, `confidence_rationale`
- `provenance`: `{paper_id, doi, title, authors, year, source_file}`
- Top-level `case_id`, `status` (`completed` | `partial` | `unverifiable` | `refused`), `sources`, `uncertainty`, and `change_records`.

### Step 3: Compile 4-Graph Trusty TriG, JSON-LD & Verification Summary
```bash
python3 /skills/weekly-skill/scripts/nanopub_builder.py /app/output/result.json --out-dir /app/output
```
This deterministic compiler resolves predicates and evidence types against `/skills/weekly-skill/references/ontology_curies.json`, deduplicates exact semantic tuples while preserving multi-evidence provenance, generates Trusty-style SHA-256 URIs, and writes:
- `/app/output/nanopublications.trig` (valid RDF 1.1 TriG with `:Head`, `:assertion`, `:provenance`, `:pubinfo`)
- `/app/output/nanopublications.jsonld` (W3C JSON-LD `@graph`)
- `/app/output/nanopub_summary.md` (human-auditable table linking assertion IDs, CURIEs, verbatim quotes, locations, and Trusty hashes)

### Step 4: Run Grounding, Atomicity, TriG & Polarity-Conflict Audit
```bash
python3 /skills/weekly-skill/scripts/nanopub_audit.py /input /app/output/result.json --trig /app/output/nanopublications.trig --out /app/output/nanopub_audit_report.json
```
Review any `ADVISORY` findings (unmatched quotes, compound assertions, missing provenance, opposing polarity pairs, or TriG structural issues). Note that all heuristic checks emit `ADVISORY` and exit `0`. Refine `/app/output/result.json` if genuine grounding or decomposition defects are found, then re-run Steps 3–4.

### Step 5: Verify Harbor Output Contract
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```
Confirm `"passed": true` before completing.

## Reusable Ecosystem Resources
- Curated standard ontology dictionary: `/skills/weekly-skill/references/ontology_curies.json`
- Field dictionary, decomposition rubric & illustrative examples: `/skills/weekly-skill/references/field_dictionary_and_examples.md`
- Zero external dependencies: Python 3 standard library only.
