# Reading-01 V5：Minimal PDF Parsing Invocation Example

> **示例 — 非正式评测答案（Synthetic Example — NOT an Official Evaluation Answer）**：以下为用于演示 V5 三步契约优先流程、逐页覆盖率对账与可选 `--structure` 校验的最小合成样例，不代表任何正式评测案例答案。

## 1. Synthetic Input (`/input/case.json`)

```json
{
  "case_id": "demo-reading01-v5",
  "input_files": ["demo_2col_booktabs.pdf"],
  "output_contract": {
    "type": "object",
    "required": ["case_id", "status", "sections", "tables", "equations", "sources", "uncertainty", "change_records"],
    "properties": {
      "status": {"type": "string", "enum": ["completed", "partial", "unverifiable", "refused"]}
    }
  }
}
```

## 2. V5 Three-Step Invocation

```bash
# Step 1: Probe runtime backends & per-page health
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py probe \
  --input /input/demo_2col_booktabs.pdf \
  --out /app/work/probe.json

# Step 2: Parse with auto OCR routing, safer marginalia filter & page coverage reconciliation
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/demo_2col_booktabs.pdf \
  --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md
# 同一命令默认额外生成 /app/work/layout_quality_report.md；
# 含逐页覆盖、低覆盖、跨页表和公式/字体/几何异常。

# Step 2b: Render ONLY flagged suspect pages (low_coverage_pages / continues_prev / OCR pages)
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
  --input /input/demo_2col_booktabs.pdf \
  --pages 3 \
  --dpi 180 \
  --out-dir /app/work/pages

# Step 3: Dual deterministic verification (--structure optional)
python3 -B /skills/weekly-skill/scripts/validate_output.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --structure /app/work/document_structure.json \
  --report /app/work/audit_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

*(When a case specifies custom parsed fields in `output_contract` without requiring `document_structure.json`, omit `--structure`: `python3 -B /skills/weekly-skill/scripts/validate_output.py --case /input/case.json --result /app/output/result.json`.)*

## 3. Illustrative Output (`/app/output/result.json` — 示例 — 非正式评测答案)

```json
{
  "case_id": "demo-reading01-v5",
  "status": "completed",
  "sections": [
    {"section_id": "sec_1", "level": 2, "number": "1", "title": "Introduction", "page": 1, "block_id": "p1_b02"}
  ],
  "tables": [
    {
      "table_id": "t_p1_1",
      "page": 1,
      "bbox": [60.0, 198.0, 520.0, 287.0],
      "extraction_method": "booktabs_vector",
      "headers": ["Catalyst", "Yield (%)", "TOF (h^-1)"],
      "rows": [["Pt/C", "84.2", "12.1"], ["Ru/TiO2", "91.6", "18.4"]],
      "continues_prev": false
    }
  ],
  "equations": [
    {"eq_id": "eq_1", "page": 1, "bbox": [72.0, 310.0, 280.0, 336.0], "number": "(1)", "raw_text": "k = A * exp(-E_a / (R*T)) (1)", "latex_balanced": true}
  ],
  "sources": [{"file": "demo_2col_booktabs.pdf", "pages_parsed": [1, 2, 3], "backend": "pymupdf", "ocr_pages": [3]}],
  "uncertainty": [],
  "change_records": [
    {"action": "isolated_header", "page": 1, "reason": "top_band_running_header"},
    {"action": "coverage_verified", "page": 3, "reason": "visually_confirmed_recovered_fallback_footnote_via_render"}
  ]
}
```
