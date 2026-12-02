#!/usr/bin/env python3
"""Invariant-masked scientific literature translation engine: extract, mask, restore, verify, render."""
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
from typing import Any

FORM_RE = re.compile(r"\$\$[^$\n]{1,220}\$\$|\$[^$\n]{1,140}\$|\\\([^)\n]{1,140}\\\)|\\\[[^\]\n]{1,220}\\\]")
CITE_RE = re.compile(r"\\cite\w*(?:\[[^\]]*\])?\{[^}]+\}|\[\d+(?:\s*[-–,]\s*\d+)*\]|\([A-Z][A-Za-z-]+(?:\s+(?:et\s+al\.|&\s+[A-Z][A-Za-z-]+))?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^()]{3,80})?\)")
REF_RE = re.compile(r"\b(?:Supplementary\s+)?(?:Fig(?:ure)?s?\.?|Tables?|Eqs?\.?|Equations?|Schemes?|Sec\.?)\s*\(?S?\d+[A-Za-z0-9.\-]*\)?")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?(?:\s*(?:%|°C|mg/kg|kJ/mol|eV|nm|μm|mm|cm|mL|L|mg|g|kg|Pa|MPa|GPa|Hz|kHz|MHz|V|mV|A|mA|W|K|h|min|s)\b)?(?![A-Za-z0-9_])")
HEAD_RE = re.compile(r"^(?:#+\s+|(?:\d+(?:\.\d+)*\.?\s+)?(?:Abstract|Introduction|Background|Methods?|Materials?\s+and\s+Methods?|Experimental|Results?|Discussion|Conclusions?|References|Acknowledgments?)\b|(?:Fig(?:ure)?\.?|Table|Scheme)\s*S?\d+)", re.I)
ABBR_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9\-]{2,}(?:\s+[A-Za-z][A-Za-z0-9\-]{1,}){1,5})\s*\(([A-Z][A-Z0-9\-]{1,10})\)")
PHRASE_RE = re.compile(r"\b(?:[A-Za-z][a-z0-9\-]{2,}\s+){1,2}[A-Za-z][a-z0-9\-]{3,}\b")
TOK_RE = re.compile(r"⟦(?:FORM|CITE|REF)_\d+⟧")

POL_NEG_EN = re.compile(r"\b(?:not|no|never|neither|nor|without|fail(?:s|ed)?\s+to|unlikely|cannot|can't|rarely|hardly)\b", re.I)
POL_NEG_ZH = re.compile(r"(?:不|未|无|非|没有|无法|未能|不大可能|不太可能|极少|罕见)")
POL_CONC_EN = re.compile(r"\b(?:however|although|though|whereas|despite|nevertheless|nonetheless|but|yet|only)\b", re.I)
POL_CONC_ZH = re.compile(r"(?:然而|但是|但|尽管|虽然|而|却|不过|仅|只)")

STOP_PHRASE = {"in this study", "in the present", "as shown in", "can be used", "has been shown", "in addition to", "on the other", "the other hand", "the results show", "for the first", "is shown in", "are shown in", "in order to", "with respect to", "based on the"}
EXTS = {".pdf", ".md", ".txt", ".xml", ".html", ".htm", ".tex", ".json"}
SEG_K = ("segments", "paragraphs", "translations", "bilingual_segments", "aligned_segments", "items")
GLOSS_K = ("glossary", "terms", "terminology", "term_table")
TGT_K = ("target_text", "translation", "translated_text", "target", "zh")
SRC_K = ("source_text", "source", "original", "en", "text")
ID_K = ("seg_id", "segment_id", "id", "paragraph_id", "index")

_get = lambda d, ks: next((str(d[k]).strip() for k in ks if d.get(k) not in (None, "")), "")
_jdump = lambda o: json.dumps(o, ensure_ascii=False, indent=2)
_jload = lambda p: json.loads(p.read_text(encoding="utf-8-sig"))
_wtxt = lambda p, s: p.write_text(s, encoding="utf-8")
_uniq = lambda xs: list(dict.fromkeys(xs))


def read_text(p: Path) -> str:
    raw = p.read_bytes()
    txt = ""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            txt = raw.decode("utf-8", errors="replace")
    if p.suffix.lower() in {".xml", ".html", ".htm"}:
        txt = re.sub(r"(?i)</(?:p|div|sec|title|caption|tr|li|h[1-6])>|<br\s*/?>", "\n\n", txt)
        txt = re.sub(r"<[^>]+>", " ", txt)
    return txt


