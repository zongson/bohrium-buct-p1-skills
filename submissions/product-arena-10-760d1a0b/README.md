# Reading-15: Literature Knowledge Graph Builder (`reading-literature-kg`)

Evidence-grounded, zero-dependency multi-paper scientific literature knowledge graph Skill designed for Harbor Reading-15 (`product-arena-10-760d1a0b`).

## Architecture & Open-Source Synthesis

Synthesizes proven graph-engineering mechanisms from `HKUDS/LightRAG` (two-pass extraction + gleaning, closed-world endpoints, self-loop rejection, offline integrity auditing), `microsoft/graphrag` (multi-document entity scoping & structured community/comparison reporting), and `Future-House/paper-qa` (strict verbatim evidence anchoring), adapted specifically for dual-paper JATS/JSON scientific corpora:

- **Schema-Adaptive Corpus Ingestor (`kg_engine.py ingest`)**: Recursively parses `corpus-manifest.json`, `primary-material.json`, `secondary-material.json`, `material.json`, nested `sections -> paragraphs`, `body_paragraphs`, `blocks`, `chunks`, dict-keyed paragraphs, JATS XML (`<p>`, `<sec>`, `<abstract>`, `<caption>`), and `.md`/`.txt` fallbacks while enforcing strict per-paper metadata isolation (`source_id`, `doi`, `title`, `authors`, `license`, `sha256`).
- **Entity-Mention Grounding & Integrity Auditor (`kg_engine.py audit`)**: Verifies verbatim quote anchoring, verifies that every node's `name` or at least one `alias` genuinely appears in its cited paragraph text (`unmentioned_hallucinated_node`), blocks fabricated PDF page locators on JATS-only corpora (`fabricated_pdf_page`), blocks Paper 1 → Paper 2 DOI/title/author leakage (`metadata_contamination`), blocks same-paper multi-format files claimed as cross-paper evidence, enforces closed-world edges (no self-loops or dangling endpoints), and verifies both `alignment_decisions` (`merge` + `do_not_merge`) and `>= 3` executed queries.
- **5-Mode Deterministic Query Engine (`kg_engine.py query`)**: Supports `neighborhood`, `path` (BFS shortest evidence path), `compare` (cross-paper comparison grouped per `source_id` preserving distinct conditions/metrics), `verify_relation` (explicit `indeterminate` / `contradicted` reporting), and **`alias`** (returns `status: "ambiguous"` with candidate IDs and empty edges whenever an alias hits `>= 2` distinct unmerged nodes).
- **Standards-Compliant Export & Contract Gate**: Exports GraphML (including node `source_ids` and edge `evidence_anchors`) + JSON, and validates `/app/output/result.json` recursively against `/input/case.json` via `verify_contract.py`.

## Directory Layout

```text
product-arena-10-760d1a0b/
├── SKILL.md                                    # Agent entry point (contract-first bilingual SOP)
├── README.md                                   # Architecture, usage & verification overview
├── scripts/
│   ├── kg_engine.py                            # Zero-dependency ingest/align/query/audit/export engine
│   └── verify_contract.py                      # Recursive output_contract & case_id verifier
├── references/
│   ├── field_checklist.md                      # Boundary-trap checklist (script vs LLM responsibilities)
│   └── kg_schema_and_alignment_rules.md        # Ontology, alignment matrix, JATS provenance & incremental rules
└── examples/
    └── minimal_example.md                      # Synthetic 2-paper walkthrough (示例 — 非正式评测答案)
```

## Dependencies & Self-Tests

- **Runtime**: Python 3.10+ standard library only (zero third-party packages).
- **Standalone verification**:
  ```bash
  python3 -B scripts/kg_engine.py --self-test
  python3 -B scripts/verify_contract.py --self-test
  ```

## Quick CLI Reference

```bash
# 1. Ingest multi-paper corpus with strict metadata isolation
python3 -B scripts/kg_engine.py ingest --input-dir /input --out /app/work/corpus_index.json

# 2. Propose conservative cross-paper alignment candidates
python3 -B scripts/kg_engine.py align --kg /app/work/kg_draft.json --corpus /app/work/corpus_index.json --out /app/work/alignment_candidates.json

# 3. Execute >= 3 deterministic graph queries (compare, path, neighborhood, verify_relation, alias)
python3 -B scripts/kg_engine.py query --kg /app/work/kg_draft.json --queries /app/work/query_specs.json --out /app/work/query_results.json

# 4. Run full-graph grounding & provenance audit + export GraphML/JSON
python3 -B scripts/kg_engine.py audit --corpus /app/work/corpus_index.json --kg /app/work/kg_draft.json --case /input/case.json --out-graphml /app/output/knowledge_graph.graphml --out-json /app/output/knowledge_graph.json --report /app/work/audit_report.json

# 5. Verify final /app/output/result.json against /input/case.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Scope & Limitations

- Does not OCR figure pixels or infer missing numerical values from unprovided supplementary files; such items are explicitly flagged in `uncertainty`.
- Semantic judgment on whether two cross-paper terms share an identical physical specimen or experimental setup remains the Agent's responsibility, backed by `kg_engine.py align` and `audit`.
