#!/usr/bin/env python3
"""Inventory & advisory auditor for Introduction/Related Work."""
import argparse, json, re, sys, tempfile
from pathlib import Path

BIB_K = {"references", "bibliography", "papers", "literature", "citations", "prior_work", "sources"}
META_K = {"case_id", "status", "schema_version", "generated_at", "output_contract", "file_path", "path"}
SECS = {
    "background": re.compile(r"introduction|background|motivation|引言|研究背景|问题背景", re.I),
    "related_work": re.compile(r"related\s+work|literature|prior\s+work|相关工作|研究现状|文献综述", re.I),
    "research_gap": re.compile(r"gap|limitation|however|remains?\s+(?:open|unsolved)|研究空白|不足|局限|缺口|尚未解决", re.I),
    "contributions": re.compile(r"contribution|in\s+this\s+paper|we\s+propose|本文贡献|主要贡献|本文提出|核心贡献", re.I),
}
CLICHE = re.compile(r"\b(?:widely\s+studied|widespread\s+attention|significant\s+progress|rapid\s+development|important\s+role)\b|近年来.{0,8}(?:广泛关注|广泛兴趣|广泛研究)|取得了显著进展|快速发展|扮演着重要角色", re.I)
OVERCLAIM = re.compile(r"\b(?:first\s+ever|completely\s+solves?|proves?\s+definitively|always\s+outperforms?|eliminates?\s+all|unprecedented)\b|首次彻底解决|完全解决|完美解决|史无前例|绝对最优|全面超越所有", re.I)
ANCHOR = re.compile(r"Fig(?:ure)?\.?\s*\d+|Tab(?:le)?\.?\s*\d+|Eq\.?\s*\d+|图\s*\d+|表\s*\d+|\b(?:ablation|accuracy|F1|BLEU|RMSE|AUC|latency|speedup)\b|\d+(?:\.\d+)?%", re.I)
_c = lambda v: re.sub(r"\s+", " ", str(v or "").strip().strip("{}"))
_g = lambda d, *ks: next((d[k] for k in ks if d.get(k)), "")
_fail = lambda m: (1, {"status": "FAIL", "error": m})

def _ref(k, au, yr, ti, vn, src):
    au = "; ".join(_c(a) for a in au) if isinstance(au, list) else _c(au)
    return {"cite_key": _c(k), "authors": au, "year": _c(yr), "title": _c(ti)[:120], "venue": _c(vn), "source": src}

