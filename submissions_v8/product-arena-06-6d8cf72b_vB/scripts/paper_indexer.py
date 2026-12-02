#!/usr/bin/env python3
"""Deep layout-aware paper indexer: sections, evidence atoms, boundary cues, glossary, and figure/table map."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

SKIP = {"case.json", "task.md", "readme.md", "prompt.md", "instructions.md", "output_contract.json", "result.json", "paper_index.json"}
EXT = {".pdf": 0, ".xml": 1, ".nxml": 1, ".md": 2, ".txt": 3, ".json": 4, ".html": 5}
NUM_RE = re.compile(r"[pnrRN]\s*[=<>≤≥]\s*\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:%|±\s*\d+(?:\.\d+)?|°C|K|mg|g|mL|μM|mM|ms|s|Hz|fold|×)|\b(?:AUC|F1|R2|RMSE|MAE|CI|SD|IC50)\s*[=:]?\s*\d+(?:\.\d+)?", re.I)
COMP_RE = re.compile(r"\b(?:vs\.?|versus|outperform\w*|compar\w+|baseline|improv\w+|reduc\w+|increas\w+|higher|lower)\b|相比|对比|基线|提升|降低", re.I)
FIG_RE = re.compile(r"\b(?:Fig(?:ure)?s?\.?|Table|Tab\.?|Eq\.?|Scheme)\s*[A-Za-z]?\d+[A-Za-z]?|[图表式]\s*\d+", re.I)
BOUND_RE = re.compile(r"\b(?:when|under|assuming|assumption|condition|limitation|caveat|however|restrict\w*|only\s+(?:for|when|under)|fail\w*|future\s+work|not\s+tested|small\s+sample)\b|前提|条件|假设|局限|不足|限制|仅适用于|未验证", re.I)
HEAD_RE = re.compile(r"^(?:#{1,6}\s+.+|(?:\d+(?:\.\d+){0,3}|[IVXLCDM]+)[.)]?\s+[A-Za-z\u4e00-\u9fff].+|(?:第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+、)\s*\S*|(?:Abstract|Introduction|Background|Related Work|Materials?\s+and\s+Methods?|Methods?|Experiments?|Experimental|Results?(?:\s+and\s+Discussion)?|Discussion|Limitations?|Conclusions?|References|Appendix|摘要|引言|方法|实验|结果|讨论|局限|结论|参考文献)\s*[:：]?)$", re.I)
ABBR_RE = re.compile(r"\b([A-Z][a-zA-Z\-]+(?:\s+[A-Za-z\-]+){1,5})\s*\(([A-Z][A-Z0-9\-]{1,9})\)")
HF_NUM = re.compile(r"^(?:page\s*)?\d+(?:\s*/\s*\d+)?$|^[ivxlcdm]+$", re.I)
LIG = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " "})

nhf = lambda s: re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip())).lower()


def clean_txt(t: str) -> str:
    t = t.translate(LIG).replace("\r\n", "\n")
    return re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", t)


def uniq(xs: list[str], lim: int) -> list[str]:
    seen, out = set(), []
    for x in xs:
        k = " ".join(x.split())
        if k and k.lower() not in seen:
            seen.add(k.lower())
            out.append(k)
            if len(out) >= lim:
                break
    return out


def find_sources(inp: Path) -> list[Path]:
    if inp.is_file():
        return [inp]
    if not inp.is_dir():
        return []
    fs = [p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in EXT and p.name.lower() not in SKIP and not any(pt.startswith(".") or pt == "__pycache__" for pt in p.relative_to(inp).parts)]
    return sorted(fs, key=lambda p: (EXT[p.suffix.lower()], -p.stat().st_size, str(p)))


def _sort_two_col(blks: list[tuple[list[float], str]], w: float) -> list[str]:
    if not blks or not w:
        return [t for _, t in blks]
    sp, lf, rt = [], [], []
    for bb, t in blks:
        x0, _, x1, _ = bb
        if (x1 - x0) >= 0.58 * w or (x0 < 0.44 * w and x1 > 0.56 * w):
            sp.append((bb, t))
        elif x0 + x1 < w:
            lf.append((bb, t))
        else:
            rt.append((bb, t))
    key = lambda x: (round(x[0][1], 1), round(x[0][0], 1))
    if not (len(lf) > 1 and len(rt) > 1 and any(min(l[0][3], r[0][3]) > max(l[0][1], r[0][1]) for l in lf for r in rt)):
        return [t for _, t in sorted(blks, key=key)]
    sp.sort(key=key)
    nar, used, out = [(b, 0) for b in lf] + [(b, 1) for b in rt], set(), []
    for lim, sb in [(s[0][1], s) for s in sp] + [(1e18, None)]:
        for sd in (0, 1):
            grp = []
            for i, (b, s) in enumerate(nar):
                if s == sd and i not in used and (b[0][1] + b[0][3]) / 2 < lim:
                    used.add(i)
                    grp.append(b)
            out.extend(t for _, t in sorted(grp, key=key))
        if sb is not None:
            out.append(sb[1])
    return out


def read_pdf(p: Path) -> tuple[list[tuple[str, str]], list[str], int]:
    pgs: list[tuple[str, str]] = []
    w: list[str] = []
    pc = 0
    for mod in ("pymupdf", "fitz", "pdfplumber", "pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            if mod in ("pymupdf", "fitz"):
                d = m.open(str(p))
                if d.is_encrypted and not d.authenticate(""):
                    return [], ["encrypted_pdf"], 0
                pc = len(d)
                raw_pages = []
                hf_cnt: Counter[str] = Counter()
                for pg in d:
                    pw, h = pg.rect.width, pg.rect.height
                    blks = [(list(b[:4]), clean_txt(b[4]).strip()) for b in pg.get_text("blocks") if len(b) > 6 and b[6] == 0 and b[4].strip()]
                    if pc > 1 and h:
                        for bb, t in blks:
                            if len(t) < 140 and (bb[3] <= 0.11 * h or bb[1] >= 0.89 * h):
                                hf_cnt[nhf(t)] += 1
                    raw_pages.append((pw, h, blks))
                for i, (pw, h, blks) in enumerate(raw_pages, 1):
                    kept = [(bb, t) for bb, t in blks if not (h and len(t) < 140 and (bb[3] <= 0.11 * h or bb[1] >= 0.89 * h) and ((pc > 1 and hf_cnt[nhf(t)] > 1) or HF_NUM.match(t)))]
                    pgs.append((f"p.{i}", "\n\n".join(_sort_two_col(kept, pw))))
            elif mod == "pdfplumber":
                with m.open(str(p)) as d:
                    pc = len(d.pages)
                    pgs = [(f"p.{i+1}", clean_txt(g.extract_text() or "")) for i, g in enumerate(d.pages)]
            else:
                d = m.PdfReader(str(p))
                if getattr(d, "is_encrypted", False):
                    return [], ["encrypted_pdf"], 0
                pc = len(d.pages)
                pgs = [(f"p.{i+1}", clean_txt(g.extract_text() or "")) for i, g in enumerate(d.pages)]
            break
        except ImportError:
            continue
        except Exception as e:
            w.append(f"{mod}:{type(e).__name__}")
    if not pgs and shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, check=False)
        if r.returncode == 0:
            chunks = [clean_txt(c) for c in r.stdout.split("\f") if c.strip()]
            pc = len(chunks)
            pgs = [(f"p.{i+1}", c) for i, c in enumerate(chunks)]
    tot = sum(len(t.strip()) for _, t in pgs)
    if not pgs:
        w.append("no_pdf_backend_or_unreadable")
    elif tot < 80:
        w.append("scanned_or_empty_pdf")
    if pc > 25 or tot > 60000:
        w.append("long_doc_chunk")
    return pgs, w, pc


def split_sections(blocks: list[tuple[str, str]]) -> tuple[list[dict], list[str]]:
    raw, cur, buf, pid = [], ["Header / Abstract", [], []], [], 0

    def flush(pg: str) -> None:
        nonlocal pid
        if buf:
            pid += 1
            if pg and pg not in cur[1]:
                cur[1].append(pg)
            cur[2].append((pg, pid, " ".join(buf)))
            buf.clear()

    for pg, txt in blocks:
        for ln in txt.replace("\r\n", "\n").splitlines():
            s = ln.strip()
            if not s:
                flush(pg)
                continue
            if len(s) <= 110 and HEAD_RE.match(s) and not s.endswith("."):
                flush(pg)
                if cur[2]:
                    raw.append(cur)
                cur = [s, [pg] if pg else [], []]
            else:
                buf.append(s)
        flush(pg)
    if cur[2]:
        raw.append(cur)

    w: list[str] = []
    if len(raw) == 1 and len(raw[0][2]) > 10:
        w.append("no_explicit_headings_fallback")
        ps = raw[0][2]
        raw = [[f"Segment {i//8+1}", uniq([p[0] for p in ps[i:i+8] if p[0]], 20), ps[i:i+8]] for i in range(0, len(ps), 8)]

    secs = []
    for i, (title, pgs_list, ps) in enumerate(raw, 1):
        sec_id = f"S{i:02d}"
        secs.append({
            "sec_id": sec_id,
            "title": re.sub(r"^#+\s*", "", title).strip(),
            "pages": pgs_list,
            "para_range": [ps[0][1], ps[-1][1]],
            "para_count": len(ps),
            "next_sec_id": f"S{i+1:02d}" if i < len(raw) else None,
            "_paras": ps,
        })
    return secs, w


def parse_source(p: Path) -> tuple[list[dict], list[str], int, int]:
    ext = p.suffix.lower()
    if ext == ".pdf":
        b, w, pc = read_pdf(p)
        s, w2 = split_sections(b)
        return s, w + w2, sum(len(t) for _, t in b), pc
    txt = clean_txt(p.read_text("utf-8", errors="replace"))
    if ext == ".json":
        obj = json.loads(txt)
        if isinstance(obj, dict) and isinstance(obj.get("sections"), list):
            secs, pid = [], 0
            valid_secs = [s for s in obj["sections"] if isinstance(s, dict)]
            for i, s in enumerate(valid_secs, 1):
                ps_raw = [str(x).strip() for x in (s.get("paragraphs") or [s.get("text") or s.get("content") or ""]) if str(x).strip()]
                ps = []
                for x in ps_raw:
                    pid += 1
                    ps.append((str(s.get("page") or ""), pid, x))
                if ps:
                    secs.append({"sec_id": f"S{i:02d}", "title": str(s.get("title") or s.get("heading") or f"Sec {i}"), "pages": [str(s["page"])] if s.get("page") else [], "para_range": [ps[0][1], ps[-1][1]], "para_count": len(ps), "next_sec_id": f"S{i+1:02d}" if i < len(valid_secs) else None, "_paras": ps})
            return secs, [], len(txt), 0
        flat: list[tuple[str, str]] = []
        def walk(n, loc: str) -> None:
            if isinstance(n, dict):
                for k, v in n.items():
                    walk(v, f"{loc}.{k}" if loc else str(k))
            elif isinstance(n, list):
                for i, v in enumerate(n):
                    walk(v, f"{loc}[{i}]")
            elif isinstance(n, str) and len(n.strip()) > 20:
                flat.append((loc, n.strip()))
        walk(obj, "")
        s, w2 = split_sections(flat or [("json", txt)])
        return s, w2, len(txt), 0
    if ext in {".xml", ".nxml"}:
        try:
            xs = ET.fromstring(txt).findall(".//sec")
            if xs:
                secs, pid = [], 0
                for i, e in enumerate(xs, 1):
                    t_el = e.find("title")
                    title = "".join(t_el.itertext()).strip() if t_el is not None else f"Sec {i}"
                    ps = []
                    for q in e.findall("p"):
                        qt = " ".join("".join(q.itertext()).split())
                        if qt:
                            pid += 1
                            ps.append(("", pid, qt))
                    if ps:
                        secs.append({"sec_id": f"S{i:02d}", "title": title, "pages": [], "para_range": [ps[0][1], ps[-1][1]], "para_count": len(ps), "next_sec_id": f"S{i+1:02d}" if i < len(xs) else None, "_paras": ps})
                if secs:
                    return secs, [], len(txt), 0
        except ET.ParseError:
            pass
    s, w2 = split_sections([("", txt)])
    return s, w2, len(txt), 0


def index_paper(inp: Path, out_dir: Path) -> tuple[dict, int]:
    srcs = find_sources(inp)
    if not srcs:
        return {"status": "error", "reason": "no_source"}, 1
    out_dir.mkdir(parents=True, exist_ok=True)
    secs, w, nch, pc = parse_source(srcs[0])

    glossary: dict[str, dict] = {}
    evidence_atoms: list[dict] = []
    boundary_cues: list[dict] = []
    fig_map: dict[str, list[str]] = defaultdict(list)
    md_lines = [f"# Anchored Source: {srcs[0].name}", f"- sections: {len(secs)} | pages: {pc or 'n/a'} | chars: {nch}"]

    for s in secs:
        sec_id = s["sec_id"]
        is_ref = bool(re.match(r"^(?:references|bibliography|参考文献)\b", s["title"], re.I))
        sec_nums: list[str] = []
        sec_figs: list[str] = []
        md_lines.append(f"\n## [{sec_id}] {s['title']}")
        for pg, pid, ptxt in s.pop("_paras", []):
            anchor = f"[{sec_id} {pg} ¶{pid}]" if pg else f"[{sec_id} ¶{pid}]"
            md_lines.append(f"\n{anchor} {ptxt}")
            if is_ref:
                continue
            for full, ab in ABBR_RE.findall(ptxt):
                if ab not in glossary and len(full) > len(ab):
                    glossary[ab] = {"abbr": ab, "full_term": full.strip(), "canonical": f"{full.strip()} ({ab})", "first_anchor": anchor}
            for fref in uniq(FIG_RE.findall(ptxt), 10):
                sec_figs.append(fref)
                if anchor not in fig_map[fref]:
                    fig_map[fref].append(anchor)
            for sent in re.split(r"(?<=[.!?。！？])\s+", ptxt):
                st = sent.strip()
                if len(st) < 15:
                    continue
                nums = uniq(NUM_RE.findall(st), 6)
                if nums:
                    sec_nums.extend(nums)
                    if len(evidence_atoms) < 60:
                        evidence_atoms.append({"anchor": anchor, "sec_id": sec_id, "numbers": nums, "has_comparison": bool(COMP_RE.search(st)), "excerpt": st[:220]})
                if BOUND_RE.search(st) and len(boundary_cues) < 40:
                    boundary_cues.append({"anchor": anchor, "sec_id": sec_id, "excerpt": st[:220]})
        s["key_numbers"] = uniq(sec_nums, 14)
        s["figure_table_refs"] = uniq(sec_figs, 12)

    idx = {
        "status": "ok" if secs else "partial",
        "primary_source": str(srcs[0]),
        "sources": [str(x) for x in srcs],
        "page_count": pc,
        "total_chars": nch,
        "total_sections": len(secs),
        "parse_warnings": uniq(w, 8),
        "sections": secs,
        "glossary_candidates": list(glossary.values())[:40],
        "evidence_atoms": evidence_atoms,
        "boundary_cues": boundary_cues,
        "figure_table_map": {k: v[:6] for k, v in list(fig_map.items())[:40]},
    }
    (out_dir / "paper_index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=2), "utf-8")
    (out_dir / "anchored_text.md").write_text("\n".join(md_lines) + "\n", "utf-8")
    summary = {k: idx[k] for k in ("status", "primary_source", "page_count", "total_sections", "parse_warnings")}
    summary["evidence_atom_count"] = len(evidence_atoms)
    summary["boundary_cue_count"] = len(boundary_cues)
    summary["glossary_count"] = len(glossary)
    return summary, 0


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "case.json").write_text('{"case_id":"demo"}', "utf-8")
        (t / "paper.md").write_text("# 1. Introduction\nGraph Neural Network (GNN) improves yield.\n# 2. Methods\nTested on n=120 samples assuming 350 °C (Table 1).\n# 3. Results\nAchieved 92.4% vs 84.1% baseline (p<0.01, Fig. 2). However, performance drops on unseen ligands.\n", "utf-8")
        rep, code = index_paper(t, t / "out")
        assert code == 0 and rep["total_sections"] == 3 and rep["glossary_count"] == 1 and rep["evidence_atom_count"] >= 2 and rep["boundary_cue_count"] >= 1
        assert (t / "out/paper_index.json").is_file() and (t / "out/anchored_text.md").is_file()
        print("paper_indexer.py SELF_TEST_OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Deep evidence-atom paper indexer.")
    ap.add_argument("--input", default="")
    ap.add_argument("--out-dir", default="/app/work/paper_index")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return run_self_test()
    if not a.input:
        ap.error("--input is required unless --self-test is passed")
    rep, code = index_paper(Path(a.input), Path(a.out_dir))
    print(json.dumps(rep, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
