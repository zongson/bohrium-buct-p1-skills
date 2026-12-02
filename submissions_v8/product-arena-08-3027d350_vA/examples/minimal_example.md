# 最小调用示例（Synthetic Example — 非正式测试答案）

> 以下为合成演示，用于说明接口与完整流程，不代表正式评测案例。

## 输入目录示意

```text
/input/
  case.json        # 包含 case_id 与 output_contract
  task.md          # 任务说明
  demo_paper.pdf   # 双栏科研论文 PDF（含表 1、公式 (1) 与第 3 页扫描页）
```

## 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/pdf_helper.py extract --input /input --out-dir /app/work/pdf_parsed
python3 -B /skills/weekly-skill/scripts/pdf_helper.py audit --result /app/output/result.json --parsed /app/work/pdf_parsed/pages.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 示意输出（`/app/output/result.json` 片段）

```json
{
  "case_id": "synthetic-pdf-demo",
  "status": "partial",
  "document": {
    "title": "Sample Two-Column Catalysis Study [p.1 b.1]",
    "sections": [
      {"level": 1, "heading": "1. Introduction", "anchor": "[p.1 b.4]", "summary": "..."}
    ],
    "tables": [
      {"table_id": "Table 1", "anchor": "[p.2 t.1]", "likely_continuation": false, "rows": [["Catalyst", "Yield (%)"], ["Cat-A", "92.4"]]}
    ],
    "equations": [
      {"eq_id": "(1)", "anchor": "[p.2 eq.1]", "text": "k = A exp(-E_{a}/RT) (1)"}
    ]
  },
  "uncertainty": [
    {"page": 3, "issue": "scan_suspected", "png_path": "/app/work/pdf_parsed/pages_png/page_003.png", "note": "无文字层，需视觉/人工复核"}
  ]
}
```
