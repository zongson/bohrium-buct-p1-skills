# Schema, Routing Rules & QA Checklist (`reading-pdf-parser` v5.0)

## 1. Document Structure IR (`document_structure.json`)

```json
{
  "schema_version": "reading-pdf-parser/v5",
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
  "layout_quality_report": "/app/output/layout_quality_report.md",
  "layout_quality": {
    "schema_version": "reading-pdf-parser/layout-quality/v5",
    "severity_policy": "All layout anomalies are ADVISORY_WARN and do not change parse exit status.",
    "pages": [
      {
        "page": 1, "page_width_pt": 595.0, "page_height_pt": 842.0,
        "coverage_status": "checked_pre_recovery", "coverage_ratio": 0.9918,
        "raw_non_ws_chars": 1820, "parsed_non_ws_chars": 1805, "missing_line_count": 0,
        "geometry_source": "pymupdf_spans|pdfplumber_chars|unavailable",
        "font_size_min_pt": 7.0, "font_size_median_pt": 10.0, "font_size_max_pt": 18.0,
        "text_bbox_overflow_count": 0, "malformed_text_bbox_count": 0,
        "extreme_font_size_count": 0, "missing_glyph_risk": false
      }
    ],
    "continuation_pairs": [
      {
        "pair_id": "table_pair_1", "previous_table_id": "t_p3_1", "previous_page": 3,
        "continuation_table_id": "t_p4_1", "continuation_page": 4,
        "status": "candidate_requires_review", "auto_merged": false,
        "evidence": {"adjacent_pages": true, "column_count_match": true, "previous_near_bottom": true, "current_near_top": true, "header_jaccard": 1.0, "explicit_continues_prev": true}
      }
    ],
    "unpaired_continuation_tables": [],
    "equation_index": [{"eq_id": "eq_1", "page": 2, "number": "(1)", "bbox": [72.0, 340.0, 285.0, 368.0], "latex_balanced": true}],
    "formula_page_index": {"2": ["eq_1"]},
    "anomalies": [{"severity": "ADVISORY_WARN", "category": "text_bbox_page_overflow", "page": 4, "bbox": [50.0, 100.0, 600.0, 114.0], "overflow_pt": 5.0}],
    "limitations": []
  },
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

## 3. V5 One-Step Layout Quality Report

Every successful `parse` invocation writes `layout_quality_report.md` beside `--out-md`, or to explicit `--layout-report`. The IR also embeds the same data in `layout_quality` and records `layout_quality_report` as its path.

1. **Every-page coverage table**:
   - Native-text pages inherit the V4 pre-recovery reconciliation result. `coverage_status="checked_pre_recovery"` prevents the automatically appended fallback lines from hiding the original gap.
   - Sparse, image-only, or OCR-routed pages without sufficient native text use `coverage_status="not_applicable_sparse_or_no_native_text"` and `coverage_ratio=null`; they are never reported as artificial 0% coverage.
2. **Continuation pairs**:
   - Required signals: adjacent physical pages, identical nonzero column count, previous bbox bottom >75% of its page height, current bbox top <22% of its page height.
   - Each pair records both table IDs/pages, header Jaccard, original `continues_prev`, `status="candidate_requires_review"`, and `auto_merged=false`.
   - Original flags without a conservative match appear in `unpaired_continuation_tables[]`. No pair is semantic proof and no cells/rows are changed by the reporter.
3. **Formula/page index**:
   - `equation_index[]` contains equation ID, physical PDF page, printed number, bbox, and LaTeX balance; `formula_page_index` groups IDs by page. It is an index, not a claim of mathematical understanding.
4. **Non-multimodal geometric/font signals**:
   - `text_bbox_page_overflow`: backend-observed non-whitespace text exceeds its page rectangle by >2 pt. The tolerance absorbs minor font-metric excursions; intentional bleed remains a review decision.
   - `malformed_text_bbox`: non-finite, inverted, or incomplete backend coordinates; synthetic fallback bboxes are excluded.
   - `extreme_font_size_risk`: size <4 pt, or size >max(36 pt, 4× page median) below the top 20% of a page with at least 8 sized items. Ordinary titles and 7 pt footnotes are intentionally quiet.
   - `missing_glyph_or_broken_tounicode_risk`: strong PUA/CID signal from the V4 detector or any U+FFFD. Normal CJK, Greek, math symbols, and font names alone do not trigger it.
   - Detailed anomalies are capped at 200; per-page counts still include all detections. Every anomaly has `severity="ADVISORY_WARN"` and does not change parse rc=0.
5. **Backend limits**: PyMuPDF supplies span geometry/font/size; pdfplumber supplies character geometry/font/size. `pdftotext`-only and plain-text fallbacks report geometry `unavailable` rather than treating synthetic coordinates as measured evidence.