def _fitz_page_text(page: Any) -> str:
    blocks = [b for b in page.get_text("blocks") if len(b) >= 5 and str(b[4]).strip()]
    if not blocks:
        return page.get_text("text") or ""
    pw = float(page.rect.width or 600.0)
    mid = pw * 0.5
    narrow = [b for b in blocks if (b[2] - b[0]) < pw * 0.52]
    left = [b for b in narrow if b[2] <= mid + pw * 0.05]
    right = [b for b in narrow if b[0] >= mid - pw * 0.05]
    if len(left) >= 2 and len(right) >= 2:
        top_span = sorted([b for b in blocks if b not in left and b not in right and b[1] < page.rect.height * 0.35], key=lambda b: (round(b[1], 1), b[0]))
        bot_span = sorted([b for b in blocks if b not in left and b not in right and b[1] >= page.rect.height * 0.35], key=lambda b: (round(b[1], 1), b[0]))
        ordered = top_span + sorted(left, key=lambda b: (round(b[1], 1), b[0])) + sorted(right, key=lambda b: (round(b[1], 1), b[0])) + bot_span
    else:
        ordered = sorted(blocks, key=lambda b: (round(b[1], 1), b[0]))
    return "\n\n".join(str(b[4]).strip() for b in ordered)


def extract_pdf(p: Path) -> tuple[list[tuple[int, str]], str | None]:
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            if mod == "fitz":
                with m.open(str(p)) as doc:
                    pgs = [(i + 1, _fitz_page_text(g)) for i, g in enumerate(doc)]
            elif mod == "pdfplumber":
                with m.open(str(p)) as doc:
                    pgs = [(i + 1, g.extract_text() or "") for i, g in enumerate(doc.pages)]
            else:
                pgs = [(i + 1, g.extract_text() or "") for i, g in enumerate(m.PdfReader(str(p)).pages)]
            if any(x.strip() for _, x in pgs):
                return pgs, None
            return [], f"{p.name}: no text layer detected ({mod})"
        except Exception:
            continue
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return [(i + 1, g) for i, g in enumerate(r.stdout.split("\f")) if g.strip()], None
    return [], f"{p.name}: PDF extractor unavailable or scanned image PDF"


def extract_json(p: Path) -> tuple[list[tuple[str, str]], list[Path]]:
    d, blks, lnk = json.loads(read_text(p)), [], []

    def walk(o: Any, pfx: str, dep: int = 0) -> None:
        if dep > 5 or not isinstance(o, dict):
            return
        for k, v in o.items():
            if k in {"materials", "files", "input_files", "documents", "source_file"}:
                for it in (v if isinstance(v, list) else [v]):
                    ps = it.get("path") or it.get("file") if isinstance(it, dict) else it
                    if isinstance(ps, str):
                        cand = Path(ps) if Path(ps).is_absolute() else p.parent / ps
                        if cand.is_file():
                            lnk.append(cand)
                            continue
                    if isinstance(it, dict):
                        walk(it, f"{pfx}.{k}", dep + 1)
            elif k in {"source_text", "document", "article", "paper", "content", "text"} and isinstance(v, str) and v.strip():
                blks.append((f"{pfx}#{k}", v))
            elif k in {"paragraphs", "sections", "segments", "blocks"} and isinstance(v, list):
                for i, e in enumerate(v, 1):
                    t = e if isinstance(e, str) else (_get(e, SRC_K) if isinstance(e, dict) else "")
                    if t.strip():
                        blks.append((f"{pfx}#{k}[{i}]", t))
            elif isinstance(v, dict) and k not in {"output_contract", "schema", "rubric", "metadata"}:
                walk(v, f"{pfx}.{k}", dep + 1)

    walk(d, p.name)
    return blks, lnk


def split_paras(txt: str) -> list[str]:
    clean = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", txt.replace("\r\n", "\n"))
    out: list[str] = []
    for blk in re.split(r"\n\s*\n+", clean):
        buf: list[str] = []
        for ln in (x.strip() for x in blk.splitlines() if x.strip()):
            if HEAD_RE.match(ln) and buf:
                out.append(" ".join(buf))
                buf = [ln]
            elif HEAD_RE.match(ln) and len(ln) < 120 and not ln.endswith("."):
                out.append(ln)
            else:
                buf.append(ln)
        if buf:
            out.append(" ".join(buf))
    return [re.sub(r"\s+", " ", x).strip() for x in out if x.strip()]


