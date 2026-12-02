---
name: literature-kg-lean-grounding
description: "Build evidence-grounded multi-paper literature knowledge graphs with strict cross-paper entity alignment, non-merge guards, executable graph queries, and GraphML/JSON-LD export."
---

# Literature Knowledge Graph Builder (Lean Grounding & Query Engine)

Construct a verifiable, multi-paper scientific knowledge graph from `/input/` materials and deliver `/app/output/result.json` plus machine-readable graph exports (`/app/output/knowledge_graph.graphml`, `/app/output/knowledge_graph.jsonld`, `/app/output/kg_audit_report.md`).

## When to Use
- Extracting entities (researchers, materials, methods, tasks, metrics, findings) and typed relations from one or more scientific papers in `/input/`.
- Performing cross-paper entity alignment while explicitly recording non-merge/conflict boundaries.
- Binding every node and edge to exact paper identifiers, paragraph/section/JATS anchors, and verbatim quotes, then executing real graph queries over the constructed KG.

## Non-Negotiable Rules
1. **Read Actual Inputs First**: Never infer paper metadata or content from filenames or labels. Always run `inspect_corpus.py` on `/input/` first.
2. **Paper Attribution Boundary**: When `corpus-manifest.json` or multiple paper files exist, bind each paper's `source_id`, DOI, title, and authors strictly to that paper. Never copy Paper 1's root DOI/title/authors onto Paper 2.
3. **Exact Location Anchors**: Use the exact anchor system present in the input (e.g., JATS `paragraph_id` such as `p-12` or section/table IDs). If no PDF page numbers exist in `/input/`, never fabricate synthetic page numbers like `"page 1"`. Check XML sources (e.g., `secondary-publisher.xml`) if inline formulas/subscripts appear linearized in JSON.
4. **No Forced Merges Across Papers**:
   - Merge only when two papers refer to the genuinely same scientific concept/entity, and record explicit `merge_rationale` + evidence from both papers.
   - Generic shared terms (e.g., same algorithm family, reagent class, or metric name) do **not** mean identical physical samples, model instances, datasets, or experimental conditions. Keep paper-scoped experimental instances or record explicit `non_merges` / `entity_conflicts`.
   - Multiple file formats of the *same* paper (e.g., JSON + Markdown/XML of Paper 1) are **not** cross-paper evidence.
