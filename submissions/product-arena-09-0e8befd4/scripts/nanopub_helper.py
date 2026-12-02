#!/usr/bin/env python3
"""Stdlib Nanopublication inspector & 4-named-graph exporter."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys, tempfile, unicodedata, xml.etree.ElementTree as ET
from pathlib import Path

SKIP = set("case.json task.md result.json nanopubs.json nanopubs.trig nanopubs.jsonld source_index.json".split())
EXTS = set(".json .md .markdown .txt .xml .jats .nxml .pdf".split())
PREDS = set("increases decreases causes inhibits activates associated_with correlates_with outperforms supports contradicts has_property measured_as requires binds_to treats prevents".split())
ETYPES = {"direct_evidence", "inferred_from_data", "cited_background"}
DOI_R, YR_R = re.compile(r"\b10\.\d{4,9}/[^\s,;)\]>\"']+"), re.compile(r"\b(?:19|20)\d{2}\b")
CTX = {"np": "http://www.nanopub.org/nschema#", "prov": "http://www.w3.org/ns/prov#", "dcterms": "http://purl.org/dc/terms/", "pav": "http://purl.org/pav/", "schema": "https://schema.org/", "ex": "https://example.org/nanopub/"}
NR = "not_reported"
ws = lambda s: re.sub(r"\s+", " ", str(s or "")).strip()
md = lambda x: x if isinstance(x, dict) else {}
J = lambda o, i=None: json.dumps(o, ensure_ascii=False, indent=i)
esc = lambda v: J(str(NR if v is None else v))

def norm(s, a=0):
    t = unicodedata.normalize("NFKC", str(s or "")).lower().translate(str.maketrans("\u00ad–—’“”", " --'\"\"")).replace("ﬁ", "fi").replace("ﬂ", "fl")
    return ws(re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t) if a else t)

def sv(d, *ks, dft=NR):
    for k in ks:
        if (v := d.get(k)) is not None and (s := (J(v) if isinstance(v, dict) else "; ".join(map(str, v)) if isinstance(v, list) else str(v)).strip()): return s
    return dft

def auths(v):
    seq = v if isinstance(v, list) else (re.split(r";|,\s*(?=[A-Z])|\band\b", str(v)) if v else [])
    return list(dict.fromkeys(n for x in seq if (n := ws((x.get("name") or f"{x.get('given','')} {x.get('family','')}") if isinstance(x, dict) else x).strip(" ,;")) and n.lower() != NR))

def walk_j(o, m, sec="body"):
    if isinstance(o, list): [walk_j(x, m, sec) for x in o]
    elif isinstance(o, dict):
        cs = str(o.get("section") or o.get("heading") or sec)
        for k, v in o.items():
            kl = k.lower()
            if kl in {"pubinfo", "curator", "annotator", "output_contract"}: continue
            if kl in {"authors", "author"} and not m["authors"]: m["authors"] = auths(v)
            elif isinstance(v, (str, int)) and (s := str(v).strip()):
                if kl in {"paper_id", "pmid", "pmcid"} and m["paper_id"] == NR: m["paper_id"] = s
                elif kl in {"doi", "title", "paper_title"} and m["doi" if kl == "doi" else "title"] == NR: m["doi" if kl == "doi" else "title"] = s
                elif kl in {"year", "pub_year", "date"} and m["year"] == NR and (y := YR_R.search(s)): m["year"] = y.group(0)
                elif kl in {"text", "content", "abstract", "body", "passage", "paragraph"} and len(s) >= 15:
                    m["paragraphs"].append({"pid": str(o.get("pid") or o.get("id") or f"P{len(m['paragraphs'])+1}"), "section": cs, "page": str(o.get("page") or NR), "text": ws(s)})
            elif isinstance(v, (dict, list)): walk_j(v, m, cs)

def read_src(p: Path):
    ext, raw, m = p.suffix.lower(), "", {"file": p.name, "paper_id": p.stem, "doi": NR, "title": NR, "authors": [], "year": NR, "warnings": [], "paragraphs": []}
    if ext == ".json":
        try: walk_j(json.loads(p.read_text("utf-8", "replace")), m)
        except Exception as e: m["warnings"].append(f"json_err:{e}")
    else:
        if ext == ".pdf":
            for fn in (lambda: [g.extract_text() or "" for g in __import__("pypdf").PdfReader(str(p)).pages], lambda: [g.get_text() or "" for g in __import__("fitz").open(str(p))], lambda: subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, timeout=20, check=True).stdout.split("\f")):
                try:
                    raw = "\n\n".join(f"[Page {i}]\n{t}" for i, t in enumerate(fn(), 1) if t.strip())
                    if raw: break
                except Exception: pass
            if not raw.strip(): m["warnings"].append("scanned_or_unreadable_pdf"); return m
        else: raw = p.read_text("utf-8", "replace")
        if ext in {".xml", ".jats", ".nxml"}:
            try:
                r = ET.fromstring(raw)
                if (t := r.find(".//article-title")) is not None: m["title"] = ws("".join(t.itertext()))
                for a in r.findall(".//article-id"):
                    if a.attrib.get("pub-id-type") == "doi" and ws(a.text): m["doi"] = ws(a.text)
                m["authors"] = list(dict.fromkeys(n for c in r.findall(".//contrib") if (n := ws("".join(c.itertext())))))
                if (y := r.find(".//pub-date/year")) is not None and (ym := YR_R.search(y.text or "")): m["year"] = ym.group(0)
                m["paragraphs"] = [{"pid": e.attrib.get("id", f"P{i}"), "section": "body", "page": NR, "text": t} for i, e in enumerate(r.findall(".//p"), 1) if len(t := ws("".join(e.itertext()))) >= 15]
            except Exception as e: m["warnings"].append(f"xml_err:{e}")
        if not m["paragraphs"]:
            sec, page = "header", NR
            for blk in re.split(r"\n\s*\n", raw):
                body = []
                for ln in (x.strip() for x in blk.splitlines() if x.strip()):
                    if ln.startswith("#"): sec = ln.lstrip("#").strip(); m["title"] = sec if m["title"] == NR else m["title"]; continue
                    if mp := re.search(r"\[?page\s*(\d+)\]?", ln, re.I): page = f"p.{mp.group(1)}"
                    if re.match(r"^title\s*[:：]", ln, re.I) and m["title"] == NR: m["title"] = re.split(r"[:：]", ln, maxsplit=1)[1].strip()
                    elif re.match(r"^authors?\s*[:：]", ln, re.I) and not m["authors"]: m["authors"] = auths(re.split(r"[:：]", ln, maxsplit=1)[1])
                    elif re.match(r"^(?:year|date)\s*[:：]", ln, re.I) and m["year"] == NR and (ym := YR_R.search(ln)): m["year"] = ym.group(0)
                    body.append(ln)
                if body: m["paragraphs"].append({"pid": f"P{len(m['paragraphs'])+1}", "section": sec, "page": page, "text": ws(" ".join(body))})
    if m["doi"] == NR and (d := DOI_R.search(raw or " ".join(x["text"] for x in m["paragraphs"]))): m["doi"] = d.group(0).rstrip(".")
    return m

def discover(t: Path):
    if t.is_file(): return [read_src(t)], []
    files, excl = [], []
    for p in sorted(t.rglob("*")):
        if p.is_file() and not ({"__pycache__", ".git"} & set(p.parts)):
            (excl.append(p.name) if p.name.lower() in SKIP else (files.append(p) if p.suffix.lower() in EXTS else None))
    srcs = [read_src(f) for f in files]
    if not srcs and (t / "case.json").is_file():
        try:
            cj = json.loads((t / "case.json").read_text("utf-8", "replace"))
            emb = {k: cj[k] for k in ("materials", "documents", "paper", "source_text", "passages", "sections") if k in cj}
            if emb: m = {"file": "case.json#embedded", "paper_id": NR, "doi": NR, "title": NR, "authors": [], "year": NR, "warnings": ["fallback_case_json"], "paragraphs": []}; walk_j(emb, m); srcs.append(m)
        except Exception: pass
    return srcs, excl

def ground(q, srcs):
    if not srcs or not any(s["paragraphs"] for s in srcs): return "unchecked", "none"
    nq, aq = norm(q), norm(q, 1); qt, bsc, bpid = set(aq.split()), 0.0, "none"
    hit = lambda txt: nq and (nq in norm(txt) or (len(aq) >= 12 and aq in norm(txt, 1)))
    for s in srcs:
        if hit(" ".join(p["text"] for p in s["paragraphs"])):
            for p in s["paragraphs"]:
                if hit(p["text"]): return "exact_normalized", f"{s['file']}:{p['pid']}"
            return "exact_normalized", f"{s['file']}:cross"
        for p in s["paragraphs"]:
            pt = set(norm(p["text"], 1).split())
            if qt and pt and (sc := len(qt & pt) / len(qt)) > bsc: bsc, bpid = sc, f"{s['file']}:{p['pid']}"
    return ("fuzzy_matched", bpid) if bsc >= 0.75 else ("unmatched", bpid)

def jld_to_trig(gs):
    fmt = lambda v: v["@id"] if isinstance(v, dict) and "@id" in v else (", ".join(esc(x) for x in v) if isinstance(v, list) else esc(v))
    out = ["".join(f"@prefix {k}: <{v}> .\n" for k, v in CTX.items())]
    for g in gs: out.append(f"{g['@id']} {{\n" + "\n".join(f"  {n['@id']} " + " ; ".join(f"a {n['@type']}" if k == "@type" else f"{k} {fmt(v)}" for k, v in n.items() if k != "@id") + " ." for n in g["@graph"]) + "\n}")
    return "\n".join(out) + "\n"

def check_trig(trig, n):
    d, q, e = 0, False, False
    for ch in trig:
        if e: e = False
        elif ch == "\\" and q: e = True
        elif ch == '"': q = not q
        elif not q and ch in "{}": d += 1 if ch == "{" else -1
        if d < 0: return ["brace"]
    return (["unbalanced"] if q or d else []) + [f"cnt:{s}" for s in ("_Head {", "_assertion {", "_provenance {", "_pubinfo {") if trig.count(s) != n]

def cmd_inspect(a):
    srcs, excl = discover(Path(a.input))
    out = {"status": "ok" if srcs else "no_source_files", "excluded_files": excl, "sources": [{**{k: v for k, v in s.items() if k != "paragraphs"}, "authors": s["authors"] or [NR], "paragraph_count": len(s["paragraphs"]), "paragraphs": [{"pid": p["pid"], "section": p["section"], "page": p["page"], "preview": p["text"][:140]} for p in s["paragraphs"]]} for s in srcs]}
    txt = J(out, 2)
    if a.out: Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt + "\n", "utf-8")
    print(txt); return 0

def cmd_export(a):
    try: data = json.loads(Path(a.result).read_text("utf-8"))
    except Exception as e: print(J({"status": "error", "error": f"invalid_json:{e}"})); return 1
    cs = [data] + [md(data).get(k) for k in ("result", "data", "extraction", "output")]
    raw = data if isinstance(data, list) else next((c[k] for c in cs if isinstance(c, dict) for k in ("nanopublications", "claims", "assertions") if isinstance(c.get(k), list)), None)
    if not isinstance(raw, list): print(J({"status": "error", "error": "no_claims_array"})); return 1
    srcs = discover(Path(a.source))[0] if a.source and Path(a.source).exists() else []
    tp, tu = md(md(data).get("source") or md(data).get("paper") or md(data).get("provenance")), md(md(data).get("pubinfo"))
    valid, rej, adv, jld = [], [], [], []
    for i, it in enumerate(raw, 1):
        if not isinstance(it, dict): rej.append({"index": i, "claim_id": f"i{i}", "reason": "not_object"}); continue
        x, p, u = {**it, **md(it.get("assertion"))}, {**tp, **md(it.get("source")), **md(it.get("provenance"))}, {**tu, **md(it.get("pubinfo"))}
        cid, subj, pred, obj = sv(x, "claim_id", "id", dft=f"C{i}"), sv(x, "subject", dft=""), sv(x, "predicate", dft=""), sv(x, "object", dft="")
        q = sv(x, "evidence_quote", "quote", "evidence", dft="") or sv(p, "evidence_quote", "quote", dft="")
        if not (subj and pred and obj) or not q: rej.append({"index": i, "claim_id": cid, "reason": "missing_quote" if subj and pred and obj else "missing_spo"}); continue
        asrt = {"subject": subj, "predicate": pred, "object": obj, "polarity": sv(x, "polarity", dft="positive"), "conditions": sv(x, "conditions"), "statement": sv(x, "statement", dft=f"{subj} {pred} {obj}")}
        prov = {"paper_id": sv(p, "paper_id", "doi"), "doi": sv(p, "doi"), "title": sv(p, "title"), "authors": auths(p.get("authors") or p.get("paper_authors")) or [NR], "year": sv(p, "year"), "evidence_quote": q, "evidence_location": sv(x, "evidence_location", dft="") or sv(p, "evidence_location"), "evidence_type": sv(x, "evidence_type", dft="") or sv(p, "evidence_type")}
        pub = {"curator": sv(u, "curator", dft="") or sv(md(data), "curator"), "created_at": sv(u, "created_at", dft="") or sv(md(data), "created_at")}
        gst, gm = ground(q, srcs)
        for ok, c, d in ((pub["curator"].lower() != NR and any(pub["curator"].lower() == z.lower() for z in prov["authors"]), "curator_in_authors", pub["curator"]), (norm(pred).replace(" ", "_") not in PREDS, "non_standard_predicate", pred), (prov["evidence_type"] not in ETYPES, "bad_evidence_type", prov["evidence_type"]), (len(asrt["statement"]) > 260 or bool(re.search(r";|\bwhereas\b|\bhowever\b", asrt["statement"], re.I)), "compound_claim", asrt["statement"][:60]), (NR in (prov["year"], prov["doi"]) or prov["authors"] == [NR], "incomplete_provenance", prov["doi"]), (gst == "unmatched", "quote_unmatched", gm)):
            if ok: adv.append({"code": c, "claim_id": cid, "detail": d})
        b = re.sub(r"[^A-Za-z0-9_]", "_", cid).strip("_") or f"c{i}"
        s = f"{(b if b[0].isalpha() else 'c_'+b)[:12]}_{hashlib.sha1(f'{i}:{cid}'.encode()).hexdigest()[:6]}"
        npu, hu, au, pu, uu, su = f"ex:np_{s}", f"ex:np_{s}_Head", f"ex:np_{s}_assertion", f"ex:np_{s}_provenance", f"ex:np_{s}_pubinfo", f"ex:src_{s}"
        jld.extend([{"@id": hu, "@graph": [{"@id": npu, "@type": "np:Nanopublication", "np:hasAssertion": {"@id": au}, "np:hasProvenance": {"@id": pu}, "np:hasPublicationInfo": {"@id": uu}}]}, {"@id": au, "@graph": [{"@id": f"ex:c_{s}", **{f"ex:{k}": v for k, v in asrt.items()}}]}, {"@id": pu, "@graph": [{"@id": au, "prov:wasDerivedFrom": {"@id": su}, "ex:evidenceQuote": q, "ex:evidenceLocation": prov["evidence_location"], "ex:evidenceType": prov["evidence_type"], "ex:groundingStatus": gst}, {"@id": su, "dcterms:identifier": prov["paper_id"], "schema:sameAs": prov["doi"], "dcterms:title": prov["title"], "dcterms:creator": prov["authors"], "dcterms:issued": prov["year"]}]}, {"@id": uu, "@graph": [{"@id": npu, "pav:createdBy": pub["curator"], "dcterms:created": pub["created_at"]}]}])
        valid.append({"id": cid, "uri": npu, "assertion": asrt, "provenance": prov, "pubinfo": pub, "audit": {"grounding_status": gst, "grounding_match": gm}})
    if not valid: print(J({"status": "error", "error": "no_valid_claims", "rejected_claims": rej})); return 1
    ttxt, jtxt = jld_to_trig(jld), J({"@context": CTX, "@graph": jld}, 2) + "\n"
    if (te := check_trig(ttxt, len(valid))) or len(json.loads(jtxt)["@graph"]) != 4 * len(valid): print(J({"status": "error", "error": "export_syntax_failed", "details": te})); return 1
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    gs = [v["audit"]["grounding_status"] for v in valid]
    sm = {"status": "partial_with_rejected" if rej else "ok", "valid_count": len(valid), "rejected_count": len(rej), "advisory_count": len(adv), "grounded_exact": gs.count("exact_normalized"), "grounded_fuzzy": gs.count("fuzzy_matched"), "unmatched": gs.count("unmatched")}
    (out / "nanopubs.trig").write_text(ttxt, "utf-8"); (out / "nanopubs.jsonld").write_text(jtxt, "utf-8")
    (out / "nanopubs.json").write_text(J({"summary": sm, "nanopublications": valid, "rejected_claims": rej, "advisories": adv}, 2) + "\n", "utf-8")
    print(J({"summary": sm, "rejected_claims": rej, "advisories": adv}, 2)); return 0

def self_test():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); (d / "case.json").write_text('{"case_id":"T1","curator":"NoLeak"}', "utf-8")
        (d / "p.md").write_text("# Demo\nAuthors: A. Chen\nYear: 2024\nDOI: 10.1000/d.1\n\n## Results\n[Page 2] Cat X increases yield by 28%.\n", "utf-8")
        (d / "result.json").write_text(J({"case_id": "T1", "pubinfo": {"curator": "bot"}, "claims": [{"claim_id": "C1", "subject": "Cat X", "predicate": "increases", "object": "yield by 28%", "evidence_quote": "Cat X increases yield by 28%.", "evidence_location": "p.2", "evidence_type": "direct_evidence", "provenance": {"paper_id": "p", "doi": "10.1000/d.1", "authors": ["A. Chen"], "year": "2024"}}, {"claim_id": "BAD", "subject": "", "predicate": "causes", "object": "x", "evidence_quote": ""}]}), "utf-8")
        srcs, excl = discover(d); assert "case.json" in excl and "result.json" in excl and len(srcs) == 1 and srcs[0]["doi"] == "10.1000/d.1"
        assert cmd_export(argparse.Namespace(result=str(d / "result.json"), source=str(d), out_dir=str(d / "out"))) == 0
        e = json.loads((d / "out" / "nanopubs.json").read_text("utf-8"))["summary"]
        assert e["valid_count"] == 1 and e["rejected_count"] == 1 and e["grounded_exact"] == 1 and len(json.loads((d / "out" / "nanopubs.jsonld").read_text("utf-8"))["@graph"]) == 4
    print("nanopub_helper.py self-test PASSED"); return 0

def main():
    ap = argparse.ArgumentParser(description="Nanopublication inspect & export")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p1 = sub.add_parser("inspect"); p1.add_argument("--input", required=True); p1.add_argument("--out")
    p2 = sub.add_parser("export"); p2.add_argument("--result", required=True); p2.add_argument("--source"); p2.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    return self_test() if a.self_test else (cmd_inspect(a) if a.cmd == "inspect" else (cmd_export(a) if a.cmd == "export" else (ap.print_help() or 0)))

if __name__ == "__main__": sys.exit(main())
