#!/usr/bin/env python3
"""Zero-dependency multi-backend scientific PDF parser toolkit (V5) for Reading-01.

Synthesizes production patterns from opendatalab/MinerU, docling-project/docling,
datalab-to/marker, and pymupdf/pymupdf4llm into a pure-stdlib + optional-backend CLI:
  - probe: inspect runtime backends, encryption, per-page text health & OCR routing
  - parse: XY-Cut with sparse-2-col guard, safer header/footer filter (protects footnotes,
           captions, equations & sentence continuations), booktabs/whitespace table recovery,
           internal-text deduplication, selective OCR overlay, page-level coverage
           reconciliation & missing-line auto-recovery, formula/heading tree, plus an
           automatic layout_quality_report.md with continuation pairs and geometric risks
  - render: render suspect pages to PNG for visual verification via pdftoppm or fitz
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\u0002": "-",
    "\u00a0": " ",
}
CID_RE = re.compile(r"\(cid:\d+\)")
PAGE_NUM_RE = re.compile(r"^(?:page\s*)?[-–—]?\s*\d{1,4}\s*[-–—]?$", re.IGNORECASE)
HEADING_NUM_RE = re.compile(
    r"^(\d+(?:\.\d+){0,3}\.?|[IVX]+\.|Appendix\s+[A-Z]|摘要|引言|结论|参考文献|Abstract|Introduction|Conclusion|References)\s*(.*)$",
    re.IGNORECASE,
)
STRICT_NUMBERED_HEADING_RE = re.compile(r"^(\d+(?:\.\d+){0,3}\.?|[IVX]+\.|Appendix\s+[A-Z])\s+(.+)$")
NAMED_SECTION_RE = re.compile(
    r"^(Abstract|Introduction|Background|Methods|Methodology|Experiments|Results|Discussion|Conclusion|Conclusions|Acknowledgments?|References|摘要|引言|方法|实验|结果|讨论|结论|致谢|参考文献)$",
    re.IGNORECASE,
)
EQ_NUM_RE = re.compile(r"\((?:Eq\.?\s*)?(\d+(?:\.\d+)?)\)\s*$")
CAPTION_RE = re.compile(r"^(?:Fig(?:ure)?\.?|Table|Scheme|图|表)\s*[S]?\d+", re.IGNORECASE)
FOOTNOTE_MARKER_RE = re.compile(
    r"^(?:[*†‡§¶]\s*\S{2,}|[¹²³⁴⁵⁶⁷⁸⁹]\s*\S{2,}|\d{1,2}[.)]\s+[A-Za-z\u4e00-\u9fff]{2,}|"
    r"\d{1,2}\s+[A-Za-z\u4e00-\u9fff]{3,}|\[\d{1,3}\]\s+\S{2,}|"
    r"(?:Notes?|Footnotes?|Corresponding\s+author|E-?mail)\s*[:：]|注\s*[:：])",
    re.IGNORECASE,
)


def parse_page_spec(spec: str | None, max_page: int | None = None) -> set[int]:
    """Parse page specifications like '1,3-5,8' into a 1-indexed set of page numbers."""
    pages: set[int] = set()
    if not spec:
        return pages
    for part in str(spec).split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            pieces = token.split("-", 1)
            if pieces[0].strip().isdigit() and pieces[1].strip().isdigit():
                lo, hi = int(pieces[0].strip()), int(pieces[1].strip())
                if lo > hi:
                    lo, hi = hi, lo
                for p in range(max(1, lo), hi + 1):
                    if max_page is None or p <= max_page:
                        pages.add(p)
        elif token.isdigit():
            p = int(token)
            if p >= 1 and (max_page is None or p <= max_page):
                pages.add(p)
    return pages


def detect_backends() -> dict[str, bool]:
    """Detect preinstalled Python PDF/OCR libraries and system CLI tools."""
    caps: dict[str, bool] = {}
    for mod in ("fitz", "pdfplumber", "pypdf", "pytesseract"):
        try:
            __import__(mod)
            caps[mod] = True
        except Exception:
            caps[mod] = False
    for exe in ("pdftotext", "pdftoppm", "tesseract"):
        caps[exe] = shutil.which(exe) is not None
    return caps


def clean_ligatures(text: str) -> str:
    """Normalize common PDF ligatures/control chars and conservatively de-hyphenate line wraps."""
    for k, v in LIGATURES.items():
        text = text.replace(k, v)
    return re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", text)


def pua_cid_stats(text: str) -> dict[str, Any]:
    """Detect broken ToUnicode CMap artifacts via Private Use Area runs and (cid:N) tokens."""
    total = max(1, len(text))
    pua = 0
    max_run = 0
    cur_run = 0
    for ch in text:
        cp = ord(ch)
        if (0xE000 <= cp <= 0xF8FF) or (0xF0000 <= cp <= 0xFFFFD) or (0x100000 <= cp <= 0x10FFFD):
            pua += 1
            cur_run += 1
            max_run = max(max_run, cur_run)
        else:
            cur_run = 0
    cids = len(CID_RE.findall(text))
    ratio = (pua + cids * 4) / total
    garbled = (pua >= 2 and (max_run >= 2 or ratio >= 0.05)) or (cids >= 2)
    return {
        "pua_count": pua,
        "max_pua_run": max_run,
        "cid_count": cids,
        "garble_ratio": round(ratio, 4),
        "garbled": garbled,
    }


def _block_line_count(blk: dict[str, Any]) -> int:
    """Estimate number of visual text lines inside a block."""
    txt = str(blk.get("text", "")).strip()
    explicit_lines = len([ln for ln in txt.splitlines() if ln.strip()])
    if explicit_lines >= 2:
        return explicit_lines
    h = float(blk["bbox"][3]) - float(blk["bbox"][1])
    if h >= 28.0 and len(txt) >= 45:
        return max(2, int(round(h / 14.0)))
    return max(1, explicit_lines)


def _passes_sparse_two_column_guard(
    left: list[dict[str, Any]],
    right: list[dict[str, Any]],
    gap: float,
    page_w: float,
    page_h: float,
) -> bool:
    """Guard against misclassifying centered titles or sparse side-by-side phrases as 2-column.

    Requires BOTH columns to have:
      1. Multiple visual lines (>= 2 lines on each side)
      2. Sufficient vertical span (>= max(36pt, 0.06 * page_h))
      3. Clear central vertical gutter (>= max(12pt, 0.025 * page_w))
      4. Vertical co-existence (left and right columns overlap vertically)
    """
    if not left or not right:
        return False
    if gap < max(12.0, 0.025 * page_w):
        return False

    left_lines = sum(_block_line_count(b) for b in left)
    right_lines = sum(_block_line_count(b) for b in right)
    if left_lines < 2 or right_lines < 2:
        return False

    min_vspan = max(36.0, 0.06 * max(page_h, 1.0))
    l_y0 = min(float(b["bbox"][1]) for b in left)
    l_y1 = max(float(b["bbox"][3]) for b in left)
    r_y0 = min(float(b["bbox"][1]) for b in right)
    r_y1 = max(float(b["bbox"][3]) for b in right)

    if (l_y1 - l_y0) < min_vspan or (r_y1 - r_y0) < min_vspan:
        return False

    vertical_overlap = min(l_y1, r_y1) - max(l_y0, r_y0)
    if vertical_overlap < 10.0:
        return False

    return True


def xy_cut_sort(blocks: list[dict[str, Any]], page_w: float, page_h: float = 800.0) -> list[dict[str, Any]]:
    """Recursive XY-Cut multi-column reading order with sparse two-column guard."""
    if len(blocks) <= 1:
        for b in blocks:
            b.setdefault("column", 0)
        return blocks

    span_thresh = 0.62 * max(page_w, 1.0)
    sorted_y = sorted(blocks, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    ordered: list[dict[str, Any]] = []
    band: list[dict[str, Any]] = []

    def flush_band(items: list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
        if len(items) <= 1 or depth > 4:
            return sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))

        best_split: float | None = None
        best_gap = 0.0
        xs = sorted((float(b["bbox"][0]), float(b["bbox"][2])) for b in items)
        max_x1 = xs[0][1]
        for x0, x1 in xs[1:]:
            if x0 > max_x1:
                mid = (max_x1 + x0) / 2.0
                gap = x0 - max_x1
                if 0.30 * page_w <= mid <= 0.70 * page_w and gap > best_gap:
                    best_gap = gap
                    best_split = mid
            max_x1 = max(max_x1, x1)

        if best_split is None:
            for b in items:
                b.setdefault("column", 0)
            return sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))

        left = [b for b in items if (b["bbox"][0] + b["bbox"][2]) / 2.0 < best_split]
        right = [b for b in items if (b["bbox"][0] + b["bbox"][2]) / 2.0 >= best_split]
        if not _passes_sparse_two_column_guard(left, right, best_gap, page_w, page_h):
            for b in items:
                b.setdefault("column", 0)
            return sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))

        for b in left:
            b["column"] = 1
        for b in right:
            b["column"] = 2
        return flush_band(left, depth + 1) + flush_band(right, depth + 1)

    for blk in sorted_y:
        w = float(blk["bbox"][2]) - float(blk["bbox"][0])
        if w >= span_thresh:
            if band:
                ordered.extend(flush_band(band))
                band = []
            blk["column"] = 0
            ordered.append(blk)
        else:
            band.append(blk)
    if band:
        ordered.extend(flush_band(band))
    return ordered


def bbox_coverage(inner: list[float], outer: list[float]) -> float:
    """Fraction of inner bbox area covered by outer bbox."""
    ix0, iy0, ix1, iy1 = inner
    ox0, oy0, ox1, oy1 = outer
    inter_w = max(0.0, min(ix1, ox1) - max(ix0, ox0))
    inter_h = max(0.0, min(iy1, oy1) - max(iy0, oy0))
    area = max(1e-6, (ix1 - ix0) * (iy1 - iy0))
    return (inter_w * inter_h) / area


def _point_in_bbox(cx: float, cy: float, bbox: list[float], margin: float = 1.0) -> bool:
    return (bbox[0] - margin <= cx <= bbox[2] + margin) and (bbox[1] - margin <= cy <= bbox[3] + margin)


def format_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    if not headers:
        return ""
    width = len(headers)
    norm_rows = [r + [""] * max(0, width - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(h.replace("|", "\\|") for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in norm_rows:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in r[:width]) + " |")
    return "\n".join(lines)


def detect_booktabs_regions(
    h_rules: list[dict[str, float]],
    page_w: float,
    page_h: float,
) -> list[dict[str, Any]]:
    """Group aligned horizontal vector rules into candidate booktabs table regions.

    Each rule dict has keys: x0, y, x1.
    Returns list of {"bbox": [x0, y0, x1, y1], "mid_rule_y": float | None, "rule_count": int}.
    """
    valid = [
        r for r in h_rules
        if (float(r["x1"]) - float(r["x0"])) >= 0.25 * max(page_w, 1.0)
        and 0.05 * page_h <= float(r["y"]) <= 0.95 * page_h
    ]
    valid.sort(key=lambda r: (float(r["y"]), float(r["x0"])))
    if len(valid) < 2:
        return []

    # Deduplicate near-identical double rules (e.g. thick double top rule within 3pt)
    dedup: list[dict[str, float]] = []
    for r in valid:
        if dedup and abs(r["y"] - dedup[-1]["y"]) <= 3.5 and abs(r["x0"] - dedup[-1]["x0"]) <= 18.0:
            dedup[-1] = {
                "x0": min(dedup[-1]["x0"], r["x0"]),
                "x1": max(dedup[-1]["x1"], r["x1"]),
                "y": (dedup[-1]["y"] + r["y"]) / 2.0,
            }
        else:
            dedup.append(dict(r))

    groups: list[list[dict[str, float]]] = []
    used = [False] * len(dedup)
    for i, r in enumerate(dedup):
        if used[i]:
            continue
        grp = [r]
        used[i] = True
        for j in range(i + 1, len(dedup)):
            if used[j]:
                continue
            cand = dedup[j]
            last = grp[-1]
            same_span = abs(cand["x0"] - grp[0]["x0"]) <= 24.0 and abs(cand["x1"] - grp[0]["x1"]) <= 24.0
            dy = cand["y"] - last["y"]
            if same_span and 6.0 <= dy <= 0.50 * page_h:
                grp.append(cand)
                used[j] = True
                if len(grp) == 3:
                    break
        if len(grp) >= 2:
            groups.append(grp)

    regions: list[dict[str, Any]] = []
    for grp in groups:
        x0 = round(min(r["x0"] for r in grp), 1)
        x1 = round(max(r["x1"] for r in grp), 1)
        y0 = round(grp[0]["y"] - 2.0, 1)
        y1 = round(grp[-1]["y"] + 2.0, 1)
        mid_y = round(grp[1]["y"], 1) if len(grp) >= 3 else None
        if y1 - y0 >= 18.0:
            regions.append({"bbox": [x0, y0, x1, y1], "mid_rule_y": mid_y, "rule_count": len(grp)})
    return regions


def reconstruct_whitespace_table(
    words: list[dict[str, Any]],
    region_bbox: list[float] | None = None,
    mid_rule_y: float | None = None,
    min_cols: int = 2,
    min_rows: int = 2,
    col_gap_pt: float = 10.0,
) -> dict[str, Any] | None:
    """Reconstruct a borderless/booktabs table grid from word bboxes via Y-row and X-gap projection."""
    selected: list[dict[str, Any]] = []
    for w in words:
        wx0, wy0, wx1, wy1 = float(w["x0"]), float(w["y0"]), float(w["x1"]), float(w["y1"])
        cx, cy = (wx0 + wx1) / 2.0, (wy0 + wy1) / 2.0
        if region_bbox is None or _point_in_bbox(cx, cy, region_bbox, margin=2.0):
            txt = clean_ligatures(str(w.get("text", "")).strip())
            if txt:
                selected.append({"x0": wx0, "y0": wy0, "x1": wx1, "y1": wy1, "text": txt})

    if len(selected) < min_cols * min_rows:
        return None

    heights = sorted(max(4.0, w["y1"] - w["y0"]) for w in selected)
    med_h = heights[len(heights) // 2]
    row_tol = max(4.0, 0.55 * med_h)

    # Group words into visual rows
    selected.sort(key=lambda w: ((w["y0"] + w["y1"]) / 2.0, w["x0"]))
    rows_words: list[list[dict[str, Any]]] = []
    for w in selected:
        cy = (w["y0"] + w["y1"]) / 2.0
        if not rows_words:
            rows_words.append([w])
            continue
        prev_cy = sum((x["y0"] + x["y1"]) / 2.0 for x in rows_words[-1]) / len(rows_words[-1])
        if abs(cy - prev_cy) <= row_tol:
            rows_words[-1].append(w)
        else:
            rows_words.append([w])

    if len(rows_words) < min_rows:
        return None

    # First merge intra-cell words (gap < col_gap_pt) per row to form cell fragments
    row_cells: list[list[dict[str, Any]]] = []
    for rw in rows_words:
        rw.sort(key=lambda w: w["x0"])
        merged: list[dict[str, Any]] = [dict(rw[0])]
        for w in rw[1:]:
            if w["x0"] - merged[-1]["x1"] < col_gap_pt:
                merged[-1]["x1"] = max(merged[-1]["x1"], w["x1"])
                merged[-1]["y0"] = min(merged[-1]["y0"], w["y0"])
                merged[-1]["y1"] = max(merged[-1]["y1"], w["y1"])
                merged[-1]["text"] += " " + w["text"]
            else:
                merged.append(dict(w))
        row_cells.append(merged)

    # Project cell X-intervals across all rows to discover column bins
    intervals = sorted((c["x0"], c["x1"]) for rc in row_cells for c in rc)
    if not intervals:
        return None
    col_bins: list[list[float]] = [[intervals[0][0], intervals[0][1]]]
    for x0, x1 in intervals[1:]:
        if x0 <= col_bins[-1][1] + max(2.0, col_gap_pt * 0.3):
            col_bins[-1][1] = max(col_bins[-1][1], x1)
        else:
            col_bins.append([x0, x1])

    if len(col_bins) < min_cols:
        return None

    # Map each row's cells into column bins
    grid_rows: list[tuple[float, list[str]]] = []
    for rc in row_cells:
        row_vals = [""] * len(col_bins)
        row_cy = sum((c["y0"] + c["y1"]) / 2.0 for c in rc) / len(rc)
        for c in rc:
            cx = (c["x0"] + c["x1"]) / 2.0
            best_col = min(
                range(len(col_bins)),
                key=lambda i: 0.0 if col_bins[i][0] <= cx <= col_bins[i][1] else min(abs(cx - col_bins[i][0]), abs(cx - col_bins[i][1])),
            )
            row_vals[best_col] = (row_vals[best_col] + " " + c["text"]).strip()
        grid_rows.append((row_cy, row_vals))

    # Split headers vs body rows using mid_rule_y if available
    if mid_rule_y is not None:
        hdr_rows = [r for cy, r in grid_rows if cy < mid_rule_y]
        body_rows = [r for cy, r in grid_rows if cy >= mid_rule_y]
        if hdr_rows and body_rows:
            headers = [
                " ".join(h[c] for h in hdr_rows if h[c]).strip()
                for c in range(len(col_bins))
            ]
        else:
            headers = grid_rows[0][1]
            body_rows = [r for _, r in grid_rows[1:]]
    else:
        headers = grid_rows[0][1]
        body_rows = [r for _, r in grid_rows[1:]]

    if not body_rows:
        return None

    # Compute tight bbox if region_bbox not provided
    bbox = region_bbox or [
        round(min(w["x0"] for w in selected), 1),
        round(min(w["y0"] for w in selected), 1),
        round(max(w["x1"] for w in selected), 1),
        round(max(w["y1"] for w in selected), 1),
    ]
    return {
        "bbox": [round(float(x), 1) for x in bbox],
        "headers": headers,
        "rows": body_rows,
        "markdown": format_markdown_table(headers, body_rows),
    }


def detect_whitespace_aligned_tables(
    words: list[dict[str, Any]],
    existing_table_bboxes: list[list[float]],
    col_gap_pt: float = 18.0,
) -> list[dict[str, Any]]:
    """Fallback detector for completely borderless whitespace-aligned tables."""
    # Filter words not already inside an extracted table
    free_words = [
        w for w in words
        if not any(
            _point_in_bbox((w["x0"] + w["x1"]) / 2.0, (w["y0"] + w["y1"]) / 2.0, tb, margin=1.0)
            for tb in existing_table_bboxes
        )
    ]
    if len(free_words) < 6:
        return []

    heights = sorted(max(4.0, w["y1"] - w["y0"]) for w in free_words)
    med_h = heights[len(heights) // 2]
    row_tol = max(4.0, 0.55 * med_h)

    free_words.sort(key=lambda w: ((w["y0"] + w["y1"]) / 2.0, w["x0"]))
    lines: list[list[dict[str, Any]]] = []
    for w in free_words:
        cy = (w["y0"] + w["y1"]) / 2.0
        if not lines:
            lines.append([w])
        else:
            prev_cy = sum((x["y0"] + x["y1"]) / 2.0 for x in lines[-1]) / len(lines[-1])
            if abs(cy - prev_cy) <= row_tol:
                lines[-1].append(w)
            else:
                lines.append([w])

    # Identify consecutive tabular lines (>= 2 cells separated by >= col_gap_pt)
    runs: list[list[list[dict[str, Any]]]] = []
    cur_run: list[list[dict[str, Any]]] = []
    for ln in lines:
        ln.sort(key=lambda w: w["x0"])
        gap_count = sum(1 for a, b in zip(ln, ln[1:]) if (b["x0"] - a["x1"]) >= col_gap_pt)
        is_tabular = gap_count >= 1 and len(ln) >= 2
        if is_tabular:
            if cur_run:
                prev_y1 = max(w["y1"] for w in cur_run[-1])
                cur_y0 = min(w["y0"] for w in ln)
                if cur_y0 - prev_y1 > max(28.0, 2.5 * med_h):
                    if len(cur_run) >= 3:
                        runs.append(cur_run)
                    cur_run = [ln]
                else:
                    cur_run.append(ln)
            else:
                cur_run = [ln]
        else:
            if len(cur_run) >= 3:
                runs.append(cur_run)
            cur_run = []
    if len(cur_run) >= 3:
        runs.append(cur_run)

    recovered: list[dict[str, Any]] = []
    for run in runs:
        run_words = [w for ln in run for w in ln]
        tbl = reconstruct_whitespace_table(run_words, region_bbox=None, mid_rule_y=None, min_cols=2, min_rows=3, col_gap_pt=col_gap_pt)
        if tbl and len(tbl["headers"]) >= 2 and len(tbl["rows"]) >= 2:
            recovered.append(tbl)
    return recovered


def suppress_table_internal_blocks(
    blocks: list[dict[str, Any]],
    table_bboxes: list[list[float]],
    coverage_threshold: float = 0.85,
) -> tuple[list[dict[str, Any]], int]:
    """Atomically remove native text blocks overlapped by extracted tables (MinerU tables.py pattern)."""
    kept: list[dict[str, Any]] = []
    removed = 0
    for b in blocks:
        bb = b["bbox"]
        cx = (bb[0] + bb[2]) / 2.0
        cy = (bb[1] + bb[3]) / 2.0
        inside_table = any(
            bbox_coverage(bb, tb) >= coverage_threshold
            or (_point_in_bbox(cx, cy, tb, margin=0.0) and bbox_coverage(bb, tb) >= 0.65)
            for tb in table_bboxes
        )
        if inside_table:
            removed += 1
        else:
            kept.append(b)
    return kept, removed


def merge_ocr_overlay(
    native_blocks: list[dict[str, Any]],
    ocr_lines: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Selectively merge OCR lines where center points do NOT overlap healthy native text.

    Healthy native blocks are preserved untouched. Garbled native blocks (flagged with
    'pua_cid_garbled') are preserved in provenance metadata when superseded by OCR lines.
    Returns (merged_blocks, superseded_garbled_provenance).
    """
    healthy = [b for b in native_blocks if "pua_cid_garbled" not in (b.get("garble_flags") or [])]
    garbled = [b for b in native_blocks if "pua_cid_garbled" in (b.get("garble_flags") or [])]

    merged: list[dict[str, Any]] = list(healthy)
    superseded_ids: set[int] = set()
    provenance_log: list[dict[str, Any]] = []

    for line in ocr_lines:
        txt = clean_ligatures(str(line.get("text", "")).strip())
        if not txt:
            continue
        bb = [round(float(x), 1) for x in line["bbox"]]
        cx = (bb[0] + bb[2]) / 2.0
        cy = (bb[1] + bb[3]) / 2.0

        # Skip OCR lines whose center falls inside any healthy native block
        if any(_point_in_bbox(cx, cy, hb["bbox"], margin=1.0) for hb in healthy):
            continue

        replaced_originals: list[dict[str, Any]] = []
        for idx, gb in enumerate(garbled):
            if _point_in_bbox(cx, cy, gb["bbox"], margin=2.0) or bbox_coverage(bb, gb["bbox"]) >= 0.4:
                superseded_ids.add(idx)
                replaced_originals.append({"bbox": gb["bbox"], "original_text": gb["text"]})

        ocr_blk: dict[str, Any] = {
            "bbox": bb,
            "text": txt,
            "type": "paragraph",
            "garble_flags": [],
            "source": "ocr_overlay",
            "ocr_confidence": round(float(line.get("confidence", -1.0)), 1),
        }
        if replaced_originals:
            ocr_blk["replaces_garbled"] = replaced_originals
            provenance_log.extend(replaced_originals)
        merged.append(ocr_blk)

    # Retain any garbled native blocks that OCR did not cover so nothing is lost
    for idx, gb in enumerate(garbled):
        if idx not in superseded_ids:
            merged.append(gb)

    return merged, provenance_log


