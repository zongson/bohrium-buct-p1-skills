# Schema, Routing Rules & QA Checklist (`reading-pdf-parser` v3.0)

## 1. Document Structure IR (`document_structure.json`)

```json
{
  "schema_version": "reading-pdf-parser/v3",
  "source_file": "paper.pdf",
  "backend_used": "pymupdf|pdfplumber|pdftotext|text_fallback|unavailable",
  "page_count": 12,
  "quality_summary": {
    "chars_per_page": 2840.5,
    "ocr_pages_applied": [3],
    "deduped_table_blocks": 4,
    "garbled_blocks_remaining": 0,
    "tables_by_method": {"pymupdf_find_tables": 1, "booktabs_vector": 2}
  },
  "sections": [
    {"section_id": "sec_1", "level": 2, "number": "1", "title": "Introduction", "page": 1, "block_id": "p1_b04"}
  ],
  "blocks": [
    {
      "block_id": "p1_b04",
      "page": 1,
      "bbox": [54.0, 210.5, 290.0, 226.0],
      "type": "heading|paragraph|caption|equation",
      "column": 1,
      "reading_order": 4,
      "text": "1. Introduction",
      "garble_flags": [],
      "source": "native|ocr_overlay|pdftotext|text"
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

## 2. V3 Algorithmic Thresholds & Decision Rules

1. **PUA / CID Garble Trigger**:
   - Private Use Area ranges: `U+E000..U+F8FF`, `U+F0000..U+FFFFD`, `U+100000..U+10FFFD`.
   - Flag `pua_cid_garbled` & trigger OCR overlay when `pua_count >= 2` and (`max_pua_run >= 2` or `garble_ratio >= 0.05`), OR when `(cid:\d+)` count `>= 2`.
2. **Scanned / Sparse Page Trigger**:
   - Native printable characters `< 80` on a page → routed to selective OCR overlay under `--mode auto` (or explicitly via `--ocr-pages`).
   - OCR lines are merged ONLY when their center point `(cx, cy)` does NOT fall inside any healthy native block; superseded garbled native blocks are recorded in `garbled_provenance[]`.
3. **Guarded XY-Cut Multi-Column Reading Order**:
   - Blocks with width `>= 0.62 * page_width` act as full-width horizontal dividers (`column = 0`).
   - Within each vertical band, search for a central vertical gutter in `[0.30, 0.70] * page_width` with `gap >= max(12pt, 0.025 * page_width)`.
   - **Sparse Two-Column Guard**: split into columns 1 & 2 ONLY when BOTH sides have `>= 2` visual lines, vertical span `>= max(36pt, 0.06 * page_height)`, and vertical overlap `>= 10pt`. Otherwise keep standard top-to-bottom left-to-right order.
4. **Open / Booktabs Vector & Whitespace Table Recovery**:
   - Tier 1: `fitz.find_tables()` / `pdfplumber`.
   - Tier 2 (`booktabs_vector`): group 2–3 horizontally aligned vector rules (width `>= 0.25 * page_width`, X-extent tolerance `<= 24pt`) and partition enclosed words into rows/columns via Y-center and X-gap projection (`mid_rule_y` separates headers from body).
   - Tier 3 (`whitespace_alignment`): detect `>= 3` consecutive rows outside existing tables having consistent wide X-gaps (`>= 18pt`) across `>= 2` columns.
   - **Atomic Deduplication**: suppress native body blocks whose coverage by any table bbox is `>= 0.85` (or center inside table bbox with coverage `>= 0.65`).
   - **Cross-Page Continuation**: flag `continues_prev: true` when a table begins near top (`y0 < 0.22 * H`) immediately after a prior page's table ending near bottom (`y1 > 0.75 * H`) with identical column count.
5. **Header / Footer / Page Number Isolation**:
   - Top band `y1 <= 0.12 * H` or bottom band `y0 >= 0.88 * H`.
   - Isolate into `marginalia[]` if standalone page number OR normalized text recurs on `>= 40%` of pages (when `page_count >= 3`).
6. **Heading Hierarchy Monotonicity**:
   - Numbered headings (`1.`, `1.1`, `I.`, `Appendix A`) and standard academic section headings (`Abstract`, `Introduction`, `References`, `摘要`, `参考文献`) map to L2–L6 clamped so `next_level <= prev_level + 1`.
