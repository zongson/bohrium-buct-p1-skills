# 合成最小调用示例（仅演示接口，非正式答案）

> 以下均为**人工合成示例**，仅演示流程与四命名图格式，不冒充正式案例结果。

## 1. 合成输入（`/input/demo.md`）
```markdown
# Ni-CeO2 Study
Authors: Lin Wei, Mei Zhou | Year: 2024 | DOI: 10.1000/demo.01
## Results
[Page 3] 5% Ni-CeO2 increased CO2 conversion to 68% at 350 C (Fig. 2a) and kept 95% selectivity.
```

## 2. 三步命令
```bash
python3 -B /skills/weekly-skill/scripts/nanopub_helper.py inspect --input /input --out /app/work/source_index.json
python3 -B /skills/weekly-skill/scripts/nanopub_helper.py export --result /app/output/result.json --source /input --out-dir /app/output
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意 `/app/output/result.json`
```json
{
  "case_id": "SYNTH_01", "status": "completed",
  "pubinfo": {"curator": "nanopub-agent", "created_at": "2026-01-01"},
  "nanopublications": [{
    "claim_id": "C1", "subject": "5% Ni-CeO2", "predicate": "increases",
    "object": "CO2 conversion to 68%", "polarity": "positive", "conditions": "at 350 C",
    "evidence_quote": "5% Ni-CeO2 increased CO2 conversion to 68% at 350 C (Fig. 2a)",
    "evidence_location": "p.3, Results, P2, Fig. 2a", "evidence_type": "direct_evidence",
    "provenance": {"paper_id": "demo", "doi": "10.1000/demo.01", "title": "Ni-CeO2 Study", "authors": ["Lin Wei", "Mei Zhou"], "year": "2024"}
  }]
}
```

## 4. 示意四命名图（`/app/output/nanopubs.trig`）
```turtle
ex:np_C1_a1b2c3_Head { ex:np_C1_a1b2c3 a np:Nanopublication ; np:hasAssertion ex:np_C1_a1b2c3_assertion ; np:hasProvenance ex:np_C1_a1b2c3_provenance ; np:hasPublicationInfo ex:np_C1_a1b2c3_pubinfo . }
ex:np_C1_a1b2c3_assertion { ex:c_C1_a1b2c3 ex:subject "5% Ni-CeO2" ; ex:predicate "increases" ; ex:object "CO2 conversion to 68%" ; ex:polarity "positive" . }
ex:np_C1_a1b2c3_provenance { ex:np_C1_a1b2c3_assertion prov:wasDerivedFrom ex:src_C1_a1b2c3 ; ex:evidenceLocation "p.3, Results, P2, Fig. 2a" ; ex:evidenceType "direct_evidence" . }
ex:np_C1_a1b2c3_pubinfo { ex:np_C1_a1b2c3 pav:createdBy "nanopub-agent" ; dcterms:created "2026-01-01" . }
```
