# 最小调用示例（Synthetic Example — 非正式测试答案）

> 以下为合成演示，用于说明证据原子索引与深度结构化笔记输出格式，不代表正式评测案例。

## 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/paper_indexer.py --input /input --out-dir /app/work/paper_index
python3 -B /skills/weekly-skill/scripts/note_auditor.py --index /app/work/paper_index/paper_index.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 示意输出（`/app/output/result.json` 片段）

```json
{
  "case_id": "synthetic-deep-notes",
  "status": "completed",
  "paper_card": {
    "research_question": "Does Graph Neural Network (GNN) outperform baselines on low-N catalysis datasets? [S01 p.1 ¶1]",
    "data_and_sample": "n=120 reactions, Table 1 [S02 p.2 ¶4]",
    "method_and_preconditions": "GNN under fixed 350 °C assumption [S02 p.2 ¶5]",
    "quantitative_findings": ["92.4% vs 84.1% baseline (p<0.01, Fig. 2) [S03 p.3 ¶9]"],
    "conclusions_and_limitations": ["Degrades on unseen ligand scaffolds [S03 p.3 ¶10]"]
  },
  "section_notes": [
    {"sec_id": "S01", "title": "1. Introduction", "follows_from": null, "leads_to": "S02", "summary": "...", "anchors": ["[S01 p.1 ¶1]"]}
  ],
  "knowledge_items": [
    {
      "canonical_term": "Graph Neural Network (GNN)",
      "type": "finding",
      "claim": "Achieves 92.4% accuracy (+8.3 pp over baseline)",
      "validity_conditions": "n=120, 350 °C fixed, seen ligand scaffolds",
      "evidence_anchor": "[S03 p.3 ¶9]"
    }
  ],
  "verification_boundary": {
    "machine_verifiable": ["numbers", "section_ids", "anchors"],
    "human_review_required": ["external_generalization", "unspoken_assumptions"]
  },
  "uncertainty": ["Inference latency not_reported in source"]
}
```
