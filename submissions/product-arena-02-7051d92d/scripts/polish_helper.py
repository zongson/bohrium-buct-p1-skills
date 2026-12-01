#!/usr/bin/env python3
"""Zero-dependency invariant extractor and post-polish auditor."""
from __future__ import annotations

import argparse, json, re, tempfile
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

EXTS = {".md", ".txt", ".tex", ".rst", ".json"}
SKIP = set("output_contract case_id status schema rubric scoring change_records edits changes needs_human_review".split())
O_KEYS = tuple("source_text original_text manuscript draft input_text abstract body text content paragraphs sections items".split())
R_KEYS = tuple("polished_text revised_text final_text edited_text output_text polished revised manuscript text content sections paragraphs items".split())
CR_KEYS = ("change_records", "edits", "changes", "modifications")
STOP = set("II III IV VI OK OR IN ON OF TO BY AS IS AT AN NO US UK EU MD CI SD SE".split())

RE_P = re.compile(r"\b[pP]\s*(?:[<=>≤≥]=?|~)\s*(?:0?\.\d+|\d+(?:\.\d+)?[eE][+-]?\d+)")
RE_C = re.compile(r"\\cite\w*(?:\[[^\]]*\])?\{[^}]+\}|\[\d+(?:\s*[-–,]\s*\d+)*\]|\([A-Z][A-Za-z\-]+(?:\s+(?:et\s+al\.|&\s+[A-Z][A-Za-z\-]+))?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^()]{3,80})?\)")
RE_R = re.compile(r"\b(?:Supplementary\s+)?(?:Figs?\.?|Figures?|Tables?|Eqs?\.?|Equations?|Schemes?|Sec\.?)\s*S?\d+[A-Za-z]?\b|(?:图|表|公式)\s*S?\d+[A-Za-z]?|\\(?:eq)?ref\{[^}]+\}")
RE_M = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\\[[\s\S]+?\\\]|\\\([^)]+\\\)")
RE_N = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*(?:%|°C|mg/kg|kJ/mol|eV|min|[kMG]?Hz|[kMG]?Pa|[mμun]?[gLmMsVAW]|K|h)\b)?(?![A-Za-z0-9_])")
RE_D = re.compile(r"([A-Za-z][A-Za-z0-9\- ]{2,60}?)\s*\(([A-Z][A-Z0-9\-]{1,10})\)")
RE_A = re.compile(r"\b[A-Z][A-Z0-9]{1,7}\b")

W_EN = tuple("may might could suggest suggests indicate indicates appear appears seem seems partially possibly potentially likely preliminary correlate correlated".split()) + ("associated with",)
W_ZH = ("可能", "或许", "提示", "初步", "部分", "倾向于", "相关")
S_EN = tuple("prove proves proved proven confirm confirms confirmed definitively conclusively undoubtedly always never completely certainly guarantee".split())
S_ZH = ("证明", "证实", "必然", "绝对", "完全", "总是", "彻底")
ws = lambda s: re.sub(r"\s+", " ", s).strip()


def _from_json(obj: Any, keys: tuple[str, ...], d: int = 0) -> str:
    if d > 6:
        return ""
    if isinstance(obj, str):
        p = Path(obj.strip())
        return p.read_text(encoding="utf-8-sig", errors="replace") if 0 < len(obj.strip()) < 260 and p.suffix.lower() in {".md", ".txt", ".tex"} and p.is_file() else obj
    if isinstance(obj, list):
        return "\n".join(x for x in (_from_json(i, keys, d + 1) for i in obj) if x.strip())
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and k not in SKIP and (v := _from_json(obj[k], keys, d + 1)).strip():
                return v
        return "\n".join(s for k, v in obj.items() if k not in SKIP for s in ([v.strip()] if isinstance(v, str) and len(v.strip()) >= 20 else ([_from_json(v, keys, d + 1)] if isinstance(v, (dict, list)) else [])) if s.strip())
    return ""


def load_text(path_str: str, keys: tuple[str, ...]) -> str:
    p = Path(path_str)
    if not p.exists():
        raise FileNotFoundError(f"Not found: {path_str}")
    if p.is_file():
        raw = p.read_text(encoding="utf-8-sig", errors="replace")
        return _from_json(json.loads(raw), keys) if p.suffix.lower() == ".json" else raw
    fs = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in EXTS and not f.name.startswith(".") and f.name != "result.json")
    docs = [f for f in fs if f.suffix.lower() != ".json" and f.name.lower() not in {"task.md", "readme.md"}]
    jsons = [f for f in fs if f.suffix.lower() == ".json" and f.name.lower() != "case.json"]
    chosen = docs or jsons or [f for f in fs if f.name.lower() == "case.json"] or fs
    return "\n\n".join(load_text(str(f), keys) for f in chosen)


def extract_invariants(text: str) -> dict[str, Any]:
    f = lambda rx, s=text: dict(Counter(ws(m.group(0)) for m in rx.finditer(s)))
    masked = RE_P.sub(" ", RE_C.sub(" ", RE_R.sub(" ", RE_M.sub(" ", text))))
    defs = {m.group(2): ws(m.group(1)) for m in RE_D.finditer(text)}
    abbrs: dict[str, Any] = {}
    for m in RE_A.finditer(text):
        t = m.group(0)
        if t not in STOP and not t.isdigit() and t not in abbrs:
            abbrs[t] = {"first_pos": m.start(), "defined": t in defs, "full_term": defs.get(t)}
    return {"char_count": len(text), "p_values": f(RE_P), "numbers_and_units": f(RE_N, masked), "citations": f(RE_C), "fig_table_refs": f(RE_R), "math_exprs": f(RE_M), "abbreviations": abbrs}


