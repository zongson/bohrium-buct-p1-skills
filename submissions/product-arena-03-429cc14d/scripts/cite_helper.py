#!/usr/bin/env python3
"""Zero-dependency citation analysis, deduplication, and sync-audit helper."""
from __future__ import annotations
import argparse, difflib, json, re, sys, tempfile
from pathlib import Path

SKIP = {"case.json", "task.md"}
PRE = ("arxiv", "biorxiv", "medrxiv", "chemrxiv", "ssrn", "preprint")
MASKS = tuple(re.compile(p) for p in (
    r"(```[\s\S]*?```|~~~[\s\S]*?~~~)", r"(`[^`\n]+`)",
    r"(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\])", r"(?<!\\)(\$(?!\s)[^$\n]+?(?<!\s)\$)",
))
RHEAD = re.compile(r"(?im)^#{1,3}\s*(references|bibliography|参考文献)\s*:?\s*$")
NUM_RE = re.compile(r"\[([1-9]\d*(?:\s*[-–—]\s*[1-9]\d*)?(?:\s*[,，;]\s*[1-9]\d*(?:\s*[-–—]\s*[1-9]\d*)?)*)\](?!\s*[\(:])")
TEX_RE = re.compile(r"\\cite[a-zA-Z*]*\{([^}]+)\}")
AY_RE = re.compile(r"[\(（]([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?|[\u4e00-\u9fff]{2,4}等?)[,，]\s*((?:19|20)\d{2}[a-z]?)[\)）]")
DOI_RE = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s,;)\]]+)", re.I)
BIB_F = re.compile(r"([A-Za-z_][\w-]*)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"((?:\\.|[^\"\\])*)\"|([^,\n}]+))")
REQ = ("title", "authors", "year", "venue", "doi")

rd = lambda p: Path(p).read_text(encoding="utf-8", errors="replace")
wr = lambda p, s: (Path(p).parent.mkdir(parents=True, exist_ok=True), Path(p).write_text(s, encoding="utf-8"))
emit = lambda o: print(json.dumps(o, ensure_ascii=False, indent=2))
err = lambda m: (emit({"status": "ERROR", "error": m}), 1)[1]
ndoi = lambda s: re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", (s or "").strip(), flags=re.I).rstrip(".,;) ").lower()
ntitle = lambda s: re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", re.sub(r"[{}]", "", (s or "").lower()))
pick = lambda d, *ks: next((d[k] for k in ks if d.get(k)), "")

def mask(s: str):
    bag = []
    for p in MASKS: s = p.sub(lambda m: (bag.append(m.group(0)) or f"\x00M{len(bag)-1}\x00"), s)
    return s, bag

def unmask(s: str, bag) -> str:
    for i in range(len(bag) - 1, -1, -1): s = s.replace(f"\x00M{i}\x00", bag[i])
    return s

def split_refs(s: str):
    m = RHEAD.search(s)
    return (s[: m.start()], s[m.start() :]) if m else (s, "")

def expand(s: str):
    out = []
    for p in re.split(r"[,，;]", s):
        p = p.strip()
        r = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", p)
        if r and 1 <= int(r.group(1)) <= int(r.group(2)) <= int(r.group(1)) + 50:
            out += range(int(r.group(1)), int(r.group(2)) + 1)
        elif p.isdigit() and int(p) >= 1: out.append(int(p))
    return out

def compress(nums) -> str:
    u, res, i = sorted(set(nums)), [], 0
    while i < len(u):
        j = i
        while j + 1 < len(u) and u[j + 1] == u[j] + 1: j += 1
        res.append(f"{u[i]}-{u[j]}" if j - i >= 2 else (f"{u[i]},{u[j]}" if j > i else str(u[i])))
        i = j + 1
    return "[" + ",".join(res) + "]"

def cites_in(body: str):
    t, _ = mask(body)
    ns = [n for m in NUM_RE.finditer(t) for n in expand(m.group(1))]
    tx = [k.strip() for m in TEX_RE.finditer(t) for k in m.group(1).split(",") if k.strip()]
    ay = [f"{m.group(1)}, {m.group(2)}" for m in AY_RE.finditer(t)]
    return {"numeric_order": list(dict.fromkeys(ns)), "numeric_count": len(ns), "latex_keys": list(dict.fromkeys(tx)), "author_year": list(dict.fromkeys(ay))}

def mk(src: str, eid: str, **kw):
    yr = re.search(r"(?:19|20)\d{2}", str(kw.get("year") or ""))
    au = kw.get("authors") or []
    if isinstance(au, str): au = [a.strip() for a in re.split(r"\s+and\s+|;\s*", au) if a.strip()]
    cl = lambda v: re.sub(r"\s+", " ", str(v or "")).strip(' {}."')
    return {"id": str(eid or "").strip() or f"{Path(src).stem}_ref", "source": src, "doi": ndoi(str(kw.get("doi") or "")), "title": cl(kw.get("title")), "authors": au, "year": yr.group(0) if yr else "", "venue": cl(kw.get("venue")), "pages": str(kw.get("pages") or "").strip()}

def parse_bib(txt: str, src: str):
    out = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", txt):
        if m.group(1).lower() in {"comment", "preamble", "string"}: continue
        i, d = m.end(), 1
        while i < len(txt) and d > 0: d += (txt[i] == "{") - (txt[i] == "}"); i += 1
        f = {x.group(1).lower(): re.sub(r"\s+", " ", x.group(2) or x.group(3) or x.group(4) or "").strip() for x in BIB_F.finditer(txt[m.end() : i - 1])}
        out.append(mk(src, m.group(2), doi=f.get("doi"), title=f.get("title"), authors=f.get("author"), year=f.get("year"), venue=pick(f, "journal", "booktitle", "publisher"), pages=f.get("pages")))
    return out

def parse_ris(txt: str, src: str):
    out = []
    for idx, blk in enumerate(re.split(r"(?m)^ER\s*-.*$", txt), 1):
        d, au = {}, []
        for t, v in re.findall(r"(?m)^([A-Z0-9]{2})\s+-\s*(.+)$", blk):
            if t in {"AU", "A1"}: au.append(v.strip())
            elif t not in d: d[t] = v.strip()
        if d.get("TI") or d.get("T1") or d.get("DO"):
            out.append(mk(src, d.get("ID") or f"ris_{idx}", doi=d.get("DO"), title=pick(d, "TI", "T1"), authors=au, year=pick(d, "PY", "Y1"), venue=pick(d, "JO", "JF", "T2", "JA"), pages=f"{d.get('SP','')}-{d.get('EP','')}".strip("-")))
    return out

def parse_txt(txt: str, src: str):
    out = []
    for m in re.finditer(r"(?m)^(?:\[(\d+)\]|(\d+)\.)\s+(.+)$", txt):
        rest = m.group(3).strip()
        dm, ym = DOI_RE.search(rest), re.search(r"\b((?:19|20)\d{2})\b", rest)
        pts = [x.strip() for x in re.split(r"\.\s+|。\s*", rest) if x.strip()]
        out.append(mk(src, m.group(1) or m.group(2), doi=dm.group(1) if dm else "", authors=pts[:1], title=pts[1] if len(pts) > 1 else rest[:120], year=ym.group(1) if ym else "", venue=pts[2] if len(pts) > 2 else ""))
    return out

def parse_json(data, src: str):
    items = data if isinstance(data, list) else (pick(data, "references", "entries", "items", "bibliography", "library", "citations", "reference_list", "formatted_references") if isinstance(data, dict) else [])
    if not isinstance(items, list): return []
    out = []
    for i, it in enumerate(items, 1):
        if isinstance(it, str): out += parse_txt(it, src)
        elif isinstance(it, dict) and (set(it) & {"title", "doi", "DOI", "authors", "author", "citation", "formatted", "text"}):
            au = pick(it, "authors", "author") or []
            if isinstance(au, list) and au and isinstance(au[0], dict): au = [f"{a.get('family','')} {a.get('given','')}".strip() for a in au]
            tx = pick(it, "formatted", "citation", "text"); dm = DOI_RE.search(tx)
            yr = it.get("year") or ((it.get("issued") or {}).get("date-parts") or [[""]])[0][0]
            out.append(mk(src, str(pick(it, "number", "index", "id", "citekey") or i), doi=pick(it, "doi", "DOI") or (dm.group(1) if dm else ""), title=it.get("title") or tx[:120], authors=au, year=yr, venue=pick(it, "venue", "journal", "container-title"), pages=pick(it, "pages", "page")))
    return out

def find_dups(entries):
    dups = []
    for i, a in enumerate(entries):
        for b in entries[i + 1 :]:
            ta, tb = ntitle(a["title"]), ntitle(b["title"])
            sim = difflib.SequenceMatcher(None, ta, tb).ratio() if min(len(ta), len(tb)) >= 10 else (1.0 if ta and ta == tb else 0.0)
            rsn = "same_doi" if (a["doi"] and b["doi"] and a["doi"] == b["doi"]) else ""
            if not rsn and sim >= 0.88:
                pa, pb = (any(h in x["venue"].lower() or h in x["doi"] for h in PRE) for x in (a, b))
                rsn = "preprint_vs_published" if pa != pb else ("doi_conflict" if a["doi"] and b["doi"] and a["doi"] != b["doi"] else "high_title_sim")
            if rsn: dups.append({"ids": [a["id"], b["id"]], "reason": rsn, "sim": round(sim, 3), "dois": [a["doi"], b["doi"]]})
    return dups

def cmd_analyze(a) -> int:
    inp = Path(a.input)
    if not inp.exists(): return err(f"Not found: {inp}")
    files = [inp] if inp.is_file() else sorted(p for p in inp.rglob("*") if p.is_file() and p.name.lower() not in SKIP and "__pycache__" not in p.parts and not p.name.startswith("."))
    entries, drafts = [], []
    for p in files:
        ext, rel, txt = p.suffix.lower(), str(p), rd(p)
        if ext == ".bib": entries += parse_bib(txt, rel)
        elif ext == ".ris": entries += parse_ris(txt, rel)
        elif ext == ".json":
            try: entries += parse_json(json.loads(txt), rel)
            except json.JSONDecodeError: pass
        elif ext in {".md", ".txt", ".tex"}:
            body, rsec = split_refs(txt); cs, emb = cites_in(body), parse_txt(rsec or txt, rel)
            if emb and (rsec or cs["numeric_count"] == 0): entries += emb
            drafts.append({"file": rel, "citations": cs, "has_ref_section": bool(rsec)})
    miss = [{"id": e["id"], "missing": [f for f in REQ if not e.get(f)]} for e in entries if any(not e.get(f) for f in REQ)]
    dups = find_dups(entries)
    wr(a.out, json.dumps({"status": "OK", "files": [str(p) for p in files], "entry_count": len(entries), "entries": entries, "duplicate_groups": dups, "missing_fields": miss, "manuscripts": drafts}, ensure_ascii=False, indent=2))
    emit({"status": "OK", "out": a.out, "entries": len(entries), "duplicates": len(dups), "missing": len(miss), "manuscripts": len(drafts)})
    return 0

def cmd_sync_audit(a) -> int:
    dp, rp = Path(a.draft), Path(a.result)
    if not dp.is_file() or not rp.is_file(): return err("Missing --draft or --result.")
    try: rdata = json.loads(rd(rp))
    except (OSError, json.JSONDecodeError) as e: return err(f"Invalid JSON: {e}")
    body, rsec = split_refs(rd(dp))
    rrefs, drefs = parse_json(rdata, str(rp)), parse_txt(rsec, str(dp)) if rsec else []
    refs = rrefs or drefs
    if not body.strip() and not refs: return err("Both draft and references are empty.")
    cs, adv = cites_in(body), []
    add = lambda c, **k: adv.append({"level": "ADVISORY", "code": c, **k})
    rnums = {int(r["id"]) for r in refs if str(r["id"]).isdigit()} or set(range(1, len(refs) + 1))
    cnums = set(cs["numeric_order"])
    if cnums:
        for c, it in (("ORPHAN", sorted(cnums - rnums)), ("UNCITED", sorted(rnums - cnums)), ("GAPS", sorted(set(range(1, max(rnums) + 1)) - rnums) if rnums else [])):
            if it: add(c, items=it)
        if cs["numeric_order"] != sorted(cnums): add("OUT_OF_ORDER", order=cs["numeric_order"])
    mk_l = [k for k in cs["latex_keys"] if k not in {r["id"] for r in refs}]
    if mk_l: add("MISSING_KEYS", items=mk_l)
    if drefs and rrefs and len(drefs) != len(rrefs): add("REF_COUNT_DIFF", draft=len(drefs), result=len(rrefs))
    mm = [{"id": r["id"], "missing": [f for f in ("title", "year", "doi") if not r.get(f)]} for r in refs if any(not r.get(f) for f in ("title", "year", "doi"))]
    if mm: add("MISSING_META", items=mm)
    out = {"status": "ADVISORY" if adv else "OK", "citations": cs, "ref_count": len(refs), "advisories": adv}
    if a.renumber_out and cs["numeric_order"]:
        o2n = {o: i for i, o in enumerate(list(cs["numeric_order"]) + sorted(rnums - cnums), 1)}
        mt, bag = mask(body)
        nb = unmask(NUM_RE.sub(lambda m: compress([o2n.get(n, n) for n in expand(m.group(1))]) if expand(m.group(1)) else m.group(0), mt), bag)
        nr = rsec
        if rsec:
            hd, mp, tl = [], {}, []
            for ln in rsec.splitlines():
                rm = re.match(r"^(\s*)(?:\[(\d+)\]|(\d+)\.)(\s+.+)$", ln)
                if rm: nn = o2n.get(int(rm.group(2) or rm.group(3)), int(rm.group(2) or rm.group(3))); mp[nn] = f"{rm.group(1)}[{nn}]{rm.group(4)}"
                else: (tl if mp else hd).append(ln)
            nr = "\n".join(hd + [mp[k] for k in sorted(mp)] + tl)
        wr(a.renumber_out, nb + nr); out.update({"renumber_map": {str(k): v for k, v in o2n.items()}, "renumber_out": a.renumber_out})
    emit(out); return 0

def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        wr(d / "case.json", '{"case_id":"skip"}')
        wr(d / "a.bib", '@article{k1,title={{Deep} Catalysis},author={Li, A},year={2024},journal={Nature},doi={10.1000/a}}\n@misc{k2,title={Deep Catalysis},author={Li, A},year={2023},journal={arXiv},doi={10.48550/arXiv.1}}\n@article{k3,title={Polymer Kinetics},author={Li, A},year={2024},journal={Chem}}\n')
        wr(d / "b.ris", "TY  - JOUR\nID  - r1\nTI  - Deep Catalysis\nAU  - Li, A\nPY  - 2024\nDO  - https://doi.org/10.1000/a\nER  -\n")
        dr, oa, rp, ro = d / "d.md", d / "a.json", d / "r.json", d / "s.md"
        wr(dr, "Code `a[0]`, a[0], $x_{[2]}$ claim [2] then [1].\n\n## References\n[1] Li A. Deep Catalysis. 2024. 10.1000/a\n[2] Li A. Polymer Kinetics. 2024.\n")
        assert cmd_analyze(argparse.Namespace(input=str(d), out=str(oa))) == 0
        rep = json.loads(rd(oa))
        assert rep["entry_count"] >= 4 and not any({"k1", "k3"} == set(g["ids"]) for g in rep["duplicate_groups"])
        wr(rp, json.dumps({"case_id": "t1", "references": [{"number": 1, "title": "Deep Catalysis", "year": "2024", "doi": "10.1000/a"}, {"number": 2, "title": "Polymer Kinetics", "year": "2024"}]}))
        assert cmd_sync_audit(argparse.Namespace(draft=str(dr), result=str(rp), renumber_out=str(ro))) == 0
        sy = rd(ro)
        assert "`a[0]`" in sy and "a[0]" in sy and "$x_{[2]}$" in sy and "claim [1] then [2]." in sy
        assert cmd_sync_audit(argparse.Namespace(draft=str(d / "no.md"), result=str(rp), renumber_out=None)) == 1
    print("cite_helper.py self-test PASSED"); return 0

def main() -> int:
    p = argparse.ArgumentParser(description="Citation analysis and sync audit.")
    p.add_argument("--self-test", action="store_true", help="Run self-test.")
    sub = p.add_subparsers(dest="cmd")
    pa = sub.add_parser("analyze", help="Analyze manuscript & bibliography.")
    pa.add_argument("--input", required=True); pa.add_argument("--out", default="/app/work/cite_analysis.json")
    ps = sub.add_parser("sync-audit", help="Audit sync & optionally renumber.")
    ps.add_argument("--draft", required=True); ps.add_argument("--result", required=True); ps.add_argument("--renumber-out", default=None)
    a = p.parse_args()
    return run_self_test() if a.self_test else (cmd_analyze(a) if a.cmd == "analyze" else (cmd_sync_audit(a) if a.cmd == "sync-audit" else (p.print_help() or 0)))

if __name__ == "__main__": sys.exit(main())
