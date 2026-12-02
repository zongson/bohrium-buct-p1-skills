# 最小调用示例（Synthetic Example）

> **声明**：虚构合成示例，仅演示接口与流程，**非正式案例或预制答案**。

## 1. 合成输入（`/input/demo_paper.md`）
```markdown
# 1. Intro
Evaluate Ni-Fe layered double hydroxide (LDH) at 60 °C alkaline water splitting.
# 2. Methods
1.0 M KOH (n=6) vs IrO2 (Table 1); >48 h durability not tested.
# 3. Results & Limits
At 100 mA/cm2, LDH got 245 ± 8 mV (Fig. 2, p<0.01) vs IrO2 310 mV (60 °C KOH only).
```

## 2. 三步调用
```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py outline --input /input --out /app/work/outline.json
# Agent 依 case.json、outline.json 与原文写 /app/output/result.json 与 structured_notes.md
python3 -B /skills/weekly-skill/scripts/notes_helper.py audit --outline /app/work/outline.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（`/app/output/result.json` 片段）
```json
{
  "case_id": "demo-001",
  "status": "completed",
  "paper_card": {
    "research_question": "Ni-Fe LDH 60 °C 析氧活性 [S01/para 1]",
    "data_materials": "n=6, 1.0 M KOH vs IrO2 [S02/Table 1]",
    "method_conditions": "100 mA/cm2, 60 °C, 1.0 M KOH [S02-S03]",
    "key_findings": "245 ± 8 mV (p<0.01) vs 310 mV [S03/Fig. 2]",
    "conclusions_limitations": "限 60 °C KOH; >48 h not_reported [S02]"
  },
  "section_notes": [
    {"sec_id": "S01", "title": "1. Intro", "anchor": "S01/para 1"},
    {"sec_id": "S02", "title": "2. Methods", "anchor": "S02/Table 1"},
    {"sec_id": "S03", "title": "3. Results & Limits", "anchor": "S03/Fig. 2"}
  ],
  "knowledge_items": [{"term": "Layered Double Hydroxide (LDH)", "aliases": ["Ni-Fe LDH"], "anchor": "S01, S03"}],
  "uncertainties": [{"item": ">48 h durability", "flag": "not_reported", "anchor": "S02"}]
}
```
同步生成的 `/app/output/structured_notes.md` 与上述字段及锚点一致。
