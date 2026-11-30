# Minimal Invocation Example — Reading-01 (`reading-pdf-parser` v5.0)

> **示例 — 非正式评测答案（Synthetic Example — NOT an Official Evaluation Answer）**：以下演示 V5 三步流程、逐页覆盖率、一步 `layout_quality_report.md`（续表配对、公式页码索引与几何风险）及可选 `--structure` 校验，不代表任何正式评测案例答案。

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

# Step 2: Parse with coverage recovery + one-step layout quality report
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/demo_2col_booktabs.pdf \
  --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md \
  --layout-report /app/output/layout_quality_report.md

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

*(When a case specifies custom parsed fields in `output_contract` without requiring `document_structure.json`, omit `--structure`: `python3 -B /skills/weekly-skill/scripts/validate_output.py --case /input/case.json --result /app/output/result.json`. If `--layout-report` is omitted, parse defaults to `layout_quality_report.md` beside `--out-md`.)*

## 3. Illustrative `layout_quality_report.md` Fragment（示例 — 非正式评测答案）

```markdown
## 1. Per-page coverage and geometry
| Page | Coverage | Raw non-ws | Parsed non-ws | Missing lines | Page size (pt) | Geometry source | BBox overflow | Extreme sizes | Glyph risk |
| 1 | 99.18% | 1820 | 1805 | 0 | 595.0×842.0 | pymupdf_spans | 0 | 0 | no |
| 3 | not_applicable_sparse_or_no_native_text | 12 | n/a | n/a | 595.0×842.0 | pymupdf_spans | 0 | 0 | no |

## 2. Cross-page continuation-table pairs
| table_pair_1 | t_p1_1 / p1 | t_p2_1 / p2 | 1.0000 | true | candidate_requires_review |

## 3. Formula and page index
| eq_1 | 1 | (1) | `[72.0, 310.0, 280.0, 336.0]` | True |
```

几何项均为 `ADVISORY_WARN`，parse 默认 rc=0；续表候选不自动合并。完整 Schema 和阈值见 `references/schema_and_rules.md`。

## 4. Illustrative Output (`/app/output/result.json` — 示例 — 非正式评测答案)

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