def _tesseract_has_lang(lang: str) -> bool:
    try:
        proc = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10)
        avail = {ln.strip() for ln in proc.stdout.splitlines() if ln.strip()}
        return all(part in avail for part in lang.split("+"))
    except Exception:
        return False


def _run_tesseract_tsv_on_image(img_path: Path, page_w: float, page_h: float, dpi: int, lang: str) -> list[dict[str, Any]]:
    """Run tesseract TSV OCR on a PNG and map pixel bboxes back to PDF points."""
    effective_lang = lang if _tesseract_has_lang(lang) else "eng"
    proc = subprocess.run(
        ["tesseract", str(img_path), "stdout", "-l", effective_lang, "--psm", "6", "tsv"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return []

    scale = 72.0 / float(max(dpi, 1))
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row_idx, line in enumerate(proc.stdout.splitlines()):
        if row_idx == 0:
            continue
        cols = line.split("\t")
        if len(cols) < 12:
            continue
        txt = cols[11].strip()
        if not txt:
            continue
        try:
            left = float(cols[6]) * scale
            top = float(cols[7]) * scale
            width = float(cols[8]) * scale
            height = float(cols[9]) * scale
            conf = float(cols[10])
        except ValueError:
            continue
        key = (cols[2], cols[3], cols[4])  # block_num, par_num, line_num
        grouped.setdefault(key, []).append(
            {"x0": left, "y0": top, "x1": min(page_w, left + width), "y1": min(page_h, top + height), "text": txt, "conf": conf}
        )

    ocr_lines: list[dict[str, Any]] = []
    for words in grouped.values():
        words.sort(key=lambda w: w["x0"])
        confs = [w["conf"] for w in words if w["conf"] >= 0]
        avg_conf = sum(confs) / len(confs) if confs else -1.0
        if avg_conf >= 0 and avg_conf < 20.0:
            continue
        ocr_lines.append(
            {
                "bbox": [
                    round(min(w["x0"] for w in words), 1),
                    round(min(w["y0"] for w in words), 1),
                    round(max(w["x1"] for w in words), 1),
                    round(max(w["y1"] for w in words), 1),
                ],
                "text": " ".join(w["text"] for w in words),
                "confidence": round(avg_conf, 1),
            }
        )
    return ocr_lines


def render_pdf_pages(
    pdf_path: Path,
    pages: set[int] | None,
    dpi: int,
    out_dir: Path,
    max_pages: int = 10,
) -> dict[str, Any]:
    """Render selected PDF pages to PNGs via pdftoppm or fitz for visual inspection."""
    caps = detect_backends()
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered: list[dict[str, Any]] = []

    if caps.get("fitz"):
        import fitz  # type: ignore

        doc = fitz.open(str(pdf_path))
        if doc.is_encrypted and not doc.authenticate(""):
            return {"ok": False, "backend": "pymupdf", "rendered": [], "error": "PDF is encrypted"}
        total = len(doc)
        target_pages = sorted(pages) if pages else list(range(1, min(total, max_pages) + 1))
        for pno in target_pages:
            if 1 <= pno <= total:
                page = doc[pno - 1]
                out_png = out_dir / f"page_{pno:03d}.png"
                pix = page.get_pixmap(dpi=dpi)
                pix.save(str(out_png))
                rendered.append({"page": pno, "path": str(out_png), "dpi": dpi})
        return {"ok": True, "backend": "pymupdf", "page_count": total, "rendered": rendered}

    if caps.get("pdftoppm"):
        target_pages = sorted(pages) if pages else list(range(1, max_pages + 1))
        for pno in target_pages:
            prefix = out_dir / f"_tmp_p{pno:03d}"
            proc = subprocess.run(
                ["pdftoppm", "-png", "-r", str(dpi), "-f", str(pno), "-l", str(pno), str(pdf_path), str(prefix)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                continue
            matches = sorted(out_dir.glob(f"_tmp_p{pno:03d}*.png"))
            if matches:
                final_png = out_dir / f"page_{pno:03d}.png"
                if final_png.exists():
                    final_png.unlink()
                matches[0].rename(final_png)
                rendered.append({"page": pno, "path": str(final_png), "dpi": dpi})
        return {"ok": len(rendered) > 0, "backend": "pdftoppm", "rendered": rendered}

    return {"ok": False, "backend": "unavailable", "rendered": [], "error": "Neither fitz nor pdftoppm is available."}


def _ocr_single_page(
    pdf_path: Path,
    page_no: int,
    page_w: float,
    page_h: float,
    dpi: int,
    lang: str,
    caps: dict[str, bool],
) -> tuple[list[dict[str, Any]], str | None]:
    """Run OCR on a single page using pdftoppm/fitz + tesseract (or pytesseract fallback)."""
    if not (caps.get("tesseract") or caps.get("pytesseract")):
        return [], f"Page {page_no}: OCR requested/triggered but tesseract/pytesseract is unavailable."

    with tempfile.TemporaryDirectory(prefix="reading01_ocr_") as td:
        tmp_dir = Path(td)
        res = render_pdf_pages(pdf_path, {page_no}, dpi=dpi, out_dir=tmp_dir)
        if not res.get("rendered"):
            return [], f"Page {page_no}: failed to rasterize page for OCR ({res.get('error', 'unknown')})."
        img_path = Path(res["rendered"][0]["path"])
        if caps.get("tesseract"):
            lines = _run_tesseract_tsv_on_image(img_path, page_w, page_h, dpi, lang)
            return lines, None
        # Fallback to pytesseract if python binding exists
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            data = pytesseract.image_to_data(Image.open(img_path), output_type=pytesseract.Output.DICT)
            scale = 72.0 / float(max(dpi, 1))
            grouped: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
            for i, txt in enumerate(data.get("text", [])):
                s = str(txt).strip()
                if not s:
                    continue
                key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
                x0 = float(data["left"][i]) * scale
                y0 = float(data["top"][i]) * scale
                x1 = min(page_w, x0 + float(data["width"][i]) * scale)
                y1 = min(page_h, y0 + float(data["height"][i]) * scale)
                conf = float(data["conf"][i])
                grouped.setdefault(key, []).append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "text": s, "conf": conf})
            lines = []
            for words in grouped.values():
                words.sort(key=lambda w: w["x0"])
                confs = [w["conf"] for w in words if w["conf"] >= 0]
                lines.append(
                    {
                        "bbox": [
                            round(min(w["x0"] for w in words), 1),
                            round(min(w["y0"] for w in words), 1),
                            round(max(w["x1"] for w in words), 1),
                            round(max(w["y1"] for w in words), 1),
                        ],
                        "text": " ".join(w["text"] for w in words),
                        "confidence": round(sum(confs) / len(confs), 1) if confs else -1.0,
                    }
                )
            return lines, None
        except Exception as exc:
            return [], f"Page {page_no}: pytesseract fallback failed ({exc})."


def _is_protected_marginalia_line(txt: str) -> bool:
    """Protect captions, footnotes, equation numbers, and sentence continuations from header/footer filtering."""
    s = txt.strip()
    if not s or PAGE_NUM_RE.match(s):
        return False
    if CAPTION_RE.match(s):
        return True
    if EQ_NUM_RE.search(s) and (len(s) > 6 or "=" in s or "\\" in s):
        return True
    if FOOTNOTE_MARKER_RE.match(s):
        return True
    if s[0].islower():
        return True
    if s[-1] in {",", ";", ":", "-", "—", "，", "；", "、"}:
        return True
    if len(s) > 100 or "\n" in s:
        return True
    words = re.findall(r"[A-Za-z0-9]+", s)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", s)
    if s.endswith((".", "。")) and (len(words) >= 8 or len(cjk_chars) >= 20):
        return True
    return False


def isolate_marginalia(
    pages_blocks: list[tuple[int, float, float, list[dict[str, Any]]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Separate genuine running headers, footers, and standalone page numbers (never footnotes/captions/equations/continuations), then XY-Cut sort each page."""
    norm_counts: Counter[str] = Counter()
    total_pages = max(1, len(pages_blocks))
    for _, _, ph, blks in pages_blocks:
        seen: set[str] = set()
        for b in blks:
            txt = b["text"].strip()
            if _is_protected_marginalia_line(txt):
                continue
            y0, y1 = float(b["bbox"][1]), float(b["bbox"][3])
            if y1 <= 0.12 * ph or y0 >= 0.88 * ph:
                norm = re.sub(r"\d+", "#", txt.lower())
                if norm and norm not in seen:
                    norm_counts[norm] += 1
                    seen.add(norm)

    kept: list[dict[str, Any]] = []
    marginalia: list[dict[str, Any]] = []
    for pno, pw, ph, blks in pages_blocks:
        page_kept: list[dict[str, Any]] = []
        for b in blks:
            txt = b["text"].strip()
            y0, y1 = float(b["bbox"][1]), float(b["bbox"][3])
            in_top = y1 <= 0.12 * ph
            in_bot = y0 >= 0.88 * ph
            is_page_num = bool(PAGE_NUM_RE.match(txt))
            protected = _is_protected_marginalia_line(txt)
            norm = re.sub(r"\d+", "#", txt.lower())
            recurrent = (not protected) and total_pages >= 3 and norm_counts[norm] >= max(2, int(0.4 * total_pages))
            if (in_top or in_bot) and (is_page_num or recurrent):
                kind = "page_number" if is_page_num else ("header" if in_top else "footer")
                marginalia.append({"page": pno, "bbox": b["bbox"], "kind": kind, "text": txt})
            else:
                page_kept.append(b)
        ordered = xy_cut_sort(page_kept, pw, ph)
        for idx, b in enumerate(ordered, start=1):
            b["page"] = pno
            b["reading_order"] = idx
            b["block_id"] = f"p{pno}_b{idx:02d}"
            kept.append(b)
    return kept, marginalia


def _norm_non_ws(text: str) -> str:
    return re.sub(r"\s+", "", clean_ligatures(text)).lower()


def _line_is_covered_in_parsed(line_text: str, parsed_norm: str) -> bool:
    ln = _norm_non_ws(line_text)
    if len(ln) < 3:
        return True
    if ln in parsed_norm:
        return True
    if len(ln) <= 8:
        return False
    # Shingle containment check handles minor line reflows or table cell concatenation
    k = 4 if re.search(r"[\u4e00-\u9fff]", ln) else 6
    if len(ln) <= k:
        return ln in parsed_norm
    shingles = [ln[i : i + k] for i in range(0, len(ln) - k + 1, max(1, k // 2))]
    if not shingles:
        return ln in parsed_norm
    hits = sum(1 for sh in shingles if sh in parsed_norm)
    return (hits / len(shingles)) >= 0.72


def reconcile_page_coverage(
    raw_page_records: list[dict[str, Any]],
    kept_blocks: list[dict[str, Any]],
    tables: list[dict[str, Any]],
    marginalia: list[dict[str, Any]],
    threshold: float = 0.88,
    auto_recover: bool = True,
) -> dict[str, Any]:
    """Compare non-whitespace coverage of parsed blocks + tables + marginalia against raw native page text.

    Flags any native-text page with coverage_ratio < threshold in low_coverage_pages[], computes exact
    missing_lines[], and optionally appends recovered fallback blocks (block_type='recovered_fallback',
    needs_review=True) while keeping per-page reading_order strictly monotonic.
    """
    blocks_by_page: dict[int, list[dict[str, Any]]] = {}
    for b in kept_blocks:
        blocks_by_page.setdefault(int(b.get("page", 0)), []).append(b)
    tables_by_page: dict[int, list[dict[str, Any]]] = {}
    for t in tables:
        tables_by_page.setdefault(int(t.get("page", 0)), []).append(t)
    marg_by_page: dict[int, list[dict[str, Any]]] = {}
    for m in marginalia:
        marg_by_page.setdefault(int(m.get("page", 0)), []).append(m)

    page_coverage: list[dict[str, Any]] = []
    low_coverage_pages: list[dict[str, Any]] = []
    new_uncertainty: list[str] = []
    recovered_total = 0

    for rec in raw_page_records:
        pno = int(rec["page"])
        raw_text = clean_ligatures(str(rec.get("raw_text", "")))
        raw_non_ws = len(re.sub(r"\s+", "", raw_text))
        if not rec.get("is_native", True) or raw_non_ws < 40:
            continue

        p_blocks = blocks_by_page.get(pno, [])
        p_tables = tables_by_page.get(pno, [])
        p_marg = marg_by_page.get(pno, [])

        parsed_chunks: list[str] = [str(b.get("text", "")) for b in p_blocks]
        for t in p_tables:
            parsed_chunks.extend(str(h) for h in (t.get("headers") or []))
            for row in (t.get("rows") or []):
                parsed_chunks.extend(str(cell) for cell in row)
        parsed_chunks.extend(str(m.get("text", "")) for m in p_marg)

        parsed_combined = "\n".join(parsed_chunks)
        parsed_non_ws = len(re.sub(r"\s+", "", parsed_combined))
        parsed_norm = _norm_non_ws(parsed_combined)
        char_ratio = min(1.0, parsed_non_ws / max(1, raw_non_ws))

        raw_lines = rec.get("raw_lines") or []
        if not raw_lines:
            pw = float(rec.get("page_w", 595.0))
            y = 40.0
            for ln in raw_text.splitlines():
                s = ln.strip()
                if s:
                    raw_lines.append({"text": s, "bbox": [50.0, round(y, 1), round(pw - 50.0, 1), round(y + 14.0, 1)]})
                    y += 16.0

        missing_lines: list[dict[str, Any]] = []
        seen_missing: set[str] = set()
        for rl in raw_lines:
            txt = clean_ligatures(str(rl.get("text", "")).strip())
            norm_ln = _norm_non_ws(txt)
            if len(norm_ln) < 3 or norm_ln in seen_missing:
                continue
            if not _line_is_covered_in_parsed(txt, parsed_norm):
                seen_missing.add(norm_ln)
                bb = [round(float(x), 1) for x in rl.get("bbox", [0.0, 0.0, float(rec.get("page_w", 595.0)), 14.0])]
                missing_lines.append({"text": txt, "bbox": bb})

        missing_non_ws = sum(len(re.sub(r"\s+", "", ml["text"])) for ml in missing_lines)
        line_ratio = max(0.0, 1.0 - (missing_non_ws / max(1, raw_non_ws)))
        coverage_ratio = round(min(char_ratio, line_ratio), 4)

        cov_entry = {
            "page": pno,
            "raw_non_ws_chars": raw_non_ws,
            "parsed_non_ws_chars": parsed_non_ws,
            "coverage_ratio": coverage_ratio,
            "missing_line_count": len(missing_lines),
        }
        page_coverage.append(cov_entry)

        if coverage_ratio < threshold:
            recovered_for_page: list[dict[str, Any]] = []
            if auto_recover and missing_lines:
                next_order = max((int(b.get("reading_order", 0)) for b in p_blocks), default=0)
                for k, ml in enumerate(sorted(missing_lines, key=lambda x: (x["bbox"][1], x["bbox"][0])), start=1):
                    next_order += 1
                    g = pua_cid_stats(ml["text"])
                    rec_blk = {
                        "block_id": f"p{pno}_rec{k:02d}",
                        "page": pno,
                        "bbox": ml["bbox"],
                        "type": "recovered_fallback",
                        "block_type": "recovered_fallback",
                        "column": 0,
                        "reading_order": next_order,
                        "text": ml["text"],
                        "garble_flags": ["pua_cid_garbled"] if g["garbled"] else [],
                        "source": "coverage_recovery",
                        "needs_review": True,
                    }
                    recovered_for_page.append(rec_blk)
                blocks_by_page.setdefault(pno, []).extend(recovered_for_page)
                recovered_total += len(recovered_for_page)

            low_coverage_pages.append(
                {
                    "page": pno,
                    "raw_non_ws_chars": raw_non_ws,
                    "parsed_non_ws_chars": parsed_non_ws,
                    "coverage_ratio": coverage_ratio,
                    "missing_line_count": len(missing_lines),
                    "missing_lines": missing_lines,
                    "recovered_count": len(recovered_for_page),
                }
            )
            new_uncertainty.append(
                f"Page {pno}: native text coverage {coverage_ratio:.1%} < {threshold:.0%} "
                f"({len(missing_lines)} missing line(s)); auto-recovered {len(recovered_for_page)} "
                f"recovered_fallback block(s) with needs_review=true — visually verify via render."
            )

    # Rebuild kept_blocks in page order with guaranteed monotonic reading_order
    rebuilt_blocks: list[dict[str, Any]] = []
    for pno in sorted(blocks_by_page.keys()):
        p_list = blocks_by_page[pno]
        for idx, blk in enumerate(p_list, start=1):
            blk["reading_order"] = idx
            rebuilt_blocks.append(blk)

    return {
        "blocks": rebuilt_blocks,
        "page_coverage": page_coverage,
        "low_coverage_pages": low_coverage_pages,
        "recovered_fallback_count": recovered_total,
        "uncertainty": new_uncertainty,
    }


def check_latex_balance(expr: str) -> bool:
    lefts = len(re.findall(r"\\left\b", expr))
    rights = len(re.findall(r"\\right\b", expr))
    begins = re.findall(r"\\begin\{([^}]+)\}", expr)
    ends = re.findall(r"\\end\{([^}]+)\}", expr)
    return lefts == rights and sorted(begins) == sorted(ends)


def build_sections_and_equations(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Assign heading hierarchy (clamped to <= +1 depth step), captions, and paired equations."""
    sections: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []
    prev_level = 1
    sec_idx = 0
    eq_idx = 0

    for b in blocks:
        txt = b["text"].strip()
        single_line = len(txt) < 140 and "\n" not in txt
        m_num = STRICT_NUMBERED_HEADING_RE.match(txt) if single_line else None
        m_named = NAMED_SECTION_RE.match(txt) if single_line else None

        if m_num:
            num, title = m_num.group(1).rstrip("."), m_num.group(2).strip()
            raw_lvl = 2 + num.count(".") if num[0].isdigit() else 2
            lvl = min(raw_lvl, prev_level + 1, 6)
            prev_level = lvl
            sec_idx += 1
            b["type"] = "heading"
            b["level"] = lvl
            sections.append(
                {
                    "section_id": f"sec_{sec_idx}",
                    "level": lvl,
                    "number": num,
                    "title": title,
                    "page": b["page"],
                    "block_id": b["block_id"],
                }
            )
        elif m_named:
            lvl = 2
            prev_level = lvl
            sec_idx += 1
            b["type"] = "heading"
            b["level"] = lvl
            sections.append(
                {
                    "section_id": f"sec_{sec_idx}",
                    "level": lvl,
                    "number": "",
                    "title": txt,
                    "page": b["page"],
                    "block_id": b["block_id"],
                }
            )
        elif CAPTION_RE.match(txt):
            b["type"] = "caption"
        elif EQ_NUM_RE.search(txt) and ("=" in txt or "\\" in txt) and len(txt) < 320:
            eq_idx += 1
            eq_match = EQ_NUM_RE.search(txt)
            eq_num = eq_match.group(1) if eq_match else str(eq_idx)
            b["type"] = "equation"
            equations.append(
                {
                    "eq_id": f"eq_{eq_idx}",
                    "page": b["page"],
                    "bbox": b["bbox"],
                    "number": f"({eq_num})",
                    "raw_text": txt,
                    "latex_balanced": check_latex_balance(txt),
                }
            )
    return sections, equations


def _extract_fitz_h_rules(page: Any) -> list[dict[str, float]]:
    """Extract horizontal vector rules from PyMuPDF page drawings (booktabs geometry)."""
    rules: list[dict[str, float]] = []
    try:
        drawings = page.get_drawings()
    except Exception:
        return rules
    for d in drawings:
        rect = d.get("rect")
        if rect is not None:
            x0, y0, x1, y1 = float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1)
            if (x1 - x0) >= 60.0 and (y1 - y0) <= 3.5:
                rules.append({"x0": x0, "x1": x1, "y": (y0 + y1) / 2.0})
                continue
        for item in d.get("items") or []:
            if item and item[0] == "l" and len(item) >= 3:
                p1, p2 = item[1], item[2]
                if abs(float(p1.y) - float(p2.y)) <= 2.0 and abs(float(p2.x) - float(p1.x)) >= 60.0:
                    rules.append(
                        {
                            "x0": min(float(p1.x), float(p2.x)),
                            "x1": max(float(p1.x), float(p2.x)),
                            "y": (float(p1.y) + float(p2.y)) / 2.0,
                        }
                    )
    return rules


def _extract_fitz_raw_lines(page: Any) -> list[dict[str, Any]]:
    """Extract raw native visual lines with exact bboxes for page-level coverage reconciliation."""
    lines: list[dict[str, Any]] = []
    try:
        pdict = page.get_text("dict") or {}
        for blk in pdict.get("blocks") or []:
            if blk.get("type", 0) != 0:
                continue
            for ln in blk.get("lines") or []:
                spans = ln.get("spans") or []
                txt = clean_ligatures("".join(str(sp.get("text", "")) for sp in spans).strip())
                if not txt:
                    continue
                bb = ln.get("bbox") or blk.get("bbox") or [0.0, 0.0, 0.0, 0.0]
                span_items: list[dict[str, Any]] = []
                for sp in spans:
                    sp_text = clean_ligatures(str(sp.get("text", "")))
                    sp_bb = sp.get("bbox") or bb
                    if not sp_text.strip() or len(sp_bb) < 4:
                        continue
                    span_items.append({
                        "text": sp_text,
                        "bbox": [round(float(x), 3) for x in sp_bb[:4]],
                        "size": round(float(sp.get("size", 0.0)), 3),
                        "font": str(sp.get("font", "")),
                    })
                lines.append({
                    "text": txt,
                    "bbox": [round(float(x), 1) for x in bb[:4]],
                    "spans": span_items,
                })
    except Exception:
        pass
    return lines


def extract_pdf_pages(
    path: Path,
    mode: str,
    ocr_pages_spec: str | None = None,
    ocr_dpi: int = 240,
    ocr_lang: str = "eng+chi_sim",
) -> dict[str, Any]:
    """Extract pages, tables (native + booktabs + whitespace), OCR overlays, raw coverage records, and health metrics."""
    caps = detect_backends()
    uncertainty: list[str] = []
    tables: list[dict[str, Any]] = []
    pages_blocks: list[tuple[int, float, float, list[dict[str, Any]]]] = []
    raw_page_records: list[dict[str, Any]] = []
    page_health: list[dict[str, Any]] = []
    ocr_pages_applied: list[int] = []
    garbled_provenance: list[dict[str, Any]] = []
    deduped_table_blocks_total = 0

    if not path.exists():
        return {
            "backend": "missing_input",
            "pages_blocks": [],
            "raw_page_records": [],
            "tables": [],
            "uncertainty": [f"Input file does not exist: {path}"],
            "page_health": [],
            "ocr_pages_applied": [],
            "garbled_provenance": [],
            "deduped_table_blocks": 0,
            "is_encrypted": False,
        }

    if path.suffix.lower() != ".pdf":
        raw = clean_ligatures(path.read_text(encoding="utf-8", errors="replace"))
        blks = []
        raw_lines = []
        y = 40.0
        for para in [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]:
            blks.append({"bbox": [50.0, y, 540.0, y + 20.0], "text": para, "type": "paragraph", "garble_flags": [], "source": "text"})
            for ln in para.splitlines():
                if ln.strip():
                    raw_lines.append({"text": ln.strip(), "bbox": [50.0, round(y, 1), 540.0, round(y + 14.0, 1)]})
            y += 28.0
        return {
            "backend": "text_fallback",
            "pages_blocks": [(1, 595.0, 842.0, blks)],
            "raw_page_records": [{"page": 1, "page_w": 595.0, "page_h": 842.0, "raw_text": raw, "raw_lines": raw_lines, "is_native": True}],
            "tables": [],
            "uncertainty": [],
            "page_health": [{"page": 1, "native_chars": len(raw), "garbled": False, "needs_ocr": False}],
            "ocr_pages_applied": [],
            "garbled_provenance": [],
            "deduped_table_blocks": 0,
            "is_encrypted": False,
        }

    if caps.get("fitz"):
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        if doc.is_encrypted and not doc.authenticate(""):
            return {
                "backend": "pymupdf",
                "pages_blocks": [],
                "raw_page_records": [],
                "tables": [],
                "uncertainty": ["PDF is encrypted and cannot be decrypted without password."],
                "page_health": [],
                "ocr_pages_applied": [],
                "garbled_provenance": [],
                "deduped_table_blocks": 0,
                "is_encrypted": True,
            }

        explicit_ocr = parse_page_spec(ocr_pages_spec, max_page=len(doc))
        prev_table_cols: int | None = None
        prev_table_y1 = 0.0

        for p_idx, page in enumerate(doc, start=1):
            pw, ph = float(page.rect.width), float(page.rect.height)
            t_bboxes: list[list[float]] = []
            page_table_idx = 0

            # 1) Native find_tables()
            try:
                ft = page.find_tables()
                for tbl in ft.tables:
                    rows = tbl.extract() or []
                    if not rows or len(rows[0]) < 2:
                        continue
                    tb = [round(float(x), 1) for x in tbl.bbox]
                    t_bboxes.append(tb)
                    headers = [clean_ligatures(str(c or "").strip()) for c in rows[0]]
                    body_rows = [[clean_ligatures(str(c or "").strip()) for c in r] for r in rows[1:]]
                    continues = bool(prev_table_cols == len(headers) and tb[1] < 0.22 * ph and prev_table_y1 > 0.75 * ph)
                    page_table_idx += 1
                    tables.append(
                        {
                            "table_id": f"t_p{p_idx}_{page_table_idx}",
                            "page": p_idx,
                            "bbox": tb,
                            "continues_prev": continues,
                            "extraction_method": "pymupdf_find_tables",
                            "headers": headers,
                            "rows": body_rows,
                            "markdown": format_markdown_table(headers, body_rows),
                        }
                    )
                    prev_table_cols = len(headers)
                    prev_table_y1 = tb[3]
            except Exception:
                pass

            # Extract page word list once for booktabs + whitespace fallbacks
            raw_words = page.get_text("words") or []
            words = [
                {"x0": float(w[0]), "y0": float(w[1]), "x1": float(w[2]), "y1": float(w[3]), "text": str(w[4])}
                for w in raw_words
                if len(w) >= 5 and str(w[4]).strip()
            ]

            # 2) Booktabs horizontal vector rule recovery for open scientific tables
            h_rules = _extract_fitz_h_rules(page)
            for reg in detect_booktabs_regions(h_rules, pw, ph):
                rb = reg["bbox"]
                if any(bbox_coverage(rb, existing) >= 0.50 or bbox_coverage(existing, rb) >= 0.50 for existing in t_bboxes):
                    continue
                rec = reconstruct_whitespace_table(words, region_bbox=rb, mid_rule_y=reg["mid_rule_y"])
                if rec:
                    t_bboxes.append(rec["bbox"])
                    continues = bool(
                        prev_table_cols == len(rec["headers"]) and rec["bbox"][1] < 0.22 * ph and prev_table_y1 > 0.75 * ph
                    )
                    page_table_idx += 1
                    tables.append(
                        {
                            "table_id": f"t_p{p_idx}_{page_table_idx}",
                            "page": p_idx,
                            "bbox": rec["bbox"],
                            "continues_prev": continues,
                            "extraction_method": "booktabs_vector",
                            "headers": rec["headers"],
                            "rows": rec["rows"],
                            "markdown": rec["markdown"],
                        }
                    )
                    prev_table_cols = len(rec["headers"])
                    prev_table_y1 = rec["bbox"][3]

            # 3) Whitespace-aligned borderless table fallback
            for rec in detect_whitespace_aligned_tables(words, t_bboxes):
                t_bboxes.append(rec["bbox"])
                continues = bool(
                    prev_table_cols == len(rec["headers"]) and rec["bbox"][1] < 0.22 * ph and prev_table_y1 > 0.75 * ph
                )
                page_table_idx += 1
                tables.append(
                    {
                        "table_id": f"t_p{p_idx}_{page_table_idx}",
                        "page": p_idx,
                        "bbox": rec["bbox"],
                        "continues_prev": continues,
                        "extraction_method": "whitespace_alignment",
                        "headers": rec["headers"],
                        "rows": rec["rows"],
                        "markdown": rec["markdown"],
                    }
                )
                prev_table_cols = len(rec["headers"])
                prev_table_y1 = rec["bbox"][3]

            # 4) Capture raw native text/lines BEFORE table dedup & marginalia filtering (for coverage reconciliation)
            raw_native_text = clean_ligatures(page.get_text("text") or "")
            raw_native_lines = _extract_fitz_raw_lines(page)

            # 5) Native text blocks + atomic table-internal deduplication
            raw_blks = page.get_text("blocks") or []
            p_blks: list[dict[str, Any]] = []
            for rb in raw_blks:
                if len(rb) < 5:
                    continue
                x0, y0, x1, y1, txt = rb[0], rb[1], rb[2], rb[3], rb[4]
                cleaned = clean_ligatures(str(txt).strip())
                if not cleaned:
                    continue
                bb = [round(float(x0), 1), round(float(y0), 1), round(float(x1), 1), round(float(y1), 1)]
                g = pua_cid_stats(cleaned)
                flags = ["pua_cid_garbled"] if g["garbled"] else []
                p_blks.append({"bbox": bb, "text": cleaned, "type": "paragraph", "garble_flags": flags, "source": "native"})

            p_blks, removed_cnt = suppress_table_internal_blocks(p_blks, t_bboxes, coverage_threshold=0.85)
            deduped_table_blocks_total += removed_cnt

            page_text = "\n".join(b["text"] for b in p_blks)
            page_chars = len(page_text.strip())
            pg_stats = pua_cid_stats(page_text)
            has_garbled_block = any("pua_cid_garbled" in b["garble_flags"] for b in p_blks)
            needs_ocr = (page_chars < 80) or pg_stats["garbled"] or has_garbled_block
            should_run_ocr = (p_idx in explicit_ocr) or (mode == "ocr") or (mode == "auto" and needs_ocr)

            if should_run_ocr:
                ocr_lines, ocr_err = _ocr_single_page(path, p_idx, pw, ph, ocr_dpi, ocr_lang, caps)
                if ocr_err:
                    uncertainty.append(ocr_err)
                elif ocr_lines:
                    p_blks, prov = merge_ocr_overlay(p_blks, ocr_lines)
                    ocr_pages_applied.append(p_idx)
                    for pr in prov:
                        garbled_provenance.append({"page": p_idx, **pr})
                else:
                    uncertainty.append(f"Page {p_idx}: OCR produced 0 usable text lines; inspect rendered PNG.")
            elif needs_ocr:
                uncertainty.append(
                    f"Page {p_idx} has low native chars ({page_chars}) or PUA/CID garble (ratio={pg_stats['garble_ratio']}); run with --mode auto or --ocr-pages {p_idx}."
                )

            page_health.append(
                {
                    "page": p_idx,
                    "native_chars": page_chars,
                    "pua_cid_ratio": pg_stats["garble_ratio"],
                    "garbled": bool(pg_stats["garbled"] or has_garbled_block),
                    "needs_ocr": needs_ocr,
                    "ocr_applied": p_idx in ocr_pages_applied,
                }
            )
            raw_page_records.append(
                {
                    "page": p_idx,
                    "page_w": pw,
                    "page_h": ph,
                    "raw_text": raw_native_text,
                    "raw_lines": raw_native_lines,
                    "layout_items": [sp for ln in raw_native_lines for sp in (ln.get("spans") or [])],
                    "geometry_source": "pymupdf_spans",
                    "is_native": len(re.sub(r"\s+", "", raw_native_text)) >= 40 and not (p_idx in ocr_pages_applied and page_chars < 80),
                }
            )
            pages_blocks.append((p_idx, pw, ph, p_blks))

        return {
            "backend": "pymupdf",
            "pages_blocks": pages_blocks,
            "raw_page_records": raw_page_records,
            "tables": tables,
            "uncertainty": uncertainty,
            "page_health": page_health,
            "ocr_pages_applied": ocr_pages_applied,
            "garbled_provenance": garbled_provenance,
            "deduped_table_blocks": deduped_table_blocks_total,
            "is_encrypted": False,
        }

    if caps.get("pdfplumber"):
        import pdfplumber  # type: ignore

        with pdfplumber.open(str(path)) as pdf:
            explicit_ocr = parse_page_spec(ocr_pages_spec, max_page=len(pdf.pages))
            for p_idx, page in enumerate(pdf.pages, start=1):
                pw, ph = float(page.width), float(page.height)
                t_bboxes: list[list[float]] = []
                for t_i, tbl in enumerate(page.find_tables() or [], start=1):
                    rows = tbl.extract() or []
                    if not rows or len(rows[0]) < 2:
                        continue
                    tb = [round(float(x), 1) for x in tbl.bbox]
                    t_bboxes.append(tb)
                    headers = [clean_ligatures(str(c or "").strip()) for c in rows[0]]
                    body_rows = [[clean_ligatures(str(c or "").strip()) for c in r] for r in rows[1:]]
                    tables.append(
                        {
                            "table_id": f"t_p{p_idx}_{t_i}",
                            "page": p_idx,
                            "bbox": tb,
                            "continues_prev": False,
                            "extraction_method": "pdfplumber",
                            "headers": headers,
                            "rows": body_rows,
                            "markdown": format_markdown_table(headers, body_rows),
                        }
                    )
                txt = clean_ligatures(page.extract_text() or "")
                p_blks: list[dict[str, Any]] = []
                y = 40.0
                for para in [p.strip() for p in re.split(r"\n\s*\n", txt) if p.strip()]:
                    g = pua_cid_stats(para)
                    p_blks.append(
                        {
                            "bbox": [50.0, y, pw - 50.0, y + 20.0],
                            "text": para,
                            "type": "paragraph",
                            "garble_flags": ["pua_cid_garbled"] if g["garbled"] else [],
                            "source": "native",
                        }
                    )
                    y += 26.0
                needs_ocr = len(txt.strip()) < 80 or pua_cid_stats(txt)["garbled"]
                if (p_idx in explicit_ocr) or (mode == "ocr") or (mode == "auto" and needs_ocr):
                    ocr_lines, ocr_err = _ocr_single_page(path, p_idx, pw, ph, ocr_dpi, ocr_lang, caps)
                    if ocr_err:
                        uncertainty.append(ocr_err)
                    elif ocr_lines:
                        p_blks, prov = merge_ocr_overlay(p_blks, ocr_lines)
                        ocr_pages_applied.append(p_idx)
                        for pr in prov:
                            garbled_provenance.append({"page": p_idx, **pr})
                page_health.append({"page": p_idx, "native_chars": len(txt.strip()), "garbled": pua_cid_stats(txt)["garbled"], "needs_ocr": needs_ocr, "ocr_applied": p_idx in ocr_pages_applied})
                raw_page_records.append(
                    {
                        "page": p_idx,
                        "page_w": pw,
                        "page_h": ph,
                        "raw_text": txt,
                        "raw_lines": [],
                        "layout_items": [
                            {
                                "text": str(ch.get("text", "")),
                                "bbox": [float(ch.get("x0", 0.0)), float(ch.get("top", 0.0)), float(ch.get("x1", 0.0)), float(ch.get("bottom", 0.0))],
                                "size": float(ch.get("size", 0.0) or 0.0),
                                "font": str(ch.get("fontname", "")),
                            }
                            for ch in (page.chars or [])
                            if str(ch.get("text", "")).strip()
                        ],
                        "geometry_source": "pdfplumber_chars",
                        "is_native": len(re.sub(r"\s+", "", txt)) >= 40,
                    }
                )
                pages_blocks.append((p_idx, pw, ph, p_blks))
        return {
            "backend": "pdfplumber",
            "pages_blocks": pages_blocks,
            "raw_page_records": raw_page_records,
            "tables": tables,
            "uncertainty": uncertainty,
            "page_health": page_health,
            "ocr_pages_applied": ocr_pages_applied,
            "garbled_provenance": garbled_provenance,
            "deduped_table_blocks": 0,
            "is_encrypted": False,
        }

    if caps.get("pdftotext"):
        proc = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, errors="replace")
        raw_pages = proc.stdout.split("\f")
        for p_idx, pg in enumerate(raw_pages, start=1):
            if not pg.strip() and p_idx == len(raw_pages):
                continue
            cleaned_pg = clean_ligatures(pg)
            y = 40.0
            p_blks = []
            for para in [p.strip() for p in re.split(r"\n\s*\n", cleaned_pg) if p.strip()]:
                g = pua_cid_stats(para)
                p_blks.append(
                    {
                        "bbox": [50.0, y, 540.0, y + 20.0],
                        "text": para,
                        "type": "paragraph",
                        "garble_flags": ["pua_cid_garbled"] if g["garbled"] else [],
                        "source": "pdftotext",
                    }
                )
                y += 25.0
            needs_ocr = len(cleaned_pg.strip()) < 80 or pua_cid_stats(cleaned_pg)["garbled"]
            page_health.append({"page": p_idx, "native_chars": len(cleaned_pg.strip()), "garbled": pua_cid_stats(cleaned_pg)["garbled"], "needs_ocr": needs_ocr, "ocr_applied": False})
            raw_page_records.append(
                {
                    "page": p_idx,
                    "page_w": 595.0,
                    "page_h": 842.0,
                    "raw_text": cleaned_pg,
                    "raw_lines": [],
                    "is_native": len(re.sub(r"\s+", "", cleaned_pg)) >= 40,
                }
            )
            pages_blocks.append((p_idx, 595.0, 842.0, p_blks))
        return {
            "backend": "pdftotext",
            "pages_blocks": pages_blocks,
            "raw_page_records": raw_page_records,
            "tables": tables,
            "uncertainty": uncertainty,
            "page_health": page_health,
            "ocr_pages_applied": [],
            "garbled_provenance": [],
            "deduped_table_blocks": 0,
            "is_encrypted": False,
        }

    uncertainty.append("No PDF extraction library (fitz/pdfplumber/pypdf/pdftotext) available in runtime.")
    return {
        "backend": "unavailable",
        "pages_blocks": [],
        "raw_page_records": [],
        "tables": [],
        "uncertainty": uncertainty,
        "page_health": [],
        "ocr_pages_applied": [],
        "garbled_provenance": [],
        "deduped_table_blocks": 0,
        "is_encrypted": False,
    }


def pair_cross_page_tables(
    tables: list[dict[str, Any]],
    raw_page_records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Conservatively pair adjacent-page continuation candidates without merging any rows.

    A pair requires adjacent pages, equal column counts, a prior table near the page bottom,
    and a continuation near the next page top. Existing ``continues_prev`` flags are retained;
    inferred pairs are explicitly candidates and never silently alter table cells.
    """
    dims = {
        int(rec["page"]): (float(rec.get("page_w", 595.0)), float(rec.get("page_h", 842.0)))
        for rec in raw_page_records
    }
    originally_flagged = [t for t in tables if t.get("continues_prev")]
    ordered = sorted(tables, key=lambda t: (int(t.get("page", 0)), float((t.get("bbox") or [0, 0, 0, 0])[1])))
    used_previous: set[str] = set()
    pairs: list[dict[str, Any]] = []

    def normalized_headers(table: dict[str, Any]) -> list[str]:
        return [_norm_non_ws(str(h)) for h in (table.get("headers") or [])]

    for current in ordered:
        page = int(current.get("page", 0))
        cb = current.get("bbox") or [0.0, 0.0, 0.0, 0.0]
        current_headers = normalized_headers(current)
        candidates: list[tuple[float, dict[str, Any]]] = []
        for previous in ordered:
            prev_page = int(previous.get("page", 0))
            prev_id = str(previous.get("table_id", ""))
            if prev_page != page - 1 or prev_id in used_previous:
                continue
            previous_headers = normalized_headers(previous)
            if not current_headers or len(current_headers) != len(previous_headers):
                continue
            pb = previous.get("bbox") or [0.0, 0.0, 0.0, 0.0]
            prev_h = dims.get(prev_page, (595.0, 842.0))[1]
            curr_h = dims.get(page, (595.0, 842.0))[1]
            geometry_match = float(pb[3]) > 0.75 * prev_h and float(cb[1]) < 0.22 * curr_h
            if not geometry_match:
                continue
            candidates.append((float(pb[3]), previous))

        if not candidates:
            continue
        _, previous = max(candidates, key=lambda item: item[0])
        previous_headers = normalized_headers(previous)
        union = set(current_headers) | set(previous_headers)
        header_similarity = len(set(current_headers) & set(previous_headers)) / max(1, len(union))
        pair_id = f"table_pair_{len(pairs) + 1}"
        evidence = {
            "adjacent_pages": True,
            "column_count_match": True,
            "previous_near_bottom": True,
            "current_near_top": True,
            "header_jaccard": round(header_similarity, 4),
            "explicit_continues_prev": bool(current.get("continues_prev")),
        }
        pair = {
            "pair_id": pair_id,
            "previous_table_id": previous.get("table_id"),
            "previous_page": int(previous.get("page", 0)),
            "continuation_table_id": current.get("table_id"),
            "continuation_page": page,
            "status": "candidate_requires_review",
            "auto_merged": False,
            "evidence": evidence,
        }
        pairs.append(pair)
        used_previous.add(str(previous.get("table_id", "")))
        current["continues_prev"] = True
        current["continuation_pair_id"] = pair_id
        previous["continued_on_next_page"] = True
        previous["continuation_pair_id"] = pair_id

    paired_ids = {p["continuation_table_id"] for p in pairs}
    unpaired = [
        {"table_id": t.get("table_id"), "page": t.get("page"), "reason": "no_conservative_adjacent_page_match"}
        for t in originally_flagged
        if t.get("table_id") not in paired_ids
    ]
    return pairs, unpaired


def analyze_layout_quality(
    raw_page_records: list[dict[str, Any]],
    page_coverage: list[dict[str, Any]],
    tables: list[dict[str, Any]],
    equations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute non-multimodal layout metrics; every anomaly is an advisory, never a parse gate.

    Only backend-observed text geometry is used. Synthetic fallback bboxes are not treated as
    evidence of overflow. Normal CJK/Greek text, titles, and ordinary footnote sizes are not
    missing-glyph or font-size anomalies.
    """
    coverage_by_page = {int(c["page"]): c for c in page_coverage}
    pages: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    anomaly_truncated = False

    def add_anomaly(entry: dict[str, Any]) -> None:
        nonlocal anomaly_truncated
        if len(anomalies) < 200:
            anomalies.append({"severity": "ADVISORY_WARN", **entry})
        else:
            anomaly_truncated = True

    for rec in raw_page_records:
        page = int(rec.get("page", 0))
        width = float(rec.get("page_w", 595.0))
        height = float(rec.get("page_h", 842.0))
        items = [it for it in (rec.get("layout_items") or []) if str(it.get("text", "")).strip()]
        source = str(rec.get("geometry_source") or "unavailable")
        sizes = [float(it["size"]) for it in items if float(it.get("size", 0.0) or 0.0) > 0.0 and math.isfinite(float(it.get("size", 0.0) or 0.0))]
        med_size = float(median(sizes)) if sizes else None
        overflow_count = 0
        abnormal_size_count = 0
        malformed_count = 0

        for item in items:
            text = str(item.get("text", "")).strip()
            raw_bbox = item.get("bbox") or []
            try:
                bbox = [float(x) for x in raw_bbox[:4]]
                valid = len(bbox) == 4 and all(math.isfinite(x) for x in bbox) and bbox[2] >= bbox[0] and bbox[3] >= bbox[1]
            except (TypeError, ValueError):
                bbox, valid = [], False
            if not valid:
                malformed_count += 1
                add_anomaly({"category": "malformed_text_bbox", "page": page, "bbox": raw_bbox, "detail": "Non-finite, inverted, or incomplete backend text bbox."})
                continue
            overflow = max(0.0, -bbox[0], -bbox[1], bbox[2] - width, bbox[3] - height)
            if overflow > 2.0:
                overflow_count += 1
                add_anomaly({
                    "category": "text_bbox_page_overflow",
                    "page": page,
                    "bbox": [round(x, 3) for x in bbox],
                    "overflow_pt": round(overflow, 3),
                    "text_sample": text[:120],
                    "detail": "Observed text bbox exceeds the PDF page rectangle by more than the 2 pt tolerance.",
                })
            size = float(item.get("size", 0.0) or 0.0)
            tiny = 0.0 < size < 4.0
            huge = bool(med_size and len(sizes) >= 8 and size > max(36.0, 4.0 * med_size) and bbox[1] > 0.20 * height)
            if tiny or huge:
                abnormal_size_count += 1
                add_anomaly({
                    "category": "extreme_font_size_risk",
                    "page": page,
                    "bbox": [round(x, 3) for x in bbox],
                    "font": str(item.get("font", "")),
                    "font_size_pt": round(size, 3),
                    "page_median_font_size_pt": round(med_size, 3) if med_size else None,
                    "text_sample": text[:120],
                    "detail": "Conservative extreme-size candidate (<4 pt, or very large outside the page header); review, do not auto-correct.",
                })

        page_text = "\n".join(str(it.get("text", "")) for it in items)
        garble = pua_cid_stats(page_text)
        replacement_count = page_text.count("\ufffd")
        glyph_risk = bool(garble["garbled"] or replacement_count)
        if glyph_risk:
            sample_item = next(
                (it for it in items if pua_cid_stats(str(it.get("text", "")))["garbled"] or "\ufffd" in str(it.get("text", ""))),
                None,
            ) or next((it for it in items if CID_RE.search(str(it.get("text", ""))) or "\ufffd" in str(it.get("text", ""))), None)
            add_anomaly({
                "category": "missing_glyph_or_broken_tounicode_risk",
                "page": page,
                "bbox": (sample_item or {}).get("bbox"),
                "text_sample": str((sample_item or {}).get("text", page_text))[:120],
                "signal_counts": {**garble, "replacement_char_count": replacement_count},
                "detail": "Strong PUA/CID or U+FFFD signal; Unicode CJK/Greek characters alone are never flagged.",
            })

        cov = coverage_by_page.get(page)
        page_entry = {
            "page": page,
            "page_width_pt": round(width, 3),
            "page_height_pt": round(height, 3),
            "coverage_status": "checked_pre_recovery" if cov else "not_applicable_sparse_or_no_native_text",
            "coverage_ratio": cov.get("coverage_ratio") if cov else None,
            "raw_non_ws_chars": cov.get("raw_non_ws_chars") if cov else len(re.sub(r"\s+", "", str(rec.get("raw_text", "")))),
            "parsed_non_ws_chars": cov.get("parsed_non_ws_chars") if cov else None,
            "missing_line_count": cov.get("missing_line_count") if cov else None,
            "geometry_source": source,
            "text_item_count": len(items),
            "font_size_min_pt": round(min(sizes), 3) if sizes else None,
            "font_size_median_pt": round(med_size, 3) if med_size else None,
            "font_size_max_pt": round(max(sizes), 3) if sizes else None,
            "text_bbox_overflow_count": overflow_count,
            "malformed_text_bbox_count": malformed_count,
            "extreme_font_size_count": abnormal_size_count,
            "missing_glyph_risk": glyph_risk,
            "glyph_signal_counts": {**garble, "replacement_char_count": replacement_count},
        }
        pages.append(page_entry)

    equation_index = [
        {
            "eq_id": eq.get("eq_id"),
            "page": eq.get("page"),
            "number": eq.get("number"),
            "bbox": eq.get("bbox"),
            "latex_balanced": eq.get("latex_balanced"),
        }
        for eq in sorted(equations, key=lambda e: (int(e.get("page", 0)), str(e.get("eq_id", ""))))
    ]
    formula_page_index: dict[str, list[str]] = {}
    for eq in equation_index:
        formula_page_index.setdefault(str(eq["page"]), []).append(str(eq["eq_id"]))

    pairs, unpaired = pair_cross_page_tables(tables, raw_page_records)
    return {
        "schema_version": "reading-pdf-parser/layout-quality/v5",
        "severity_policy": "All layout anomalies are ADVISORY_WARN and do not change parse exit status.",
        "pages": pages,
        "continuation_pairs": pairs,
        "unpaired_continuation_tables": unpaired,
        "equation_index": equation_index,
        "formula_page_index": formula_page_index,
        "anomaly_count_reported": len(anomalies),
        "anomaly_truncated": anomaly_truncated,
        "anomalies": anomalies,
        "limitations": [
            "Coverage ratios are pre-recovery native-text reconciliation metrics; sparse/scanned pages are not scored as zero coverage.",
            "Geometry requires exact backend spans/characters; pdftotext-only and plain-text fallback runs report geometry as unavailable.",
            "Continuation pairs and layout anomalies are review candidates, not proof of semantic table continuity or visible corruption.",
        ],
    }


def _md_cell(value: Any) -> str:
    if value is None:
        return "n/a"
    return str(value).replace("|", "\\|").replace("\n", " ")


def build_layout_quality_report(layout: dict[str, Any], source_file: str) -> str:
    """Render the deterministic one-step V5 layout quality Markdown deliverable."""
    lines = [
        "# Layout Quality Report",
        "",
        f"- Source: `{source_file}`",
        "- Policy: geometric and glyph findings are `ADVISORY_WARN`; parse remains rc=0 for heuristic findings.",
        "- Coverage is measured before `recovered_fallback` insertion; inspect `document_structure.json` for recovered lines.",
        "",
        "## 1. Per-page coverage and geometry",
        "",
        "| Page | Coverage | Raw non-ws | Parsed non-ws | Missing lines | Page size (pt) | Geometry source | BBox overflow | Extreme sizes | Glyph risk |",
        "|---:|---:|---:|---:|---:|---|---|---:|---:|---|",
    ]
    for page in layout["pages"]:
        ratio = page["coverage_ratio"]
        ratio_text = f"{100.0 * float(ratio):.2f}%" if ratio is not None else page["coverage_status"]
        lines.append(
            f"| {page['page']} | {ratio_text} | {_md_cell(page['raw_non_ws_chars'])} | {_md_cell(page['parsed_non_ws_chars'])} | "
            f"{_md_cell(page['missing_line_count'])} | {page['page_width_pt']}×{page['page_height_pt']} | {page['geometry_source']} | "
            f"{page['text_bbox_overflow_count']} | {page['extreme_font_size_count']} | {'yes' if page['missing_glyph_risk'] else 'no'} |"
        )
    if not layout["pages"]:
        lines.append("| n/a | no extractable page records | n/a | n/a | n/a | n/a | unavailable | 0 | 0 | no |")

    lines.extend([
        "",
        "## 2. Cross-page continuation-table pairs",
        "",
        "Pairs are conservative candidates only; no rows or cells are auto-merged.",
        "",
        "| Pair | Previous table/page | Continuation table/page | Header Jaccard | Explicit flag | Status |",
        "|---|---|---|---:|---|---|",
    ])
    for pair in layout["continuation_pairs"]:
        ev = pair["evidence"]
        lines.append(
            f"| {pair['pair_id']} | {pair['previous_table_id']} / p{pair['previous_page']} | "
            f"{pair['continuation_table_id']} / p{pair['continuation_page']} | {ev['header_jaccard']:.4f} | "
            f"{str(ev['explicit_continues_prev']).lower()} | {pair['status']} |"
        )
    if not layout["continuation_pairs"]:
        lines.append("| none | n/a | n/a | n/a | n/a | no conservative pair detected; not proof of absence |")
    for unpaired in layout["unpaired_continuation_tables"]:
        lines.append(f"| unpaired | n/a | {unpaired['table_id']} / p{unpaired['page']} | n/a | true | {unpaired['reason']} |")

    lines.extend([
        "",
        "## 3. Formula and page index",
        "",
        "| Equation | Page | Printed number | BBox | LaTeX balanced |",
        "|---|---:|---|---|---|",
    ])
    for eq in layout["equation_index"]:
        lines.append(f"| {eq['eq_id']} | {eq['page']} | {_md_cell(eq['number'])} | `{_md_cell(eq['bbox'])}` | {_md_cell(eq['latex_balanced'])} |")
    if not layout["equation_index"]:
        lines.append("| none | n/a | n/a | n/a | n/a |")

    lines.extend([
        "",
        "## 4. Non-multimodal layout anomaly index",
        "",
        "| Severity | Page | Category | BBox | Detail |",
        "|---|---:|---|---|---|",
    ])
    for item in layout["anomalies"]:
        lines.append(
            f"| {item['severity']} | {item.get('page')} | {item['category']} | `{_md_cell(item.get('bbox'))}` | {_md_cell(item.get('detail'))} |"
        )
    if not layout["anomalies"]:
        lines.append("| n/a | n/a | none detected | n/a | No checked anomaly; unavailable backends and unscored pages remain limitations. |")
    if layout["anomaly_truncated"]:
        lines.extend(["", "Anomaly detail list was capped at 200 entries; per-page counts retain all detections."])
    lines.extend(["", "## 5. Limits", ""] + [f"- {note}" for note in layout["limitations"]] + [""])
    return "\n".join(lines)


def render_markdown(blocks: list[dict[str, Any]], tables: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for b in blocks:
        src_tag = f" source={b.get('source', 'native')}" if b.get("source") and b.get("source") != "native" else ""
        rev_tag = " needs_review=true" if b.get("needs_review") else ""
        btype_tag = f" block_type={b['block_type']}" if b.get("block_type") else ""
        anchor = f"<!-- {b['block_id']} page={b['page']} bbox={b['bbox']}{src_tag}{btype_tag}{rev_tag} -->"
        if b.get("type") == "heading":
            lines.append(f"{'#' * int(b.get('level', 2))} {b['text']}\n{anchor}\n")
        else:
            lines.append(f"{b['text']}\n{anchor}\n")
    for t in tables:
        lines.append(
            f"\n<!-- {t['table_id']} page={t['page']} bbox={t['bbox']} "
            f"method={t.get('extraction_method', 'native')} continues_prev={t['continues_prev']} -->"
        )
        md = t.get("markdown") or format_markdown_table(t.get("headers", []), t.get("rows", []))
        if md:
            lines.append(md)
    return "\n".join(lines).strip() + "\n"


def run_self_test() -> int:
    """Comprehensive unit tests covering all V3 features."""
    # 1. Page spec parsing
    assert parse_page_spec("1,3-5,8", max_page=10) == {1, 3, 4, 5, 8}
    assert parse_page_spec("5-3,99", max_page=6) == {3, 4, 5}

    # 2. Sparse two-column guard: 2 short side-by-side phrases must NOT split as 2-col
    sparse_blocks = [
        {"bbox": [50, 100, 220, 116], "text": "Received: 12 Jan 2025", "type": "paragraph", "garble_flags": []},
        {"bbox": [360, 100, 540, 116], "text": "Accepted: 04 Mar 2025", "type": "paragraph", "garble_flags": []},
        {"bbox": [50, 130, 240, 146], "text": "DOI: 10.1000/demo", "type": "paragraph", "garble_flags": []},
    ]
    sparse_sorted = xy_cut_sort(sparse_blocks, page_w=600.0, page_h=800.0)
    assert all(b.get("column", 0) == 0 for b in sparse_sorted), f"Sparse phrases misclassified as 2-col: {sparse_sorted}"
    assert [b["text"] for b in sparse_sorted] == [
        "Received: 12 Jan 2025",
        "Accepted: 04 Mar 2025",
        "DOI: 10.1000/demo",
    ]

    # 3. Genuine 2-column XY-Cut + marginalia isolation + ligatures + de-hyphenation + heading clamping + equation pairing
    sample_pages = [
        (
            1,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 40], "text": "Journal of AI Science Vol. 1", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 60, 560, 100], "text": "Paper Title Spanning Full Width", "type": "paragraph", "garble_flags": []},
                {"bbox": [310, 130, 560, 165], "text": "Right col line 1 with E = mc^2 (1)", "type": "paragraph", "garble_flags": []},
                {"bbox": [310, 175, 560, 225], "text": "Right col line 2 de-\nhyphenated text.", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 130, 285, 160], "text": "1. Introduction", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 170, 285, 240], "text": "Left col para with fi ligature: \ufb01nal.", "type": "paragraph", "garble_flags": []},
                {"bbox": [280, 760, 320, 780], "text": "1", "type": "paragraph", "garble_flags": []},
            ],
        ),
        (
            2,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 40], "text": "Journal of AI Science Vol. 2", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 130, 285, 160], "text": "1.1.1 Deep Subsection Jump Clamped", "type": "paragraph", "garble_flags": []},
                {"bbox": [280, 760, 320, 780], "text": "2", "type": "paragraph", "garble_flags": []},
            ],
        ),
        (
            3,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 40], "text": "Journal of AI Science Vol. 3", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 130, 285, 160], "text": "2. Conclusion", "type": "paragraph", "garble_flags": []},
            ],
        ),
    ]
    for _, _, _, blks in sample_pages:
        for b in blks:
            b["text"] = clean_ligatures(b["text"])
    kept, marg = isolate_marginalia(sample_pages)
    p1_texts = [b["text"] for b in kept if b["page"] == 1]
    assert p1_texts[0].startswith("Paper Title"), f"Spanning title should be first: {p1_texts}"
    assert p1_texts[1] == "1. Introduction" and "final." in p1_texts[2], f"Left col must precede right col: {p1_texts}"
    assert p1_texts[3].startswith("Right col line 1") and "dehyphenated" in p1_texts[4], f"Right col order/dehyphen failed: {p1_texts}"
    assert len(marg) >= 5, f"Headers and page numbers must be isolated: {marg}"
    secs, eqs = build_sections_and_equations(kept)
    assert secs[0]["level"] == 2 and secs[1]["level"] == 3 and secs[2]["level"] == 2, f"Heading jump clamp failed: {secs}"
    assert len(eqs) == 1 and eqs[0]["number"] == "(1)" and eqs[0]["latex_balanced"] is True

    # 4. Booktabs vector table recovery + internal body-block deduplication
    rules = [
        {"x0": 60.0, "x1": 520.0, "y": 200.0},
        {"x0": 60.0, "x1": 520.0, "y": 225.0},
        {"x0": 60.0, "x1": 520.0, "y": 285.0},
    ]
    regions = detect_booktabs_regions(rules, page_w=600.0, page_h=800.0)
    assert len(regions) == 1 and regions[0]["mid_rule_y"] == 225.0, f"Booktabs region failed: {regions}"
    tbl_words = [
        {"x0": 70, "y0": 205, "x1": 130, "y1": 218, "text": "Catalyst"},
        {"x0": 260, "y0": 205, "x1": 310, "y1": 218, "text": "Yield"},
        {"x0": 420, "y0": 205, "x1": 470, "y1": 218, "text": "TOF"},
        {"x0": 70, "y0": 235, "x1": 115, "y1": 248, "text": "Pt/C"},
        {"x0": 260, "y0": 235, "x1": 300, "y1": 248, "text": "84.2%"},
        {"x0": 420, "y0": 235, "x1": 455, "y1": 248, "text": "12.1"},
        {"x0": 70, "y0": 260, "x1": 130, "y1": 273, "text": "Ru/TiO2"},
        {"x0": 260, "y0": 260, "x1": 300, "y1": 273, "text": "91.6%"},
        {"x0": 420, "y0": 260, "x1": 455, "y1": 273, "text": "18.4"},
    ]
    rec_tbl = reconstruct_whitespace_table(tbl_words, region_bbox=regions[0]["bbox"], mid_rule_y=regions[0]["mid_rule_y"])
    assert rec_tbl is not None and rec_tbl["headers"] == ["Catalyst", "Yield", "TOF"], f"Booktabs parse failed: {rec_tbl}"
    assert rec_tbl["rows"] == [["Pt/C", "84.2%", "12.1"], ["Ru/TiO2", "91.6%", "18.4"]]

    body_plus_dup = [
        {"bbox": [60, 150, 520, 180], "text": "Table 1. Catalytic performance.", "type": "caption", "garble_flags": []},
        {"bbox": [70, 235, 455, 273], "text": "Pt/C 84.2% 12.1 Ru/TiO2 91.6% 18.4", "type": "paragraph", "garble_flags": []},
    ]
    deduped, removed_cnt = suppress_table_internal_blocks(body_plus_dup, [rec_tbl["bbox"]])
    assert removed_cnt == 1 and len(deduped) == 1, f"Internal table block dedup failed: {deduped}"

    # 5. Pure whitespace-aligned borderless table fallback
    ws_tables = detect_whitespace_aligned_tables(tbl_words, existing_table_bboxes=[])
    assert len(ws_tables) == 1 and ws_tables[0]["headers"] == ["Catalyst", "Yield", "TOF"]

    # 6. Selective OCR overlay merge (skip healthy native overlap; replace garbled & preserve provenance)
    native_mix = [
        {"bbox": [50, 100, 300, 130], "text": "Healthy native sentence.", "type": "paragraph", "garble_flags": [], "source": "native"},
        {"bbox": [50, 150, 300, 180], "text": "\ue001\ue002\ue003 (cid:12)(cid:13)", "type": "paragraph", "garble_flags": ["pua_cid_garbled"], "source": "native"},
    ]
    ocr_candidates = [
        {"bbox": [55, 105, 290, 125], "text": "Healthy native sentence OCR dup", "confidence": 92.0},
        {"bbox": [52, 152, 295, 176], "text": "Recovered formula α + β = γ", "confidence": 88.5},
        {"bbox": [52, 210, 295, 232], "text": "Image-only scanned caption line", "confidence": 91.0},
    ]
    merged_blks, prov = merge_ocr_overlay(native_mix, ocr_candidates)
    merged_texts = [b["text"] for b in merged_blks]
    assert "Healthy native sentence." in merged_texts
    assert "Healthy native sentence OCR dup" not in merged_texts, "OCR must not duplicate healthy native text"
    assert "Recovered formula α + β = γ" in merged_texts
    assert "Image-only scanned caption line" in merged_texts
    assert len(prov) == 1 and "(cid:12)" in prov[0]["original_text"], f"Garbled provenance missing: {prov}"

    # 7. PUA/CID & LaTeX balance
    assert pua_cid_stats("\ue001\ue002 bad")["garbled"] is True
    assert pua_cid_stats("clean text")["garbled"] is False
    assert check_latex_balance(r"\left( x \right)") and not check_latex_balance(r"\left( x")

    # 8. Safer Header/Footer Filter: NEVER drop footnotes, captions, equations, or sentence continuations in top/bottom bands
    protected_pages = [
        (
            1,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 38], "text": "Journal of Catalysis Vol. 1", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 715, 560, 732], "text": "* Corresponding author: prof@uni.edu", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 735, 560, 750], "text": "Fig. 2. Catalyst stability over 50 h.", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 752, 560, 768], "text": "k = A exp(-Ea / RT) (1)", "type": "paragraph", "garble_flags": []},
                {"bbox": [280, 772, 320, 788], "text": "1", "type": "paragraph", "garble_flags": []},
            ],
        ),
        (
            2,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 38], "text": "Journal of Catalysis Vol. 2", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 715, 560, 732], "text": "* Corresponding author: prof@uni.edu", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 735, 560, 750], "text": "1 Footnote explaining buffer pH calibration.", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 752, 560, 768], "text": "indicating that the reaction follows first-order kinetics.", "type": "paragraph", "garble_flags": []},
                {"bbox": [280, 772, 320, 788], "text": "2", "type": "paragraph", "garble_flags": []},
            ],
        ),
        (
            3,
            600.0,
            800.0,
            [
                {"bbox": [40, 20, 560, 38], "text": "Journal of Catalysis Vol. 3", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 715, 560, 732], "text": "* Corresponding author: prof@uni.edu", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 735, 560, 750], "text": "† Values averaged over triplicate kinetic runs.", "type": "paragraph", "garble_flags": []},
                {"bbox": [40, 752, 560, 768], "text": "表 1 不同温度下的催化转化率对比", "type": "paragraph", "garble_flags": []},
                {"bbox": [280, 772, 320, 788], "text": "3", "type": "paragraph", "garble_flags": []},
            ],
        ),
    ]
    prot_kept, prot_marg = isolate_marginalia(protected_pages)
    prot_kept_texts = [b["text"] for b in prot_kept]
    prot_marg_texts = [m["text"] for m in prot_marg]
    assert any("* Corresponding author" in t for t in prot_kept_texts), f"Footnote dropped into marginalia: {prot_marg_texts}"
    assert any("Fig. 2." in t for t in prot_kept_texts), f"Caption dropped into marginalia: {prot_marg_texts}"
    assert any("k = A exp(-Ea / RT) (1)" in t for t in prot_kept_texts), f"Equation dropped into marginalia: {prot_marg_texts}"
    assert any("1 Footnote explaining" in t for t in prot_kept_texts), f"Numbered footnote dropped: {prot_marg_texts}"
    assert any("indicating that the reaction" in t for t in prot_kept_texts), f"Sentence continuation dropped: {prot_marg_texts}"
    assert any("† Values averaged" in t for t in prot_kept_texts), f"Dagger footnote dropped: {prot_marg_texts}"
    assert any("表 1 不同温度下的催化转化率对比" in t for t in prot_kept_texts), f"ZH table caption dropped: {prot_marg_texts}"
    assert len(prot_marg) == 6, f"Only 3 running headers + 3 page numbers should be isolated, got {prot_marg}"

    # 9. Page-Level Coverage Reconciliation & Missing-Line Auto-Recovery
    raw_p1_lines = [
        {"text": "1. Experimental Section", "bbox": [50.0, 80.0, 260.0, 96.0]},
        {"text": "Catalytic hydrogenation was performed in a fixed-bed stainless steel reactor at 350 C and 2.5 MPa.", "bbox": [50.0, 110.0, 540.0, 126.0]},
        {"text": "Product streams were analyzed online by gas chromatography equipped with FID and TCD detectors.", "bbox": [50.0, 132.0, 540.0, 148.0]},
        {"text": "Fig. 4. In-situ XRD diffractograms of spent Ru/TiO2 catalyst after 50 h stability testing.", "bbox": [50.0, 680.0, 540.0, 696.0]},
        {"text": "* Supplementary kinetic raw data are archived in Table S2 with standard error bounds.", "bbox": [50.0, 720.0, 540.0, 736.0]},
    ]
    raw_records = [
        {
            "page": 1,
            "page_w": 600.0,
            "page_h": 800.0,
            "raw_text": "\n".join(x["text"] for x in raw_p1_lines),
            "raw_lines": raw_p1_lines,
            "is_native": True,
        },
        {
            "page": 2,
            "page_w": 600.0,
            "page_h": 800.0,
            "raw_text": "2. Conclusion\nThe bifunctional catalyst achieved 91.6% yield over 50 h without measurable deactivation.",
            "raw_lines": [
                {"text": "2. Conclusion", "bbox": [50.0, 80.0, 200.0, 96.0]},
                {"text": "The bifunctional catalyst achieved 91.6% yield over 50 h without measurable deactivation.", "bbox": [50.0, 110.0, 540.0, 126.0]},
            ],
            "is_native": True,
        },
    ]
    partial_kept = [
        {"block_id": "p1_b01", "page": 1, "bbox": [50.0, 80.0, 260.0, 96.0], "type": "heading", "reading_order": 1, "text": "1. Experimental Section", "garble_flags": [], "source": "native"},
        {"block_id": "p1_b02", "page": 1, "bbox": [50.0, 110.0, 540.0, 148.0], "type": "paragraph", "reading_order": 2, "text": "Catalytic hydrogenation was performed in a fixed-bed stainless steel reactor at 350 C and 2.5 MPa.\nProduct streams were analyzed online by gas chromatography equipped with FID and TCD detectors.", "garble_flags": [], "source": "native"},
        {"block_id": "p2_b01", "page": 2, "bbox": [50.0, 80.0, 200.0, 96.0], "type": "heading", "reading_order": 1, "text": "2. Conclusion", "garble_flags": [], "source": "native"},
        {"block_id": "p2_b02", "page": 2, "bbox": [50.0, 110.0, 540.0, 126.0], "type": "paragraph", "reading_order": 2, "text": "The bifunctional catalyst achieved 91.6% yield over 50 h without measurable deactivation.", "garble_flags": [], "source": "native"},
    ]
    cov_res = reconcile_page_coverage(raw_records, partial_kept, tables=[], marginalia=[], threshold=0.88, auto_recover=True)
    assert len(cov_res["low_coverage_pages"]) == 1, f"Expected page 1 flagged as low coverage: {cov_res}"
    lcp = cov_res["low_coverage_pages"][0]
    assert lcp["page"] == 1 and lcp["coverage_ratio"] < 0.88 and lcp["missing_line_count"] == 2 and lcp["recovered_count"] == 2, f"Unexpected low_coverage_pages entry: {lcp}"
    rec_blocks = [b for b in cov_res["blocks"] if b.get("block_type") == "recovered_fallback"]
    assert len(rec_blocks) == 2 and all(b.get("needs_review") is True and b.get("page") == 1 and len(b.get("bbox", [])) == 4 for b in rec_blocks), f"Recovered fallback blocks invalid: {rec_blocks}"
    p1_orders = [b["reading_order"] for b in cov_res["blocks"] if b["page"] == 1]
    assert p1_orders == [1, 2, 3, 4], f"Reading order must stay strictly monotonic after recovery: {p1_orders}"
    assert len(cov_res["uncertainty"]) == 1

    # 10. V5 layout quality: conservative continuation pairing, formula index, geometry & glyph risks
    layout_records = [
        {
            "page": 1,
            "page_w": 600.0,
            "page_h": 800.0,
            "raw_text": "Title\n" + "\n".join(f"Normal body line {i} with α and 中文." for i in range(8)),
            "layout_items": (
                [{"text": "A Normal 18 pt Title", "bbox": [50, 45, 350, 66], "size": 18.0, "font": "TitleFont"}]
                + [
                    {"text": f"Normal body line {i} with α and 中文.", "bbox": [50, 100 + i * 20, 350, 112 + i * 20], "size": 10.0, "font": "BodyFont"}
                    for i in range(8)
                ]
                + [{"text": "* Ordinary footnote", "bbox": [50, 730, 220, 739], "size": 7.0, "font": "FootnoteFont"}]
            ),
            "geometry_source": "pymupdf_spans",
        }
    ]
    good_layout = analyze_layout_quality(
        layout_records,
        [{"page": 1, "coverage_ratio": 1.0, "raw_non_ws_chars": 300, "parsed_non_ws_chars": 300, "missing_line_count": 0}],
        tables=[],
        equations=[{"eq_id": "eq_1", "page": 1, "number": "(1)", "bbox": [50, 400, 250, 420], "latex_balanced": True}],
    )
    assert good_layout["anomalies"] == [], f"Normal titles/footnotes/CJK/Greek must not be flagged: {good_layout['anomalies']}"
    assert good_layout["formula_page_index"] == {"1": ["eq_1"]}
    bad_items = [
        {"text": "overflow beyond right edge", "bbox": [560, 100, 612, 112], "size": 10.0, "font": "BodyFont"},
        {"text": "tiny malformed extraction", "bbox": [50, 150, 180, 153], "size": 2.5, "font": "BodyFont"},
        {"text": "\ue001\ue002 (cid:12)(cid:13) ", "bbox": [50, 200, 250, 214], "size": 10.0, "font": "BrokenFont"},
    ]
    bad_layout = analyze_layout_quality(
        [{**layout_records[0], "layout_items": bad_items}],
        [], tables=[], equations=[],
    )
    bad_categories = {a["category"] for a in bad_layout["anomalies"]}
    assert {"text_bbox_page_overflow", "extreme_font_size_risk", "missing_glyph_or_broken_tounicode_risk"} <= bad_categories, bad_layout

    continuation_tables = [
        {"table_id": "t_p1_1", "page": 1, "bbox": [50, 600, 550, 790], "headers": ["A", "B"], "rows": [["1", "2"]], "continues_prev": False},
        {"table_id": "t_p2_1", "page": 2, "bbox": [50, 40, 550, 180], "headers": ["A", "B"], "rows": [["3", "4"]], "continues_prev": False},
    ]
    pair_layout = analyze_layout_quality(
        [
            {"page": 1, "page_w": 600.0, "page_h": 800.0, "raw_text": "", "layout_items": []},
            {"page": 2, "page_w": 600.0, "page_h": 800.0, "raw_text": "", "layout_items": []},
        ],
        [], tables=continuation_tables, equations=[],
    )
    assert len(pair_layout["continuation_pairs"]) == 1, pair_layout
    assert continuation_tables[1]["continues_prev"] is True and continuation_tables[1]["continuation_pair_id"] == "table_pair_1"
    report_md = build_layout_quality_report(good_layout, "synthetic.pdf")
    assert "Per-page coverage" in report_md and "Cross-page continuation-table pairs" in report_md and "Formula and page index" in report_md
    assert "100.00%" in report_md and "eq_1" in report_md

    print("pdf_parser_toolkit.py V5 self-test PASSED (V4 parsing plus layout report, table pairs, formula/page index, conservative geometry & glyph risks)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Scientific PDF parser toolkit (V5) for Reading-01 with automatic layout_quality_report.md.")
    sub = ap.add_subparsers(dest="cmd")

    p_probe = sub.add_parser("probe", help="Inspect runtime backends and per-page PDF health")
    p_probe.add_argument("--input", required=True, help="Input PDF or text path")
    p_probe.add_argument("--out", help="Optional JSON output path for probe report")

    p_parse = sub.add_parser("parse", help="Parse PDF/text into JSON IR + Markdown + layout_quality_report.md")
    p_parse.add_argument("--input", required=True, help="Input PDF or text path")
    p_parse.add_argument("--mode", choices=["auto", "native", "ocr"], default="auto", help="Extraction mode")
    p_parse.add_argument("--ocr-pages", default=None, help="Explicit 1-indexed pages for OCR overlay, e.g. '1,3-5'")
    p_parse.add_argument("--ocr-dpi", type=int, default=240, help="Rasterization DPI for OCR (default: 240)")
    p_parse.add_argument("--ocr-lang", default="eng+chi_sim", help="Tesseract language spec (default: eng+chi_sim)")
    p_parse.add_argument("--coverage-threshold", type=float, default=0.88, help="Min native-page char coverage ratio before flagging/recovery (default: 0.88)")
    p_parse.add_argument("--no-auto-recover", action="store_true", help="Disable appending recovered_fallback blocks on low-coverage pages")
    p_parse.add_argument("--out-json", required=True, help="Output path for document_structure.json")
    p_parse.add_argument("--out-md", required=True, help="Output path for parsed_document.md")
    p_parse.add_argument("--layout-report", help="Optional layout report path (default: layout_quality_report.md beside --out-md)")

    p_render = sub.add_parser("render", help="Render PDF pages to PNG for visual inspection")
    p_render.add_argument("--input", required=True, help="Input PDF path")
    p_render.add_argument("--pages", default=None, help="Page range spec, e.g. '1,3-5' (default: first --max-pages)")
    p_render.add_argument("--dpi", type=int, default=180, help="Render DPI (default: 180)")
    p_render.add_argument("--max-pages", type=int, default=10, help="Max pages when --pages omitted (default: 10)")
    p_render.add_argument("--out-dir", required=True, help="Output directory for page_NNN.png files")

    ap.add_argument("--self-test", action="store_true", help="Run built-in V5 unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "probe":
        inp = Path(args.input)
        caps = detect_backends()
        res = extract_pdf_pages(inp, mode="native")
        pages = res["pages_blocks"]
        total_chars = sum(len(b["text"]) for _, _, _, blks in pages for b in blks)
        needs_ocr_pages = [ph["page"] for ph in res["page_health"] if ph.get("needs_ocr")]
        info = {
            "input": str(inp),
            "exists": inp.exists(),
            "is_encrypted": res["is_encrypted"],
            "backends": caps,
            "selected_backend": res["backend"],
            "page_count": len(pages),
            "chars_per_page": round(total_chars / max(1, len(pages)), 1),
            "tables_detected": len(res["tables"]),
            "recommended_mode": "auto" if needs_ocr_pages else "native",
            "recommended_ocr_pages": needs_ocr_pages,
            "page_health": res["page_health"],
            "uncertainty": res["uncertainty"],
        }
        txt = json.dumps(info, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0

    if args.cmd == "parse":
        inp = Path(args.input)
        res = extract_pdf_pages(
            inp,
            mode=args.mode,
            ocr_pages_spec=args.ocr_pages,
            ocr_dpi=args.ocr_dpi,
            ocr_lang=args.ocr_lang,
        )
        kept, marg = isolate_marginalia(res["pages_blocks"])
        cov = reconcile_page_coverage(
            res.get("raw_page_records") or [],
            kept,
            res["tables"],
            marg,
            threshold=args.coverage_threshold,
            auto_recover=not args.no_auto_recover,
        )
        kept = cov["blocks"]
        all_uncertainty = list(res["uncertainty"]) + list(cov["uncertainty"])
        sections, equations = build_sections_and_equations(kept)
        layout = analyze_layout_quality(
            res.get("raw_page_records") or [],
            cov["page_coverage"],
            res["tables"],
            equations,
        )
        total_chars = sum(len(b["text"]) for b in kept)
        layout_report_path = Path(args.layout_report) if args.layout_report else Path(args.out_md).parent / "layout_quality_report.md"
        ir = {
            "schema_version": "reading-pdf-parser/v5",
            "source_file": inp.name,
            "backend_used": res["backend"],
            "page_count": len(res["pages_blocks"]),
            "quality_summary": {
                "chars_per_page": round(total_chars / max(1, len(res["pages_blocks"])), 1),
                "ocr_pages_applied": res["ocr_pages_applied"],
                "deduped_table_blocks": res["deduped_table_blocks"],
                "garbled_blocks_remaining": sum(1 for b in kept if "pua_cid_garbled" in (b.get("garble_flags") or [])),
                "tables_by_method": dict(Counter(t.get("extraction_method", "native") for t in res["tables"])),
                "coverage_threshold": args.coverage_threshold,
                "low_coverage_page_count": len(cov["low_coverage_pages"]),
                "recovered_fallback_blocks": cov["recovered_fallback_count"],
                "page_coverage": cov["page_coverage"],
            },
            "low_coverage_pages": cov["low_coverage_pages"],
            "sections": sections,
            "blocks": kept,
            "tables": res["tables"],
            "equations": equations,
            "marginalia": marg,
            "garbled_provenance": res["garbled_provenance"],
            "layout_quality": layout,
            "layout_quality_report": str(layout_report_path),
            "uncertainty": all_uncertainty,
        }
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_md).write_text(render_markdown(kept, res["tables"]), encoding="utf-8")
        layout_report_path.parent.mkdir(parents=True, exist_ok=True)
        layout_report_path.write_text(build_layout_quality_report(layout, inp.name), encoding="utf-8")
        print(
            f"Parsed {len(kept)} blocks, {len(sections)} sections, {len(res['tables'])} tables, "
            f"{len(equations)} equations, {len(res['ocr_pages_applied'])} OCR page(s), "
            f"{len(cov['low_coverage_pages'])} low-coverage page(s) ({cov['recovered_fallback_count']} recovered_fallback); "
            f"layout report: {layout_report_path} ({layout['anomaly_count_reported']} advisory finding(s), "
            f"{len(layout['continuation_pairs'])} continuation pair candidate(s))."
        )
        return 1 if (res.get("is_encrypted") or res["backend"] in {"missing_input", "unavailable"}) else 0

    if args.cmd == "render":
        inp = Path(args.input)
        pages_set = parse_page_spec(args.pages) if args.pages else None
        rep = render_pdf_pages(inp, pages_set, dpi=args.dpi, out_dir=Path(args.out_dir), max_pages=args.max_pages)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep.get("ok") else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
