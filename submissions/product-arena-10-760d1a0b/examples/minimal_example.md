# Minimal Runnable Example — V5 Direct 3-Step Pipeline (`示例 — 非正式评测答案`)

> **DISCLAIMER / 声明**: This document is a **synthetic minimal example (`示例 — 非正式评测答案`)** illustrating the dual-paper input structure, exact V5 3-step direct-on-output CLI invocation (`ingest` → `align` + `query --auto --write-back` → `audit` + `verify_contract.py`), and Harbor `result.json` contract for `reading-literature-kg`. It uses fabricated toy papers (`doi:10.0000/demo-p1`, `doi:10.0000/demo-p2`) and is **NOT** derived from or substituting for any official Harbor evaluation case.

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

## 2. Exact V5 3-Step Direct CLI Invocation (100% Parity with `scripts/`)

### Step 1: Schema-Adaptive Corpus Ingestion
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py ingest \
  --input-dir /tmp/demo_input \
  --out /app/work/corpus_index.json
```
Produces `/app/work/corpus_index.json` with isolated per-paper metadata (`primary` vs `secondary`), `locator_type: "jats_paragraph_id"`, `has_pdf_pages: false`, `duplicate_format_groups`, and indexed `(source_id, paragraph_id) -> text` units. V5 also embeds `shared_entity_candidates[]` / `alignment_suggestions[]` and writes `/app/work/shared_entity_candidates.md` (or `--candidates-out <path>`): rows show cross-paper frequencies and verbatim anchors, all `candidate` with `auto_merge: false`, never an automatic merge.

### Step 2: Draft `/app/output/result.json` Directly + Run `align` & 1-Command `query --auto --write-back`
Write the graph directly into `/app/output/result.json` matching `/tmp/demo_input/case.json`'s `output_contract` (supports either top-level `nodes`/`edges` OR wrapped `knowledge_graph: {entities, relations}`), then run:
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py align \
  --kg /app/output/result.json \
  --corpus /app/work/corpus_index.json \
  --out /app/work/alignment_candidates.json

python3 -B /skills/weekly-skill/scripts/kg_engine.py query \
  --kg /app/output/result.json \
  --auto \
  --out /app/work/query_results.json \
  --write-back
```
`query --auto --write-back` deterministically generates and executes **4 real evidence-backed queries** and writes them directly into `/app/output/result.json`:
- `Q1` (`compare`): Compares `Pt-Co` across `primary` (`0.1 M HClO4`) and `secondary` (`0.5 M H2SO4`) with conditions kept strictly separate.
- `Q2` (`path`): Traces the most informative multi-hop evidence path (`Material`/`Method` → `Metric`/`Finding`).
- `Q3` (`neighborhood`): Inspects the highest-degree hub entity neighborhood with verbatim `evidence_quotes`.
- `Q4` (`alias` or `verify_relation`): Detects shorthand ambiguity (`RC` → `status: "ambiguous"`, `candidate_node_ids: ["n1", "n3"]`, `edges: []`) OR probes an unsupported cross-paper `outperforms` claim (`status: "indeterminate"`).

*(Optional: if the task asks custom questions, supply `--queries /app/work/query_specs.json --write-back` instead of `--auto`.)*

### Step 3: Full-Graph Smart Grounding Audit, GraphML/JSON Export & Contract Gate
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py audit \
  --corpus /app/work/corpus_index.json \
  --kg /app/output/result.json \
  --case /tmp/demo_input/case.json \
  --out-graphml /app/output/knowledge_graph.graphml \
  --out-json /app/output/knowledge_graph.json \
  --report /app/work/audit_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /tmp/demo_input/case.json \
  /app/output/result.json
```
Exit code `0` on both verifies:
- Smart normalized mention grounding (`α-Al2O3`↔`alpha-Al2O3`, `CO₂`↔`CO2`, plural/hyphen variants PASS; `50–75%` emits non-blocking `REVIEW_WARN: partial_mention_match`; `< 50%` blocked by `HARD_ERROR: unmentioned_hallucinated_node`).
- Zero `fabricated_pdf_page`, zero `metadata_contamination`, zero self-loops/dangling edges, both `merge` & `do_not_merge` alignment decisions present, `>= 3` executed queries, GraphML exported with `source_ids` & `evidence_anchors`, and `/app/output/result.json` passes `output_contract`.

---

## 3. Standalone Self-Test Commands
```bash
python3 -B scripts/kg_engine.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
