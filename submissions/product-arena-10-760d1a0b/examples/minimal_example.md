# Minimal Runnable Example (`示例 — 非正式评测答案`)

> **DISCLAIMER / 声明**: This document is a **synthetic minimal example (`示例 — 非正式评测答案`)** illustrating the dual-paper input structure, exact CLI invocation, 5-mode query execution, and Harbor `result.json` contract for `reading-literature-kg`. It uses fabricated toy papers (`doi:10.0000/demo-p1`, `doi:10.0000/demo-p2`) and is **NOT** derived from or substituting for any official Harbor evaluation case.

---

## 1. Synthetic Dual-Paper Input Layout

```text
/tmp/demo_input/
├── case.json                  # Synthetic task metadata + case_id + output_contract
├── corpus-manifest.json       # Distinct DOI, title, authors, license, sha256 for primary & secondary
├── primary-material.json      # Paper 1 nested sections -> paragraphs (sec1_p1, ...)
├── secondary-material.json    # Paper 2 body_paragraphs & chunks (sec2_p3, ...)
├── secondary-publisher.xml    # Paper 2 original JATS XML (same paper as secondary-material.json)
└── material.json              # Combined paragraph index (root DOI/title belong ONLY to primary)
```

---

## 2. Step-by-Step CLI Invocation (Exact Parity with `scripts/`)

### Step 1: Schema-Adaptive Corpus Ingestion
```bash
python3 -B scripts/kg_engine.py ingest \
  --input-dir /tmp/demo_input \
  --out /app/work/corpus_index.json
```
Produces `/app/work/corpus_index.json` with isolated per-paper metadata (`primary` vs `secondary`), `locator_type: "jats_paragraph_id"`, `has_pdf_pages: false`, `duplicate_format_groups` flagging `secondary-material.json` + `secondary-publisher.xml` as same-paper twins, and indexed `(source_id, paragraph_id) -> text` units.

### Step 2: Conservative Cross-Paper Alignment Proposal
```bash
python3 -B scripts/kg_engine.py align \
  --kg /app/work/kg_draft.json \
  --corpus /app/work/corpus_index.json \
  --out /app/work/alignment_candidates.json
```
Synthetic output excerpt:
```json
{
  "candidate_count": 2,
  "candidates": [
    {
      "node_a": "n2_p1", "name_a": "Mass Activity", "type_a": "Metric", "sources_a": ["primary"],
      "node_b": "n2_p2", "name_b": "mass activity", "type_b": "Metric", "sources_b": ["secondary"],
      "matched_key": "massactivity", "cross_paper": true, "same_paper_multi_format": false,
      "recommendation": "candidate_concept_merge"
    },
    {
      "node_a": "n1", "name_a": "Pt-Co (Paper 1)", "type_a": "Material", "sources_a": ["primary"],
      "node_b": "n3", "name_b": "Pt-Co (Paper 2)", "type_b": "Material", "sources_b": ["secondary"],
      "matched_key": "ptco", "cross_paper": true, "same_paper_multi_format": false,
      "recommendation": "requires_condition_check_do_not_auto_merge"
    }
  ]
}
```
The Agent records BOTH decisions in `alignment_decisions[]`: `merge` for standardized `Mass Activity`, and `do_not_merge` (with `condition_difference: "0.1 M HClO4 vs 0.5 M H2SO4"`) for the two distinct `Pt-Co` samples.

### Step 3: Execute ≥3 Deterministic Graph Queries (Including Ambiguous `alias`)
```bash
python3 -B scripts/kg_engine.py query \
  --kg /app/work/kg_draft.json \
  --queries /app/work/query_specs.json \
  --out /app/work/query_results.json
```
Synthetic `/app/work/query_specs.json` (4 queries):
```json
[
  {
    "query_id": "Q1",
    "type": "compare",
    "term": "Pt-Co",
    "question": "Compare Pt-Co measurements across Paper 1 and Paper 2 while preserving separate electrolytes."
  },
  {
    "query_id": "Q2",
    "type": "path",
    "start_id": "n1",
    "target_id": "n2",
    "question": "Trace the evidence path from Paper 1 Pt-Co catalyst to Mass Activity."
  },
  {
    "query_id": "Q3",
    "type": "verify_relation",
    "source_id": "n3",
    "target_id": "n1",
    "relation_type": "outperforms",
    "question": "Does the corpus prove Paper 2 Pt-Co outperforms Paper 1 Pt-Co under identical conditions?"
  },
  {
    "query_id": "Q4",
    "type": "alias",
    "alias": "RC",
    "question": "Resolve shorthand alias RC across the two papers without silent merging."
  }
]
```
Expected deterministic highlights:
- `Q1` (`compare`): returns `by_paper` grouped strictly by `primary` (`0.1 M HClO4`) and `secondary` (`0.5 M H2SO4`).
- `Q3` (`verify_relation`): returns `"status": "indeterminate"` with explicit unsupported note.
- `Q4` (`alias`): returns `"status": "ambiguous"`, `"candidate_node_ids": ["n1", "n3"]`, `"edges": []`, `"note": "Disambiguate with source_id or exact node_id"`.

### Step 4: Full-Graph Mention Grounding Audit & GraphML/JSON Export
```bash
python3 -B scripts/kg_engine.py audit \
  --corpus /app/work/corpus_index.json \
  --kg /app/work/kg_draft.json \
  --case /tmp/demo_input/case.json \
  --out-graphml /app/output/knowledge_graph.graphml \
  --out-json /app/output/knowledge_graph.json \
  --report /app/work/audit_report.json
```
Exit code `0` verifies: zero `unmentioned_hallucinated_node`, zero `fabricated_pdf_page`, zero `metadata_contamination`, zero self-loops/dangling edges, both `merge` & `do_not_merge` alignment decisions present, `>=3` executed queries, and GraphML exported with `source_ids` & `evidence_anchors`.

### Step 5: Final Harbor Contract Gate & Standalone Self-Tests
```bash
python3 -B scripts/verify_contract.py /tmp/demo_input/case.json /app/output/result.json
python3 -B scripts/kg_engine.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
