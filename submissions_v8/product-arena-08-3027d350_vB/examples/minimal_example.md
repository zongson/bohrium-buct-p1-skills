# 最小调用示例（Synthetic Example — 非正式测试答案）

> 以下为合成演示，仅用于说明调用流程与输出结构，不代表正式评测案例。

## 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/layout_engine.py --input /input --out-dir /app/work/reconstructed
python3 -B /skills/weekly-skill/scripts/post_audit.py --result /app/output/result.json --index /app/work/reconstructed/structure_index.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 示意输出（`/app/output/result.json` 片段）

```json
{
  "case_id": "synthetic-xycut-demo",
  "status": "completed",
  "sections": [
    {"level": 1, "title": "1. Introduction", "anchor": "[p.1 b.3]"},
    {"level": 2, "title": "1.1 Problem Formulation", "anchor": "[p.2 b.1]"}
  ],
  "tables": [
    {
      "merged_id": "MT.1",
      "caption": "Table 1. Benchmark comparison across datasets [p.3 b.5]",
      "pages": [3, 4],
      "anchors": ["[p.3 t.1]", "[p.4 t.1]"],
      "rows": [{"page": 3, "cells": ["Method", "F1"]}, {"page": 4, "cells": ["Ours", "0.94"]}]
    }
  ],
  "equations": [{"anchor": "[p.2 eq.1]", "text": "L = L_{ce} + λ L_{reg} (1)"}],
  "uncertainty": []
}
```