def infer_role(para: str, idx: int, cur_role: str) -> str:
    if idx == 1 and len(para) < 220:
        return "title"
    if re.match(r"^(?:#+\s*)?(?:Fig(?:ure)?\.?|Table|Scheme)\s*S?\d+", para, re.I):
        return "caption"
    if re.match(r"^(?:#+\s*)?Abstract\b", para, re.I):
        return "abstract"
    if re.match(r"^(?:#+\s*)?(?:\d+\.?\s*)?Conclusions?\b", para, re.I):
        return "conclusion"
    if re.match(r"^(?:#+\s*)?(?:\d+\.?\s*)?(?:Introduction|Methods?|Materials?|Results?|Discussion)\b", para, re.I):
        return "body"
    return cur_role


def mask_invariants(text: str) -> tuple[str, dict[str, str]]:
    cmap: dict[str, str] = {}
    counters = {"FORM": 0, "CITE": 0, "REF": 0}
    masked = text
    for kind, rx in (("FORM", FORM_RE), ("CITE", CITE_RE), ("REF", REF_RE)):
        def _repl(m: re.Match[str], k: str = kind) -> str:
            counters[k] += 1
            tok = f"⟦{k}_{counters[k]}⟧"
            cmap[tok] = m.group(0)
            return tok
        masked = rx.sub(_repl, masked)
    return masked, cmap


