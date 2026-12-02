# 最小调用示例（Synthetic Example — 非正式测试答案）

> 以下为合成演示，用于说明接口、锚点格式与结构化笔记输出，不冒充正式案例结果。

## 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py outline --input /input --out /app/work/outline.json --indexed-md /app/work/indexed_paper.md
python3 -B /skills/weekly-skill/scripts/notes_helper.py audit --outline /app/work/outline.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 示意输出（`/app/output/result.json` 片段）

```json
{
  "case_id": "synthetic-notes-demo",
  "status": "completed",
  "paper_card": {
    "research_question": "Can Graph Neural Network (GNN) improve catalyst yield prediction under low-data regimes? [S01 p.1 ¶2]",
    "data": "120 catalyst reactions, 5-fold CV [S02 p.2 ¶5]",
    "method_and_preconditions": "GNN compared against Random Forest baseline; assumes 350 °C fixed temperature [S02 p.2 ¶6]",
    "key_findings": ["Yield accuracy 92.4% vs 84.1% baseline (p<0.01, Table 1, Fig. 2) [S03 p.4 ¶11]"],
    "limitations": ["Degrades under low-light/unseen ligand scaffolds [S04 p.5 ¶14]"]
  },
  "section_notes": [
    {"sec_id": "S01", "title": "1. Introduction", "summary": "...", "anchors": ["[S01 p.1 ¶1]"], "leads_to": "S02"}
  ],
  "knowledge_items": [
    {"term": "Graph Neural Network (GNN)", "type": "method", "statement": "...", "anchor": "[S01 p.1 ¶2]"}
  ],
  "verification_boundary": {
    "machine_verifiable": ["numbers", "anchors", "section_order"],
    "human_review_required": ["external_validity", "unspoken_assumptions"]
  },
  "uncertainty": ["Training runtime not_reported in source"]
}
```
