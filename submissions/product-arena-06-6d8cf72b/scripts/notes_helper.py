#!/usr/bin/env python3
"""Outline extractor & advisory auditor for structured literature notes."""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, sys, tempfile, xml.etree.ElementTree as ET
from pathlib import Path

SKIP = {"case.json", "task.md", "readme.md", "prompt.md", "instructions.md", "output_contract.json", "result.json", "outline.json"}
EXT = {".pdf": 0, ".xml": 1, ".nxml": 1, ".md": 2, ".txt": 3, ".json": 4, ".html": 5}
NUM_RE = re.compile(r"[pnrRN]\s*[=<>≤≥]\s*\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:%|±\s*\d+(?:\.\d+)?|°C|mg|mL|μM|ms|Hz|fold|×)|\b(?:AUC|F1|R2|RMSE|MAE|CI|SD)\s*[=:]?\s*\d+(?:\.\d+)?", re.I)
FIG_RE = re.compile(r"\b(?:Fig(?:ure)?s?\.?|Table|Tab\.?|Eq\.?)\s*[A-Za-z]?\d+[A-Za-z]?|[图表式]\s*\d+", re.I)
COND_RE = re.compile(r"\b(?:when|under|assuming|condition|dataset|sample|baseline|limitation|caveat)\b|前提|条件|假设|数据集|样本|基线|局限|不足", re.I)
HEAD_RE = re.compile(r"^(?:#{1,6}\s+.+|(?:\d+(?:\.\d+){0,3}|[IVXLCDM]+)[.)]?\s+[A-Za-z\u4e00-\u9fff].+|(?:第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+、)\s*\S*|(?:Abstract|Introduction|Background|Related Work|Methods?|Experiments?|Results?(?: and Discussion)?|Discussion|Limitations?|Conclusions?|References|Appendix|摘要|引言|方法|实验|结果|讨论|局限|结论|参考文献)\s*[:：]?)$", re.I)
ANC_RE = re.compile(r"\b(?:p\.?\s*\d+|para\.?\s*\d+|sec(?:tion)?\.?\s*[\dA-Za-z]+|S\d{2}|Fig(?:ure)?\.?\s*\d+|Table\s*\d+|Eq\.?\s*\d+)\b|第\s*\d+\s*[章节页段]|[图表式]\s*\d+", re.I)
ELEMS = {k: re.compile(v, re.I) for k, v in [("question", r"question|objective|problem|研究问题|目的"), ("data", r"data|material|sample|数据|材料|样本"), ("method", r"method|condition|baseline|assumption|方法|条件|前提|基线"), ("findings", r"finding|result|metric|发现|结果|指标"), ("limitations", r"conclusion|limitation|caveat|结论|局限|不足")]}
UNC_RE = re.compile(r"not[_\s-]?reported|uncertain|unknown|missing|未报告|无法判断|不确定", re.I)
jd = lambda o, n=None: json.dumps(o, ensure_ascii=False, indent=n)
rd = lambda p: Path(p).read_text("utf-8", errors="replace")

def uniq(xs, lim):
    seen, out = set(), []
    for x in xs:
        k = " ".join(x.split())
        if k and k.lower() not in seen:
            seen.add(k.lower()); out.append(k)
            if len(out) >= lim: break
    return out

def find_sources(inp: Path):
    if inp.is_file(): return [inp]
    fs = [p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in EXT and p.name.lower() not in SKIP and not any(pt.startswith(".") or pt == "__pycache__" for pt in p.relative_to(inp).parts)] if inp.is_dir() else []
    return sorted(fs, key=lambda p: (EXT[p.suffix.lower()], -p.stat().st_size, str(p)))

def read_pdf(p: Path):
    pgs, w = [], []
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            if mod == "fitz":
                d = m.open(str(p))
                if d.is_encrypted: return [], ["encrypted_pdf"]
                pgs = [(f"p.{i+1}", g.get_text("text") or "") for i, g in enumerate(d)]
            elif mod == "pdfplumber":
                with m.open(str(p)) as d: pgs = [(f"p.{i+1}", g.extract_text() or "") for i, g in enumerate(d.pages)]
            else:
                d = m.PdfReader(str(p))
                if getattr(d, "is_encrypted", False): return [], ["encrypted_pdf"]
                pgs = [(f"p.{i+1}", g.extract_text() or "") for i, g in enumerate(d.pages)]
            break
        except ImportError: continue
        except Exception as e: w.append(f"{mod}:{type(e).__name__}")
    if not pgs and shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, check=False)
        if r.returncode == 0: pgs = [(f"p.{i+1}", c) for i, c in enumerate(r.stdout.split("\f")) if c.strip()]
    tot = sum(len(t.strip()) for _, t in pgs)
    if not pgs: w.append("no_pdf_backend_or_unreadable")
    elif tot < 80: w.append("scanned_or_empty_pdf")
    if len(pgs) > 25 or tot > 60000: w.append("long_doc_chunk")
    return pgs, w

