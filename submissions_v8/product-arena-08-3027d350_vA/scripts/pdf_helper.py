#!/usr/bin/env python3
"""Span-aware layout-preserving scientific PDF extractor & advisory auditor (stdlib core)."""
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
ANC_RE = re.compile(r"\[p\.(\d+)\b")
PG_RE = re.compile(r'"page(?:_num|_number)?"\s*:\s*(-?\d+)')
CAP_RE = re.compile(r"^(?:Fig(?:ure)?s?\.?|Table|Tab\.?|Scheme|Chart|图|表)\s*[A-Za-z]?\d+[A-Za-z]?\b", re.I)
EQ_NUM_RE = re.compile(r"(?:\(\s*\d+(?:\.\d+)?[a-z]?\s*\)|\[\s*\d+(?:\.\d+)?\s*\])$")
HEAD_NUM_RE = re.compile(r"^(?:\d+(?:\.\d+){0,3}\.?|[IVXLCDM]+\.)\s+\S+", re.I)
SEC_KW_RE = re.compile(r"^(?:Abstract|Introduction|Background|Related Work|Materials? and Methods?|Methods?|Experimental|Experiments?|Results?(?: and Discussion)?|Discussion|Limitations?|Conclusions?|Acknowledgements?|References|Appendix|摘要|引言|方法|实验|结果|讨论|结论|参考文献)\b", re.I)
MATH_CHARS = set("=<>≤≥≈≠±×÷∑∏∫∂∇√∞∈∉⊂⊃∪∩→←↔αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ")
LIGATURES = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " "})

r4 = lambda b: [round(float(v), 1) for v in b[:4]]
enc_e = lambda e: "encrypt" in str(e).lower() or "password" in str(e).lower()
nhf = lambda s: re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip())).lower()
jout = lambda o, **k: print(json.dumps(o, ensure_ascii=False), **k)


def clean_text(text: str) -> str:
    t = text.translate(LIGATURES).replace("\r\n", "\n")
    t = re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", t)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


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
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area = max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)
    return inter / area


def detect_gutter(blks: list[dict], w: float) -> float | None:
    if not w or len(blks) < 4:
        return None
    narrow = [b["bbox"] for b in blks if b.get("bbox") and (b["bbox"][2] - b["bbox"][0]) < 0.54 * w]
    if len(narrow) < 4:
        return None
    lo, hi = int(0.36 * w), int(0.64 * w)
    best_x, best_cov = None, 10**9
    for x in range(lo, hi + 1, 4):
        cov = sum(1 for bb in narrow if bb[0] < x < bb[2])
        if cov < best_cov or (cov == best_cov and best_x is not None and abs(x - w / 2) < abs(best_x - w / 2)):
            best_cov, best_x = cov, x
    if best_x is None or best_cov > max(1, int(0.08 * len(narrow))):
        return None
    lf = [bb for bb in narrow if (bb[0] + bb[2]) / 2 < best_x]
    rt = [bb for bb in narrow if (bb[0] + bb[2]) / 2 >= best_x]
    if len(lf) >= 2 and len(rt) >= 2 and any(min(l[3], r[3]) > max(l[1], r[1]) for l in lf for r in rt):
        return float(best_x)
    return None


def sort_order(blks: list[dict], w: float) -> tuple[list[dict], str]:
    if not blks or not w or any(not b.get("bbox") for b in blks):
        return blks, ("text_only" if blks and not blks[0].get("bbox") else "single_column")
    gutter = detect_gutter(blks, w)
    key = lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1))
    if gutter is None:
        return [{**b, "column": "full"} for b in sorted(blks, key=key)], "single_column"
    sp, lf, rt = [], [], []
    for b in blks:
        x0, _, x1, _ = b["bbox"]
        if (x1 - x0) >= 0.56 * w or (x0 < gutter - 0.04 * w and x1 > gutter + 0.04 * w):
            sp.append(b)
        elif (x0 + x1) / 2 < gutter:
            lf.append(b)
        else:
            rt.append(b)
    sp.sort(key=key)
    nar, used, out = [(b, "left") for b in lf] + [(b, "right") for b in rt], set(), []
    for lim, sb in [(s["bbox"][1], s) for s in sp] + [(1e18, None)]:
        for sd in ("left", "right"):
            grp = []
            for i, (b, s) in enumerate(nar):
                if s == sd and i not in used and (b["bbox"][1] + b["bbox"][3]) / 2 < lim:
                    used.add(i)
                    grp.append({**b, "column": sd})
            out.extend(sorted(grp, key=key))
        if sb is not None:
            out.append({**sb, "column": "span"})
    return out, "two_column"


