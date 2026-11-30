# Schema, Routing Rules & QA Checklist (`reading-pdf-parser` v4.0)

## 1. Document Structure IR (`document_structure.json`)

```json
{
  "schema_version": "reading-pdf-parser/v4",
  "source_file": "paper.pdf",
  "backend_used": "pymupdf|pdfplumber|pdftotext|text_fallback|unavailable",
  "page_count": 12,
  "quality_summary": {
    "chars_per_page": 2840.5,
    "ocr_pages_applied": [3],
    "deduped_table_blocks": 4,
    "garbled_blocks_remaining": 0,
    "tables_by_method": {"pymupdf_find_tables": 1, "booktabs_vector": 2},
    "coverage_threshold": 0.88,
    "low_coverage_page_count": 1,
    "recovered_fallback_blocks": 2,
    "page_coverage": [
      {"page": 1, "raw_non_ws_chars": 1820, "parsed_non_ws_chars": 1805, "coverage_ratio": 0.9918, "missing_line_count": 0}
    ]
  },
  "low_coverage_pages": [
    {
      "page": 4,
      "raw_non_ws_chars": 950,
      "parsed_non_ws_chars": 760,
      "coverage_ratio": 0.80,
      "missing_line_count": 2,
      "missing_lines": [
        {"text": "* Supplementary kinetic raw data are archived in Table S2.", "bbox": [50.0, 720.0, 540.0, 736.0]}
      ],
      "recovered_count": 2
    }
  ],
  "sections": [
    {"section_id": "sec_1", "level": 2, "number": "1", "title": "Introduction", "page": 1, "block_id": "p1_b04"}
  ],
  "blocks": [
    {
      "block_id": "p1_b04",
      "page": 1,
      "bbox": [54.0, 210.5, 290.0, 226.0],
      "type": "heading|paragraph|caption|equation|recovered_fallback",
      "column": 1,
      "reading_order": 4,
      "text": "1. Introduction",
      "garble_flags": [],
      "source": "native|ocr_overlay|coverage_recovery|pdftotext|text"
    },
    {
      "block_id": "p4_rec01",
      "page": 4,
      "bbox": [50.0, 720.0, 540.0, 736.0],
      "type": "recovered_fallback",
      "block_type": "recovered_fallback",
      "column": 0,
      "reading_order": 18,
      "text": "* Supplementary kinetic raw data are archived in Table S2.",
      "garble_flags": [],
      "source": "coverage_recovery",
      "needs_review": true
    }
  ],
  "tables": [
    {
      "table_id": "t_p3_1",
      "page": 3,
      "bbox": [54.0, 92.0, 540.0, 280.0],
      "continues_prev": false,
      "extraction_method": "pymupdf_find_tables|pdfplumber|booktabs_vector|whitespace_alignment",
      "headers": ["Method", "Accuracy (%)", "F1"],
      "rows": [["Baseline", "81.2", "0.80"], ["Ours", "88.7", "0.88"]],
      "markdown": "| Method | Accuracy (%) | F1 |\n| --- | --- | --- |\n| Baseline | 81.2 | 0.80 |\n| Ours | 88.7 | 0.88 |"
    }
  ],
  "equations": [
    {
      "eq_id": "eq_1",
      "page": 2,
      "bbox": [72.0, 340.0, 285.0, 368.0],
      "number": "(1)",
      "raw_text": "L = sum_i ||y_i - y_hat_i||^2 (1)",
      "latex_balanced": true
    }
  ],
  "marginalia": [
    {"page": 2, "bbox": [54.0, 24.0, 540.0, 38.0], "kind": "header|footer|page_number", "text": "Journal of Chemistry Vol. 12"}
  ],
  "garbled_provenance": [
    {"page": 3, "bbox": [52.0, 150.0, 298.0, 178.0], "original_text": "(cid:12)(cid:13)"}
  ],
  "uncertainty": []
}
```

## 2. V4 Algorithmic Thresholds & Decision Rules

1. **Page-Level Coverage Reconciliation Guard (`reconcile_page_coverage`)**:
   - Runs automatically during `parse` on every native-text page (`raw_non_ws_chars >= 40`).
   - Compares non-whitespace coverage and shingle-verified line coverage of `parsed_blocks + tables + marginalia` against raw native page text (`coverage_ratio`).
   - Any page with `coverage_ratio < 0.88` (configurable via `--coverage-threshold`) is recorded in `low_coverage_pages[]` with exact `missing_lines[]`, and (unless `--no-auto-recover` is passed) missing lines are appended as `block_type: "recovered_fallback"` with `needs_review: true`, exact `page`/`bbox`, and monotonic `reading_order`.
2. **Safer Header / Footer / Page Number Isolation**:
   - Top band `y1 <= 0.12 * H` or bottom band `y0 >= 0.88 * H`.
   - **Never filtered** if line matches a figure/table caption (`Fig.`, `Table`, `图`, `表`), equation number `(1)`, footnote marker (`1 ...`, `*`, `†`, `Note:`, `注：`, `Corresponding author`), or sentence continuation (lowercase start, trailing comma/semicolon/hyphen, or full prose sentence).
   - Isolated into `marginalia[]` ONLY if standalone page number (`PAGE_NUM_RE`) OR unprotected normalized text recurs on `>= 40%` of pages (when `page_count >= 3`).
3. **PUA / CID Garble & OCR Overlay Trigger**:
   - Private Use Area ranges: `U+E000..U+F8FF`, `U+F0000..U+FFFFD`, `U+100000..U+10FFFD`.
   - Trigger OCR overlay when native chars `< 80`, or `pua_count >= 2` (`max_pua_run >= 2` or `garble_ratio >= 0.05`), or `(cid:\d+)` count `>= 2`, or explicit `--ocr-pages`.
   - OCR lines merge ONLY when center point `(cx, cy)` does NOT fall inside any healthy native block; superseded garbled native blocks are recorded in `garbled_provenance[]`.
4. **Guarded XY-Cut Multi-Column Reading Order**:
   - Blocks with width `>= 0.62 * page_width` act as full-width dividers (`column = 0`).
   - Split into columns 1 & 2 ONLY when central gutter `>= max(12pt, 0.025 * page_width)`, BOTH sides have `>= 2` visual lines, vertical span `>= max(36pt, 0.06 * page_height)`, and vertical overlap `>= 10pt`.
5. **3-Tier Table Recovery & Atomic Deduplication**:
   - `pymupdf_find_tables` / `pdfplumber` → `booktabs_vector` → `whitespace_alignment`.
   - Suppress native body blocks overlapped by table bbox (`coverage >= 0.85`, or center inside table with `coverage >= 0.65`).
   - Flag `continues_prev: true` when a table begins near top (`y0 < 0.22 * H`) immediately after a prior page's table ending near bottom (`y1 > 0.75 * H`) with identical column count.
6. **Flexible Contract Validation (`validate_output.py`)**:
   - `--structure` is optional: validates `result.json` directly against `/input/case.json` `output_contract` (including direct PUA/CID garble detection) even when a case does not require `document_structure.json`.
