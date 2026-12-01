# 最小调用示例（SYNTHETIC EXAMPLE — 非正式案例）

> 合成示意，仅演示接口，非正式测试案例与答案。

## 1. 版面提取
```bash
python -B scripts/pdf_helper.py extract --input /app/work/demo/synth.pdf --out-dir /app/work/pdf_parsed
```

## 2. `reading_order.md` 示意
```markdown
# synth.pdf
- backend: `pymupdf` | pages: 2 | status: `partial`

## Page 1 (`two_column` | `ok`)
<!-- [HEADER p.1] Synthetic Journal Vol. 1 -->
[p.1 b.1] Layout-Aware Scientific PDF Parsing
[p.1 b.2] Abstract — Evaluates column order (α = 0.05, Eq. 1).
[p.1 t.1]
| Method | F1 (%) |
| --- | --- |
| Baseline | 81.2 |
| LayoutSort | 94.6 |

## Page 2 (`single_column` | `partial`)
> [DIAGNOSTIC] flags=['scan_suspected'] png=/app/work/pdf_parsed/pages_png/page_002.png
```

## 3. `/app/output/result.json` 示意
```json
{
  "case_id": "synth-demo-01",
  "status": "partial",
  "title": {"text": "Layout-Aware Scientific PDF Parsing", "anchor": "[p.1 b.1]"},
  "tables": [{"id": "Table 1", "anchor": "[p.1 t.1]", "rows": [["Method", "F1 (%)"], ["LayoutSort", "94.6"]]}],
  "uncertainty": ["Page 2 scan_suspected; PNG: /app/work/pdf_parsed/pages_png/page_002.png"]
}
```

## 4. 核验
```bash
python -B scripts/pdf_helper.py audit --result /app/output/result.json --parsed /app/work/pdf_parsed/pages.json
python -B scripts/verify_contract.py /input/case.json /app/output/result.json
```
