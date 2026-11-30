# Reading-15: Literature Knowledge Graph Builder (`reading-literature-kg` v5.0)

Evidence-grounded, zero-dependency multi-paper scientific literature knowledge graph Skill designed for Harbor Reading-15 (`product-arena-10-760d1a0b`).

## Architecture & V5 Breakthrough Upgrades

Synthesizes proven graph-engineering mechanisms from `HKUDS/LightRAG`, `microsoft/graphrag`, and `Future-House/paper-qa`, engineered for minimal agent turn overhead and maximum grounding precision:

- **One-Step Shared Candidate Discovery (`ingest`, V5)**: Every ingest ranks frequent normalized surface forms shared by at least two independent `source_id`s, with per-paper frequencies and verbatim `{source_id, paragraph_id, quote}` anchors. Results are embedded as `shared_entity_candidates[]` and `alignment_suggestions[]` in `corpus_index.json` and rendered by default to `shared_entity_candidates.md` beside `--out` (override with `--candidates-out`). Every row is explicitly `decision: candidate`, `auto_merge: false`; same-paper formats are collapsed before discovery and cannot become cross-paper evidence.
- **Direct-on-Output Flexible KG Extraction**: `align`, `query`, and `audit` accept EITHER standalone `kg.json` OR `/app/output/result.json` directly — auto-unwrapping `knowledge_graph`/`graph`/`kg`/root objects and normalizing common aliases (`nodes`/`entities`, `edges`/`relations`/`triples`, `alignment_decisions`/`alignments`/`entity_alignment`, `queries`/`query_results`). Eliminates multi-turn schema-rewriting tax.
- **Smart Normalized Entity-Mention Grounding (`kg_engine.py audit`)**: Normalizes hyphens, punctuation, Greek symbols (`α↔alpha`, `β↔beta`, `μ↔mu`), subscripts/superscripts (`CO₂↔CO2`), English singular/plural forms, and paper-scope suffixes (`(Paper 1)`, `[primary]`):
  - Substring match or `>= 75%` core content token overlap → **PASS**
  - `50% <= overlap < 75%` → **`REVIEW_WARN: partial_mention_match`** (never hard-blocks valid normalized concept labels)
  - `< 50%` overlap → **`HARD_ERROR: unmentioned_hallucinated_node`** (strictly blocks true hallucinations)
- **1-Command Automatic Query Execution (`kg_engine.py query --auto --write-back`)**: Automatically executes 4 real deterministic, evidence-backed queries with zero manual `query_specs.json` friction:
  - `Q1` (`compare`): Cross-paper comparison on the top shared/aligned concept across Paper 1 vs Paper 2 preserving distinct conditions & metrics
  - `Q2` (`path`): Longest/most informative multi-hop evidence path (`Material`/`Method` → `Metric`/`Finding`)
  - `Q3` (`neighborhood`): Highest-degree hub entity neighborhood with verbatim `evidence_quotes`
  - `Q4` (`alias` or `verify_relation`): Explicit cross-paper homonym/ambiguity check (`status: "ambiguous"`) OR unsupported cross-paper relation probe (`status: "indeterminate"`)
  - Custom `--queries <file>` supporting all 5 modes (`compare`, `path`, `neighborhood`, `verify_relation`, `alias`) remains fully supported.
- **Preserved Core Invariants + Strict V5 Evidence**: Schema-adaptive recursive ingestion, strict Paper-1→Paper-2 DOI/title/author isolation, zero fabricated PDF page locators on JATS-only corpora, `duplicate_format_groups`, closed-world endpoints, and coexisting `merge` + `do_not_merge` decisions. Evidence quotes must be contiguous normalized source excerpts (Greek/subscript/dash variants allowed); legal JATS `p1`/`p2` IDs are accepted while absent `page_1` is rejected. Audit also rejects duplicate/empty-payload query placeholders, and GraphML/JSON export preserves `source_ids` & `evidence_anchors`.

## Directory Layout

```text
product-arena-10-760d1a0b/
├── SKILL.md                                    # Agent entry point (V5 crisp 3-step direct pipeline)
├── README.md                                   # Architecture, V5 upgrades & CLI overview
├── scripts/
│   ├── kg_engine.py                            # Zero-dependency V5 ingest/align/query(--auto)/audit/export engine
│   └── verify_contract.py                      # Recursive output_contract & case_id verifier
├── references/
│   ├── field_checklist.md                      # Boundary-trap checklist (script vs LLM responsibilities)
│   └── kg_schema_and_alignment_rules.md        # Ontology, alignment matrix, JATS provenance & incremental rules
└── examples/
    └── minimal_example.md                      # Synthetic 2-paper V5 walkthrough (示例 — 非正式评测答案)
```

## Dependencies & Self-Tests

- **Runtime**: Python 3.10+ standard library only (zero third-party packages).
- **Standalone verification**:
  ```bash
  python3 -B scripts/kg_engine.py --self-test
  python3 -B scripts/verify_contract.py --self-test
  ```

## Quick 3-Step Direct CLI Reference

```bash
# Step 1: Ingest multi-paper corpus with strict metadata isolation
python3 -B scripts/kg_engine.py ingest --input-dir /input --out /app/work/corpus_index.json

# Step 2: Run alignment check + 4 automatic deterministic queries directly on /app/output/result.json
python3 -B scripts/kg_engine.py align --kg /app/output/result.json --corpus /app/work/corpus_index.json --out /app/work/alignment_candidates.json
python3 -B scripts/kg_engine.py query --kg /app/output/result.json --auto --out /app/work/query_results.json --write-back

# Step 3: Full-graph grounding & provenance audit + GraphML/JSON export + Harbor contract gate
python3 -B scripts/kg_engine.py audit --corpus /app/work/corpus_index.json --kg /app/output/result.json --case /input/case.json --out-graphml /app/output/knowledge_graph.graphml --out-json /app/output/knowledge_graph.json --report /app/work/audit_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Scope & Limitations

- Does not OCR figure pixels or infer missing numerical values from unprovided supplementary files; such items are explicitly flagged in `uncertainty`.
- Semantic judgment on whether two cross-paper terms share an identical physical specimen or experimental setup remains the Agent's responsibility, backed by `kg_engine.py align` and `audit`.
