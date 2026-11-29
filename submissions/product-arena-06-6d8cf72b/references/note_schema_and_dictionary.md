# Field Dictionary, Anchor Syntax & Note Template (`reading-structured-notes` v3.0)

## 1. Deterministic Anchor & Span Convention (`anchors.json`)

Every claim, metric, Paper Card slot (when `reporting_status` is not `not_reported`/`not_applicable`), and atomic knowledge unit MUST reference at least one anchor in `/app/output/anchors.json`:

| Anchor Field | Type | Description |
|---|---|---|
| `anchor_id` | string | Deterministic locator `P{page}-{section_id}-{para_id}` (e.g., `P1-S2-Para1`). |
| `section_id` | string | Ordered section identifier (`S0`, `S1`, `S2`, ... or native XML `sec@id`). |
| `para_id` | string | Paragraph sequence within section (`Para1`, `Para2`, ...); optional `native_para_id` preserves JATS/JSON IDs. |
| `char_start`, `char_end` | int | Exact Unicode character offset span `[char_start, char_end)` inside `canonical_text`. |
| `sha256` | string | 12-character lowercase SHA-256 hex prefix of the paragraph text for tamper-evident verification. |
| `floats` | array[string] | Detected figure/table/equation references (`Fig. 2`, `Table 1`, `Eq. 3`). |
| `numbers` | array[string] | Extracted numeric tokens used for digit-transposition and cross-section conflict checks. |

- **Verbatim Quote Rule**: Pair every `anchor_id` with a short contiguous verbatim quote (10–35 words / 15–60 Chinese chars) copied from the anchored paragraph so `audit-notes` can deterministically verify both textual grounding and numeric fidelity.

## 2. Paper Card Field Dictionary & Dynamic `requested_fields` Aliases

| Canonical Field | Accepted Short Aliases | Default Required? | Reporting Status Values |
|---|---|---|---|
| `research_question` | `question`, `rq`, `problem`, `objective` | Yes | `reported`, `partially_reported`, `not_reported`, `inferred` |
| `hypotheses` | `hypothesis` | Optional | `reported`, `not_reported`, `inferred` |
| `data_and_samples` | `data`, `dataset`, `samples` | Optional | `reported`, `partially_reported`, `not_reported`, `not_applicable` |
| `methodology_and_preconditions` | `method`, `methods`, `methodology`, `preconditions` | Yes | `reported`, `partially_reported`, `not_reported` |
| `quantitative_findings` | `result`, `results`, `finding`, `findings` | Yes | `reported`, `partially_reported`, `not_reported` |
| `baselines_and_comparisons` | `baseline`, `baselines` | Optional | `reported`, `not_reported`, `not_applicable` |
| `limitations_and_failure_modes` | `limitation`, `limitations` | Yes | `reported`, `partially_reported`, `not_reported`, `inferred` |
| `reproducibility_artifacts` | `reproducibility` | Optional | `reported`, `not_reported` |

> **Dynamic Scoping Rule**: When `--requested-fields` is passed to `audit-notes` or `case.json` declares `requested_fields` / `target_fields` / `paper_card_fields`, ONLY those requested slots are audited as required — preventing false missing-field errors on partial tasks.

## 3. Provenance Role & Epistemic Honesty Rules

- **`provenance_role`** (required on key points & knowledge units):
  - `author_work`: Direct experimental, theoretical, or analytical finding produced by the paper's authors.
  - `cited_prior_work`: Claim or baseline attributed to prior literature (e.g., `[12]`, `Smith et al., 2022`).
  - `inferred`: Carefully scoped synthesis inferred across reported evidence (must be explicitly flagged).
- **Digit-Transposition Guard**: Any note number that fails to appear in the anchored paragraph while sharing the exact sorted digits (length >= 2) of a source number (e.g., `41` vs `14`, `2.35` vs `2.53`) triggers `ERROR: possible_digit_transposition`.
- **Cross-Section Conflict Guard**: If Abstract and Results/Table report different values for the same metric (e.g., `92.4%` vs `89.1%`), both anchors and values MUST be documented in `uncertainty` / `contradictions[]`.

## 4. Searchable Markdown Template (`structured_notes.md`)

```markdown
---
case_id: "<case_id>"
status: "completed|partial|unverifiable"
skill: reading-structured-notes
version: "3.0"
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
