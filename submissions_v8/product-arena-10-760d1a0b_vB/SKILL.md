---
name: literature-kg-fullstack-engine
description: "Full-stack multi-paper scientific knowledge graph toolkit with JATS/XML formula indexing, condition-aware entity disambiguation, incremental diff logging, multi-hop graph querying, and GraphML/JSON-LD/Mermaid export."
---

# Literature Knowledge Graph Full-Stack Engine (Disambiguation, Incremental Update & Multi-Hop Provenance)

Build a rigorously grounded, cross-paper scientific knowledge graph from `/input/` and deliver `/app/output/result.json` alongside publication-ready graph exports (`knowledge_graph.graphml`, `knowledge_graph.jsonld`, `knowledge_graph.mmd`, `kg_provenance_report.md`, and `incremental_diff.json`).

## Core Architecture & Anti-Hallucination Guarantees
1. **Strict Source Isolation**: Parse `corpus-manifest.json` (when present) and keep Paper 1 (`primary-material.json`) and Paper 2 (`secondary-material.json`) metadata completely separate. Never copy root DOI/title/authors from Paper 1 onto Paper 2, and never count multiple file formats of the *same* paper (`material.json` vs `primary-material.json` vs `.xml`) as cross-paper evidence.
2. **Exact Anchor Fidelity**: Use the exact anchor identifiers in `/input/` (e.g., JATS `paragraph_id`). If no PDF pages exist, never fabricate synthetic page numbers. When XML files (e.g., `secondary-publisher.xml`) are provided, verify linearized inline formulas and subscripts/superscripts against the XML index.
3. **Two-Tier Cross-Paper Alignment (Concept vs. Experimental Instance)**:
   - **Merge** canonical conceptual entities across papers only with explicit `merge_rationale` and mentions from ≥2 distinct `source_id`s.
   - **Never Collapse** distinct physical samples, datasets, model instances, or experimental conditions merely because two papers share a generic method or material term. Record explicit `non_merges` / `entity_conflicts` and keep quantitative results condition-scoped.
4. **Epistemic & Attribution Precision**: Tag every mention and edge with `attribution` (`author_claim` vs `cited_work`) and `evidence_strength` (`direct_experimental`, `observational`, `cited_secondary`, `speculative`). Preserve unreported fields, missing figures/supplements, and contradictions explicitly.

## 5-Step Execution Playbook

### Step 1: Index Corpus, XML Formulas & Output Contract
Run the deterministic corpus & XML indexer:
```bash
python3 /skills/weekly-skill/scripts/corpus_indexer.py /input --out /app/work/corpus_index.json
```
Inspect `/app/work/corpus_index.json` and `/input/task.md` to confirm:
- Exact `case_id` and every field required by `/input/case.json`'s `output_contract`.
- Distinct `source_id`s, DOIs, authors, paragraph counts, JATS ID patterns, and any XML formula snippets.

### Step 2: Build the Multi-Paper KG Directly into `/app/output/result.json`
Write `/app/output/result.json` directly (no intermediate private JSON files), conforming to `/input/case.json`'s `output_contract` and `case_id`. Use the controlled vocabulary in `/skills/weekly-skill/references/kg_ontology.json` and include:
- `nodes` (entities with `id`, `canonical_name`, `entity_type`, `aliases`, `source_ids`, `mentions` containing `{source_id, location, surface_form, quote, attribution}`).
- `edges` (directed relations with `id`, `source`, `target`, `relation_type`, `conditions`, `evidence_strength`, `attribution`, `evidence` containing `{source_id, location, quote}`).
- `alignments` (verified cross-paper merges with `merge_rationale`) AND `non_merges` (explicit do-not-merge decisions for shared generic terms, acronym collisions, or distinct experimental setups).
- `incremental_update` (how Paper 2 extends Paper 1: preserved IDs, added nodes/edges, merged aliases, newly surfaced conflicts).
- `queries` (at least **3 actually executed queries** following `/skills/weekly-skill/references/query_templates.md`, returning matched subgraphs, verbatim evidence, and explicit `undetermined_or_unanswerable` boundaries).
- `status`, `sources`, `uncertainty`, and `change_records`.

### Step 3: Run Cross-Paper Alignment & Incremental Diff Analyzer
Audit entity disambiguation, acronym expansion candidates, condition-aware non-merge boundaries, and Paper 1 → Paper 2 incremental deltas:
```bash
python3 /skills/weekly-skill/scripts/kg_align_and_diff.py /app/output/result.json --out /app/output/incremental_diff.json
```
This script emits `ADVISORY` diagnostics (always exits `0` for heuristics) highlighting:
- Potential unmerged exact/acronym duplicates across papers,
- Suspicious single-paper pseudo-cross-paper merges,
- Shared generic terms lacking `non_merges` documentation or condition scoping.

### Step 4: Execute Real Multi-Hop Queries, Verify Grounding & Export Artifacts
Run the grounding verifier, multi-hop query engine, and multi-format exporter:
```bash
python3 /skills/weekly-skill/scripts/kg_query_and_export.py /input /app/output/result.json --out-dir /app/output
```
This verifies verbatim quotes and JATS locations against `/input/`, runs deterministic multi-hop traversals (cross-paper bridges, shortest paths, conflict subgraphs, author-claim vs cited-work splits), and writes:
- `/app/output/knowledge_graph.graphml` (Gephi / Cytoscape / NetworkX compatible)
- `/app/output/knowledge_graph.jsonld` (W3C JSON-LD with PROV-O / Schema.org context)
- `/app/output/knowledge_graph.mmd` (Mermaid graph of cross-paper bridges & conflicts)
- `/app/output/kg_provenance_report.md` (human-auditable verification report)

Address any genuine grounding or alignment advisories in `/app/output/result.json`, then re-run Step 4.

### Step 5: Verify Harbor Output Contract
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```
Confirm `"passed": true` before completing the run.

## Reusable Ecosystem Assets
- Ontology & controlled vocabulary: `/skills/weekly-skill/references/kg_ontology.json`
- Query templates & negative-query patterns: `/skills/weekly-skill/references/query_templates.md`
- Illustrative schematic example (not formal test data): `/skills/weekly-skill/examples/minimal_example.json`
- Zero external dependencies: all scripts run on Python 3 standard library only.
