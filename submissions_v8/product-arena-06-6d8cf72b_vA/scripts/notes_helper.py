#!/usr/bin/env python3
"""Layout-aware outline/anchor indexer & advisory auditor for structured literature notes."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

SKIP = {"case.json", "task.md", "readme.md", "prompt.md", "instructions.md", "output_contract.json", "result.json", "outline.json"}
EXT = {".pdf": 0, ".xml": 1, ".nxml": 1, ".md": 2, ".txt": 3, ".json": 4, ".html": 5}
NUM_RE = re.compile(r"[pnrRN]\s*[=<>≤≥]\s*\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:%|±\s*\d+(?:\.\d+)?|°C|K|mg|g|mL|μM|mM|ms|s|Hz|fold|×)|\b(?:AUC|F1|R2|RMSE|MAE|CI|SD|IC50)\s*[=:]?\s*\d+(?:\.\d+)?", re.I)
FIG_RE = re.compile(r"\b(?:Fig(?:ure)?s?\.?|Table|Tab\.?|Eq\.?|Scheme)\s*[A-Za-z]?\d+[A-Za-z]?|[图表式]\s*\d+", re.I)
COND_RE = re.compile(r"\b(?:when|under|assuming|condition|dataset|sample|baseline|limitation|caveat|however|restrict|only\s+for)\b|前提|条件|假设|数据集|样本|基线|局限|不足|限制", re.I)
HEAD_RE = re.compile(r"^(?:#{1,6}\s+.+|(?:\d+(?:\.\d+){0,3}|[IVXLCDM]+)[.)]?\s+[A-Za-z\u4e00-\u9fff].+|(?:第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+、)\s*\S*|(?:Abstract|Introduction|Background|Related Work|Materials?\s+and\s+Methods?|Methods?|Experiments?|Experimental|Results?(?:\s+and\s+Discussion)?|Discussion|Limitations?|Conclusions?|References|Appendix|摘要|引言|方法|实验|结果|讨论|局限|结论|参考文献)\s*[:：]?)$", re.I)
ABBR_RE = re.compile(r"\b([A-Z][a-zA-Z\-]+(?:\s+[A-Za-z\-]+){1,5})\s*\(([A-Z][A-Z0-9\-]{1,9})\)")
ANC_RE = re.compile(r"\[S\d{2}[^\]]*\]|\b(?:p\.?\s*\d+|para\.?\s*\d+|¶\s*\d+|sec(?:tion)?\.?\s*[\dA-Za-z]+|S\d{2}|Fig(?:ure)?\.?\s*\d+|Table\s*\d+|Eq\.?\s*\d+)\b|第\s*\d+\s*[章节页段]|[图表式]\s*\d+", re.I)
PG_CITE_RE = re.compile(r"\bp\.(\d+)\b")
ELEMS = {
    "question": re.compile(r"question|objective|problem|research_question|研究问题|目的", re.I),
    "data": re.compile(r"data|material|sample|dataset|数据|材料|样本", re.I),
    "method": re.compile(r"method|condition|baseline|assumption|precondition|方法|条件|前提|基线", re.I),
    "findings": re.compile(r"finding|result|metric|quantitative|发现|结果|指标", re.I),
    "limitations": re.compile(r"conclusion|limitation|caveat|boundary|结论|局限|不足|边界", re.I),
}
UNC_RE = re.compile(r"not[_\s-]?reported|uncertain|unknown|missing|human[_\s-]?review|未报告|无法判断|不确定|人工", re.I)
HF_NUM = re.compile(r"^(?:page\s*)?\d+(?:\s*/\s*\d+)?$|^[ivxlcdm]+$", re.I)
LIG = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00a0": " "})

jd = lambda o, n=None: json.dumps(o, ensure_ascii=False, indent=n)
rd = lambda p: Path(p).read_text("utf-8", errors="replace")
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
    page_count = 0
    for mod in ("pymupdf", "fitz", "pdfplumber", "pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            if mod in ("pymupdf", "fitz"):
                d = m.open(str(p))
                if d.is_encrypted and not d.authenticate(""):
                    return [], ["encrypted_pdf"], 0
                page_count = len(d)
                raw_pages = []
                hf_cnt: Counter[str] = Counter()
                for pg in d:
                    h, pw = pg.rect.height, pg.rect.width
                    blks = [(list(b[:4]), clean_txt(b[4]).strip()) for b in pg.get_text("blocks") if len(b) > 6 and b[6] == 0 and b[4].strip()]
                    if page_count > 1 and h:
                        for bb, t in blks:
                            if len(t) < 140 and (bb[3] <= 0.11 * h or bb[1] >= 0.89 * h):
                                hf_cnt[nhf(t)] += 1
                    raw_pages.append((pw, h, blks))
                for i, (pw, h, blks) in enumerate(raw_pages, 1):
                    kept = []
                    for bb, t in blks:
                        if h and len(t) < 140 and (bb[3] <= 0.11 * h or bb[1] >= 0.89 * h) and ((page_count > 1 and hf_cnt[nhf(t)] > 1) or HF_NUM.match(t)):
                            continue
                        kept.append((bb, t))
                    pgs.append((f"p.{i}", "\n\n".join(_sort_two_col(kept, pw))))
            elif mod == "pdfplumber":
                with m.open(str(p)) as d:
                    page_count = len(d.pages)
                    pgs = [(f"p.{i+1}", clean_txt(g.extract_text() or "")) for i, g in enumerate(d.pages)]
            else:
                d = m.PdfReader(str(p))
                if getattr(d, "is_encrypted", False):
                    return [], ["encrypted_pdf"], 0
                page_count = len(d.pages)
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
            page_count = len(chunks)
            pgs = [(f"p.{i+1}", c) for i, c in enumerate(chunks)]
    tot = sum(len(t.strip()) for _, t in pgs)
    if not pgs:
        w.append("no_pdf_backend_or_unreadable")
    elif tot < 80:
        w.append("scanned_or_empty_pdf")
    if page_count > 25 or tot > 60000:
        w.append("long_doc_chunk")
    return pgs, w, page_count


def mk_sec(i: int, title: str, loc: str, paras: list[tuple[str, int, str]]) -> dict:
    body = "\n".join(txt for _, _, txt in paras)
    cues = [s.strip()[:100] for s in re.split(r"(?<=[.!?。！？;\n])\s+", body) if COND_RE.search(s) and len(s.strip()) > 12]
    return {
        "sec_id": f"S{i:02d}",
        "title": re.sub(r"^#+\s*", "", title).strip(),
        "locator": loc,
        "para_count": len(paras),
        "key_numbers": uniq(NUM_RE.findall(body), 14),
        "figure_table_refs": uniq(FIG_RE.findall(body), 12),
        "conditions_cues": uniq(cues, 6),
        "_paras": paras,
    }


def to_secs(blocks: list[tuple[str, str]]) -> tuple[list[dict], list[str]]:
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
    for i, (t, pgs_list, ps) in enumerate(raw, 1):
        p0, p1 = ps[0][1], ps[-1][1]
        pg_part = f"{pgs_list[0]}-{pgs_list[-1]} | " if len(pgs_list) > 1 else (f"{pgs_list[0]} | " if pgs_list else "")
        secs.append(mk_sec(i, t, f"{pg_part}¶{p0}-¶{p1}", ps))
    return secs, w


def parse_doc(p: Path) -> tuple[list[dict], list[str], int, int]:
    ext = p.suffix.lower()
    if ext == ".pdf":
        b, w, pc = read_pdf(p)
        s, w2 = to_secs(b)
        return s, w + w2, sum(len(t) for _, t in b), pc
    txt = clean_txt(rd(p))
    if ext == ".json":
        obj = json.loads(txt)
        if isinstance(obj, dict) and isinstance(obj.get("sections"), list):
            secs, pid = [], 0
            for i, s in enumerate(obj["sections"], 1):
                if not isinstance(s, dict):
                    continue
                ps_raw = [str(x).strip() for x in (s.get("paragraphs") or [s.get("text") or s.get("content") or ""]) if str(x).strip()]
                ps = []
                for x in ps_raw:
                    pid += 1
                    ps.append((str(s.get("page") or ""), pid, x))
                secs.append(mk_sec(i, str(s.get("title") or s.get("heading") or f"Sec {i}"), str(s.get("locator") or f"json.sections[{i-1}]"), ps))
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
        s, w2 = to_secs(flat or [("json", txt)])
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
                        secs.append(mk_sec(i, title, f"xml.sec[{i}] | ¶{ps[0][1]}-¶{ps[-1][1]}", ps))
                if secs:
                    return secs, [], len(txt), 0
        except ET.ParseError:
            pass
    s, w2 = to_secs([("", txt)])
    return s, w2, len(txt), 0


def cmd_outline(a: argparse.Namespace) -> int:
    srcs = find_sources(Path(a.input))
    if not srcs:
        print(jd({"status": "error", "reason": "no_source"}))
        return 1
    secs, w, nch, pc = parse_doc(srcs[0])

    # Extract canonical abbreviations & write indexed_paper.md
    abbr_map: dict[str, str] = {}
    md_lines = [f"# Indexed Source: {srcs[0].name}", f"- sections: {len(secs)} | pages: {pc or 'n/a'} | chars: {nch}"]
    for s in secs:
        md_lines.append(f"\n## [{s['sec_id']}] {s['title']} ({s['locator']})")
        for pg, pid, ptxt in s.pop("_paras", []):
            for full, ab in ABBR_RE.findall(ptxt):
                if ab not in abbr_map and len(full) > len(ab):
                    abbr_map[ab] = f"{full.strip()} ({ab})"
            tag = f"[{s['sec_id']} {pg} ¶{pid}]" if pg else f"[{s['sec_id']} ¶{pid}]"
            md_lines.append(f"\n{tag} {ptxt}")

    d = {
        "status": "ok" if secs else "partial",
        "primary_source": str(srcs[0]),
        "sources": [str(p) for p in srcs],
        "page_count": pc,
        "total_chars": nch,
        "total_sections": len(secs),
        "abbreviations": list(abbr_map.values())[:40],
        "parse_warnings": uniq(w, 8),
        "sections": secs,
    }
    o = Path(a.out)
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(jd(d, 2), "utf-8")
    if a.indexed_md:
        mp = Path(a.indexed_md)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text("\n".join(md_lines) + "\n", "utf-8")
    print(jd({k: d[k] for k in ("status", "primary_source", "page_count", "total_sections", "parse_warnings")}))
    return 0


def cmd_audit(a: argparse.Namespace) -> int:
    rp = Path(a.result)
    if not rp.is_file():
        print(jd({"status": "FAIL", "reason": "missing"}))
        return 1
    try:
        obj = json.loads(rd(rp))
    except Exception as e:
        print(jd({"status": "FAIL", "reason": f"bad_json:{e}"}))
        return 1
    blob = jd(obj)
    if not obj or len(re.sub(r'[\s{}\[\]",:]', "", blob)) < 10:
        print(jd({"status": "FAIL", "reason": "empty"}))
        return 1

    adv, chk = [], {}
    bl, bns = blob.lower(), re.sub(r"\s+", "", blob.lower())
    if a.outline and Path(a.outline).is_file():
        ol = json.loads(rd(a.outline))
        secs = [s for s in ol.get("sections", []) if not re.match(r"^(?:references|bibliography|参考文献)$", s.get("title", ""), re.I)]
        hs = [s for s in secs if s["sec_id"].lower() in bl or any(w in bl for w in re.findall(r"[a-z\u4e00-\u9fff]{3,}", s["title"].lower())[:3])]
        chk["section_coverage"] = f"{len(hs)}/{len(secs)}"
        if secs and len(hs) / len(secs) < 0.6:
            adv.append("ADVISORY: Low section coverage relative to outline.")
        nums = uniq([n for s in secs for n in s.get("key_numbers", [])], 30)
        hn = [n for n in nums if re.sub(r"\s+", "", n.lower()) in bns]
        chk["key_number_overlap"] = f"{len(hn)}/{len(nums)}"
        if nums and not hn:
            adv.append("ADVISORY: No outline quantitative numbers matched.")
        pc = int(ol.get("page_count") or 0)
        if pc > 0:
            bad_p = sorted({int(m) for m in PG_CITE_RE.findall(blob) if int(m) < 1 or int(m) > pc})
            if bad_p:
                adv.append(f"ADVISORY: Out-of-range page anchors {bad_p} (valid 1..{pc}).")
    chk["anchor_hits"] = len(ANC_RE.findall(blob))
    if chk["anchor_hits"] < 3:
        adv.append("ADVISORY: Few source anchors found; add [Sxx p.N ¶M] locators.")
    miss = [k for k, rx in ELEMS.items() if not rx.search(blob)]
    chk["core_elements"] = f"{len(ELEMS)-len(miss)}/{len(ELEMS)}"
    if miss:
        adv.append(f"ADVISORY: Check coverage of core paper-card elements: {','.join(miss)}")
    chk["uncertainty_disclosed"] = bool(UNC_RE.search(blob))
    if not chk["uncertainty_disclosed"]:
        adv.append("ADVISORY: Disclose not_reported/uncertain items and human-review boundaries.")
    print(jd({"status": "ADVISORY" if adv else "PASS", "checks": chk, "advisories": adv}, 2))
    return 0


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "case.json").write_text('{"case_id":"x"}', "utf-8")
        (t / "p.md").write_text("# 1. Intro\nGraph Neural Network (GNN) at 350 °C p<0.01.\n# 2. Methods\nDataset n=120 baseline Table 1.\n# 3. Results\n92.4% Fig. 2 limitation under low-light.\n", "utf-8")
        (t / "r.json").write_text('{"case_id":"x","s":["S01","S02","S03"],"question":"q","data":"n=120","method":"GNN baseline","findings":"92.4% [S03 ¶3] Fig. 2 Table 1","limitations":"not_reported"}', "utf-8")
        (t / "e.json").write_text("{}", "utf-8")
        of, imd = t / "o.json", t / "idx.md"
        ns = argparse.Namespace
        assert cmd_outline(ns(input=str(t), out=str(of), indexed_md=str(imd))) == 0
        ol = json.loads(rd(of))
        assert ol["total_sections"] == 3 and "Graph Neural Network (GNN)" in ol["abbreviations"] and imd.is_file()
        assert cmd_audit(ns(outline=str(of), result=str(t / "r.json"))) == 0
        assert cmd_audit(ns(outline=str(of), result=str(t / "e.json"))) == 1
    print("notes_helper.py self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Layout-aware outline & audit helper.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    po = sub.add_parser("outline")
    po.add_argument("--input", required=True)
    po.add_argument("--out", required=True)
    po.add_argument("--indexed-md", default="/app/work/indexed_paper.md")
    pa = sub.add_parser("audit")
    pa.add_argument("--result", required=True)
    pa.add_argument("--outline", default="")
    a = ap.parse_args()
    if a.self_test:
        return run_self_test()
    if a.cmd == "outline":
        return cmd_outline(a)
    if a.cmd == "audit":
        return cmd_audit(a)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
