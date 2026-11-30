#!/usr/bin/env python3
"""Reading-01 red candidate: dependency-light, auditable scientific PDF parsing.

Only the Python standard library is mandatory. fitz/pdfplumber/pypdf/pdftotext are
optional extraction backends; fitz/pdftoppm render; tesseract performs real OCR.
The parser never substitutes fake OCR or visual inspection for unavailable tools.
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
from typing import Any

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u0002": "-", "\u00a0": " "}
CID_RE = re.compile(r"\(cid:\d+\)")
PAGE_NUM_RE = re.compile(r"^(?:page\s*)?[-–—]?\s*\d{1,4}\s*[-–—]?$", re.I)
CAPTION_RE = re.compile(r"^(?:Fig(?:ure)?\.?|Table|Scheme|图|表)\s*[S]?\d+", re.I)
EQ_NUM_RE = re.compile(r"\((?:Eq\.?\s*)?(\d+(?:\.\d+)?)\)\s*$")
HEADING_RE = re.compile(r"^(\d+(?:\.\d+){0,3}\.?|[IVX]+\.|Appendix\s+[A-Z])\s+(.+)$")
NAMED_HEADING_RE = re.compile(r"^(Abstract|Introduction|Background|Methods?|Methodology|Experiments?|Results?|Discussion|Conclusions?|Acknowledgments?|References|摘要|引言|方法|实验|结果|讨论|结论|致谢|参考文献)$", re.I)
FOOTNOTE_RE = re.compile(r"^(?:[*†‡§¶]\s*\S+|[¹²³⁴⁵⁶⁷⁸⁹]\s*\S+|\d{1,2}[.)]\s+\S+|\d{1,2}\s+[A-Za-z\u4e00-\u9fff]{3,}|\[\d{1,3}\]\s+\S+|Notes?\s*[:：]|Footnotes?\s*[:：]|Corresponding\s+author|E-?mail|注\s*[:：])", re.I)


def clean_text(text: str) -> str:
    for old, new in LIGATURES.items():
        text = text.replace(old, new)
    return re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", text)


def norm_text(text: str) -> str:
    return re.sub(r"\s+", "", clean_text(text)).lower()


def detect_backends() -> dict[str, bool]:
    caps: dict[str, bool] = {}
    for module in ("fitz", "pdfplumber", "pypdf"):
        try:
            __import__(module)
            caps[module] = True
        except Exception:
            caps[module] = False
    for executable in ("pdftotext", "pdftoppm", "tesseract"):
        caps[executable] = shutil.which(executable) is not None
    return caps


def parse_page_spec(spec: str | None, max_page: int | None = None) -> set[int]:
    pages: set[int] = set()
    for part in (spec or "").split(","):
        token = part.strip()
        if re.fullmatch(r"\d+", token):
            value = int(token)
            if value >= 1 and (max_page is None or value <= max_page):
                pages.add(value)
        elif re.fullmatch(r"\d+\s*-\s*\d+", token):
            lo, hi = [int(x) for x in re.split(r"\s*-\s*", token)]
            lo, hi = min(lo, hi), max(lo, hi)
            pages.update(p for p in range(max(1, lo), hi + 1) if max_page is None or p <= max_page)
    return pages


def pua_cid_stats(text: str) -> dict[str, Any]:
    pua = sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF or 0xF0000 <= ord(ch) <= 0xFFFFD or 0x100000 <= ord(ch) <= 0x10FFFD)
    cid = len(CID_RE.findall(text))
    replacement = text.count("\ufffd")
    total = max(1, len(text))
    return {"pua_count": pua, "cid_count": cid, "replacement_count": replacement,
            "garble_ratio": round((pua + 4 * cid + replacement) / total, 4),
            "garbled": bool(pua >= 2 or cid >= 2 or replacement >= 2)}


def bbox_coverage(inner: list[float], outer: list[float]) -> float:
    ix0, iy0, ix1, iy1 = inner
    ox0, oy0, ox1, oy1 = outer
    area = max(1e-6, (ix1 - ix0) * (iy1 - iy0))
    return max(0.0, min(ix1, ox1) - max(ix0, ox0)) * max(0.0, min(iy1, oy1) - max(iy0, oy0)) / area


def point_in_bbox(x: float, y: float, bbox: list[float], margin: float = 1.0) -> bool:
    return bbox[0] - margin <= x <= bbox[2] + margin and bbox[1] - margin <= y <= bbox[3] + margin


def bbox_of(items: list[dict[str, Any]]) -> list[float]:
    return [round(min(float(x["bbox"][0]) for x in items), 2), round(min(float(x["bbox"][1]) for x in items), 2),
            round(max(float(x["bbox"][2]) for x in items), 2), round(max(float(x["bbox"][3]) for x in items), 2)]


def _line_count(line: dict[str, Any]) -> int:
    return max(1, len([x for x in str(line.get("text", "")).splitlines() if x.strip()]))


def _passes_sparse_guard(items: list[dict[str, Any]], left: list[dict[str, Any]], right: list[dict[str, Any]], gap: float, pw: float, ph: float) -> bool:
    if not left or not right or gap < max(12.0, 0.018 * pw):
        return False
    if len(left) < 2 or len(right) < 2:
        return False
    # Dates/affiliations arranged on two short rows are metadata, not reading columns.
    if len(items) <= 6 and sum(len(str(x.get("text", ""))) for x in items) < 240:
        return False
    ly0, ly1 = min(x["bbox"][1] for x in left), max(x["bbox"][3] for x in left)
    ry0, ry1 = min(x["bbox"][1] for x in right), max(x["bbox"][3] for x in right)
    if min(ly1 - ly0, ry1 - ry0) < max(28.0, 0.04 * ph):
        return False
    if min(ly1, ry1) - max(ly0, ry0) < max(12.0, 0.015 * ph):
        return False
    return True


def _column_cut(items: list[dict[str, Any]], pw: float, ph: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    intervals = sorted((float(x["bbox"][0]), float(x["bbox"][2])) for x in items)
    if len(intervals) < 4:
        return None
    best_gap, best_split = 0.0, None
    max_x1 = intervals[0][1]
    for x0, x1 in intervals[1:]:
        if x0 > max_x1:
            mid = (x0 + max_x1) / 2.0
            gap = x0 - max_x1
            if 0.32 * pw <= mid <= 0.68 * pw and gap > best_gap:
                best_gap, best_split = gap, mid
        max_x1 = max(max_x1, x1)
    if best_split is None:
        return None
    left = [x for x in items if (x["bbox"][0] + x["bbox"][2]) / 2 < best_split]
    right = [x for x in items if (x["bbox"][0] + x["bbox"][2]) / 2 >= best_split]
    if not _passes_sparse_guard(items, left, right, best_gap, pw, ph):
        return None
    return left, right


def order_page_blocks(blocks: list[dict[str, Any]], pw: float, ph: float) -> list[dict[str, Any]]:
    """Line-level guarded dual-column ordering with full-width band separators."""
    def is_full_width(b: dict[str, Any]) -> bool:
        x0, y0, x1, y1 = b["bbox"]
        geometric_span = (x1 - x0) >= 0.58 * pw and x0 < 0.43 * pw and x1 > 0.57 * pw
        # A short centered title/abstract is logically full-width even when its ink
        # bounding box does not span the physical columns. Restrict this to the top
        # band or display-size text so centered cell content does not become a divider.
        centered_top = (x1 - x0) >= 0.32 * pw and abs((x0 + x1) / 2 - pw / 2) <= 0.08 * pw and (y1 < 0.20 * ph or (b.get("size_max") or 0) >= 11)
        broad_body_line = x0 < 0.12 * pw and x1 > 0.52 * pw and (x1 - x0) >= 0.45 * pw
        protected_bottom = y0 >= 0.88 * ph and x0 < 0.20 * pw and (x1 - x0) >= 0.25 * pw
        return geometric_span or centered_top or broad_body_line or protected_bottom

    def flush(band: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(band) < 4:
            return sorted(band, key=lambda b: (b["bbox"][1], b["bbox"][0]))
        cut = _column_cut(band, pw, ph)
        if cut is None:
            for b in band:
                b["column"] = 0
            return sorted(band, key=lambda b: (b["bbox"][1], b["bbox"][0]))
        left, right = cut
        for b in left:
            b["column"] = 1
        for b in right:
            b["column"] = 2
        # Left column exhausts before right; do not interleave equal-Y rows.
        return sorted(left, key=lambda b: (b["bbox"][1], b["bbox"][0])) + sorted(right, key=lambda b: (b["bbox"][1], b["bbox"][0]))

    output: list[dict[str, Any]] = []
    band: list[dict[str, Any]] = []
    for block in sorted(blocks, key=lambda b: (b["bbox"][1], b["bbox"][0])):
        if is_full_width(block):
            output.extend(flush(band))
            band = []
            block["column"] = 0
            output.append(block)
        else:
            band.append(block)
    output.extend(flush(band))
    return output


def protected_marginalia(text: str) -> bool:
    s = text.strip()
    if not s or PAGE_NUM_RE.match(s):
        return False
    if CAPTION_RE.match(s) or FOOTNOTE_RE.match(s):
        return True
    if EQ_NUM_RE.search(s) and (len(s) > 6 or "=" in s or "\\" in s):
        return True
    if s[0].islower() or s[-1:] in {",", ";", ":", "-", "—", "，", "；", "、"}:
        return True
    return len(s) > 100 or "\n" in s or (s.endswith((".", "。")) and len(s.split()) >= 8)


def isolate_marginalia(page_records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    counts: Counter[str] = Counter()
    for rec in page_records:
        seen: set[str] = set()
        for b in rec["lines"]:
            text = b["text"].strip()
            y0, y1 = b["bbox"][1], b["bbox"][3]
            if (y1 <= 0.055 * rec["page_h"] or y0 >= 0.945 * rec["page_h"]) and not protected_marginalia(text):
                token = re.sub(r"\d+", "#", text.lower())
                if token and token not in seen:
                    counts[token] += 1
                    seen.add(token)
    body: list[dict[str, Any]] = []
    marginalia: list[dict[str, Any]] = []
    for rec in page_records:
        pno, pw, ph = rec["page"], rec["page_w"], rec["page_h"]
        candidates: list[dict[str, Any]] = []
        for source in rec["lines"]:
            b = dict(source)
            b["bbox"] = list(source["bbox"])
            text = b["text"].strip()
            y0, y1 = b["bbox"][1], b["bbox"][3]
            edge = y1 <= 0.11 * ph or y0 >= 0.89 * ph
            token = re.sub(r"\d+", "#", text.lower())
            page_num = bool(PAGE_NUM_RE.match(text))
            recurrent_tight_band = y1 <= 0.055 * ph or y0 >= 0.945 * ph
            recurrent = recurrent_tight_band and len(page_records) >= 2 and counts[token] >= max(2, math.ceil(0.4 * len(page_records))) and not protected_marginalia(text)
            if edge and (page_num or recurrent):
                marginalia.append({"page": pno, "bbox": b["bbox"], "kind": "page_number" if page_num else ("header" if y1 <= 0.11 * ph else "footer"), "text": text})
            else:
                b.update({"page": pno, "type": "paragraph", "source": b.get("source", "native"), "garble_flags": ["pua_cid_garbled"] if pua_cid_stats(text)["garbled"] else []})
                candidates.append(b)
        body.extend(order_page_blocks(candidates, pw, ph))
    return body, marginalia


def format_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    if not headers:
        return ""
    def esc(x: Any) -> str:
        return re.sub(r"\s*\n\s*", " ", str(x or "")).replace("|", "\\|").strip()
    width = len(headers)
    lines = ["| " + " | ".join(esc(x) for x in headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        padded = list(row[:width]) + [""] * max(0, width - len(row))
        lines.append("| " + " | ".join(esc(x) for x in padded) + " |")
    return "\n".join(lines)


def reconstruct_whitespace_table(words: list[dict[str, Any]], region: list[float] | None = None, mid_rule_y: float | None = None, col_gap: float = 12.0) -> dict[str, Any] | None:
    selected: list[dict[str, Any]] = []
    for word in words:
        cx, cy = (word["x0"] + word["x1"]) / 2, (word["y0"] + word["y1"]) / 2
        text = clean_text(str(word.get("text", ""))).strip()
        if text and (region is None or point_in_bbox(cx, cy, region, 2.0)):
            selected.append({"x0": float(word["x0"]), "y0": float(word["y0"]), "x1": float(word["x1"]), "y1": float(word["y1"]), "text": text})
    if len(selected) < 6:
        return None
    heights = sorted(max(4.0, w["y1"] - w["y0"]) for w in selected)
    tolerance = max(4.0, 0.55 * heights[len(heights) // 2])
    rows_words: list[list[dict[str, Any]]] = []
    for word in sorted(selected, key=lambda w: ((w["y0"] + w["y1"]) / 2, w["x0"])):
        cy = (word["y0"] + word["y1"]) / 2
        if not rows_words or abs(cy - sum((x["y0"] + x["y1"]) / 2 for x in rows_words[-1]) / len(rows_words[-1])) > tolerance:
            rows_words.append([word])
        else:
            rows_words[-1].append(word)
    if len(rows_words) < 3:
        return None
    row_cells: list[list[dict[str, Any]]] = []
    for row in rows_words:
        cells: list[dict[str, Any]] = []
        for word in sorted(row, key=lambda w: w["x0"]):
            if cells and word["x0"] - cells[-1]["x1"] < col_gap:
                cells[-1]["x1"] = max(cells[-1]["x1"], word["x1"])
                cells[-1]["y0"] = min(cells[-1]["y0"], word["y0"])
                cells[-1]["y1"] = max(cells[-1]["y1"], word["y1"])
                cells[-1]["text"] += " " + word["text"]
            else:
                cells.append(dict(word))
        row_cells.append(cells)
    intervals = sorted((c["x0"], c["x1"]) for row in row_cells for c in row)
    bins: list[list[float]] = []
    for x0, x1 in intervals:
        if bins and x0 <= bins[-1][1] + 3.0:
            bins[-1][1] = max(bins[-1][1], x1)
        else:
            bins.append([x0, x1])
    if len(bins) < 2:
        return None
    grid: list[tuple[float, list[str]]] = []
    for cells in row_cells:
        values = [""] * len(bins)
        cy = sum((c["y0"] + c["y1"]) / 2 for c in cells) / len(cells)
        for cell in cells:
            cx = (cell["x0"] + cell["x1"]) / 2
            index = min(range(len(bins)), key=lambda i: 0.0 if bins[i][0] <= cx <= bins[i][1] else min(abs(cx - bins[i][0]), abs(cx - bins[i][1])))
            values[index] = (values[index] + " " + cell["text"]).strip()
        grid.append((cy, values))
    if mid_rule_y is not None:
        header_rows = [r for y, r in grid if y < mid_rule_y]
        body = [r for y, r in grid if y >= mid_rule_y]
    else:
        header_rows, body = [grid[0][1]], [r for _, r in grid[1:]]
    if not header_rows or len(body) < 2:
        return None
    headers = [" ".join(h[i] for h in header_rows if h[i]).strip() for i in range(len(bins))]
    if sum(bool(x) for x in headers) < 2:
        return None
    tight = region or [min(w["x0"] for w in selected), min(w["y0"] for w in selected), max(w["x1"] for w in selected), max(w["y1"] for w in selected)]
    return {"bbox": [round(float(x), 2) for x in tight], "headers": headers, "rows": body, "markdown": format_markdown_table(headers, body)}


def extract_fitz_rules(page: Any) -> list[dict[str, float]]:
    rules: list[dict[str, float]] = []
    try:
        drawings = page.get_drawings()
    except Exception:
        return rules
    for drawing in drawings:
        rect = drawing.get("rect")
        if rect is not None and rect.width >= 80 and rect.height <= 3.5:
            rules.append({"x0": float(rect.x0), "x1": float(rect.x1), "y": (float(rect.y0) + float(rect.y1)) / 2})
        for item in drawing.get("items") or []:
            if item and item[0] == "l" and len(item) >= 3:
                p1, p2 = item[1], item[2]
                if abs(float(p1.y) - float(p2.y)) <= 2 and abs(float(p2.x) - float(p1.x)) >= 80:
                    rules.append({"x0": min(float(p1.x), float(p2.x)), "x1": max(float(p1.x), float(p2.x)), "y": (float(p1.y) + float(p2.y)) / 2})
    return rules


def detect_booktabs(words: list[dict[str, Any]], rules: list[dict[str, float]], existing: list[list[float]], pw: float, ph: float) -> list[dict[str, Any]]:
    valid = sorted({(round(r["x0"], 1), round(r["x1"], 1), round(r["y"], 1)) for r in rules if r["x1"] - r["x0"] >= max(80.0, 0.16 * pw) and 0.035 * ph <= r["y"] <= 0.965 * ph}, key=lambda r: (r[2], r[0]))
    used: set[int] = set()
    found: list[dict[str, Any]] = []
    for i, rule in enumerate(valid):
        if i in used:
            continue
        group = [rule]
        for j in range(i + 1, len(valid)):
            candidate = valid[j]
            if j in used or candidate[2] - group[-1][2] > 0.75 * ph:
                continue
            if abs(candidate[0] - group[0][0]) <= 24 and abs(candidate[1] - group[0][1]) <= 24 and 5 <= candidate[2] - group[-1][2]:
                group.append(candidate)
                if len(group) == 3:
                    break
        if len(group) < 2:
            continue
        used.update(valid.index(x) for x in group)
        region = [min(x[0] for x in group) - 2, group[0][2] - 2, max(x[1] for x in group) + 2, group[-1][2] + 3]
        if region[3] - region[1] < 20 or any(bbox_coverage(region, old) >= 0.45 or bbox_coverage(old, region) >= 0.45 for old in existing):
            continue
        table = reconstruct_whitespace_table(words, region, group[1][2] if len(group) >= 3 else None)
        if table:
            table["extraction_method"] = "booktabs_vector"
            found.append(table)
    return found


def detect_numeric_whitespace_tables(words: list[dict[str, Any]], existing: list[list[float]]) -> list[dict[str, Any]]:
    """Conservative numeric-only fallback: avoids mistaking two prose columns for tables."""
    free = [w for w in words if not any(point_in_bbox((w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2, box, 0) for box in existing)]
    if len(free) < 12:
        return []
    heights = sorted(max(4.0, w["y1"] - w["y0"]) for w in free)
    tol = max(4.0, 0.55 * heights[len(heights) // 2])
    rows: list[list[dict[str, Any]]] = []
    for word in sorted(free, key=lambda w: ((w["y0"] + w["y1"]) / 2, w["x0"])):
        cy = (word["y0"] + word["y1"]) / 2
        if not rows or abs(cy - sum((x["y0"] + x["y1"]) / 2 for x in rows[-1]) / len(rows[-1])) > tol:
            rows.append([word])
        else:
            rows[-1].append(word)
    runs: list[list[list[dict[str, Any]]]] = []
    current: list[list[dict[str, Any]]] = []
    for row in rows:
        ordered = sorted(row, key=lambda w: w["x0"])
        gaps = sum(1 for a, b in zip(ordered, ordered[1:]) if b["x0"] - a["x1"] >= 20)
        numeric = any(re.search(r"\d", w["text"]) for w in ordered)
        if gaps >= 1 and numeric:
            current.append(ordered)
        else:
            if len(current) >= 3:
                runs.append(current)
            current = []
    if len(current) >= 3:
        runs.append(current)
    result = []
    for run in runs:
        table = reconstruct_whitespace_table([w for row in run for w in row], col_gap=18.0)
        if table and len(table["headers"]) >= 3 and len(table["rows"]) >= 2:
            body_cells = [str(c).strip() for row in table["rows"] for c in row if str(c).strip()]
            plain_numeric = sum(bool(re.fullmatch(r"[-+±]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?%?", c)) for c in body_cells)
            # Prose tokens containing digits (dois, labels such as L101) are not numeric cells.
            if body_cells and plain_numeric / len(body_cells) >= 0.45:
                table["extraction_method"] = "whitespace_alignment"
                result.append(table)
    return result


def font_and_geometry_anomalies(lines: list[dict[str, Any]], pw: float, ph: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    fonts: list[dict[str, Any]] = []
    geometry: list[dict[str, Any]] = []
    for line in lines:
        text = line["text"]
        stats = pua_cid_stats(text)
        if stats["garbled"]:
            fonts.append({"type": "pua_cid_or_replacement", "bbox": line["bbox"], "text_sample": text[:160], "fonts": line.get("fonts", []), **stats})
        x0, y0, x1, y1 = line["bbox"]
        if x1 <= x0 or y1 <= y0 or x0 < -1 or y0 < -1 or x1 > pw + 1 or y1 > ph + 1:
            geometry.append({"type": "invalid_or_off_page_bbox", "bbox": line["bbox"], "text_sample": text[:120]})
        size_min = line.get("size_min")
        if size_min is not None and size_min < 4 and norm_text(text):
            geometry.append({"type": "very_small_font", "size": size_min, "bbox": line["bbox"], "text_sample": text[:120]})
    return fonts, geometry


def _extract_fitz(path: Path, caps: dict[str, bool]) -> dict[str, Any]:
    import fitz  # type: ignore
    doc = fitz.open(str(path))
    if doc.is_encrypted and not doc.authenticate(""):
        return {"backend": "pymupdf", "pages": [], "tables": [], "uncertainty": ["Encrypted PDF requires a password."], "is_encrypted": True}
    pages, tables, uncertainty = [], [], []
    for pno, page in enumerate(doc, 1):
        pw, ph = float(page.rect.width), float(page.rect.height)
        lines: list[dict[str, Any]] = []
        try:
            data = page.get_text("dict", sort=False)
        except Exception as exc:
            uncertainty.append(f"Page {pno}: fitz dictionary extraction failed: {exc}")
            data = {}
        for block in data.get("blocks") or []:
            if block.get("type", 0) != 0:
                continue
            for raw_line in block.get("lines") or []:
                spans = raw_line.get("spans") or []
                text = clean_text("".join(str(span.get("text", "")) for span in spans).strip())
                if not text:
                    continue
                bbox = raw_line.get("bbox") or block.get("bbox") or [0, 0, 0, 0]
                sizes = [float(s.get("size", 0)) for s in spans if s.get("size") is not None]
                lines.append({"text": text, "bbox": [round(float(x), 2) for x in bbox[:4]], "fonts": sorted({str(s.get("font", "")) for s in spans if s.get("font")}), "size_min": min(sizes) if sizes else None, "size_max": max(sizes) if sizes else None, "source": "native"})
        raw_words = page.get_text("words") or []
        words = [{"x0": float(w[0]), "y0": float(w[1]), "x1": float(w[2]), "y1": float(w[3]), "text": str(w[4])} for w in raw_words if len(w) >= 5 and str(w[4]).strip()]
        page_tables: list[dict[str, Any]] = []
        boxes: list[list[float]] = []
        try:
            native = page.find_tables()
            for raw_table in native.tables:
                rows = raw_table.extract() or []
                if len(rows) < 2 or len(rows[0]) < 2:
                    continue
                headers = [clean_text(str(x or "")).strip() for x in rows[0]]
                body = [[clean_text(str(x or "")).strip() for x in row] for row in rows[1:]]
                box = [round(float(x), 2) for x in raw_table.bbox]
                page_tables.append({"bbox": box, "headers": headers, "rows": body, "markdown": format_markdown_table(headers, body), "extraction_method": "pymupdf_find_tables"})
                boxes.append(box)
        except Exception as exc:
            uncertainty.append(f"Page {pno}: native table finder unavailable/failed: {type(exc).__name__}")
        for table in detect_booktabs(words, extract_fitz_rules(page), boxes, pw, ph) + detect_numeric_whitespace_tables(words, boxes):
            if any(bbox_coverage(table["bbox"], old) >= 0.45 or bbox_coverage(old, table["bbox"]) >= 0.45 for old in boxes):
                continue
            boxes.append(table["bbox"])
            page_tables.append(table)
        for index, table in enumerate(page_tables, 1):
            table.update({"table_id": f"t_p{pno}_{index}", "page": pno, "continues_prev": False})
        tables.extend(page_tables)
        font_anomalies, geometry_anomalies = font_and_geometry_anomalies(lines, pw, ph)
        native_chars = len(re.sub(r"\s+", "", "\n".join(x["text"] for x in lines)))
        pages.append({"page": pno, "page_w": pw, "page_h": ph, "lines": lines, "raw_native_chars": native_chars, "font_anomalies": font_anomalies, "geometry_anomalies": geometry_anomalies, "ocr_applied": False, "ocr_attempted": False})
    return {"backend": "pymupdf", "pages": pages, "tables": tables, "uncertainty": uncertainty, "is_encrypted": False}


def _extract_pdfplumber(path: Path) -> dict[str, Any]:
    import pdfplumber  # type: ignore
    pages, tables, uncertainty = [], [], []
    with pdfplumber.open(str(path)) as pdf:
        if getattr(pdf, "is_encrypted", False):
            try:
                pdf.pages[0]
            except Exception:
                return {"backend": "pdfplumber", "pages": [], "tables": [], "uncertainty": ["Encrypted PDF requires a password."], "is_encrypted": True}
        for pno, page in enumerate(pdf.pages, 1):
            pw, ph = float(page.width), float(page.height)
            # pdfplumber coordinates are converted to top-left coordinates.
            lines: list[dict[str, Any]] = []
            for word in page.extract_words(use_text_flow=False, keep_blank_chars=False) or []:
                text = clean_text(str(word.get("text", ""))).strip()
                if text:
                    lines.append({"text": text, "bbox": [float(word["x0"]), float(word["top"]), float(word["x1"]), float(word["bottom"])], "fonts": [], "size_min": None, "size_max": None, "source": "native"})
            lines = merge_word_lines(lines)
            for line in lines:
                line["bbox"] = [round(x, 2) for x in line["bbox"]]
            for index, raw_table in enumerate(page.find_tables() or [], 1):
                rows = raw_table.extract() or []
                if len(rows) < 2 or len(rows[0]) < 2:
                    continue
                headers = [clean_text(str(x or "")).strip() for x in rows[0]]
                body = [[clean_text(str(x or "")).strip() for x in row] for row in rows[1:]]
                tables.append({"table_id": f"t_p{pno}_{index}", "page": pno, "bbox": list(raw_table.bbox), "headers": headers, "rows": body, "markdown": format_markdown_table(headers, body), "extraction_method": "pdfplumber", "continues_prev": False})
            fonts, geometry = font_and_geometry_anomalies(lines, pw, ph)
            native_chars = len(re.sub(r"\s+", "", "\n".join(x["text"] for x in lines)))
            pages.append({"page": pno, "page_w": pw, "page_h": ph, "lines": lines, "raw_native_chars": native_chars, "font_anomalies": fonts, "geometry_anomalies": geometry, "ocr_applied": False, "ocr_attempted": False})
            uncertainty.append(f"Page {pno}: pdfplumber fallback has no booktabs/vector fallback and approximate font metadata.")
    return {"backend": "pdfplumber", "pages": pages, "tables": tables, "uncertainty": uncertainty, "is_encrypted": False}


def merge_word_lines(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not words:
        return []
    tolerance = max(3.0, sorted(w["bbox"][3] - w["bbox"][1] for w in words)[len(words) // 2] * 0.45)
    rows: list[list[dict[str, Any]]] = []
    for word in sorted(words, key=lambda w: ((w["bbox"][1] + w["bbox"][3]) / 2, w["bbox"][0])):
        cy = (word["bbox"][1] + word["bbox"][3]) / 2
        if not rows or abs(cy - sum((x["bbox"][1] + x["bbox"][3]) / 2 for x in rows[-1]) / len(rows[-1])) > tolerance:
            rows.append([word])
        else:
            rows[-1].append(word)
    lines = []
    for row in rows:
        row.sort(key=lambda w: w["bbox"][0])
        lines.append({"text": " ".join(w["text"] for w in row), "bbox": bbox_of(row), "fonts": [], "size_min": None, "size_max": None, "source": "native"})
    return lines


def _extract_pypdf(path: Path) -> dict[str, Any]:
    from pypdf import PdfReader  # type: ignore
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            if reader.decrypt("") == 0:
                return {"backend": "pypdf", "pages": [], "tables": [], "uncertainty": ["Encrypted PDF requires a password."], "is_encrypted": True}
        except Exception:
            return {"backend": "pypdf", "pages": [], "tables": [], "uncertainty": ["Encrypted PDF requires a password."], "is_encrypted": True}
    pages, uncertainty = [], ["pypdf fallback provides approximate geometry and no native table geometry; verify low-coverage pages."]
    for pno, page in enumerate(reader.pages, 1):
        pw, ph = float(page.mediabox.width), float(page.mediabox.height)
        text = clean_text(page.extract_text() or "")
        lines = []
        for index, raw in enumerate(text.splitlines()):
            if raw.strip():
                y = min(ph - 14, 36 + index * 14.0)
                lines.append({"text": raw.strip(), "bbox": [42.0, y, max(44.0, pw - 42), y + 12.0], "fonts": [], "size_min": None, "size_max": None, "source": "pypdf_approximate"})
        fonts, geometry = font_and_geometry_anomalies(lines, pw, ph)
        pages.append({"page": pno, "page_w": pw, "page_h": ph, "lines": lines, "raw_native_chars": len(re.sub(r"\s+", "", text)), "font_anomalies": fonts, "geometry_anomalies": geometry, "ocr_applied": False, "ocr_attempted": False})
    return {"backend": "pypdf", "pages": pages, "tables": [], "uncertainty": uncertainty, "is_encrypted": False}


def _extract_pdftotext(path: Path) -> dict[str, Any]:
    proc = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, errors="replace", timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"pdftotext rc={proc.returncode}: {proc.stderr.strip()[:300]}")
    pages = []
    raw_pages = proc.stdout.split("\f")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages.pop()
    for pno, text in enumerate(raw_pages, 1):
        text = clean_text(text)
        lines = []
        pw, ph = 595.0, 842.0
        for index, raw in enumerate(text.splitlines()):
            if raw.strip():
                y = min(ph - 14, 36 + index * 13.0)
                lines.append({"text": raw.strip(), "bbox": [42.0, y, pw - 42, y + 12.0], "fonts": [], "size_min": None, "size_max": None, "source": "pdftotext_approximate"})
        fonts, geometry = font_and_geometry_anomalies(lines, pw, ph)
        pages.append({"page": pno, "page_w": pw, "page_h": ph, "lines": lines, "raw_native_chars": len(re.sub(r"\s+", "", text)), "font_anomalies": fonts, "geometry_anomalies": geometry, "ocr_applied": False, "ocr_attempted": False})
    return {"backend": "pdftotext", "pages": pages, "tables": [], "uncertainty": ["pdftotext fallback uses approximate coordinates and cannot guarantee complex table geometry."], "is_encrypted": False}


def extract_native(path: Path, caps: dict[str, bool] | None = None) -> dict[str, Any]:
    caps = caps or detect_backends()
    if not path.exists():
        return {"backend": "missing_input", "pages": [], "tables": [], "uncertainty": [f"Input does not exist: {path}"], "is_encrypted": False}
    if path.suffix.lower() != ".pdf":
        text = clean_text(path.read_text(encoding="utf-8", errors="replace"))
        lines = [{"text": raw.strip(), "bbox": [42.0, 36 + i * 14.0, 553.0, 48 + i * 14.0], "fonts": [], "source": "text", "size_min": None, "size_max": None} for i, raw in enumerate(text.splitlines()) if raw.strip()]
        return {"backend": "text_fallback", "pages": [{"page": 1, "page_w": 595.0, "page_h": max(842.0, 72 + 14 * len(lines)), "lines": lines, "raw_native_chars": len(re.sub(r"\s+", "", text)), "font_anomalies": [], "geometry_anomalies": [], "ocr_applied": False, "ocr_attempted": False}], "tables": [], "uncertainty": [], "is_encrypted": False}
    errors = []
    for name, function, available in (("fitz", _extract_fitz, caps.get("fitz")), ("pdfplumber", lambda p: _extract_pdfplumber(p), caps.get("pdfplumber")), ("pypdf", lambda p: _extract_pypdf(p), caps.get("pypdf")), ("pdftotext", lambda p: _extract_pdftotext(p), caps.get("pdftotext"))):
        if not available:
            continue
        try:
            return function(path, caps) if name == "fitz" else function(path)
        except Exception as exc:
            errors.append(f"{name} failed: {type(exc).__name__}: {exc}")
    return {"backend": "unavailable", "pages": [], "tables": [], "uncertainty": errors + ["No usable fitz/pdfplumber/pypdf/pdftotext extraction backend."], "is_encrypted": False}


def render_pdf_pages(path: Path, pages: set[int] | None, dpi: int, out_dir: Path, max_pages: int = 10) -> dict[str, Any]:
    caps = detect_backends()
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered = []
    if caps.get("fitz"):
        try:
            import fitz  # type: ignore
            doc = fitz.open(str(path))
            targets = sorted(pages) if pages else list(range(1, min(len(doc), max_pages) + 1))
            for pno in targets:
                if 1 <= pno <= len(doc):
                    target = out_dir / f"page_{pno:03d}.png"
                    doc[pno - 1].get_pixmap(dpi=dpi).save(str(target))
                    rendered.append({"page": pno, "path": str(target), "dpi": dpi})
            return {"ok": True, "backend": "pymupdf", "page_count": len(doc), "rendered": rendered}
        except Exception as exc:
            return {"ok": False, "backend": "pymupdf", "rendered": [], "error": str(exc)}
    if caps.get("pdftoppm"):
        targets = sorted(pages) if pages else list(range(1, max_pages + 1))
        for pno in targets:
            prefix = out_dir / f"_p{pno:03d}"
            proc = subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", str(pno), "-l", str(pno), str(path), str(prefix)], capture_output=True, text=True, timeout=120)
            matches = sorted(out_dir.glob(f"_p{pno:03d}*.png"))
            if proc.returncode == 0 and matches:
                target = out_dir / f"page_{pno:03d}.png"
                matches[0].replace(target)
                rendered.append({"page": pno, "path": str(target), "dpi": dpi})
        return {"ok": bool(rendered), "backend": "pdftoppm", "rendered": rendered, "error": None if rendered else "No pages rendered."}
    return {"ok": False, "backend": "unavailable", "rendered": [], "error": "Neither fitz nor pdftoppm is available; rendering not performed."}


def _tesseract_language(requested: str) -> tuple[str, str | None]:
    try:
        proc = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10)
        available = {x.strip() for x in proc.stdout.splitlines() if x.strip() and not x.startswith("List of")}
        if all(x in available for x in requested.split("+")):
            return requested, None
        if "eng" in available:
            return "eng", f"Requested OCR language {requested!r} unavailable; actual fallback language is 'eng'."
        return "", f"Requested OCR language {requested!r} unavailable and no eng model found; OCR not run."
    except Exception as exc:
        return "", f"Could not inspect tesseract languages: {exc}; OCR not run."


def _ocr_page(path: Path, page: dict[str, Any], dpi: int, lang: str) -> tuple[list[dict[str, Any]], str | None]:
    language, error = _tesseract_language(lang)
    if not language:
        return [], error
    with tempfile.TemporaryDirectory(prefix="reading_red_ocr_") as temp:
        render = render_pdf_pages(path, {page["page"]}, dpi, Path(temp), 1)
        if not render.get("rendered"):
            return [], f"OCR rasterization failed: {render.get('error')}"
        image = Path(render["rendered"][0]["path"])
        proc = subprocess.run(["tesseract", str(image), "stdout", "-l", language, "--psm", "3", "tsv"], capture_output=True, text=True, errors="replace", timeout=120)
        if proc.returncode != 0:
            return [], f"tesseract rc={proc.returncode}: {proc.stderr.strip()[:300]}"
        scale = 72.0 / dpi
        words = []
        for index, row in enumerate(proc.stdout.splitlines()):
            cols = row.split("\t")
            if index == 0 or len(cols) < 12 or not cols[11].strip():
                continue
            try:
                conf = float(cols[10])
                if conf < 20:
                    continue
                x0, y0 = float(cols[6]) * scale, float(cols[7]) * scale
                words.append({"text": cols[11].strip(), "bbox": [x0, y0, min(page["page_w"], x0 + float(cols[8]) * scale), min(page["page_h"], y0 + float(cols[9]) * scale)], "ocr_confidence": conf, "source": "ocr"})
            except ValueError:
                continue
        lines = merge_word_lines(words)
        for line in lines:
            line["source"] = "ocr"
        note = f"Actual tesseract language: {language}." + (f" {error}" if error else "")
        return lines, note


def apply_ocr(path: Path, extracted: dict[str, Any], mode: str, pages_spec: str | None, dpi: int, lang: str, caps: dict[str, bool]) -> None:
    explicit = parse_page_spec(pages_spec, len(extracted["pages"]))
    for page in extracted["pages"]:
        garbled = bool(page["font_anomalies"]) or any(pua_cid_stats(x["text"])["garbled"] for x in page["lines"])
        needs = page["raw_native_chars"] < 80 or garbled
        page["needs_ocr"] = needs
        requested = page["page"] in explicit or mode == "ocr" or (mode == "auto" and needs)
        if not requested:
            continue
        page["ocr_attempted"] = True
        if not caps.get("tesseract"):
            extracted["uncertainty"].append(f"Page {page['page']}: OCR required/requested but tesseract executable is unavailable; no OCR text was generated.")
            continue
        try:
            lines, note = _ocr_page(path, page, dpi, lang)
            if note:
                extracted["uncertainty"].append(f"Page {page['page']}: {note}")
            if lines:
                # Replace garbled lines only; healthy native lines win by geometric overlap.
                healthy = [x for x in page["lines"] if not pua_cid_stats(x["text"])["garbled"]]
                additions = []
                for line in lines:
                    cx, cy = (line["bbox"][0] + line["bbox"][2]) / 2, (line["bbox"][1] + line["bbox"][3]) / 2
                    if not any(point_in_bbox(cx, cy, old["bbox"], 1) for old in healthy):
                        additions.append(line)
                page["lines"] = healthy + additions
                page["ocr_applied"] = bool(additions)
                if not additions:
                    extracted["uncertainty"].append(f"Page {page['page']}: real OCR returned no non-overlapping usable lines.")
            else:
                extracted["uncertainty"].append(f"Page {page['page']}: real OCR produced zero usable lines; no recovery claimed.")
        except Exception as exc:
            extracted["uncertainty"].append(f"Page {page['page']}: OCR failed honestly: {type(exc).__name__}: {exc}")


def _line_covered(text: str, parsed_norm: str) -> bool:
    line = norm_text(text)
    if len(line) < 3 or line in parsed_norm:
        return True
    k = 4 if re.search(r"[\u4e00-\u9fff]", line) else 6
    if len(line) <= k:
        return False
    shingles = [line[i:i + k] for i in range(0, len(line) - k + 1, max(1, k // 2))]
    return sum(s in parsed_norm for s in shingles) / max(1, len(shingles)) >= 0.72


def suppress_table_lines(blocks: list[dict[str, Any]], tables: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    kept, removed = [], 0
    for table in tables:
        table["reading_order"] = None
    for block in blocks:
        cx, cy = (block["bbox"][0] + block["bbox"][2]) / 2, (block["bbox"][1] + block["bbox"][3]) / 2
        containing = [t for t in tables if t["page"] == block["page"] and point_in_bbox(cx, cy, t["bbox"], 0)]
        if containing:
            removed += 1
            order = block.get("reading_order", 0)
            for table in containing:
                table["reading_order"] = order if table["reading_order"] is None else min(table["reading_order"], order)
        else:
            kept.append(block)
    return kept, removed


def reconcile_coverage(pages: list[dict[str, Any]], blocks: list[dict[str, Any]], tables: list[dict[str, Any]], marginalia: list[dict[str, Any]], threshold: float, recover: bool) -> dict[str, Any]:
    page_coverage, low, uncertainties, recovered = [], [], [], []
    for page in pages:
        pno = page["page"]
        raw_lines = page["lines"]
        raw_non_ws = len(re.sub(r"\s+", "", "\n".join(x["text"] for x in raw_lines)))
        own = [b for b in blocks if b["page"] == pno]
        own_tables = [t for t in tables if t["page"] == pno]
        own_marg = [m for m in marginalia if m["page"] == pno]
        chunks = [b["text"] for b in own] + [m["text"] for m in own_marg]
        for table in own_tables:
            chunks.extend(table["headers"])
            chunks.extend(str(cell) for row in table["rows"] for cell in row)
        parsed_norm = norm_text("\n".join(chunks))
        parsed_non_ws = len(re.sub(r"\s+", "", "\n".join(chunks)))
        missing = []
        for line in raw_lines:
            if len(norm_text(line["text"])) >= 3 and not _line_covered(line["text"], parsed_norm):
                missing.append({"text": line["text"], "bbox": line["bbox"]})
        if raw_non_ws < 40:
            ratio = None
            status = "no_or_sparse_native_text"
        else:
            char_ratio = min(1.0, parsed_non_ws / raw_non_ws)
            missing_chars = sum(len(norm_text(x["text"])) for x in missing)
            line_ratio = max(0.0, 1 - missing_chars / raw_non_ws)
            ratio = round(min(char_ratio, line_ratio), 4)
            status = "ok" if ratio >= threshold else "low_coverage"
        recovered_this_page = []
        if ratio is not None and ratio < threshold:
            if recover:
                for index, line in enumerate(missing, 1):
                    recovered_this_page.append({"page": pno, "text": line["text"], "bbox": line["bbox"], "type": "recovered_fallback", "block_type": "recovered_fallback", "source": "coverage_recovery", "needs_review": True, "garble_flags": ["pua_cid_garbled"] if pua_cid_stats(line["text"])["garbled"] else [], "recovery_id": f"p{pno}_rec{index:02d}"})
            low.append({"page": pno, "coverage_ratio": ratio, "raw_non_ws_chars": raw_non_ws, "parsed_non_ws_chars": parsed_non_ws, "missing_lines": missing, "missing_line_count": len(missing), "recovered_count": len(recovered_this_page)})
            uncertainties.append(f"Page {pno}: initial native coverage {ratio:.1%} below {threshold:.0%}; {len(recovered_this_page)} line(s) restored as needs_review recovered_fallback.")
        recovered.extend(recovered_this_page)
        final_chunks = chunks + [b["text"] for b in recovered_this_page]
        final_norm = norm_text("\n".join(final_chunks))
        final_missing = [x for x in raw_lines if len(norm_text(x["text"])) >= 3 and not _line_covered(x["text"], final_norm)]
        final_ratio = None if ratio is None else round(max(0.0, 1 - sum(len(norm_text(x["text"])) for x in final_missing) / raw_non_ws), 4)
        page_coverage.append({"page": pno, "raw_non_ws_chars": raw_non_ws, "parsed_non_ws_chars": parsed_non_ws, "coverage_ratio": ratio, "final_coverage_ratio": final_ratio, "missing_line_count": len(missing), "recovered_count": len(recovered_this_page), "status": status, "ocr_attempted": page.get("ocr_attempted", False), "ocr_applied": page.get("ocr_applied", False)})
    return {"page_coverage": page_coverage, "low_coverage_pages": low, "recovered_blocks": recovered, "uncertainty": uncertainties}


def link_cross_page_tables(tables: list[dict[str, Any]], pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dimensions = {p["page"]: (p["page_w"], p["page_h"]) for p in pages}
    groups: list[dict[str, Any]] = []
    roots: dict[int, str] = {}
    for table in sorted(tables, key=lambda t: (t["page"], t["bbox"][1])):
        pno = table["page"]
        candidates = [t for t in tables if t["page"] == pno - 1]
        previous = None
        if pno in dimensions and pno - 1 in dimensions and candidates:
            ph = dimensions[pno][1]
            prev_ph = dimensions[pno - 1][1]
            plausible = [t for t in candidates if len(t["headers"]) == len(table["headers"]) and t["bbox"][3] > 0.65 * prev_ph]
            if plausible and table["bbox"][1] < 0.25 * ph:
                previous = max(plausible, key=lambda t: t["bbox"][3])
        if previous:
            table["continues_prev"] = True
            root = roots.get(previous["page"] - 1, previous["table_id"])
            roots[pno - 1] = root
            table["continuation_of"] = previous["table_id"]
            table["table_group_id"] = root
            repeated_header = norm_text("".join(table["headers"])) == norm_text("".join(previous["headers"]))
            table["repeated_header"] = repeated_header
            table["continuation_link_reason"] = "consecutive_pages+same_column_count+previous_bottom+current_top"
        else:
            table["table_group_id"] = table["table_id"]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for table in tables:
        grouped.setdefault(table["table_group_id"], []).append(table)
    for group_id, members in grouped.items():
        members.sort(key=lambda t: t["page"])
        all_rows = []
        for member in members:
            for row_index, row in enumerate(member["rows"], 1):
                all_rows.append({"source_table_id": member["table_id"], "page": member["page"], "source_row": row_index, "cells": row})
        groups.append({"table_group_id": group_id, "pages": [t["page"] for t in members], "member_table_ids": [t["table_id"] for t in members], "cross_page": len(members) > 1, "headers": members[0]["headers"], "row_count_with_provenance": len(all_rows), "rows_with_provenance": all_rows})
    return groups


def check_latex_balance(text: str) -> bool:
    return len(re.findall(r"\\left\b", text)) == len(re.findall(r"\\right\b", text)) and sorted(re.findall(r"\\begin\{([^}]+)\}", text)) == sorted(re.findall(r"\\end\{([^}]+)\}", text))


def build_sections_equations(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    sections, equations, formula_anomalies = [], [], []
    previous_level, eq_index = 1, 0
    for block in blocks:
        text = block["text"].strip()
        single = len(text) < 140 and "\n" not in text
        numbered = HEADING_RE.match(text) if single else None
        named = NAMED_HEADING_RE.match(text) if single else None
        if numbered or named:
            if numbered:
                number, title = numbered.group(1).rstrip("."), numbered.group(2)
                raw_level = 2 + number.count(".") if number[0].isdigit() else 2
            else:
                number, title, raw_level = "", text, 2
            level = min(6, raw_level, previous_level + 1)
            previous_level = level
            block["type"], block["level"] = "heading", level
            sections.append({"section_id": f"sec_{len(sections) + 1}", "level": level, "number": number, "title": title, "page": block["page"], "block_id": block["block_id"]})
        elif CAPTION_RE.match(text):
            block["type"] = "caption"
        if EQ_NUM_RE.search(text) and ("=" in text or "\\" in text) and len(text) < 320:
            eq_index += 1
            match = EQ_NUM_RE.search(text)
            balanced = check_latex_balance(text)
            block["type"] = "equation"
            equation = {"eq_id": f"eq_{eq_index}", "page": block["page"], "bbox": block["bbox"], "number": f"({match.group(1) if match else eq_index})", "raw_text": text, "latex_balanced": balanced}
            equations.append(equation)
            if not balanced:
                formula_anomalies.append({"type": "unbalanced_latex_delimiters", **equation})
    return sections, equations, formula_anomalies


def assign_block_ids(blocks: list[dict[str, Any]], pages: list[dict[str, Any]]) -> None:
    dimensions = {p["page"]: (p["page_w"], p["page_h"]) for p in pages}
    result = []
    for pno in sorted({b["page"] for b in blocks}):
        own = [b for b in blocks if b["page"] == pno]
        ordered = order_page_blocks(own, *dimensions[pno])
        for index, block in enumerate(ordered, 1):
            block["reading_order"] = index
            if block.get("recovery_id"):
                block["block_id"] = block["recovery_id"]
                block.pop("recovery_id", None)
            else:
                block["block_id"] = f"p{pno}_b{index:03d}"
            result.append(block)
    blocks[:] = result


def render_markdown(ir: dict[str, Any]) -> str:
    lines = []
    pages = sorted({b["page"] for b in ir["blocks"]} | {t["page"] for t in ir["tables"]})
    for pno in pages:
        events: list[tuple[float, int, str]] = []
        for block in [b for b in ir["blocks"] if b["page"] == pno]:
            anchor = f"<!-- {block['block_id']} page={pno} bbox={block['bbox']} source={block.get('source', 'native')} -->"
            text = ("#" * int(block.get("level", 2)) + " " + block["text"]) if block.get("type") == "heading" else block["text"]
            if block.get("needs_review"):
                anchor = anchor[:-3] + " needs_review=true -->"
            events.append((float(block.get("reading_order", 0)), 1, text + "\n" + anchor + "\n"))
        for table in [t for t in ir["tables"] if t["page"] == pno]:
            order = table.get("reading_order")
            if order is None:
                order = 0.5
            anchor = f"<!-- {table['table_id']} page={pno} bbox={table['bbox']} method={table.get('extraction_method')} continues_prev={table.get('continues_prev', False)} group={table.get('table_group_id')} -->"
            events.append((float(order), 0, anchor + "\n" + (table.get("markdown") or format_markdown_table(table["headers"], table["rows"])) + "\n"))
        lines.extend(text for _, _, text in sorted(events, key=lambda x: (x[0], x[1])))
    return "\n".join(lines).strip() + ("\n" if lines else "")


def render_quality_report(ir: dict[str, Any]) -> str:
    q = ir["quality_summary"]
    lines = ["# Layout Quality Report", "", f"- Source: `{ir['source_file']}`", f"- Backend: `{ir['backend_used']}`; pages: **{ir['page_count']}**; run status: **{ir['run_status']}**", f"- Coverage threshold: **{q['coverage_threshold']:.0%}** (native-text pages only)", "- OCR is reported only when the real tesseract executable ran. No visual-model inspection is performed by `parse`.", "", "## Backend availability", "", "| Backend | Available |", "|---|---:|"]
    for name in ("fitz", "pdfplumber", "pypdf", "pdftotext", "pdftoppm", "tesseract"):
        lines.append(f"| {name} | {'yes' if ir['backends'].get(name) else 'no'} |")
    lines.extend(["", "## Per-page coverage reconciliation", "", "`initial` is measured after table/marginalia handling; `final` includes explicitly flagged recovered_fallback lines. Sparse/scanned pages have `n/a`, not 100%.", "", "| Page | Raw non-ws | Parsed non-ws | Initial | Final | Missing | Recovered | State | OCR attempted/applied |", "|---:|---:|---:|---:|---:|---:|---:|---|---|"])
    for row in ir["page_coverage"]:
        fmt = lambda x: "n/a" if x is None else f"{x:.2%}"
        lines.append(f"| {row['page']} | {row['raw_non_ws_chars']} | {row['parsed_non_ws_chars']} | {fmt(row['coverage_ratio'])} | {fmt(row['final_coverage_ratio'])} | {row['missing_line_count']} | {row['recovered_count']} | {row['status']} | {row['ocr_attempted']}/{row['ocr_applied']} |")
    lines.extend(["", "## Low-coverage pages", ""])
    if not ir["low_coverage_pages"]:
        lines.append("None detected. This does not certify scientific correctness or scanned-page readability.")
    for low in ir["low_coverage_pages"]:
        lines.append(f"- **Page {low['page']}**: initial {low['coverage_ratio']:.2%}; {low['missing_line_count']} missing line(s); {low['recovered_count']} recovered with `needs_review=true`.")
        for missing in low["missing_lines"][:12]:
            lines.append(f"  - `{missing['bbox']}`: {missing['text']}")
    lines.extend(["", "## Cross-page tables", ""])
    cross = [g for g in ir.get("table_groups", []) if g["cross_page"]]
    if not cross:
        lines.append("No linked cross-page table group detected.")
    for group in cross:
        lines.append(f"- `{group['table_group_id']}`: pages {group['pages']}; members {group['member_table_ids']}; rows with provenance: {group['row_count_with_provenance']}.")
    lines.extend(["", "## Formula anomalies", ""])
    if ir["quality_anomalies"]["formula"]:
        for item in ir["quality_anomalies"]["formula"]:
            lines.append(f"- Page {item['page']} `{item['bbox']}`: {item['type']}; {item['raw_text']}")
    else:
        lines.append("None detected by conservative LaTeX delimiter/number checks; formula semantics were not inferred.")
    lines.extend(["", "## Font anomalies", ""])
    if ir["quality_anomalies"]["font"]:
        for item in ir["quality_anomalies"]["font"]:
            lines.append(f"- Page {item['page']} `{item['bbox']}`: {item['type']}; PUA={item.get('pua_count', 0)}, CID={item.get('cid_count', 0)}, replacement={item.get('replacement_count', 0)}; {item['text_sample']}")
    else:
        lines.append("No PUA/CID/U+FFFD anomaly detected in extracted spans. Absence of an anomaly is not OCR verification.")
    lines.extend(["", "## Geometry anomalies", ""])
    if ir["quality_anomalies"]["geometry"]:
        for item in ir["quality_anomalies"]["geometry"]:
            lines.append(f"- Page {item['page']} `{item['bbox']}`: {item['type']}; {item['text_sample']}")
    else:
        lines.append("No invalid/off-page text bbox or very-small-font anomaly detected.")
    lines.extend(["", "## Duplicate and processing diagnostics", "", f"- Suppressed table-internal native lines: **{q['deduped_table_blocks']}**.", f"- Exact duplicate normalized lines beyond native multiplicity: **{q['duplicate_line_excess_count']}**.", f"- OCR attempted pages: **{q['ocr_pages_attempted']}**; actual OCR pages with added text: **{q['ocr_pages_applied']}**.", "", "## Uncertainty / honest degradation", ""])
    lines.extend(f"- {x}" for x in ir["uncertainty"])
    if not ir["uncertainty"]:
        lines.append("- No parser-level uncertainty recorded; targeted human/visual review may still be needed.")
    lines.extend(["", "## Unperformed checks", "", "- No visual-model or human page-image verification was run by this command.", "- No scanned-page OCR success is claimed unless `ocr_applied=true` and actual tesseract output exists.", "- Formula meaning, table scientific meaning, and factual correctness were not inferred.", ""])
    return "\n".join(lines)


def build_ir(path: Path, extracted: dict[str, Any], caps: dict[str, bool], threshold: float, recover: bool) -> dict[str, Any]:
    pages = extracted["pages"]
    blocks, marginalia = isolate_marginalia(pages)
    for pno in sorted({b["page"] for b in blocks}):
        for index, block in enumerate([b for b in blocks if b["page"] == pno], 1):
            block["reading_order"] = index
    blocks, removed = suppress_table_lines(blocks, extracted["tables"])
    coverage = reconcile_coverage(pages, blocks, extracted["tables"], marginalia, threshold, recover)
    blocks.extend(coverage["recovered_blocks"])
    assign_block_ids(blocks, pages)
    groups = link_cross_page_tables(extracted["tables"], pages)
    sections, equations, formula_anomalies = build_sections_equations(blocks)
    font_anomalies = [{"page": p["page"], **a} for p in pages for a in p["font_anomalies"]]
    geometry_anomalies = [{"page": p["page"], **a} for p in pages for a in p["geometry_anomalies"]]
    raw_counts = Counter(norm_text(x["text"]) for p in pages for x in p["lines"] if len(norm_text(x["text"])) >= 8)
    output_counts = Counter(norm_text(b["text"]) for b in blocks if len(norm_text(b["text"])) >= 8)
    duplicate_excess = sum(max(0, count - raw_counts[line]) for line, count in output_counts.items())
    unresolved = [x for x in coverage["page_coverage"] if x["coverage_ratio"] is not None and (x["final_coverage_ratio"] or 0) < threshold]
    no_ocr = [p["page"] for p in pages if p.get("ocr_attempted") and not p.get("ocr_applied")]
    status = "partial" if unresolved or no_ocr or extracted["backend"] in {"unavailable", "missing_input"} or font_anomalies else "completed"
    if extracted.get("is_encrypted"):
        status = "unverifiable"
    uncertainty = list(extracted["uncertainty"]) + coverage["uncertainty"]
    total_chars = sum(len(b["text"]) for b in blocks)
    ir = {"schema_version": "reading-pdf-parser/v5-red", "source_file": path.name, "backend_used": extracted["backend"], "backends": caps, "page_count": len(pages), "run_status": status,
          "quality_summary": {"chars_per_page": round(total_chars / max(1, len(pages)), 1), "coverage_threshold": threshold, "low_coverage_page_count": len(coverage["low_coverage_pages"]), "recovered_fallback_blocks": len(coverage["recovered_blocks"]), "deduped_table_blocks": removed, "garbled_blocks_remaining": sum(1 for b in blocks if b.get("garble_flags")), "tables_by_method": dict(Counter(t["extraction_method"] for t in extracted["tables"])), "ocr_pages_attempted": [p["page"] for p in pages if p.get("ocr_attempted")], "ocr_pages_applied": [p["page"] for p in pages if p.get("ocr_applied")], "duplicate_line_excess_count": duplicate_excess, "page_coverage": coverage["page_coverage"], "visual_review_performed": False},
          "page_coverage": coverage["page_coverage"], "low_coverage_pages": coverage["low_coverage_pages"], "sections": sections, "blocks": blocks, "tables": extracted["tables"], "table_groups": groups, "equations": equations, "marginalia": marginalia, "quality_anomalies": {"formula": formula_anomalies, "font": font_anomalies, "geometry": geometry_anomalies}, "uncertainty": uncertainty}
    return ir


def run_self_test() -> int:
    sparse = [{"text": "Received 1 Jan", "bbox": [40, 100, 200, 112]}, {"text": "Accepted 2 Feb", "bbox": [330, 100, 520, 112]}, {"text": "DOI 10/demo", "bbox": [40, 130, 200, 142]}, {"text": "Published 3 Mar", "bbox": [330, 130, 520, 142]}]
    ordered = order_page_blocks([dict(x) for x in sparse], 600, 800)
    assert [x["text"] for x in ordered] == [x["text"] for x in sparse] and all(x["column"] == 0 for x in ordered)
    dual = []
    for side, x0 in (("L", 40), ("R", 330)):
        for i in range(8):
            dual.append({"text": f"{side}{i} enough text for native line", "bbox": [x0, 180 + i * 30, x0 + 220, 194 + i * 30]})
    ordered = order_page_blocks(dual, 600, 800)
    assert [x["text"][0] for x in ordered] == ["L"] * 8 + ["R"] * 8
    pages = [{"page": 1, "page_w": 600.0, "page_h": 800.0, "lines": [{"text": "Running header", "bbox": [40, 20, 500, 36]}, {"text": "Fig. 1 important caption", "bbox": [40, 730, 500, 746]}, {"text": "1 Footnote remains", "bbox": [40, 750, 500, 766]}, {"text": "1", "bbox": [290, 775, 310, 790]}]}, {"page": 2, "page_w": 600.0, "page_h": 800.0, "lines": [{"text": "Running header", "bbox": [40, 20, 500, 36]}, {"text": "2", "bbox": [290, 775, 310, 790]}]}]
    for p in pages:
        for b in p["lines"]:
            b.setdefault("source", "native")
    body, marg = isolate_marginalia(pages)
    assert any("Footnote remains" in b["text"] for b in body) and any("Fig. 1" in b["text"] for b in body)
    assert len(marg) == 4
    words = []
    for r, values in enumerate((("Sample", "Yield", "TOF"), ("A", "84.2", "12.1"), ("B", "91.6", "18.4"))):
        for x, text in zip((60, 270, 430), values):
            words.append({"x0": x, "x1": x + 50, "y0": 200 + 25 * r, "y1": 213 + 25 * r, "text": text})
    table = reconstruct_whitespace_table(words, [50, 190, 500, 280], 225)
    assert table and table["headers"] == ["Sample", "Yield", "TOF"] and len(table["rows"]) == 2
    tables = [{"table_id": "t1", "page": 1, "bbox": [50, 600, 500, 720], "headers": ["A", "B"], "rows": [["1", "2"]], "continues_prev": False}, {"table_id": "t2", "page": 2, "bbox": [50, 70, 500, 200], "headers": ["A", "B"], "rows": [["3", "4"]], "continues_prev": False}]
    groups = link_cross_page_tables(tables, [{"page": 1, "page_w": 600, "page_h": 800}, {"page": 2, "page_w": 600, "page_h": 800}])
    assert tables[1]["continues_prev"] and groups[0]["cross_page"] and groups[0]["row_count_with_provenance"] == 2
    print("pdf_parser_toolkit.py red-candidate self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Reading-01 red candidate: guarded layout parsing with direct quality report.")
    sub = ap.add_subparsers(dest="cmd")
    probe = sub.add_parser("probe", help="Detect every optional backend and inspect real per-page health")
    probe.add_argument("--input", required=True)
    probe.add_argument("--out")
    parse = sub.add_parser("parse", help="Write IR, Markdown and layout_quality_report.md in one command")
    parse.add_argument("--input", required=True)
    parse.add_argument("--mode", choices=["auto", "native", "ocr"], default="auto")
    parse.add_argument("--ocr-pages")
    parse.add_argument("--ocr-dpi", type=int, default=240)
    parse.add_argument("--ocr-lang", default="eng+chi_sim")
    parse.add_argument("--coverage-threshold", type=float, default=0.88)
    parse.add_argument("--no-auto-recover", action="store_true")
    parse.add_argument("--out-json", required=True)
    parse.add_argument("--out-md", required=True)
    parse.add_argument("--quality-report", help="Default: layout_quality_report.md next to --out-json")
    render = sub.add_parser("render", help="Rasterize actual pages; does not claim visual review")
    render.add_argument("--input", required=True)
    render.add_argument("--pages")
    render.add_argument("--dpi", type=int, default=180)
    render.add_argument("--max-pages", type=int, default=10)
    render.add_argument("--out-dir", required=True)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return run_self_test()
    if args.cmd == "probe":
        path, caps = Path(args.input), detect_backends()
        native = extract_native(path, caps)
        total = sum(p["raw_native_chars"] for p in native["pages"])
        health = [{"page": p["page"], "native_non_ws_chars": p["raw_native_chars"], "needs_ocr": p["raw_native_chars"] < 80 or bool(p["font_anomalies"]), "font_anomaly_count": len(p["font_anomalies"]), "geometry_anomaly_count": len(p["geometry_anomalies"])} for p in native["pages"]]
        report = {"input": str(path), "exists": path.exists(), "is_encrypted": native["is_encrypted"], "backends": caps, "selected_backend": native["backend"], "page_count": len(native["pages"]), "chars_per_page": round(total / max(1, len(native["pages"])), 1), "tables_detected": len(native["tables"]), "recommended_mode": "auto" if any(x["needs_ocr"] for x in health) else "native", "recommended_ocr_pages": [x["page"] for x in health if x["needs_ocr"]], "page_health": health, "uncertainty": native["uncertainty"], "ocr_honesty": "No OCR was run by probe; tesseract availability is only a capability flag."}
        text = json.dumps(report, ensure_ascii=False, indent=2)
        if args.out:
            target = Path(args.out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        print(text)
        return 0 if native["pages"] else 2
    if args.cmd == "parse":
        path, caps = Path(args.input), detect_backends()
        extracted = extract_native(path, caps)
        if not args.ocr_pages and args.mode == "auto" and not caps.get("tesseract") and any(p["raw_native_chars"] < 80 or p["font_anomalies"] for p in extracted["pages"]):
            pass  # apply_ocr still records the exact unavailable degradation.
        apply_ocr(path, extracted, args.mode, args.ocr_pages, max(72, args.ocr_dpi), args.ocr_lang, caps)
        ir = build_ir(path, extracted, caps, min(1.0, max(0.1, args.coverage_threshold)), not args.no_auto_recover)
        quality_path = Path(args.quality_report) if args.quality_report else Path(args.out_json).with_name("layout_quality_report.md")
        ir["quality_report"] = str(quality_path)
        for target in (Path(args.out_json), Path(args.out_md), quality_path):
            target.parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        Path(args.out_md).write_text(render_markdown(ir), encoding="utf-8")
        quality_path.write_text(render_quality_report(ir), encoding="utf-8")
        print(f"Parsed {len(ir['blocks'])} blocks, {len(ir['tables'])} tables, {len(ir['page_coverage'])} page coverage rows; quality report: {quality_path}; status={ir['run_status']}")
        return 0 if ir["page_count"] else 2
    if args.cmd == "render":
        report = render_pdf_pages(Path(args.input), parse_page_spec(args.pages) if args.pages else None, args.dpi, Path(args.out_dir), args.max_pages)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report.get("ok") else 2
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