def _lex(text: str, en: tuple[str, ...], zh: tuple[str, ...]) -> Counter[str]:
    low = text.lower()
    c = Counter({t: n for t in en if (n := len(re.findall(r"\b" + re.escape(t) + r"\b", low)))})
    c.update({t: n for t in zh if (n := text.count(t))})
    return c


def audit_polish(orig: str, res: Any, rev_ov: str | None = None) -> tuple[dict[str, Any], int]:
    if not orig.strip():
        return {"status": "ERROR", "error": "Empty original text."}, 1
    rev = rev_ov if rev_ov is not None else _from_json(res, R_KEYS)
    if not rev.strip():
        return {"status": "ERROR", "error": "Empty revised text."}, 1
    io, ir = extract_invariants(orig), extract_invariants(rev)
    idiff, adv = {}, []
    for k in ("p_values", "numbers_and_units", "citations", "fig_table_refs", "math_exprs"):
        c1, c2 = Counter(io[k]), Counter(ir[k])
        ms = sorted(f"{x}(-{c1[x]-c2[x]})" for x in c1 if c1[x] > c2[x])
        ad = sorted(f"{x}(+{c2[x]-c1[x]})" for x in c2 if c2[x] > c1[x])
        idiff[k] = {"missing": ms, "added": ad}
        if ms or ad:
            adv.append(f"{k}: miss={ms}, add={ad}")
    wo, wr = _lex(orig, W_EN, W_ZH), _lex(rev, W_EN, W_ZH)
    so, sr = _lex(orig, S_EN, S_ZH), _lex(rev, S_EN, S_ZH)
    w0, w1, s0, s1 = sum(wo.values()), sum(wr.values()), sum(so.values()), sum(sr.values())
    add_s = sorted(k for k in sr if sr[k] > so[k])
    srisk, wrisk = (w0 > 0 and w1 < w0) or bool(add_s), s0 > 0 and s1 < s0 and w1 > w0
    if srisk:
        adv.append(f"Hedging strengthening: weak {w0}->{w1}, added={add_s}")
    if wrisk:
        adv.append(f"Assertion weakening: strong {s0}->{s1}")
    ratio = round(1.0 - SequenceMatcher(None, ws(orig), ws(rev)).ratio(), 4)
    if ratio > 0.45:
        adv.append(f"High edit ratio ({ratio:.2%})")
    a = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", orig) if s.strip()]
    b = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", rev) if s.strip()]
    sd = [{"op": t, "orig": " ".join(a[i1:i2])[:140], "rev": " ".join(b[j1:j2])[:140]} for t, i1, i2, j1, j2 in SequenceMatcher(None, a, b).get_opcodes() if t != "equal"][:25]
    cr = next((len(res[k]) for k in CR_KEYS if isinstance(res, dict) and isinstance(res.get(k), list)), None)
    if sd and cr == 0:
        adv.append("Text changed but change_records is empty.")
    return {"status": "ADVISORY" if adv else "OK", "advisories": adv, "edit_ratio": ratio, "invariants_diff": idiff, "change_records_count": cr, "sentence_diff": sd, "hedging": {"orig_weak": w0, "rev_weak": w1, "added_strong": add_s, "strengthening_risk": srisk, "weakening_risk": wrisk}}, 0


def run_self_test() -> int:
    o = "The catalyst (CAT) may suggest a 12.5% gain (p = 0.032) in Fig. 2 [1], with $E_a = 42$ kJ/mol."
    g = {"case_id": "t1", "polished_text": o.replace("gain", "increase"), "change_records": [{"orig": "gain", "rev": "increase"}]}
    d = {"case_id": "t1", "polished_text": "The catalyst definitively proves a 15% increase in Fig. 3.", "change_records": []}
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "draft.md"
        p.write_text(o, encoding="utf-8")
        inv = extract_invariants(load_text(str(p), O_KEYS))
        assert inv["p_values"] and inv["citations"] and inv["fig_table_refs"] and inv["math_exprs"] and "CAT" in inv["abbreviations"]
        r1, c1 = audit_polish(o, g)
        r2, c2 = audit_polish(o, d)
        _, c3 = audit_polish(o, {"case_id": "t1", "polished_text": ""})
        assert c1 == 0 and r1["status"] == "OK" and c2 == 0 and r2["status"] == "ADVISORY" and r2["hedging"]["strengthening_risk"] and c3 == 1
    print("polish_helper.py self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Invariant extractor and post-polish auditor.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("extract-invariants").add_argument("--orig", required=True)
    p2 = sub.add_parser("audit")
    for fl, req in (("--orig", True), ("--result", True), ("--revised", False)):
        p2.add_argument(fl, required=req)
    args = ap.parse_args()
    if args.self_test:
        return run_self_test()
    try:
        if args.cmd == "extract-invariants":
            txt = load_text(args.orig, O_KEYS)
            if not txt.strip():
                raise ValueError("Empty --orig")
            print(json.dumps(extract_invariants(txt), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "audit":
            rp = Path(args.result)
            if not rp.is_file():
                raise FileNotFoundError(f"Missing: {args.result}")
            rep, rc = audit_polish(load_text(args.orig, O_KEYS), json.loads(rp.read_text(encoding="utf-8-sig")), load_text(args.revised, R_KEYS) if args.revised else None)
            print(json.dumps(rep, ensure_ascii=False, indent=2))
            return rc
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
