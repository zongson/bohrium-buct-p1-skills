---
name: literature-knowledge-graph
description: Build evidence-grounded multi-paper scientific KGs from dual-paper JATS/JSON corpora with paper isolation, alias alignment, conflict logging, and queries.
---

# Literature Knowledge Graph Construction

## Trigger & Scope
Use for multi-paper scientific KG tasks under `/input/`:
- Extract grounded entities, directed relations, and evidence.
- Align cross-paper aliases; log non-merged conflicts.
- Run graph queries and export readable KG files.
Never fabricate missing data or submit pre-authored answers.

## 3-Step Workflow

### Step 1 — Inspect Paper Boundaries
1. Read `/input/case.json` (`case_id`, `output_contract`) and `/input/task.md`.
2. Run boundary inspection first:
   ```bash
   python3 /skills/weekly-skill/scripts/kg_helper.py inspect --input-dir /input
   ```
3. Lock each paper's `source_id`, DOI, title, authors, hash, license, and JATS `paragraph_id` range from manifest, material JSONs, and XML.
4. Put scratch notes under `/app/work`.

### Step 2 — Write `/app/output/result.json` Directly
Use `references/field_checklist.md` to write `/app/output/result.json`:
- Include `case_id` and every `output_contract` key.
- Keep both papers in one graph; bind each node/edge to `source_id`, JATS `paragraph_id`, `quote`, direction, conditions, and author vs. cited claim.
- Log alias merges and `non_merged_conflicts` for distinct objects sharing terms.
- Run `>=3` queries with subgraph IDs, evidence, and `undetermined` relations.
- Report `status` (`success`/`partial`/`undetermined`/`refused`), unreported items, conflicts, and change records.
- Save a valid partial `result.json` early (64 req / 900s / 16384 tokens).

### Step 3 — Export KG & Final Gates
1. Export `knowledge_graph.graphml` & `knowledge_graph.json`:
   ```bash
   python3 /skills/weekly-skill/scripts/kg_helper.py export --result /app/output/result.json --input-dir /input --out-dir /app/output
   ```
   Fix `hard_errors` (rc=1); inspect `ADVISORY` notes.
2. Run the Harbor contract gate:
   ```bash
   python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## Iron Rules
1. **Paper boundary**: Root DOI/title/authors = paper 1 only; never copy to paper 2. Two formats of one paper != cross-paper evidence.
2. **JATS IDs only**: Use JATS `paragraph_id` (`p1`); never label `page 1` as a PDF page.
3. **Zero fabrication**: Math is linearized; images, supplements, raw data absent — never infer values.
4. **No forced merging**: Shared terms != identical samples/models/datasets/conditions; keep results separate.
5. **Grounded edges**: Never treat co-occurrence, citations, or speculation as direct edges.

## Resources
- `scripts/kg_helper.py` — Inspector, exporter, checker.
- `scripts/verify_contract.py` — Contract validator.
- `references/field_checklist.md` — Field checklist.
- `examples/minimal_example.md` — Synthetic example.