5. **Direct Evidence vs. Attribution**: Distinguish `author_claim` (reported directly by the paper's authors) from `cited_work` (background or prior work attributed to others). Never upgrade co-occurrence, speculation, or cited background into direct experimental evidence.
6. **Honest Boundaries**: Preserve unreported values, missing attachments/figures, and intra- or cross-paper conflicts explicitly in `uncertainty` / `conflicts` rather than filling gaps from prior knowledge.

## Execution Workflow (4 Steps)

### Step 1: Profile Corpus & Output Contract
Run the zero-dependency corpus inspector to enumerate all input files, per-paper metadata (`source_id`, DOI, authors, paragraph IDs), XML formula anchors, and the exact `/input/case.json` `output_contract` schema:
```bash
python3 /skills/weekly-skill/scripts/inspect_corpus.py /input --out /app/work/corpus_profile.json
```
Read `/app/work/corpus_profile.json` and `/input/task.md` carefully before extracting.

### Step 2: Construct Grounded Multi-Paper KG Directly into `/app/output/result.json`
Write `/app/output/result.json` directly (no intermediate private JSON layers), strictly matching `case_id` and every field required by `/input/case.json`'s `output_contract`. Ensure your graph covers:
- **Entities (`nodes`)**: `id`, `canonical_name`, `entity_type`, `aliases`, `source_ids`, `mentions` (each with `source_id`, `paragraph_id`/location, `surface_form`, `quote`, `attribution`: `author_claim` | `cited_work`).
- **Relations (`edges`)**: `id`, `source` (node id), `target` (node id), `relation_type`, `direction`, `conditions` (applicable dataset/sample/experimental scope), `evidence_strength` (`direct_experimental` | `observational` | `cited_secondary` | `speculative`), `attribution`, `evidence` (list of `{source_id, location, quote}`).
- **Cross-Paper Alignment (`alignments` / `non_merges`)**:
  - Merged cross-paper entities with `merge_rationale` and supporting mentions from distinct `source_id`s.
  - Explicit `non_merges` / `conflicts` documenting shared terms, homonyms, or distinct experimental setups that must **not** be collapsed.
- **Queries (`queries`)**: At least **3 actually executed queries** (e.g., cross-paper shared concept bridge, method-to-metric performance comparison with conditions, and a conflict/undetermined boundary query), each with `query_id`, `question`, `matched_nodes`, `matched_edges`, `evidence`, and `undetermined_or_unanswerable`.
- **Honest Metadata**: `case_id`, `status` (`completed` | `partial` | `unverifiable` | `refused`), `sources`, `uncertainty`, and `change_records` (or incremental update log when Paper 2 is integrated onto Paper 1).

See `/skills/weekly-skill/references/schema_and_rules.md` for the concise entity/relation taxonomy and merge decision matrix.

### Step 3: Grounding Audit, Real Graph Query Execution & Multi-Format Export
Run the deterministic grounding verifier, graph query runner, and GraphML/JSON-LD exporter on `/app/output/result.json`:
```bash
python3 /skills/weekly-skill/scripts/kg_ground_and_query.py /input /app/output/result.json --out-dir /app/output
```
This script:
1. Verifies every node/edge verbatim `quote` and `location`/`paragraph_id` against the actual files in `/input/` (with whitespace/linearization tolerance and zero false positives on JATS IDs).
2. Flags any DOI/source_id bleed, single-paper pseudo-cross-paper merges, or missing non-merge guards as `ADVISORY` (always exits `0` for heuristics).
3. Executes real graph traversals (1-hop, cross-paper bridges, conflict subgraphs, coverage stats) over your JSON graph and writes:
   - `/app/output/knowledge_graph.graphml`
   - `/app/output/knowledge_graph.jsonld`
   - `/app/output/kg_audit_report.md`
Review any `ADVISORY` warnings in stdout or `/app/output/kg_audit_report.md`, refine `/app/output/result.json` if a real grounding error is caught, and re-run Step 3.

### Step 4: Contract Verification
Validate `/app/output/result.json` against `/input/case.json`:
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```
Ensure `"passed": true` before finishing.

## Minimal Illustrative Example (Schematic Only — Not Formal Case Data)
```json
{
  "case_id": "example-kg-001",
  "status": "completed",
  "nodes": [
    {
      "id": "ent_m1",
      "canonical_name": "Graph Attention Network",
      "entity_type": "method",
      "aliases": ["GAT"],
      "source_ids": ["paper_A", "paper_B"],
      "mentions": [
        {"source_id": "paper_A", "location": "p-04", "surface_form": "GAT", "quote": "We adopt GAT for molecular property prediction.", "attribution": "author_claim"}
      ]
    }
  ],
  "edges": [
    {
      "id": "rel_1",
      "source": "ent_m1",
      "target": "ent_t1",
      "relation_type": "applied_to",
      "conditions": "Paper A benchmark split (n=1,200 compounds)",
      "evidence_strength": "direct_experimental",
      "attribution": "author_claim",
      "evidence": [{"source_id": "paper_A", "location": "p-04", "quote": "We adopt GAT for molecular property prediction."}]
    }
  ],
  "non_merges": [
    {"term": "GAT", "reason": "Paper A and Paper B share the GAT architecture family but train on distinct datasets and hyperparameters; experimental results are not merged."}
  ]
}
```

## Error Handling & Limits
- **Missing/corrupt source files or PDFs without text layer**: Set `status: "partial"` or `"unverifiable"`, list unreadable files in `uncertainty`, and never fabricate missing data.
- **Zero-dependency runtime**: All scripts use Python 3 standard library only (`json`, `re`, `xml.etree.ElementTree`, `pathlib`, `collections`).