def mine_terms(segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    abbrs: dict[str, dict[str, Any]] = {}
    phrase_segs: dict[str, list[str]] = {}
    phrase_cnt: Counter[str] = Counter()
    for s in segs:
        sid, txt = s["seg_id"], s["text"]
        for m in ABBR_RE.finditer(txt):
            full_t, abbr = m.group(1).strip(), m.group(2).strip()
            if abbr not in abbrs:
                abbrs[abbr] = {"term": f"{full_t} ({abbr})", "kind": "abbreviation", "first_seg": sid, "count": 0}
        for abbr in abbrs:
            if re.search(rf"\b{re.escape(abbr)}\b", txt):
                abbrs[abbr]["count"] += 1
        seen: set[str] = set()
        for m in PHRASE_RE.finditer(txt):
            low = m.group(0).strip().lower()
            if low in STOP_PHRASE or len(low) < 8:
                continue
            phrase_cnt[low] += 1
            if low not in seen:
                seen.add(low)
                phrase_segs.setdefault(low, []).append(sid)
    out = list(abbrs.values())
    for low, cnt in phrase_cnt.most_common(40):
        sids = phrase_segs.get(low, [])
        if cnt >= 2 and len(sids) >= 2:
            out.append({"term": low, "kind": "repeated_phrase", "first_seg": sids[0], "seg_count": len(sids), "count": cnt})
    return out[:35]


def cmd_extract(inp: Path, out: Path, chunk_chars: int = 3500) -> int:
    warns: list[str] = []
    files: list[Path] = [inp] if inp.is_file() else []
    blks: list[tuple[str, str]] = []
    if inp.is_dir():
        files = sorted(
            p for p in inp.rglob("*")
            if p.is_file() and p.suffix.lower() in EXTS
            and p.name.lower() not in {"case.json", "task.md"}
            and not any(x.startswith(".") for x in p.parts)
        )
        if (inp / "case.json").is_file():
            try:
                b, lnk = extract_json(inp / "case.json")
                files += [p for p in lnk if p not in files]
                if not files:
                    blks += b
            except Exception as e:
                warns.append(f"case.json: {e}")
        if not files and not blks and (inp / "task.md").is_file():
            files = [inp / "task.md"]
    elif not inp.is_file():
        warns.append(f"Not found: {inp}")

    for fp in files:
        rel = fp.name if inp.is_file() else str(fp.relative_to(inp)).replace("\\", "/")
        if fp.suffix.lower() == ".pdf":
            pgs, w = extract_pdf(fp)
            if w:
                warns.append(w)
            blks += [(f"{rel}#p{pn}", pt) for pn, pt in pgs]
        elif fp.suffix.lower() == ".json":
            blks += extract_json(fp)[0]
        else:
            blks.append((rel, read_text(fp)))

    segs: list[dict[str, Any]] = []
    prev_text, cur_role, n = "", "body", 0
    for loc, blk in blks:
        for i, para in enumerate(split_paras(blk), 1):
            n += 1
            cur_role = infer_role(para, n, cur_role)
            cont = bool(prev_text and not re.search(r"[.!?:;。！？：；\]\)\"”]$", prev_text) and re.match(r"^[a-z]", para))
            masked, mmap = mask_invariants(para)
            segs.append({
                "seg_id": f"S{n:03d}",
                "section_role": cur_role,
                "source_locator": f"{loc}-para{i}",
                "continues_from_prev": cont,
                "text": para,
                "masked_text": masked,
                "mask_map": mmap,
                "anchors": {
                    "numbers": _uniq(NUM_RE.findall(para)),
                    "citations": _uniq(CITE_RE.findall(para)),
                    "refs": _uniq([m.group(0) for m in REF_RE.finditer(para)]),
                    "formulas": _uniq(FORM_RE.findall(para)),
                    "negations": _uniq([m.group(0).lower() for m in POL_NEG_EN.finditer(para)]),
                    "concessives": _uniq([m.group(0).lower() for m in POL_CONC_EN.finditer(para)]),
                },
            })
            prev_text = para

    chunks: list[dict[str, Any]] = []
    cur_ids: list[str] = []
    cur_len = 0
    for s in segs:
        ln = len(s["text"])
        if cur_ids and cur_len + ln > chunk_chars:
            chunks.append({"chunk_id": f"C{len(chunks)+1:02d}", "seg_ids": cur_ids, "char_count": cur_len, "carry_context_seg": cur_ids[-1]})
            cur_ids, cur_len = [], 0
        cur_ids.append(s["seg_id"])
        cur_len += ln
    if cur_ids:
        chunks.append({"chunk_id": f"C{len(chunks)+1:02d}", "seg_ids": cur_ids, "char_count": cur_len, "carry_context_seg": cur_ids[-1]})

    terms = mine_terms(segs)
    payload = {"input": str(inp), "total_segments": len(segs), "total_chunks": len(chunks), "warnings": warns, "term_candidates": terms, "chunks": chunks, "segments": segs}
    out.parent.mkdir(parents=True, exist_ok=True)
    _wtxt(out, _jdump(payload))
    print(_jdump({"status": "OK", "total_segments": len(segs), "total_chunks": len(chunks), "term_candidates": len(terms), "warnings": warns}))
    return 0


def _find_segs(o: Any) -> list[dict[str, Any]]:
    ok = lambda v: isinstance(v, list) and bool(v) and all(isinstance(x, dict) for x in v) and any(k in x for x in v for k in TGT_K)
    if ok(o):
        return o
    if isinstance(o, dict):
        for k in SEG_K:
            if ok(o.get(k)):
                return o[k]
        for k, v in o.items():
            if k not in GLOSS_K:
                f = _find_segs(v)
                if f:
                    return f
    return []


def _find_key(o: Any, ks: tuple[str, ...]) -> Any:
    if isinstance(o, dict):
        for k in ks:
            if o.get(k):
                return o[k]
        for v in o.values():
            if isinstance(v, dict):
                f = _find_key(v, ks)
                if f is not None:
                    return f
    return None


def _restore_in_obj(res_segs: list[dict[str, Any]], pack_by_id: dict[str, dict[str, Any]]) -> tuple[int, list[dict[str, Any]]]:
    restored = 0
    unmatched: list[dict[str, Any]] = []
    for i, it in enumerate(res_segs, 1):
        sid = _get(it, ID_K) or f"S{i:03d}"
        pseg = pack_by_id.get(sid)
        if not pseg:
            continue
        mmap = pseg.get("mask_map") or {}
        if not mmap:
            continue
        for k in TGT_K:
            if isinstance(it.get(k), str) and it[k]:
                txt = it[k]
                if "⟦" in txt:
                    for tok, orig in mmap.items():
                        if tok in txt:
                            txt = txt.replace(tok, orig)
                            restored += 1
                    leftover = TOK_RE.findall(txt)
                    if leftover:
                        unmatched.append({"seg_id": sid, "leftover_tokens": leftover})
                    it[k] = txt
                break
    return restored, unmatched


def _render_md(segs: list[dict[str, Any]], rmap: dict[str, dict[str, Any]], gloss: list[tuple[str, str]], out_md: Path) -> None:
    lines = ["# Verifiable Bilingual Translation (可核验双语对照译文)", ""]
    if gloss:
        lines += ["## Locked Glossary (锁定术语表)", "", "| Source Term | Target Term |", "|---|---|"]
        lines += [f"| {s} | {t} |" for s, t in gloss]
        lines.append("")
    lines += ["## Aligned Bilingual Segments (逐段双语对照)", ""]
    review: list[str] = []
    for s in segs:
        sid, loc, role = s["seg_id"], s.get("source_locator", ""), s.get("section_role", "body")
        rec = rmap.get(sid, {})
        tgt, basis = rec.get("target", "[MISSING]"), rec.get("basis", "")
        lines += [f"### {sid} `{loc}` ({role})", "", f"**Source:** {s.get('text', '')}", "", f"**Target:** {tgt}", ""]
        if basis:
            lines += [f"> *Basis:* {basis}", ""]
        if "[待人工确认]" in tgt or "[MISSING]" in tgt:
            review.append(f"- `{sid}` (`{loc}`): {tgt[:120]}")
    if review:
        lines += ["## Human Review Checklist (待人工确认清单)", ""] + review + [""]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    _wtxt(out_md, "\n".join(lines))


def cmd_verify(pack_p: Path, res_p: Path, restore: bool = False, render_md: Path | None = None) -> int:
    try:
        pack = _jload(pack_p)
        segs = pack.get("segments", [])
        res = _jload(res_p)
        if not isinstance(res, (dict, list)):
            raise ValueError("result.json root must be object or array")
    except Exception as e:
        print(_jdump({"status": "ERROR", "reason": str(e)}))
        return 1

    pack_by_id = {s["seg_id"]: s for s in segs if isinstance(s, dict) and "seg_id" in s}
    res_segs = _find_segs(res)
    restored_cnt, mask_issues = (0, [])
    if restore and res_segs:
        restored_cnt, mask_issues = _restore_in_obj(res_segs, pack_by_id)
        if restored_cnt > 0:
            _wtxt(res_p, _jdump(res))

    rmap: dict[str, dict[str, Any]] = {}
    dups, emp, parts = [], [], []
    for i, it in enumerate(res_segs, 1):
        sid = _get(it, ID_K) or f"S{i:03d}"
        tgt = _get(it, TGT_K)
        basis = _get(it, ("translation_basis", "basis", "note", "notes", "rationale"))
        if sid in rmap:
            dups.append(sid)
        rmap[sid] = {"target": tgt, "basis": basis}
        (parts if tgt else emp).append(tgt or sid)
    if not parts and isinstance(res, dict):
        f = _find_key(res, ("full_translation",) + TGT_K)
        if isinstance(f, str) and f.strip():
            parts.append(f.strip())
    full = "\n".join(parts)
    if not full.strip():
        print(_jdump({"status": "ERROR", "reason": "Empty translation"}))
        return 1

    exp = list(pack_by_id.keys())
    miss_id = [i for i in exp if i not in rmap] if rmap else []
    anc_i, pol_i = [], []
    for s in segs:
        sid = s["seg_id"]
        tgt = rmap.get(sid, {}).get("target", "") if rmap else full
        if not tgt:
            continue
        if TOK_RE.search(tgt):
            mask_issues.append({"seg_id": sid, "unrestored_tokens": TOK_RE.findall(tgt)})
        a = s.get("anchors", {})
        ms = [f"num:{n}" for n in a.get("numbers", []) if n.split()[0] not in tgt and n.rstrip("%") not in tgt]
        for c in a.get("citations", []):
            if c.startswith("[") and c not in tgt:
                ms.append(f"cite:{c}")
            elif c.startswith("("):
                y, u = re.search(r"\d{4}", c), re.match(r"\(([A-Z][A-Za-z-]+)", c)
                if (y and y.group(0) not in tgt) or (u and u.group(1) not in tgt):
                    ms.append(f"cite:{c}")
        ms += [f"ref:{r}" for r in a.get("refs", []) if (m := re.search(r"S?\d+[A-Za-z0-9.\-]*", r)) and m.group(0) not in tgt]
        ms += [f"formula:{f}" for f in a.get("formulas", []) if f.strip("$\\()[]") not in tgt]
        if ms:
            anc_i.append({"seg_id": sid, "missing": ms[:10]})
        if a.get("negations") and not POL_NEG_ZH.search(tgt) and not POL_NEG_EN.search(tgt):
            pol_i.append({"seg_id": sid, "type": "negation_review", "cues": a["negations"][:5]})
        if a.get("concessives") and not POL_CONC_ZH.search(tgt) and not POL_CONC_EN.search(tgt):
            pol_i.append({"seg_id": sid, "type": "concessive_review", "cues": a["concessives"][:5]})

    rg = _find_key(res, GLOSS_K)
    gl = (
        [(str(k).strip(), str(v).strip()) for k, v in rg.items() if k and v]
        if isinstance(rg, dict)
        else [
            (st, tt)
            for it in (rg if isinstance(rg, list) else [])
            if isinstance(it, dict)
            and (st := _get(it, ("source_term", "source", "term", "en")))
            and (tt := _get(it, ("target_term", "target", "translation", "zh")))
        ]
    )
    gm: dict[str, set[str]] = {}
    for st, tt in gl:
        gm.setdefault(st.lower(), set()).add(tt)
    gc = [{"term": k, "targets": sorted(v)} for k, v in gm.items() if len(v) > 1]
    gd = []
    for st, tt in gl:
        pat = re.compile(rf"\b{re.escape(st)}\b", re.I) if re.search(r"[A-Za-z0-9]", st) else re.compile(re.escape(st))
        bad = [
            f"{s['seg_id']}({s.get('section_role', 'body')})"
            for s in segs
            if pat.search(s.get("text", "")) and rmap.get(s["seg_id"], {}).get("target") and tt not in rmap[s["seg_id"]]["target"]
        ]
        if bad:
            gd.append({"term": st, "expected": tt, "drift_locations": bad[:10]})

    if render_md is not None:
        _render_md(segs, rmap, gl, render_md)

    adv = bool(miss_id or emp or dups or anc_i or pol_i or gc or gd or mask_issues)
    print(_jdump({
        "status": "ADVISORY" if adv else "OK",
        "restored_tokens": restored_cnt,
        "mask_issues": mask_issues[:15],
        "rendered_md": str(render_md) if render_md else None,
        "coverage": {"expected": len(exp), "matched": len(rmap), "missing": miss_id, "empty": emp, "dup": dups},
        "anchor_issues": anc_i[:20],
        "polarity_review": pol_i[:15],
        "glossary": {"entries": len(gl), "conflicts": gc, "cross_section_drift": gd[:20]},
    }))
    return 0


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        src, pack, res_p, md = t / "p.md", t / "pack.json", t / "res.json", t / "bi.md"
        _wtxt(src, "Solid-state electrolyte (SSE) does not fail at 120.5 °C (Smith, 2020).\n\nFig. 1 shows SSE retains 98% [1] with $R^2=0.9$.\n")
        assert cmd_extract(src, pack) == 0
        pk = _jload(pack)
        assert pk["total_segments"] == 2 and "⟦CITE_1⟧" in pk["segments"][0]["masked_text"]
        res = {"glossary": {"SSE": "固态电解质"}, "segments": [
            {"seg_id": "S001", "target_text": "固态电解质(SSE)在120.5 °C下不会失效⟦CITE_1⟧。"},
            {"seg_id": "S002", "target_text": "⟦REF_1⟧显示固态电解质保持98% ⟦CITE_1⟧，其中⟦FORM_1⟧。"},
        ]}
        _wtxt(res_p, _jdump(res))
        assert cmd_verify(pack, res_p, restore=True, render_md=md) == 0
        restored_res = _jload(res_p)
        assert "(Smith, 2020)" in restored_res["segments"][0]["target_text"] and "$R^2=0.9$" in restored_res["segments"][1]["target_text"] and md.is_file()
    print("SELF_TEST_PASS")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Invariant-masked scientific literature translation engine.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p1 = sub.add_parser("extract")
    p1.add_argument("--input", required=True, type=Path)
    p1.add_argument("--out", required=True, type=Path)
    p1.add_argument("--chunk-chars", type=int, default=3500)
    p2 = sub.add_parser("verify")
    p2.add_argument("--pack", required=True, type=Path)
    p2.add_argument("--result", required=True, type=Path)
    p2.add_argument("--restore", action="store_true")
    p2.add_argument("--render-md", type=Path, default=None)
    a = ap.parse_args()
    if a.self_test:
        return run_self_test()
    if a.cmd == "extract":
        return cmd_extract(a.input, a.out, a.chunk_chars)
    if a.cmd == "verify":
        return cmd_verify(a.pack, a.result, a.restore, a.render_md)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
