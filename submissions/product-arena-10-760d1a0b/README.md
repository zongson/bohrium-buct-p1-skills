# Literature Knowledge Graph Skill

Lightweight Skill for grounded scientific KGs from dual-paper JATS/JSON corpora.

## Features
- **Paper Isolation**: Reads manifest, material JSONs, and XML so paper 1 metadata never leaks to paper 2.
- **Direct Export**: Writes `/app/output/result.json` per `/input/case.json`; exports `.graphml` & `.json`.
- **Precision Checks**: Hard fail (rc=1) only on bad JSON, empty graph, or dangling edges; heuristics are `ADVISORY`.
- **Conflict Alignment**: Logs alias merges and `non_merged_conflicts` across distinct samples/models/conditions.

## Dependencies
- Python 3.9+ stdlib only (no third-party packages).
- Harbor paths: `/input/case.json`, `/input/task.md`, `/app/work`, `/app/output/result.json`.

## Layout
- `SKILL.md` — Entrypoint, 3-step workflow, iron rules.
- `scripts/kg_helper.py` — Helper (`inspect`, `export`, `--self-test`).
- `scripts/verify_contract.py` — Contract validator.
- `references/field_checklist.md` — Field checklist.
- `examples/minimal_example.md` — Synthetic example.
- `GITHUB_URL.txt` — Public GitHub link.

## Usage
```bash
python3 scripts/kg_helper.py inspect --input-dir /input
# Write /app/output/result.json per /input/case.json
python3 scripts/kg_helper.py export --result /app/output/result.json --input-dir /input --out-dir /app/output
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Self-Test
```bash
python3 -B scripts/kg_helper.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## Limitations & Reuse
- Uses JATS `paragraph_id`; never fabricates PDF pages or infers absent images/supplements/raw data.
- Reports missing inputs, unanswerable queries, and conflicts via `status` & `non_merged_conflicts`.
- Reusable on any multi-paper corpus; `.graphml` opens in Gephi, Cytoscape, or NetworkX.