def tag_headers_footers(pgs: list[dict]) -> None:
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


def format_span_line(spans: list[dict], line_size: float) -> str:
    if not spans:
        return ""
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
    d = pg.get_text("dict")
    blks: list[dict] = []
    for b in d.get("blocks", []):
        if b.get("type") != 0:
            continue
        lines_txt, sizes, bold_chars, total_chars = [], [], 0, 0
        for ln in b.get("lines", []):
            spans = ln.get("spans", [])
            lsizes = [float(s.get("size", 0)) for s in spans if s.get("text", "").strip()]
            lsz = max(lsizes) if lsizes else 0.0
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
        dom_size = Counter({sz: sum(c for s2, c in sizes if s2 == sz) for sz, _ in sizes}).most_common(1)[0][0] if sizes else 0.0
        blks.append({
            "bbox": r4(b["bbox"]),
            "text": merged,
            "font_size": dom_size,
            "is_bold": total_chars > 0 and (bold_chars / total_chars) >= 0.6,
        })
    return blks


def clean_table_rows(raw_rows: list) -> list[list[str]]:
    out = []
    for row in raw_rows or []:
        r = [re.sub(r"\s+", " ", ("" if c is None else str(c)).translate(LIGATURES).strip()) for c in row]
        if any(r):
            out.append(r)
    return out


