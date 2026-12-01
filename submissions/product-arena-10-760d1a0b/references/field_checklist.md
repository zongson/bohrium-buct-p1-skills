# Field Checklist (`result.json`)

Use with `/input/case.json` `output_contract` for `/app/output/result.json`.

## 1. Entities (`nodes` / `entities`)
- `id`, `label`, `type` (`researcher`/`material`/`method`/`task`/`dataset`/`metric`/`finding`), `aliases`, `evidence`.
- Text-grounded concepts only; tag `author_claim` vs. `cited_work`.

## 2. Relations (`edges` / `relations`)
- `id`, `source`, `target`, `relation` (`uses`/`compares`/`outperforms`/`supports`/`contradicts`), `direction`, `condition`, `evidence`.
- `source` & `target` must match existing node IDs (hard gate).
- Never encode co-occurrence or speculation as direct edges.

## 3. Provenance (`evidence`)
- Bind each node/edge to `source_id`, JATS `paragraph_id`, and short `quote`.
- Root DOI/title/authors = paper 1 only; check paper 2 in manifest & XML.
- Never fabricate PDF pages (`page 1`) when only JATS IDs exist.

## 4. Alignment & Conflicts
- `alignments`: canonical ID, merged aliases, `source_ids`, rationale.
- `non_merged_conflicts`: shared terms kept separate for distinct samples, models, datasets, or conditions.

## 5. Queries & Status
- `queries`: `>=3` queries with subgraph IDs, evidence, and `undetermined` relations.
- `status`: `success`/`partial`/`undetermined`/`refused`; log `unreported` data, conflicts, `change_records`.
