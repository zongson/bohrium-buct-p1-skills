# Literature Knowledge Graph Schema, Alignment Matrix & Provenance Rules (V5)

This reference defines the ontology, flexible direct-on-output schema unwrapping, cross-paper alignment rules, smart normalized mention grounding, JATS provenance contract, and incremental update semantics for `reading-literature-kg` v5.0 (`product-arena-10-760d1a0b`).

---

## 0. V5 Ingest-Time Shared Candidate Contract

`ingest` writes `shared_entity_candidates[]` into `corpus_index.json` and a default `shared_entity_candidates.md` beside `--out` (or `--candidates-out`). Each row contains normalized/surface forms, mention/paragraph/source frequencies and one verbatim short anchor per independent `source_id`. `alignment_suggestions[]` always uses `decision: "candidate"` and `auto_merge: false`. These hints reduce reading friction but never create nodes, merge entities, or turn `duplicate_format_groups` into cross-paper evidence.

---

## 1. Direct-on-Output Schema Compatibility (`kg_engine.py` V5)

To eliminate redundant intermediate-file rewrites, `kg_engine.py` (`align`, `query`, `audit`) accepts EITHER a standalone `knowledge_graph.json` OR `/app/output/result.json` directly:
- **Wrapper Unwrapping**: Auto-detects root-level graphs OR nested objects under `knowledge_graph`, `graph`, `kg`, `literature_kg`, `result`, `data`.
- **Canonical & Accepted Aliases**:
  - `nodes` (aliases: `entities`, `vertices`)
  - `edges` (aliases: `relations`, `triples`, `links`, `relationships`; edge endpoints accept `source`/`from`/`head`/`subject`, `target`/`to`/`tail`/`object`, `relation_type`/`relation`/`predicate`/`type`)
  - `alignment_decisions` (aliases: `alignments`, `entity_alignment`, `entity_alignments`, `alignment`)
  - `queries` (aliases: `query_results`, `graph_queries`, `executed_queries`)
  - `papers` (aliases: `documents`, `sources` containing paper metadata)

---

## 2. Entity Ontology (`nodes[]`) & Smart Mention Grounding

Every node MUST represent a concrete scientific object explicitly grounded in the input corpus.

| `entity_type` | Scope / Definition | Paper-Scoped vs. Canonical Guidance |
|---|---|---|
| `Researcher` | Named authors or cited investigators explicitly mentioned in text/metadata | Canonicalize only when full name + affiliation/paper context confirm identity; keep ambiguous surnames separate. |
| `Material` | Chemical compounds, catalysts, biological specimens, drugs, alloys, physical samples | **Concept vs. Sample Split**: Distinct physical batches/samples/preparations MUST remain paper-scoped (`Material (Paper 1)`, `Material (Paper 2)`) with explicit `do_not_merge` records. |
| `Method` | Algorithms, protocols, synthesis routes, experimental assays, analytical techniques | Same generic name (e.g., `DFT`, `PCR`, `RDE`) across two papers does NOT imply identical hyperparameters or experimental setups. |
| `Task` | Scientific problem, benchmark, clinical endpoint, synthesis/prediction objective | Can align across papers when definitions match; keep distinct scopes/subtasks separate. |
| `Metric` | Quantitative evaluation measure or physical observable (e.g., `F1`, `AUC`, `Mass Activity`, `IC50`) | Distinguish metric definition (`Metric`) from a paper's specific measured value (`Finding`). |
| `Finding` | Specific empirical result, numerical measurement, or author claim scoped to a paper and condition | **NEVER merge** findings from two different papers into a single claim node. Connect cross-paper findings via `supports`, `contradicts`, or `compares` edges. |
| `Condition` | Experimental parameters, temperature, pH, electrolyte, dataset split, cohort inclusion criteria, sample size | Almost always paper-scoped; explicitly attached to `Finding` or `Method` via `under_condition`. |
| `Dataset` | Named corpus, benchmark split, clinical cohort, or observational dataset | Same base dataset name with different versions/splits/filtering MUST be flagged and kept distinct. |

### Smart Normalized Entity-Mention Grounding Thresholds (V5)
When verifying that each node appears in its cited paragraph(s), `kg_engine.py audit` normalizes Greek letters (`α↔alpha`, `β↔beta`, `μ↔mu`), subscripts/superscripts (`CO₂↔CO2`, `mg⁻¹↔mg^-1`), hyphens/punctuation, English singular/plural forms, and paper-scope suffixes (`(Paper 1)`, `[primary]`):
- **PASS**: Full normalized name or any alias is substring-present (word-boundary for `<= 3` char acronyms) **OR** `>= 75%` of core content tokens (`len >= 2`) appear in the cited paragraph.
- **`REVIEW_WARN: partial_mention_match`**: `50% <= overlap < 75%` — logged as a non-blocking warning so valid normalized concept labels are not falsely rejected.
- **`HARD_ERROR: unmentioned_hallucinated_node`**: `< 50%` token overlap — strictly blocks unmentioned/hallucinated nodes.

