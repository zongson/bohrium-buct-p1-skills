# Minimal Invocation Example — Reading-01 (`reading-pdf-parser` v3.0)

> **示例 — 非正式评测答案（Synthetic Example — NOT an Official Evaluation Answer）**：以下为用于演示 V3 接口、命令参数与输出契约的最小合成样例，不代表任何正式评测案例答案。

## 1. Synthetic Input (`/input/case.json`)

```json
{
  "case_id": "demo-reading01-v3",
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

## 2. V3 Invocation Steps

```bash
# Step 1: Probe runtime backends & per-page health
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py probe \
  --input /input/demo_2col_booktabs.pdf \
  --out /app/work/probe.json

# Step 2: Parse with auto OCR routing (or explicit --ocr-pages for mixed/degraded pages)
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/demo_2col_booktabs.pdf \
  --mode auto \
  --ocr-pages 3 \
  --out-json /app/output/document_structure.json \
  --out-md /app/output/parsed_document.md

# Step 3: Render suspect page(s) to PNG for visual table/formula verification
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
  --input /input/demo_2col_booktabs.pdf \
  --pages 1,3 \
  --dpi 180 \
  --out-dir /app/work/pages

# Step 4: Dual deterministic verification
python3 /skills/weekly-skill/scripts/validate_output.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --structure /app/output/document_structure.json \
  --report /app/work/audit_report.json

python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 3. Illustrative Output (`/app/output/result.json` — 示例 — 非正式评测答案)

```json
{
  "case_id": "demo-reading01-v3",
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
    {"action": "ocr_overlay", "page": 3, "reason": "pua_cid_garbled_region_replaced_with_provenance"}
  ]
}
```