def extract_tables_plumber(pdf: Path) -> dict[int, list[dict]]:
    res: dict[int, list[dict]] = {}
    try:
        import pdfplumber
        with pdfplumber.open(str(pdf)) as doc:
            for idx, pg in enumerate(doc.pages, 1):
                found = pg.find_tables() or []
                if not found:
                    found = pg.find_tables(table_settings={"vertical_strategy": "text", "horizontal_strategy": "lines", "snap_tolerance": 3}) or []
                tbs = []
                for ti, t in enumerate(found, 1):
                    rows = clean_table_rows(t.extract())
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        tbs.append({"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows})
                if tbs:
                    res[idx] = tbs
    except Exception:
        pass
    return res


def try_ocr_png(png_path: Path) -> str:
    if not shutil.which("tesseract") or not png_path.is_file():
        return ""
    r = subprocess.run(["tesseract", str(png_path), "stdout", "--psm", "6"], capture_output=True, text=True, check=False)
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
        ocr = try_ocr_png(Path(png))
        if len(ocr) >= 40:
            flags.append("ocr_fallback_applied")
            blks = [{"bbox": None, "text": p.strip(), "font_size": 0.0, "is_bold": False} for p in re.split(r"\n\s*\n", ocr) if p.strip()]
    return {"page": n, "width": round(w, 1), "height": round(h, 1), "status": "partial" if flags else "ok", "flags": flags, "png_path": png, "blocks": blks, "headers_footers": [], "tables": tbs}


def _raw_extract(pdf: Path, pdir: Path, rall: bool) -> dict:
    doc_d = lambda bk, st, pgs=None, err="": {"source_pdf": str(pdf), "backend": bk, "status": st, "page_count": len(pgs or []), "pages": pgs or [], **({"error": err} if err else {})}
    plumber_tbs: dict[int, list[dict]] | None = None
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
                    rows = clean_table_rows(t.extract())
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        tbs.append({"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows})
            except Exception:
                tbs = []
            if not tbs and any(CAP_RE.match(b["text"]) and re.match(r"^(?:Table|Tab\.?|表)", b["text"], re.I) for b in blks):
                if plumber_tbs is None:
                    plumber_tbs = extract_tables_plumber(pdf)
                tbs = plumber_tbs.get(i, [])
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
                tbs = []
                for ti, t in enumerate((pg.find_tables() or []), 1):
                    rows = clean_table_rows(t.extract())
                    if len(rows) >= 2:
                        tbs.append({"table_id": f"t.{ti}", "bbox": r4(t.bbox), "rows": rows})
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
        return doc_d("none", "unreadable", err="No PDF backend available")
    return doc_d(bk, "ok", [mk_page(i, 0, 0, [{"bbox": None, "text": clean_text(p), "font_size": 0.0, "is_bold": False} for p in re.split(r"\n\s*\n", t) if p.strip()], [], pdf, pdir, rall) for i, t in enumerate(raw, 1)])


def classify_blocks(pgs: list[dict]) -> float:
    size_weights: Counter[float] = Counter()
    for pg in pgs:
        for b in pg["blocks"]:
            sz = float(b.get("font_size") or 0)
            if sz > 0:
                size_weights[sz] += len(b["text"])
    body_sz = size_weights.most_common(1)[0][0] if size_weights else 0.0
    for pg in pgs:
        h, eq_idx = pg["height"], 0
        for b in pg["blocks"]:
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
    return body_sz


def table_to_md(rows: list[list[str]]) -> str:
    nc = max(len(r) for r in rows)
    nm = [[c.replace("|", "\\|") for c in r + [""] * (nc - len(r))] for r in rows]
    return "\n".join(["| " + " | ".join(nm[0]) + " |", "| " + " | ".join(["---"] * nc) + " |"] + ["| " + " | ".join(r) + " |" for r in nm[1:]])


def extract_pdf(pdf: Path, out_dir: Path, rall: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    d = _raw_extract(pdf, out_dir / "pages_png", rall)
    pgs = d["pages"]
    tag_headers_footers(pgs)
    body_sz = classify_blocks(pgs)

    two, sc, gb, nt, nh, neq = [], [], [], 0, 0, 0
    sections_map, captions_map, tables_map, equations_map = [], [], [], []

    for i, pg in enumerate(pgs):
        n = pg["page"]
        # Deduplicate text blocks overlapping extracted tables
        tbs = pg["tables"]
        kept_blocks = []
        for b in pg["blocks"]:
            if b.get("bbox") and any(overlap_ratio(b["bbox"], t["bbox"]) >= 0.65 for t in tbs if t.get("bbox")):
                continue
            kept_blocks.append(b)
        ob, pg["layout"] = sort_order(kept_blocks, pg["width"])
        for bi, b in enumerate(ob, 1):
            b["block_id"] = f"b.{bi}"
            b["anchor"] = f"[p.{n} {b['eq_id']}]" if b.get("role") == "equation" else f"[p.{n} b.{bi}]"
            if b.get("role") == "heading":
                sections_map.append({"anchor": b["anchor"], "page": n, "text": b["text"]})
            elif b.get("role") == "caption":
                captions_map.append({"anchor": b["anchor"], "page": n, "text": b["text"][:160]})
            elif b.get("role") == "equation":
                neq += 1
                equations_map.append({"anchor": b["anchor"], "page": n, "text": b["text"][:160]})
        pg["blocks"] = ob

        if i and pgs[i - 1]["tables"] and tbs:
            tp, tc = pgs[i - 1]["tables"][-1], tbs[0]
            ph, ch = pgs[i - 1]["height"], pg["height"]
            if len(tp["rows"][0]) == len(tc["rows"][0]) and (not (ph and ch and tp["bbox"] and tc["bbox"]) or (tp["bbox"][3] >= 0.62 * ph and tc["bbox"][1] <= 0.38 * ch)):
                tc["likely_continuation"] = True
        for t in tbs:
            tables_map.append({"anchor": f"[p.{n} {t['table_id']}]", "page": n, "rows": len(t["rows"]), "cols": max(len(r) for r in t["rows"]), "likely_continuation": bool(t.get("likely_continuation"))})
        if pg["layout"] == "two_column":
            two.append(n)
        if "scan_suspected" in pg["flags"]:
            sc.append(n)
        if "garbled_font" in pg["flags"]:
            gb.append(n)
        nt += len(tbs)
        nh += len(pg["headers_footers"])

    if d["status"] == "ok" and (sc or gb):
        d["status"] = "partial"
    d["diagnostics"] = {
        "body_font_size": body_sz,
        "two_column_pages": two,
        "scan_suspected_pages": sc,
        "garbled_font_pages": gb,
        "table_count": nt,
        "equation_count": neq,
        "header_footer_count": nh,
    }
    doc_map = {
        "source_pdf": d["source_pdf"],
        "backend": d["backend"],
        "status": d["status"],
        "page_count": d["page_count"],
        "diagnostics": d["diagnostics"],
        "headings": sections_map[:80],
        "captions": captions_map[:60],
        "tables": tables_map[:60],
        "equations": equations_map[:60],
    }
    (out_dir / "pages.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), "utf-8")
    (out_dir / "doc_map.json").write_text(json.dumps(doc_map, ensure_ascii=False, indent=2), "utf-8")

    md = [f"# {pdf.name}", f"- backend: `{d['backend']}` | pages: {d['page_count']} | status: `{d['status']}` | tables: {nt} | equations: {neq}"]
    for pg in pgs:
        n = pg["page"]
        md.append(f"\n## Page {n} (`{pg['layout']}` | `{pg['status']}`)")
        if pg["flags"]:
            md.append(f"> [DIAGNOSTIC] flags={pg['flags']} png={pg['png_path'] or 'none'}")
        md.extend(f"<!-- [{h['role'].upper()} p.{n}] {h['text']} -->" for h in pg["headers_footers"])
        # Interleave tables near their vertical position
        placed_t: set[int] = set()
        for b in pg["blocks"]:
            by = b["bbox"][1] if b.get("bbox") else 1e18
            for ti, t in enumerate(pg["tables"]):
                if ti not in placed_t and t.get("bbox") and t["bbox"][1] <= by:
                    placed_t.add(ti)
                    md.append(f"\n[p.{n} {t['table_id']}]{' (likely_continuation)' if t.get('likely_continuation') else ''}\n" + table_to_md(t["rows"]))
            prefix = "### " if b.get("role") == "heading" else ""
            role_tag = f" ({b['role']})" if b.get("role") in ("caption", "equation", "footnote") else ""
            md.append(f"\n{prefix}{b['anchor']}{role_tag} {b['text']}")
        for ti, t in enumerate(pg["tables"]):
            if ti not in placed_t:
                md.append(f"\n[p.{n} {t['table_id']}]{' (likely_continuation)' if t.get('likely_continuation') else ''}\n" + table_to_md(t["rows"]))
    (out_dir / "reading_order.md").write_text("\n".join(md) + "\n", "utf-8")
    return d


def cmd_audit(rp: Path, pp: Path | None) -> int:
    try:
        res = json.loads(rp.read_text("utf-8-sig"))
    except Exception as e:
        jout({"ok": False, "fatal": str(e)})
        return 1
    if not isinstance(res, dict) or not res:
        jout({"ok": False, "fatal": "Empty JSON object"})
        return 1
    adv = [f"ADVISORY: missing recommended key '{k}'" for k in ("case_id", "status", "uncertainty") if k not in res]
    blob = json.dumps(res, ensure_ascii=False)
    if pp and pp.is_file():
        try:
            prs = json.loads(pp.read_text("utf-8"))
            mp = int(prs.get("page_count") or 0)
            ct = {int(m) for m in ANC_RE.findall(blob)} | {int(m) for m in PG_RE.findall(blob)}
            for a in re.findall(r'"pages"\s*:\s*\[([^\]]*)\]', blob):
                ct.update(int(x) for x in re.findall(r"-?\d+", a))
            bad = sorted(p for p in ct if mp > 0 and (p < 1 or p > mp))
            if bad:
                adv.append(f"ADVISORY: out-of-range page refs {bad} (valid 1..{mp})")
            elif mp and not ct:
                adv.append("ADVISORY: no page anchors found in result.json")
            dg = prs.get("diagnostics") or {}
            if (dg.get("scan_suspected_pages") or dg.get("garbled_font_pages")) and not re.search(r"partial|unverifiable|scan|garbled|ocr", blob, re.I):
                adv.append("ADVISORY: disclose scan_suspected/garbled_font pages in status/uncertainty")
            if dg.get("table_count", 0) > 0 and not re.search(r"table|t\.\d+|表", blob, re.I):
                adv.append("ADVISORY: extracted tables exist in source; verify table coverage")
        except Exception as e:
            adv.append(f"ADVISORY: parsed check skipped ({e})")
    jout({"ok": True, "advisories": adv})
    return 0


def cmd_self_test() -> int:
    pts = [(50, 40, 550, 80, "Title"), (320, 120, 550, 200, "R1"), (50, 120, 280, 200, "L1"), (50, 220, 280, 300, "L2"), (320, 220, 550, 300, "R2"), (50, 330, 550, 390, "Span"), (320, 420, 550, 480, "R3"), (50, 420, 280, 480, "L3")]
    ob, ly = sort_order([{"bbox": list(x[:4]), "text": x[4]} for x in pts], 600)
    assert ly == "two_column" and [b["text"] for b in ob] == ["Title", "L1", "L2", "R1", "R2", "Span", "L3", "R3"]
    assert clean_text("com-\nputational \ufb01eld") == "computational field"
    with tempfile.TemporaryDirectory() as td:
        t, pdf = Path(td), Path(td) / "sample.pdf"
        try:
            import pymupdf
            d = pymupdf.open()
            d.new_page().insert_text((72, 72), "1. Introduction\nSynthetic PDF test sample. " * 3)
            d.save(str(pdf))
        except ImportError:
            pdf.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
        out = extract_pdf(pdf, t / "o")
        assert (t / "o/pages.json").is_file() and (t / "o/reading_order.md").is_file() and (t / "o/doc_map.json").is_file()
        (t / "ok.json").write_text('{"case_id":"t","status":"ok","uncertainty":[],"note":"[p.1 b.1]"}', "utf-8")
        (t / "bad.json").write_text("{}", "utf-8")
        assert cmd_audit(t / "ok.json", t / "o/pages.json") == 0 and cmd_audit(t / "bad.json", t / "o/pages.json") == 1
        print(f"SELF_TEST_OK backend={out['backend']} pages={out['page_count']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Span-aware scientific PDF helper.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    pe = sub.add_parser("extract")
    pe.add_argument("--input", required=True)
    pe.add_argument("--out-dir", default="/app/work/pdf_parsed")
    pe.add_argument("--render-pages", action="store_true")
    pa = sub.add_parser("audit")
    pa.add_argument("--result", required=True)
    pa.add_argument("--parsed", default="")
    a = ap.parse_args()
    if a.self_test:
        return cmd_self_test()
    if a.cmd == "extract":
        pdfs = resolve_pdfs(Path(a.input))
        if not pdfs:
            jout({"ok": False, "error": f"No PDF found in {a.input}"}, file=sys.stderr)
            return 1
        root, sums = Path(a.out_dir), []
        for i, p in enumerate(pdfs):
            sd = root if len(pdfs) == 1 else root / f"{i+1}_{p.stem}"
            d = extract_pdf(p, sd, a.render_pages)
            sums.append({"pdf": p.name, "backend": d["backend"], "status": d["status"], "pages": d["page_count"], "diagnostics": d["diagnostics"], "out_dir": str(sd)})
        jout({"ok": True, "files": sums})
        return 0
    if a.cmd == "audit":
        return cmd_audit(Path(a.result), Path(a.parsed) if a.parsed else None)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
