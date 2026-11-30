# Field Dictionary, Anchor Syntax & Adaptive Audit Spec (`reading-structured-notes` v5.0)

## 1. Deterministic Anchor & Span Convention (`anchors.json`)

Every claim, metric, Paper Card slot (when `reporting_status` is not `not_reported`/`not_applicable`), and atomic knowledge unit should reference at least one anchor in `/app/output/anchors.json`:

| Anchor Field | Type | Description |
|---|---|---|
| `anchor_id` | string | Deterministic locator `P{page}-{section_id}-{para_id}` (e.g., `P1-S2-Para1`). |
| `section_id` | string | Ordered section identifier (`S0`, `S1`, `S2`, ... or native XML `sec@id`). |
| `para_id` | string | Paragraph sequence within section (`Para1`, `Para2`, ...); optional `native_para_id` preserves JATS/JSON IDs. |
| `char_start`, `char_end` | int | Exact Unicode character offset span `[char_start, char_end)` inside `canonical_text`. |
| `sha256` | string | 12-character lowercase SHA-256 hex prefix of the paragraph text for tamper-evident verification. |
| `floats` | array[string] | Detected figure/table/equation references (`Fig. 2`, `Table 1`, `Eq. 3`). |
| `numbers` | array[string] | Extracted numeric tokens used for digit-transposition and cross-section conflict review. |

- **Verbatim Quote Rule**: Pair each `anchor_id` with a short contiguous verbatim quote (10–35 words / 15–60 Chinese chars) copied from the anchored paragraph. Quotes with `<35%` token overlap trigger `HARD_ERROR`; `35%–78%` emit a non-blocking `ADVISORY`.

## 2. Schema-Adaptive JSON & Markdown Containers (`audit-notes` v5.0)

`notes_engine.py audit-notes --notes <path>` accepts `/app/output/result.json`, `/app/output/structured_notes.md`, or any draft JSON directly:

| Role | Automatically Detected JSON Keys | Markdown Recognition |
|---|---|---|
| Section Summaries | `section_summaries`, `sections`, `summary`, `summaries`, `chapter_summaries`, `section_notes` | Headings (`#`–`######`) + bullet/table lines with `P{page}-S{sec}-Para{n}` |
| Paper Card / Fields | `paper_card`, `card`, `fields`, `structured_card`, `metadata_card`, `extracted_fields`, `extraction` | Markdown table rows or bullet items with inline anchors |
| Atomic Knowledge | `knowledge_units`, `atomic_knowledge`, `atomic_units`, `findings`, `key_findings`, `claims`, `facts` | Bullet items with inline anchors and quoted snippets |
| Custom Nodes | Recursive fallback for any nested object containing `anchor_id`, `anchors`, `evidence_anchor`, `anchor` | YAML frontmatter (`case_id`, `status`) + Uncertainty/Conflict sections |

## 3. Paper Card Field Dictionary & Dynamic `requested_fields` Aliases

| Canonical Field | Accepted Short Aliases | Reporting Status Values |
|---|---|---|
| `research_question` | `question`, `rq`, `problem`, `objective` | `reported`, `partially_reported`, `not_reported`, `inferred` |
| `hypotheses` | `hypothesis` | `reported`, `not_reported`, `inferred` |
| `data_and_samples` | `data`, `dataset`, `samples` | `reported`, `partially_reported`, `not_reported`, `not_applicable` |
| `methodology_and_preconditions` | `method`, `methods`, `methodology`, `preconditions` | `reported`, `partially_reported`, `not_reported` |
| `quantitative_findings` | `result`, `results`, `finding`, `findings` | `reported`, `partially_reported`, `not_reported` |
| `baselines_and_comparisons` | `baseline`, `baselines` | `reported`, `not_reported`, `not_applicable` |
| `limitations_and_failure_modes` | `limitation`, `limitations` | `reported`, `partially_reported`, `not_reported`, `inferred` |
| `reproducibility_artifacts` | `reproducibility` | `reported`, `not_reported` |

## 4. Two-Tier Audit Severity & Epistemic Honesty Rules

| Severity Tier | Exit Code | Triggers |
|---|---|---|
| **`HARD_ERROR`** | `1` (`passed: false`) | Broken/nonexistent `anchor_id`; fabricated non-empty quote (`<35%` token overlap vs anchored paragraph); `case_id` or `output_contract` failure (when `--case` is provided). |
| **`CRITICAL_REVIEW`** | `0` (`passed: true`) | `possible_digit_transposition`; source condition absent from statement/preconditions; quote-local citation attributed as `author_work`; requested field missing; cross-section values not disclosed with both values and both anchors. |
| **`ADVISORY`** | `0` (`passed: true`) | Optional missing subfields only when in scope; paraphrased quote (`35%–78%` overlap); numeric tokens inside a `not_reported` field. |

V5 structured report keys: `requested_field_audit[]` records requested/canonical key, found state and exact JSON path; `evidence_checks[]` records anchor existence, section, SHA and quote overlap; `condition_reviews[]` lists exact source condition spans and uncovered values; `provenance_reviews[]` includes the quote-local citation context; `conflict_disclosures[]` records value/anchor disclosure separately. All heuristic tiers return rc=0.

- **`provenance_role`**: `author_work` (paper's own finding) | `cited_prior_work` (attributed to `[12]` / `et al.`) | `inferred` (explicitly marked synthesis).

## 5. Searchable Markdown Template (`structured_notes.md`)

```markdown
---
case_id: "<case_id>"
status: "completed|partial|unverifiable"
skill: reading-structured-notes
version: "5.0"
---

# Structured Paper Notes (<case_id>)

## Paper Card
| Dimension | Summary & Preconditions | Status | Provenance Role | Anchors |
|---|---|---|---|---|

## Section-Aligned Summaries
### <Verbatim Section Heading> (`<canonical_role>`)
- **Purpose**: ...
- [<provenance_role>] <statement> (`<anchor_id>`: "<verbatim quote>")
- **Transition**: ...

## Atomic Knowledge Units
- **<canonical_term>** (<category>, `<provenance_role>`): <statement> | Preconditions: <...> | Anchors: <anchor_id>

## Uncertainty & Cross-Section Conflicts
- ...
```