def _bib(t, src):
    out = []
    for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", t):
        i, d = m.end(), 1
        while i < len(t) and d > 0: d += (t[i] == "{") - (t[i] == "}"); i += 1
        f = {x.group(1).lower(): _c(x.group(2) or x.group(3) or x.group(4)) for x in re.finditer(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", t[m.end():i - 1], re.S)}
        out.append(_ref(m.group(1), _g(f, "author", "authors"), _g(f, "year"), _g(f, "title"), _g(f, "journal", "booktitle", "venue"), src))
    return out

def _jrefs(o, src, out, bib=False):
    if isinstance(o, dict):
        h = any(k in o for k in ("cite_key", "bibkey", "ref_id"))
        if (h or ("title" in o and any(k in o for k in ("author", "authors", "year", "venue")))) and (bib or h or "author" in o or "authors" in o):
            out.append(_ref(_g(o, "cite_key", "bibkey", "ref_id", "id"), _g(o, "authors", "author"), _g(o, "year"), _g(o, "title"), _g(o, "venue", "journal", "booktitle"), src)); return
        for k, v in o.items():
            if k not in {"output_contract", "scoring", "rubric"}: _jrefs(v, src, out, bib or k.lower() in BIB_K)
    elif isinstance(o, list): [_jrefs(x, src, out, bib) for x in o]

def _scan(t, src):
    refs, ancs = _bib(t, src), []
    for ln, raw in enumerate(t.splitlines(), 1):
        s = raw.strip()
        rm = re.match(r"^(?:[-*]\s*)?\[([A-Za-z0-9_.:-]+)\]\s+(.{15,})$", s)
        if rm and not s.startswith("[http"):
            ym = re.search(r"\b(?:19|20)\d{2}[a-z]?\b", rm.group(2))
            refs.append(_ref(rm.group(1), "", ym.group(0) if ym else "", rm.group(2), "", f"{src}:{ln}"))
        elif len(s) >= 12 and ANCHOR.search(s): ancs.append({"text": s[:120], "source": f"{src}:{ln}"})
    return refs, ancs

def build_inventory(inp: Path, out: Path):
    if not inp.exists(): return _fail(f"Missing:{inp}")
    fs = [inp] if inp.is_file() else sorted(p for p in inp.rglob("*") if p.is_file() and p.name.lower() != "task.md" and not any(x.startswith(".") for x in p.relative_to(inp).parts) and p.suffix.lower() in {".bib", ".json", ".md", ".txt", ".tex"})
    refs, ancs, warns = [], [], []
    for f in fs:
        rel, t = (f.name if inp.is_file() else str(f.relative_to(inp)).replace("\\", "/")), f.read_text("utf-8", errors="replace")
        if f.suffix.lower() == ".bib": refs.extend(_bib(t, rel))
        elif f.suffix.lower() == ".json":
            try: d = json.loads(t)
            except json.JSONDecodeError: warns.append(f"bad_json:{rel}"); continue
            _jrefs(d, rel, refs)
            if isinstance(d, dict):
                for k in ("manuscript", "draft", "results", "experiments", "methods", "figures", "tables"):
                    if k in d: ancs.extend(_scan(json.dumps(d[k], ensure_ascii=False), f"{rel}#{k}")[1])
        else: r, a = _scan(t, rel); refs.extend(r); ancs.extend(a)
    seen, dedup = set(), []
    for r in refs:
        sig = (r["cite_key"].lower(), r["title"].lower()[:50])
        if sig not in seen and (r["cite_key"] or r["title"]):
            seen.add(sig); r["cite_key"] = r["cite_key"] or f"ref_{len(dedup)+1}"; dedup.append(r)
    ancs = [{"id": f"A{i}", **a} for i, a in enumerate(ancs[:80], 1)]
    if not dedup: warns.append("empty_bibliography")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"references": dedup, "manuscript_anchors": ancs, "warnings": warns}, ensure_ascii=False, indent=2), "utf-8")
    return 0, {"status": "OK", "refs": len(dedup), "anchors": len(ancs), "cite_keys": [r["cite_key"] for r in dedup[:30]], "warnings": warns}

def _prose(o, out):
    if isinstance(o, str) and o.strip(): out.append(o)
    elif isinstance(o, dict): [_prose(v, out) for k, v in o.items() if k not in META_K]
    elif isinstance(o, list): [_prose(x, out) for x in o]

def _cites(t):
    ks = [k.strip() for m in re.finditer(r"\\cite\w*(?:\[[^\]]*\])*\{([^}]+)\}", t) for k in m.group(1).split(",") if k.strip()]
    for m in re.finditer(r"(?<!\!)\[(\d+(?:\s*[-,]\s*\d+)*)\](?!\()", t):
        for p in m.group(1).split(","):
            if "-" in p: a, b = map(int, p.split("-", 1)); ks.extend(map(str, range(a, min(b, a + 30) + 1)))
            else: ks.append(p.strip())
    ays = [(am.group(1).lower(), am.group(2)[:4]) for pm in re.finditer(r"[（(]([^()（）\n]{5,100})[）)]", t) for seg in re.split(r"[;；]", pm.group(1))
           if (am := re.search(r"([A-Z][A-Za-z-]+|[\u4e00-\u9fff]{2,4})(?:\s*(?:et\s+al\.|&|and|等)[^,，\d]{0,16})?[,，]?\s*((?:19|20)\d{2}[a-z]?)", seg))]
    return ks, ays