### Recommended Node Shape
```json
{
  "id": "ent_001",
  "name": "Canonical or paper-scoped entity name",
  "type": "Method",
  "paper_ids": ["primary"],
  "aliases": ["exact surface forms seen in text"],
  "description": "Concise factual description strictly grounded in the cited quotes.",
  "attribution": "author_work",
  "evidence": [
    {
      "source_id": "primary",
      "paragraph_id": "p-004",
      "locator_type": "jats_paragraph_id",
      "section": "Methods",
      "quote": "exact verbatim short quote from paragraph p-004"
    }
  ]
}
```

---

## 3. Directed Relation Ontology (`edges[]`)

Scientific claims are **strictly directed and condition-scoped**. Self-loops (`source == target`) and dangling endpoints are forbidden.

| `relation_type` | Direction (`source -> target`) | Evidence Requirement & Guardrail |
|---|---|---|
| `uses` | `Method/Paper/Researcher -> Material/Method/Dataset` | Must be explicitly stated as used in the study. |
| `evaluates_on` / `evaluated_on` | `Method -> Task/Dataset/Material` | Direct experimental evaluation reported in the paper. |
| `measured_by` | `Task/Method/Material/Finding -> Metric` | Explicit metric used to quantify performance or physical property. |
| `reports` | `Method/Material/Researcher -> Finding` | Binds a concrete empirical result to the method/material that produced it. |
| `under_condition` | `Finding/Method -> Condition` | Captures experimental setup, sample size, temperature, electrolyte, or dataset split. |
| `compares` | `Method/Material/Finding -> Method/Material/Finding` | Explicit comparative evaluation; record intra-paper vs cross-paper scope. |
| `outperforms` | `Method/Material -> Method/Material` | **Strict Guard**: ONLY allowed when the paper explicitly reports superior performance under a stated `Condition`. NEVER infer cross-paper `outperforms` from unaligned numbers! |
| `supports` | `Finding -> Finding` | Corroboration where conditions are compatible; state caveats explicitly. |
| `contradicts` | `Finding -> Finding` | Explicit conflict in direction, magnitude, or conclusion; never average away conflicts. |
| `cites_as_prior_work` | `Method/Finding/Researcher -> Method/Finding/Researcher` | Separates literature background from authors' own experimental results. |

> **Weight Invariant**: When `weight` is provided, it MUST be a finite positive number `>= len(unique (source_id, paragraph_id) evidence anchors)`.

---

## 4. Cross-Paper Alignment & Anti-False-Merge Decision Matrix

Every cross-paper alignment candidate MUST be recorded in `alignment_decisions[]` using `merge`/`merged`, `do_not_merge`, `conflict_kept_separate`, or `same_paper_duplicate_format`.

| Case Pattern | Decision | Required Rationale & Handling |
|---|---|---|
| Standardized concept/metric/algorithm family across two independent papers (e.g., `Mass Activity`, `AUROC`) | `merge` | Cite both papers' `(source_id, paragraph_id, quote)`; preserve paper-specific aliases and keep empirical measurements as separate nodes/edges. |
| Same generic method/material term across papers with different physical samples, preparations, electrolytes, checkpoints, or cohorts | `do_not_merge` | **MANDATORY**: Keep distinct nodes (e.g., `Pt-Co (Paper 1)` vs `Pt-Co (Paper 2)`) and record `condition_difference`. |
| Acronym homonym or incompatible numerical findings | `conflict_kept_separate` | Keep separate nodes with disambiguated names; connect conflicting findings with `contradicts`/`compares` edges. |
| Same paper in multiple formats (`secondary-material.json` + `secondary-publisher.xml`) | `same_paper_duplicate_format` | **NOT cross-paper evidence!** Use XML strictly to verify linearized formulas/subscripts/superscripts. |

---

## 5. Dual-Paper Provenance, JATS Anchoring & Incremental Update

1. **Metadata Isolation**: Inspect `corpus-manifest.json` first. Root-level `doi`, `title`, `authors` in `case.json` or `material.json` belong **ONLY to the primary paper** — never copy onto secondary papers.
2. **JATS Paragraph ID Anchoring (Zero Fabricated PDF Pages)**: For JATS-only packages, every evidence anchor MUST use `"locator_type": "jats_paragraph_id"`, a non-empty real `source_id`/`paragraph_id`, and a short contiguous normalized verbatim `quote`. Existing JATS IDs `p1`/`p2` are legal paragraph IDs, not pages; an absent `page_1` or any `pdf_page`/`page` field is a hard error. Quotes longer than 320 characters receive a non-blocking short-quote review.
3. **Linearized Formulas & Missing Modalities**: Cross-check `secondary-publisher.xml` for ambiguous formulas/units; never infer numbers from unavailable figures or supplementary files — disclose in `uncertainty`.
4. **Incremental Updates (`change_records[]`)**: Keep existing canonical IDs immutable, append provenance without truncation, and log updates in `change_records[]`.