def mk_sec(i, t, loc, ps):
    b = "\n".join(ps)
    cues = [s.strip()[:80] for s in re.split(r"(?<=[.!?。！？;\n])\s+", b) if COND_RE.search(s) and len(s.strip()) > 12]
    return {"sec_id": f"S{i:02d}", "title": re.sub(r"^#+\s*", "", t).strip(), "locator": loc, "para_count": len(ps), "key_numbers": uniq(NUM_RE.findall(b), 12), "figure_table_refs": uniq(FIG_RE.findall(b), 10), "conditions_cues": uniq(cues, 5)}

def to_secs(blocks):
    raw, cur, buf, pid = [], ["Header / Abstract", [], 1, []], [], 0
    def flush(pg):
        nonlocal pid
        if buf:
            pid += 1
            if pg and pg not in cur[1]: cur[1].append(pg)
            cur[3].append(" ".join(buf)); buf.clear()
    for pg, txt in blocks:
        for ln in txt.replace("\r\n", "\n").splitlines():
            s = ln.strip()
            if not s: flush(pg); continue
            if len(s) <= 105 and HEAD_RE.match(s) and not s.endswith("."):
                flush(pg); (raw.append(cur) if cur[3] else None); cur = [s, [pg] if pg else [], pid + 1, []]
            else: buf.append(s)
        flush(pg)
    if cur[3]: raw.append(cur)
    w = []
    if len(raw) == 1 and len(raw[0][3]) > 10:
        w.append("no_explicit_headings_fallback"); ps = raw[0][3]
        raw = [[f"Segment {i//8+1}", raw[0][1], i + 1, ps[i:i+8]] for i in range(0, len(ps), 8)]
    return [mk_sec(i, t, (f"{g[0]}-{g[-1]} | " if len(g) > 1 else (f"{g[0]} | " if g else "")) + f"para {p0}-{p0+max(len(ps)-1,0)}", ps) for i, (t, g, p0, ps) in enumerate(raw, 1)], w

def parse_doc(p: Path):
    ext = p.suffix.lower()
    if ext == ".pdf": b, w = read_pdf(p); s, w2 = to_secs(b); return s, w + w2, sum(len(t) for _, t in b)
    txt = rd(p)
    if ext == ".json":
        obj = json.loads(txt)
        if isinstance(obj, dict) and isinstance(obj.get("sections"), list):
            return [mk_sec(i, str(s.get("title") or s.get("heading") or f"Sec {i}"), str(s.get("locator") or f"json.sections[{i-1}]"), [str(x).strip() for x in (s.get("paragraphs") or [s.get("text") or s.get("content") or ""]) if str(x).strip()]) for i, s in enumerate(obj["sections"], 1) if isinstance(s, dict)], [], len(txt)
        flat = []
        def walk(n, loc):
            if isinstance(n, dict): [walk(v, f"{loc}.{k}" if loc else str(k)) for k, v in n.items()]
            elif isinstance(n, list): [walk(v, f"{loc}[{i}]") for i, v in enumerate(n)]
            elif isinstance(n, str) and len(n.strip()) > 20: flat.append((loc, n.strip()))
        walk(obj, ""); return (*to_secs(flat or [("json", txt)]), len(txt))
    if ext in {".xml", ".nxml"}:
        try:
            xs = ET.fromstring(txt).findall(".//sec")
            if xs: return [mk_sec(i, "".join(e.find("title").itertext()).strip() if e.find("title") is not None else f"Sec {i}", f"xml.sec[{i}]", ["".join(q.itertext()).strip() for q in e.findall("p") if "".join(q.itertext()).strip()]) for i, e in enumerate(xs, 1)], [], len(txt)
        except ET.ParseError: pass
    return (*to_secs([("", txt)]), len(txt))