def run_audit(inv_p: Path, res_p: Path, draft_p: Path | None):
    for p in (inv_p, res_p) + ((draft_p,) if draft_p else ()):
        if not p.exists(): return _fail(f"Missing:{p}")
    try: inv, res = json.loads(inv_p.read_text("utf-8")), json.loads(res_p.read_text("utf-8"))
    except json.JSONDecodeError as e: return _fail(f"Invalid JSON:{e}")
    ch = []; _prose(res, ch)
    if draft_p: ch.append(draft_p.read_text("utf-8", errors="replace"))
    t = "\n".join(ch).strip()
    if not t: return _fail("Empty prose")
    refs = inv.get("references", [])
    km = {str(r.get("cite_key", "")).lower(): r.get("cite_key", "") for r in refs}
    im = {str(i): r.get("cite_key", str(i)) for i, r in enumerate(refs, 1)}
    hit, unm = set(), []
    ks, ays = _cites(t)
    for k in ks: (hit.add(h) if (h := km.get(k.lower()) or im.get(k)) else unm.append(k))
    for nm, yr in ays:
        h = next((r["cite_key"] for r in refs if nm in r.get("authors", "").lower() and yr in r.get("year", "")), None)
        (hit.add(h) if h else unm.append(f"{nm},{yr}"))
    sec = {k: bool(p.search(t)) for k, p in SECS.items()}
    cl, oc = CLICHE.findall(t), OVERCLAIM.findall(t)
    adv = [x for x in (f"unmatched:{sorted(set(unm))}" if unm else "", "no_matched_cites" if refs and not hit else "",
                       f"missing_sections:{[k for k, v in sec.items() if not v]}" if not all(sec.values()) else "",
                       f"cliches:{cl[:6]}" if cl else "", f"overclaims:{oc[:6]}" if oc else "") if x]
    return 0, {"status": "ADVISORY" if adv else "PASS", "advisories": adv, "metrics": {"refs": len(refs), "matched": len(hit), "coverage": round(len(hit) / len(refs), 3) if refs else 0.0, "unmatched": sorted(set(unm)), "sections": sec, "cliches": len(cl), "overclaims": len(oc)}}

def run_self_test():
    with tempfile.TemporaryDirectory() as td:
        r, inp = Path(td), Path(td) / "in"; inp.mkdir()
        (inp / "task.md").write_text("Fig. 99", "utf-8"); (inp / "ms.md").write_text("Figure 1 cuts 32%.\n", "utf-8")
        (inp / "a.bib").write_text("@article{s23,author={Alice Smith},year={2023},title={Sparse},journal={NeurIPS}}\n", "utf-8")
        (inp / "case.json").write_text('{"case_id":"d","references":[{"cite_key":"w24","authors":"Wei Wang","year":"2024","title":"Fast"}]}', "utf-8")
        inv, res, md, bad, emp = r / "i.json", r / "r.json", r / "d.md", r / "b.md", r / "e.json"
        assert build_inventory(inp, inv)[1]["refs"] == 2
        res.write_text('{"case_id":"d","s":"Intro"}', "utf-8")
        md.write_text("# Introduction\n# Related Work\n\\cite{s23} (Wang, 2024).\nResearch gap.\nContribution: Figure 1.\n", "utf-8")
        assert run_audit(inv, res, md)[1]["status"] == "PASS"
        bad.write_text("Widely studied \\cite{bad1}. Completely solves. 近年来受到广泛关注。", "utf-8")
        rc, rep = run_audit(inv, res, bad); assert rc == 0 and rep["status"] == "ADVISORY" and rep["metrics"]["cliches"] >= 2
        emp.write_text('{"case_id":"d"}', "utf-8"); assert run_audit(inv, emp, None)[0] == 1
    print("intro_helper.py self-test PASSED"); return 0

def main():
    ap = argparse.ArgumentParser(description="Intro/Related Work helper.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p1 = sub.add_parser("inventory"); p1.add_argument("--input", required=True, type=Path); p1.add_argument("--out", required=True, type=Path)
    p2 = sub.add_parser("audit"); p2.add_argument("--inventory", required=True, type=Path); p2.add_argument("--result", required=True, type=Path); p2.add_argument("--draft", type=Path, default=None)
    a = ap.parse_args()
    if a.self_test: return run_self_test()
    rc, rep = build_inventory(a.input, a.out) if a.cmd == "inventory" else run_audit(a.inventory, a.result, a.draft) if a.cmd == "audit" else (0, None)
    if rep is None: ap.print_help(); return 0
    print(json.dumps(rep, ensure_ascii=False, indent=2)); return rc

if __name__ == "__main__": sys.exit(main())
