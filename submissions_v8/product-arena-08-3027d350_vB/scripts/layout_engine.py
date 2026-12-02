#!/usr/bin/env python3
"""Deterministic XY-Cut scientific PDF structural reconstruction engine (stdlib core)."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HF_NUM = re.compile(r"^(?:page\s*)?\d+(?:\s*/\s*\d+)?$|^[ivxlcdm]+$", re.I)
CID_RE = re.compile(r"\(cid:\d+\)")
CAP_RE = re.compile(r"^(?:Fig(?:ure)?s?\.?|Table|Tab\.?|Scheme|Chart|图|表)\s*[A-Za-z]?\d+[A-Za-z]?\b", re.I)
TAB_CAP_RE = re.compile(r"^(?:Table|Tab\.?|表)\s*[A-Za-z]?\d+[A-Za-z]?\b", re.I)
EQ_NUM_RE = re.compile(r"(?:\(\s*\d+(?:\.\d+)?[a-z]?\s*\)|\[\s*\d+(?:\.\d+)?\s*\])$")
HEAD_NUM_RE = re.compile(r"^(\d+(?:\.\d+){0,3})\.?\s+\S+")
SEC_KW_RE = re.compile(r"^(?:Abstract|Introduction|Background|Related Work|Materials? and Methods?|Methods?|Experimental|Experiments?|Results?(?: and Discussion)?|Discussion|Limitations?|Conclusions?|Acknowledgements?|References|Appendix|摘要|引言|方法|实验|结果|讨论|结论|参考文献)\b", re.I)
REF_ITEM_RE = re.compile(r"^(?:\[\d+\]|\d+\.\s+[A-Z\u4e00-\u9fff])")
MATH_CHARS = set("=<>≤≥≈≠±×÷∑∏∫∂∇√∞∈∉⊂⊃∪∩→←↔αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ")
LIGATURES = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " "})

r4 = lambda b: [round(float(v), 1) for v in b[:4]]
enc_e = lambda e: "encrypt" in str(e).lower() or "password" in str(e).lower()
nhf = lambda s: re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip())).lower()


def clean_text(text: str) -> str:
    t = text.translate(LIGATURES).replace("\r\n", "\n")
    t = re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", t)
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in t.splitlines() if ln.strip()).strip()


def resolve_pdfs(p: Path) -> list[Path]:
    if p.is_dir():
        return sorted(p.rglob("*.pdf"))
    if p.is_file() and p.suffix.lower() == ".pdf":
        return [p]
    if p.is_file() and p.suffix.lower() == ".json":
        hits = []
        for m in re.findall(r'[^"\s]+\.pdf', p.read_text("utf-8", "ignore"), re.I):
            q = Path(m) if Path(m).is_absolute() else p.parent / m
            if q.is_file():
                hits.append(q)
        return list(dict.fromkeys(hits)) or sorted(p.parent.rglob("*.pdf"))
    return []


def overlap_ratio(a: list[float], b: list[float]) -> float:
    ix0, iy0, ix1, iy1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    return ((ix1 - ix0) * (iy1 - iy0)) / max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)


def _find_split(intervals: list[tuple[float, float]], min_gap: float) -> float | None:
    if len(intervals) < 2:
        return None
    ivs = sorted(intervals)
    cur_end = ivs[0][1]
    best_gap, best_mid = 0.0, None
    for s, e in ivs[1:]:
        if s - cur_end >= min_gap and (s - cur_end) > best_gap:
            best_gap, best_mid = s - cur_end, (cur_end + s) / 2.0
        cur_end = max(cur_end, e)
    return best_mid


def xy_cut_sort(blks: list[dict], page_w: float, depth: int = 0) -> list[dict]:
    """Recursive XY-Cut reading-order solver (handles 1/2/3 columns & mixed spans)."""
    if len(blks) <= 1 or depth > 12:
        return blks
    # Try horizontal cut first (separating top/mid/bottom full-width regions from multi-column regions)
    y_split = _find_split([(b["bbox"][1], b["bbox"][3]) for b in blks], min_gap=4.0)
    if y_split is not None:
        top = [b for b in blks if (b["bbox"][1] + b["bbox"][3]) / 2.0 < y_split]
        bot = [b for b in blks if (b["bbox"][1] + b["bbox"][3]) / 2.0 >= y_split]
        if top and bot:
            return xy_cut_sort(top, page_w, depth + 1) + xy_cut_sort(bot, page_w, depth + 1)
    # Try vertical cut (separating columns left -> right)
    x_gap = max(8.0, 0.015 * page_w) if page_w else 8.0
    x_split = _find_split([(b["bbox"][0], b["bbox"][2]) for b in blks], min_gap=x_gap)
    if x_split is not None:
        left = [b for b in blks if (b["bbox"][0] + b["bbox"][2]) / 2.0 < x_split]
        right = [b for b in blks if (b["bbox"][0] + b["bbox"][2]) / 2.0 >= x_split]
        if left and right:
            return xy_cut_sort(left, page_w, depth + 1) + xy_cut_sort(right, page_w, depth + 1)
    # Fallback: span-aware 2-column partition when tight margins prevent clean XY gap
    if page_w and len(blks) >= 4:
        mid = page_w / 2.0
        lf = [b for b in blks if b["bbox"][2] <= mid + 0.04 * page_w]
        rt = [b for b in blks if b["bbox"][0] >= mid - 0.04 * page_w]
        sp = [b for b in blks if b not in lf and b not in rt]
        if len(lf) >= 2 and len(rt) >= 2 and any(min(l["bbox"][3], r["bbox"][3]) > max(l["bbox"][1], r["bbox"][1]) for l in lf for r in rt):
            key = lambda x: (round(x["bbox"][1], 1), round(x["bbox"][0], 1))
            if sp:
                sp.sort(key=key)
                nar, used, out = [(b, 0) for b in lf] + [(b, 1) for b in rt], set(), []
                for lim, sb in [(s["bbox"][1], s) for s in sp] + [(1e18, None)]:
                    for sd in (0, 1):
                        g = [b for i, (b, s) in enumerate(nar) if s == sd and i not in used and (b["bbox"][1] + b["bbox"][3]) / 2 < lim]
                        for i, (b, s) in enumerate(nar):
                            if s == sd and i not in used and (b["bbox"][1] + b["bbox"][3]) / 2 < lim:
                                used.add(i)
                        out.extend(sorted(g, key=key))
                    if sb is not None:
                        out.append(sb)
                return out
            return sorted(lf, key=key) + sorted(rt, key=key)
    return sorted(blks, key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1)))


def detect_layout_label(blks: list[dict], w: float) -> str:
    if not blks or not w or any(not b.get("bbox") for b in blks):
        return "text_only" if blks and not blks[0].get("bbox") else "single_column"
    narrow = [b["bbox"] for b in blks if (b["bbox"][2] - b["bbox"][0]) < 0.52 * w]
    lf = [bb for bb in narrow if (bb[0] + bb[2]) / 2 < 0.48 * w]
    rt = [bb for bb in narrow if (bb[0] + bb[2]) / 2 > 0.52 * w]
    if len(lf) >= 2 and len(rt) >= 2 and any(min(l[3], r[3]) > max(l[1], r[1]) for l in lf for r in rt):
        mid = [bb for bb in narrow if 0.33 * w <= (bb[0] + bb[2]) / 2 <= 0.67 * w and (bb[2] - bb[0]) < 0.36 * w]
        return "multi_column" if len(mid) >= 2 else "two_column"
    return "single_column"


def format_span_line(spans: list[dict], line_size: float) -> str:
    valid = [s for s in spans if s.get("text", "").strip()]
    if not valid:
        return ""
    base_y = sum((s["bbox"][1] + s["bbox"][3]) / 2 for s in valid) / len(valid)
    parts: list[str] = []
    for s in spans:
        raw = s.get("text", "").translate(LIGATURES)
        if not raw:
            continue
        st = raw.strip()
        sz = float(s.get("size", line_size) or line_size)
        cy = (s["bbox"][1] + s["bbox"][3]) / 2 if s.get("bbox") else base_y
        if st and line_size > 0 and sz <= 0.78 * line_size and len(st) <= 12:
            if cy < base_y - 0.14 * line_size:
                parts.append(f"^{{{st}}}")
                continue
            if cy > base_y + 0.14 * line_size:
                parts.append(f"_{{{st}}}")
                continue
        parts.append(raw)
    return re.sub(r"[ \t]+", " ", "".join(parts)).strip()


def extract_fitz_blocks(pg) -> list[dict]:
    blks: list[dict] = []
    for b in pg.get_text("dict").get("blocks", []):
        if b.get("type") != 0:
            continue
        lines_txt, sizes, bold_chars, total_chars = [], [], 0, 0
        for ln in b.get("lines", []):
            spans = ln.get("spans", [])
            lsz = max((float(s.get("size", 0)) for s in spans if s.get("text", "").strip()), default=0.0)
            txt = format_span_line(spans, lsz)
            if txt:
                lines_txt.append(txt)
            for s in spans:
                st = s.get("text", "").strip()
                if not st:
                    continue
                n = len(st)
                total_chars += n
                sizes.append((round(float(s.get("size", 0)), 1), n))
                if (int(s.get("flags", 0)) & 16) or "bold" in str(s.get("font", "")).lower():
                    bold_chars += n
        merged = clean_text("\n".join(lines_txt))
        if not merged:
            continue
        dom_sz = Counter({sz: sum(c for s2, c in sizes if s2 == sz) for sz, _ in sizes}).most_common(1)[0][0] if sizes else 0.0
        blks.append({"bbox": r4(b["bbox"]), "text": merged, "font_size": dom_sz, "is_bold": total_chars > 0 and (bold_chars / total_chars) >= 0.6})
    return blks


def clean_rows(raw_rows: list) -> list[list[str]]:
    out = []
    for row in raw_rows or []:
        r = [re.sub(r"\s+", " ", ("" if c is None else str(c)).translate(LIGATURES).strip()) for c in row]
        if any(r):
            out.append(r)
    return out


def extract_plumber_tables(pdf: Path) -> dict[int, list[dict]]:
    res: dict[int, list[dict]] = {}
    try:
        import pdfplumber
        with pdfplumber.open(str(pdf)) as doc:
            for idx, pg in enumerate(doc.pages, 1):
                found = pg.find_tables() or pg.find_tables(table_settings={"vertical_strategy": "text", "horizontal_strategy": "lines", "snap_tolerance": 3}) or []
                tbs = []
                for ti, t in enumerate(found, 1):
                    rows = clean_rows(t.extract())
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        tbs.append({"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows})
                if tbs:
                    res[idx] = tbs
    except Exception:
        pass
    return res


def try_ocr(png: Path) -> str:
    if not shutil.which("tesseract") or not png.is_file():
        return ""
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "6"], capture_output=True, text=True, check=False)
    return clean_text(r.stdout) if r.returncode == 0 else ""


def mk_page(n: int, w: float, h: float, blks: list[dict], tbs: list[dict], pdf: Path, pdir: Path, rall: bool, fpg=None) -> dict:
    txt = "\n".join(b["text"] for b in blks)
    comp = re.sub(r"\s+", "", txt)
    c, flags, png = len(comp), [], None
    if c < 40:
        flags.append("scan_suspected")
    if len(CID_RE.findall(txt)) > 2 or (c and sum(x == "\ufffd" or 0xE000 <= ord(x) <= 0xF8FF for x in comp) / c > 0.05):
        flags.append("garbled_font")
    if rall or flags:
        pdir.mkdir(parents=True, exist_ok=True)
        out = pdir / f"page_{n:03d}.png"
        if fpg is not None:
            fpg.get_pixmap(dpi=150).save(str(out))
            png = str(out)
        elif shutil.which("pdftoppm"):
            r = subprocess.run(["pdftoppm", "-png", "-r", "150", "-f", str(n), "-l", str(n), "-singlefile", str(pdf), str(out.with_suffix(""))], capture_output=True)
            if r.returncode == 0 and out.is_file():
                png = str(out)
    if "scan_suspected" in flags and png:
        ocr = try_ocr(Path(png))
        if len(ocr) >= 40:
            flags.append("ocr_fallback_applied")
            blks = [{"bbox": None, "text": p.strip(), "font_size": 0.0, "is_bold": False} for p in re.split(r"\n\s*\n", ocr) if p.strip()]
    return {"page": n, "width": round(w, 1), "height": round(h, 1), "status": "partial" if flags else "ok", "flags": flags, "png_path": png, "blocks": blks, "headers_footers": [], "tables": tbs}


def extract_raw(pdf: Path, pdir: Path, rall: bool) -> dict:
    doc_d = lambda bk, st, pgs=None, err="": {"source_pdf": str(pdf), "backend": bk, "status": st, "page_count": len(pgs or []), "pages": pgs or [], **({"error": err} if err else {})}
    plumber_cache: dict[int, list[dict]] | None = None
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(str(pdf))
        if doc.is_encrypted and not doc.authenticate(""):
            return doc_d("pymupdf", "encrypted")
        pgs = []
        for i, pg in enumerate(doc, 1):
            blks = extract_fitz_blocks(pg)
            tbs = []
            try:
                for ti, t in enumerate(pg.find_tables().tables or [], 1):
                    rows = clean_rows(t.extract())
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        tbs.append({"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows})
            except Exception:
                tbs = []
            if not tbs and any(TAB_CAP_RE.match(b["text"]) for b in blks):
                if plumber_cache is None:
                    plumber_cache = extract_plumber_tables(pdf)
                tbs = plumber_cache.get(i, [])
            pgs.append(mk_page(i, pg.rect.width, pg.rect.height, blks, tbs, pdf, pdir, rall, pg))
        return doc_d("pymupdf", "ok", pgs)
    except ImportError:
        pass
    except Exception as e:
        if enc_e(e):
            return doc_d("pymupdf", "encrypted")

    try:
        import pdfplumber
        with pdfplumber.open(str(pdf)) as doc:
            pgs = []
            for i, pg in enumerate(doc.pages, 1):
                lines = pg.extract_text_lines() if hasattr(pg, "extract_text_lines") else []
                blks = [{"bbox": r4([l["x0"], l["top"], l["x1"], l["bottom"]]), "text": clean_text(l["text"]), "font_size": 0.0, "is_bold": False} for l in lines if l.get("text", "").strip()]
                if not blks:
                    blks = [{"bbox": None, "text": clean_text(p), "font_size": 0.0, "is_bold": False} for p in re.split(r"\n\s*\n", pg.extract_text() or "") if p.strip()]
                tbs = [{"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows} for ti, t in enumerate(pg.find_tables() or [], 1) if len(rows := clean_rows(t.extract())) >= 2]
                pgs.append(mk_page(i, pg.width, pg.height, blks, tbs, pdf, pdir, rall))
        return doc_d("pdfplumber", "ok", pgs)
    except ImportError:
        pass
    except Exception as e:
        if enc_e(e):
            return doc_d("pdfplumber", "encrypted")

    raw, bk = [], ""
    for m in ("pypdf", "PyPDF2"):
        try:
            rd = __import__(m).PdfReader(str(pdf))
            if getattr(rd, "is_encrypted", False):
                return doc_d(m, "encrypted")
            raw, bk = [(p.extract_text() or "") for p in rd.pages], m
            break
        except ImportError:
            continue
        except Exception as e:
            return doc_d(m, "unreadable", err=str(e))
    if not bk and shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True)
        if r.returncode == 0:
            bk, raw = "pdftotext", [p for p in r.stdout.split("\f") if p.strip()]
    if not bk:
        return doc_d("none", "unreadable", err="No PDF backend")
    return doc_d(bk, "ok", [mk_page(i, 0, 0, [{"bbox": None, "text": clean_text(p), "font_size": 0.0, "is_bold": False} for p in re.split(r"\n\s*\n", t) if p.strip()], [], pdf, pdir, rall) for i, t in enumerate(raw, 1)])


def strip_headers_footers(pgs: list[dict]) -> None:
    cnt, mul = Counter(), len(pgs) > 1
    for pg in pgs:
        h = pg["height"]
        if not h:
            continue
        for b in pg["blocks"]:
            bb = b.get("bbox")
            if bb and len(b["text"]) < 145 and (bb[3] <= 0.11 * h or bb[1] >= 0.89 * h):
                cnt[nhf(b["text"])] += 1
    for pg in pgs:
        h = pg["height"]
        if not h:
            continue
        body, hf = [], []
        for b in pg["blocks"]:
            bb, t = b.get("bbox"), b["text"].strip()
            if not bb:
                body.append(b)
                continue
            top, bot = bb[3] <= 0.11 * h, bb[1] >= 0.89 * h
            is_num = (bb[3] <= 0.09 * h or bb[1] >= 0.91 * h) and bool(HF_NUM.match(t))
            if (mul and (top or bot) and len(t) < 145 and cnt[nhf(t)] > 1) or is_num:
                hf.append({**b, "role": "header" if top else "footer"})
            else:
                body.append(b)
        pg["blocks"], pg["headers_footers"] = body, hf


def table_to_md(rows: list[list[str]]) -> str:
    nc = max(len(r) for r in rows)
    nm = [[c.replace("|", "\\|") for c in r + [""] * (nc - len(r))] for r in rows]
    return "\n".join(["| " + " | ".join(nm[0]) + " |", "| " + " | ".join(["---"] * nc) + " |"] + ["| " + " | ".join(r) + " |" for r in nm[1:]])


def reconstruct_pdf(pdf: Path, out_dir: Path, rall: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    d = extract_raw(pdf, out_dir / "pages_png", rall)
    pgs = d["pages"]
    strip_headers_footers(pgs)

    # Determine dominant body font size
    sz_w: Counter[float] = Counter()
    for pg in pgs:
        for b in pg["blocks"]:
            if b.get("font_size", 0) > 0:
                sz_w[b["font_size"]] += len(b["text"])
    body_sz = sz_w.most_common(1)[0][0] if sz_w else 0.0

    # Sort each page via XY-Cut, deduplicate table text, classify roles
    section_tree, captions, equations, references, merged_tables = [], [], [], [], []
    in_refs = False
    prev_body_blk: dict | None = None
    two_p, scan_p, garble_p, nhf_cnt = [], [], [], 0

    for idx, pg in enumerate(pgs):
        n, w, h = pg["page"], pg["width"], pg["height"]
        tbs = pg["tables"]
        kept = [b for b in pg["blocks"] if not (b.get("bbox") and any(overlap_ratio(b["bbox"], t["bbox"]) >= 0.65 for t in tbs if t.get("bbox")))]
        pg["layout"] = detect_layout_label(kept, w)
        ob = xy_cut_sort(kept, w) if (kept and w and all(b.get("bbox") for b in kept)) else kept

        eq_idx = 0
        for bi, b in enumerate(ob, 1):
            t = b["text"]
            sz = float(b.get("font_size") or 0)
            bb = b.get("bbox")
            math_hits = sum(1 for ch in t if ch in MATH_CHARS)
            if CAP_RE.match(t) and len(t) < 600:
                b["role"] = "caption"
            elif (EQ_NUM_RE.search(t) and (math_hits >= 1 or "^" in t or "_" in t) and len(t) < 260) or (len(t) < 160 and math_hits >= 4 and len(t.split()) <= 25):
                eq_idx += 1
                b["role"] = "equation"
                b["eq_id"] = f"eq.{eq_idx}"
            elif body_sz and bb and h and bb[1] >= 0.78 * h and 0 < sz <= body_sz - 1.2 and len(t) < 400:
                b["role"] = "footnote"
            elif len(t) <= 130 and "\n" not in t and (
                (body_sz and sz >= body_sz + 1.4)
                or (b.get("is_bold") and (HEAD_NUM_RE.match(t) or SEC_KW_RE.match(t)))
                or (not body_sz and (HEAD_NUM_RE.match(t) or SEC_KW_RE.match(t)))
            ):
                b["role"] = "heading"
            else:
                b["role"] = "body"

            b["block_id"] = f"b.{bi}"
            b["anchor"] = f"[p.{n} {b['eq_id']}]" if b["role"] == "equation" else f"[p.{n} b.{bi}]"

            if b["role"] == "heading":
                m = HEAD_NUM_RE.match(t)
                lvl = min(3, m.group(1).count(".") + 1) if m else 1
                section_tree.append({"level": lvl, "heading": t, "page": n, "anchor": b["anchor"]})
                if re.match(r"^(?:\d+\.?\s+)?(?:references|bibliography|参考文献)\b", t, re.I):
                    in_refs = True
                prev_body_blk = None
            elif b["role"] == "caption":
                captions.append({"page": n, "anchor": b["anchor"], "text": t[:220]})
            elif b["role"] == "equation":
                equations.append({"page": n, "anchor": b["anchor"], "text": t})
            elif b["role"] == "body":
                if in_refs and (REF_ITEM_RE.match(t) or len(t) > 25):
                    references.append({"page": n, "anchor": b["anchor"], "text": t[:260]})
                elif prev_body_blk is not None:
                    pt = prev_body_blk["text"]
                    if pt and pt[-1] not in ".!?。！？:" and t and (t[0].islower() or ("\u4e00" <= t[0] <= "\u9fff" and "\u4e00" <= pt[-1] <= "\u9fff")):
                        b["continues_from"] = prev_body_blk["anchor"]
                prev_body_blk = b
        pg["blocks"] = ob

        # Table continuation merge & caption binding
        for ti, t in enumerate(tbs):
            anc = f"[p.{n} {t['table_id']}]"
            # Bind nearest table caption on same page
            cap_txt = ""
            if t.get("bbox"):
                cands = [b for b in ob if b["role"] == "caption" and TAB_CAP_RE.match(b["text"]) and b.get("bbox")]
                if cands:
                    nearest = min(cands, key=lambda b: abs(b["bbox"][3] - t["bbox"][1]))
                    cap_txt = nearest["text"][:200]
            merged = False
            if ti == 0 and merged_tables and merged_tables[-1]["pages"][-1] == n - 1:
                prev_mt = merged_tables[-1]
                prev_cols = prev_mt["cols"]
                cur_cols = max(len(r) for r in t["rows"])
                ph = pgs[idx - 1]["height"]
                if prev_cols == cur_cols and (not (ph and h and prev_mt.get("_last_bbox") and t.get("bbox")) or (prev_mt["_last_bbox"][3] >= 0.60 * ph and t["bbox"][1] <= 0.40 * h)):
                    t["likely_continuation"] = True
                    # Skip repeated header row if identical
                    add_rows = t["rows"][1:] if (prev_mt["rows"] and t["rows"][0] == prev_mt["rows"][0]["cells"]) else t["rows"]
                    prev_mt["pages"].append(n)
                    prev_mt["anchors"].append(anc)
                    prev_mt["rows"].extend({"page": n, "cells": r} for r in add_rows)
                    prev_mt["_last_bbox"] = t.get("bbox")
                    merged = True
            if not merged:
                merged_tables.append({
                    "merged_id": f"MT.{len(merged_tables)+1}",
                    "caption": cap_txt,
                    "pages": [n],
                    "anchors": [anc],
                    "cols": max(len(r) for r in t["rows"]),
                    "rows": [{"page": n, "cells": r} for r in t["rows"]],
                    "_last_bbox": t.get("bbox"),
                })

        if pg["layout"] in ("two_column", "multi_column"):
            two_p.append(n)
        if "scan_suspected" in pg["flags"]:
            scan_p.append(n)
        if "garbled_font" in pg["flags"]:
            garble_p.append(n)
        nhf_cnt += len(pg["headers_footers"])

    for mt in merged_tables:
        mt.pop("_last_bbox", None)
    if d["status"] == "ok" and (scan_p or garble_p):
        d["status"] = "partial"

    d["diagnostics"] = {
        "body_font_size": body_sz,
        "multi_column_pages": two_p,
        "scan_suspected_pages": scan_p,
        "garbled_font_pages": garble_p,
        "raw_table_count": sum(len(pg["tables"]) for pg in pgs),
        "merged_table_count": len(merged_tables),
        "equation_count": len(equations),
        "reference_count": len(references),
        "header_footer_count": nhf_cnt,
    }

    structure_index = {
        "source_pdf": d["source_pdf"],
        "backend": d["backend"],
        "status": d["status"],
        "page_count": d["page_count"],
        "diagnostics": d["diagnostics"],
        "section_tree": section_tree[:100],
        "captions": captions[:80],
        "merged_tables": merged_tables[:40],
        "equations": equations[:80],
        "references_preview": references[:40],
        "problem_pages": [{"page": pg["page"], "flags": pg["flags"], "png_path": pg["png_path"]} for pg in pgs if pg["flags"]],
    }
    (out_dir / "structure_index.json").write_text(json.dumps(structure_index, ensure_ascii=False, indent=2), "utf-8")

    md = [f"# {pdf.name}", f"- backend: `{d['backend']}` | pages: {d['page_count']} | status: `{d['status']}` | merged_tables: {len(merged_tables)} | equations: {len(equations)}"]
    for pg in pgs:
        n = pg["page"]
        md.append(f"\n## Page {n} (`{pg['layout']}` | `{pg['status']}`)")
        if pg["flags"]:
            md.append(f"> [DIAGNOSTIC] flags={pg['flags']} png={pg['png_path'] or 'none'}")
        md.extend(f"<!-- [{h['role'].upper()} p.{n}] {h['text']} -->" for h in pg["headers_footers"])
        placed: set[int] = set()
        for b in pg["blocks"]:
            by = b["bbox"][1] if b.get("bbox") else 1e18
            for ti, t in enumerate(pg["tables"]):
                if ti not in placed and t.get("bbox") and t["bbox"][1] <= by:
                    placed.add(ti)
                    md.append(f"\n[p.{n} {t['table_id']}]{' (merged_continuation)' if t.get('likely_continuation') else ''}\n" + table_to_md(t["rows"]))
            pre = "### " if b["role"] == "heading" else ""
            cont = f" (continues_from {b['continues_from']})" if b.get("continues_from") else ""
            role = f" ({b['role']})" if b["role"] in ("caption", "equation", "footnote") else ""
            md.append(f"\n{pre}{b['anchor']}{role}{cont} {b['text']}")
        for ti, t in enumerate(pg["tables"]):
            if ti not in placed:
                md.append(f"\n[p.{n} {t['table_id']}]{' (merged_continuation)' if t.get('likely_continuation') else ''}\n" + table_to_md(t["rows"]))
    (out_dir / "clean_document.md").write_text("\n".join(md) + "\n", "utf-8")
    return structure_index


def cmd_self_test() -> int:
    blks = [
        {"bbox": [40, 30, 560, 70], "text": "Title"},
        {"bbox": [310, 100, 560, 180], "text": "R1"},
        {"bbox": [40, 100, 290, 180], "text": "L1"},
        {"bbox": [40, 200, 290, 280], "text": "L2"},
        {"bbox": [310, 200, 560, 280], "text": "R2"},
        {"bbox": [40, 310, 560, 360], "text": "MidSpan"},
    ]
    out = xy_cut_sort(blks, 600)
    assert [b["text"] for b in out] == ["Title", "L1", "L2", "R1", "R2", "MidSpan"]
    with tempfile.TemporaryDirectory() as td:
        t, pdf = Path(td), Path(td) / "demo.pdf"
        pdf.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
        idx = reconstruct_pdf(pdf, t / "out")
        assert (t / "out/structure_index.json").is_file() and (t / "out/clean_document.md").is_file()
        print(f"SELF_TEST_OK backend={idx['backend']} pages={idx['page_count']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="XY-Cut scientific PDF structural reconstruction engine.")
    ap.add_argument("--input", default="")
    ap.add_argument("--out-dir", default="/app/work/reconstructed")
    ap.add_argument("--render-pages", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return cmd_self_test()
    if not a.input:
        ap.error("--input is required unless --self-test is passed")
    pdfs = resolve_pdfs(Path(a.input))
    if not pdfs:
        print(json.dumps({"ok": False, "error": f"No PDF found in {a.input}"}), file=sys.stderr)
        return 1
    root, sums = Path(a.out_dir), []
    for i, p in enumerate(pdfs):
        sd = root if len(pdfs) == 1 else root / f"{i+1}_{p.stem}"
        idx = reconstruct_pdf(p, sd, a.render_pages)
        sums.append({"pdf": p.name, "backend": idx["backend"], "status": idx["status"], "pages": idx["page_count"], "diagnostics": idx["diagnostics"], "out_dir": str(sd)})
    print(json.dumps({"ok": True, "files": sums}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