def cmd_outline(a):
    srcs = find_sources(Path(a.input))
    if not srcs: print(jd({"status": "error", "reason": "no_source"})); return 1
    secs, w, nch = parse_doc(srcs[0])
    d = {"status": "ok" if secs else "partial", "primary_source": str(srcs[0]), "sources": [str(p) for p in srcs], "total_chars": nch, "total_sections": len(secs), "parse_warnings": uniq(w, 8), "sections": secs}
    o = Path(a.out); o.parent.mkdir(parents=True, exist_ok=True); o.write_text(jd(d, 2), "utf-8")
    print(jd({k: d[k] for k in ("status", "primary_source", "total_sections", "parse_warnings")})); return 0

def cmd_audit(a):
    rp = Path(a.result)
    if not rp.is_file(): print(jd({"status": "FAIL", "reason": "missing"})); return 1
    try: obj = json.loads(rd(rp))
    except Exception as e: print(jd({"status": "FAIL", "reason": f"bad_json:{e}"})); return 1
    blob = jd(obj)
    if not obj or len(re.sub(r'[\s{}\[\]",:]', "", blob)) < 10: print(jd({"status": "FAIL", "reason": "empty"})); return 1
    adv, chk, bl, bns = [], {}, blob.lower(), re.sub(r"\s+", "", blob.lower())
    if a.outline and Path(a.outline).is_file():
        secs = [s for s in json.loads(rd(a.outline)).get("sections", []) if not re.match(r"^(?:references|参考文献)$", s.get("title", ""), re.I)]
        hs = [s for s in secs if s["sec_id"].lower() in bl or any(w in bl for w in re.findall(r"[a-z\u4e00-\u9fff]{3,}", s["title"].lower())[:3])]
        chk["section_coverage"] = f"{len(hs)}/{len(secs)}"
        if secs and len(hs) / len(secs) < 0.6: adv.append("Low section coverage.")
        nums = uniq([n for s in secs for n in s.get("key_numbers", [])], 30)
        hn = [n for n in nums if re.sub(r"\s+", "", n.lower()) in bns]
        chk["key_number_overlap"] = f"{len(hn)}/{len(nums)}"
        if nums and not hn: adv.append("No outline numbers matched.")
    chk["anchor_hits"] = len(ANC_RE.findall(blob))
    if chk["anchor_hits"] < 3: adv.append("Few anchors.")
    miss = [k for k, rx in ELEMS.items() if not rx.search(blob)]
    chk["core_elements"] = f"{len(ELEMS)-len(miss)}/{len(ELEMS)}"
    if miss: adv.append(f"Missing:{','.join(miss)}")
    chk["uncertainty_disclosed"] = bool(UNC_RE.search(blob))
    if not chk["uncertainty_disclosed"]: adv.append("No uncertainty note.")
    print(jd({"status": "ADVISORY" if adv else "PASS", "checks": chk, "advisories": adv}, 2)); return 0

def run_self_test():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        for fn, c in [("case.json", '{"case_id":"x"}'), ("task.md", "# x"), ("p.md", "# 1. Intro\n350 °C p<0.01.\n# 2. Methods\nDataset n=120 Table 1.\n# 3. Results\n92.4% Fig. 2 <24 h.\n"), ("n.json", '{"sections":[{"title":"Intro","paragraphs":["AUC=0.91 n=50."]}]}'), ("r.json", '{"case_id":"d","s":["S01","S02","S03"],"question":"q","data":"X","method":"baseline","findings":"92.4% Fig. 2 Table 1 para 3","limitations":"not_reported"}'), ("e.json", "{}")]:
            (t / fn).write_text(c, "utf-8")
        of = t / "o.json"; ns = argparse.Namespace
        assert cmd_outline(ns(input=str(t), out=str(of))) == 0
        ol = json.loads(rd(of)); assert Path(ol["primary_source"]).name == "p.md" and ol["total_sections"] == 3
        assert cmd_outline(ns(input=str(t / "n.json"), out=str(t / "o2.json"))) == 0
        assert cmd_audit(ns(outline=str(of), result=str(t / "r.json"))) == 0
        assert cmd_audit(ns(outline=str(of), result=str(t / "e.json"))) == 1
    print("notes_helper.py self-test PASSED"); return 0

def main():
    ap = argparse.ArgumentParser(description="Outline & audit helper.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    for n, rq, op in (("outline", ("--input", "--out"), ()), ("audit", ("--result",), ("--outline",))):
        sp = sub.add_parser(n)
        for f in rq: sp.add_argument(f, required=True)
        for f in op: sp.add_argument(f, default="")
    a = ap.parse_args()
    return run_self_test() if a.self_test else (cmd_outline(a) if a.cmd == "outline" else (cmd_audit(a) if a.cmd == "audit" else (ap.print_help() or 0)))

if __name__ == "__main__": sys.exit(main())
