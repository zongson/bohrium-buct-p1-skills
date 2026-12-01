# Minimal Two-Paper Example (Synthetic Only)

> Synthetic illustration only — NOT an official case or answer.

## 1. Synthetic `/input/`
- `case.json`: `case_id: "demo-01"` + `output_contract`.
- `corpus-manifest.json`: `pa` (`10/a`), `pb` (`10/b`).
- `primary-material.json` (`pa`, `p1`): `"NiFe-LDH (NFL): 91% FE in 1 M KOH."`
- `secondary-material.json` (`pb`, `p1`) + XML: `"NiFe-LDH nanosheets: 78% FE in 0.1 M KOH."`

## 2. Commands
```bash
python3 scripts/kg_helper.py inspect --input-dir /input
python3 scripts/kg_helper.py export --result /app/output/result.json --input-dir /input --out-dir /app/output
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. Illustrative `result.json`
```json
{
  "case_id": "demo-01", "status": "success",
  "sources": [{"source_id": "pa", "doi": "10/a"}, {"source_id": "pb", "doi": "10/b"}],
  "nodes": [
    {"id": "fe", "label": "FE", "type": "metric", "evidence": [{"source_id": "pa", "paragraph_id": "p1", "quote": "91% FE"}]},
    {"id": "na", "label": "NiFe-LDH(A)", "aliases": ["NFL"], "evidence": [{"source_id": "pa", "paragraph_id": "p1", "quote": "NiFe-LDH (NFL)"}]},
    {"id": "nb", "label": "NiFe-LDH(B)", "evidence": [{"source_id": "pb", "paragraph_id": "p1", "quote": "NiFe-LDH nanosheets"}]}
  ],
  "edges": [
    {"id": "e1", "source": "na", "target": "fe", "relation": "achieves", "condition": "1 M KOH"},
    {"id": "e2", "source": "nb", "target": "fe", "relation": "achieves", "condition": "0.1 M KOH"}
  ],
  "alignments": [{"id": "na", "aliases": ["NFL"], "rationale": "Abbrev. in p1."}],
  "non_merged_conflicts": [{"ids": ["na", "nb"], "reason": "Distinct KOH & morphology."}],
  "queries": [
    {"id": "q1", "q": "Equal-KOH winner?", "nodes": ["na", "nb"], "undetermined": ["KOH differs."]},
    {"id": "q2", "q": "Shared metric?", "nodes": ["fe"], "edges": ["e1", "e2"]},
    {"id": "q3", "q": "Raw curves?", "nodes": [], "undetermined": ["Absent."]}
  ]
}
```
