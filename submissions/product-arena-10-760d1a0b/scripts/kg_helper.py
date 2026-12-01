#!/usr/bin/env python3
"""Stdlib helper for dual-paper KG inspection, GraphML/JSON export, and checks."""
import argparse, json, re, sys, tempfile, xml.etree.ElementTree as ET
from pathlib import Path

BOXES = ("knowledge_graph", "graph", "kg", "result", "output", "answer", "data")
PKEYS = ("paragraphs", "sections", "chunks", "blocks", "items", "segments", "documents", "papers", "corpus")
META = ("doi", "title", "license", "sha256", "role")
FAKE_PG = re.compile(r"(?:\bpdf\s*page\b|\bpage\s*[:#]?\s*1\b|\bp\.\s*1\b|第\s*1\s*页)", re.I)
_norm = lambda s: re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s.lower())
_jc = lambda o: json.dumps(o, ensure_ascii=False)
_jd = lambda o: json.dumps(o, ensure_ascii=False, indent=2)
_pick = lambda d, *ks, default="": next((d[k] for k in ks if d.get(k) not in (None, "")), default)


def _paras(o, sid=""):
    out = []
    if isinstance(o, dict):
        cur = str(_pick(o, "source_id", "doc_id", "paper_id", default=sid))
        txt = _pick(o, "text", "content", "body", default=None)
        pid = _pick(o, "paragraph_id", "para_id", "pid", default=o.get("id") if isinstance(txt, str) else None)
        if pid not in (None, "") and isinstance(txt, str): out.append((cur, str(pid), txt))
        for k, v in o.items():
            if k in PKEYS: out.extend(_paras(v, cur))
    elif isinstance(o, list):
        for x in o: out.extend(_paras(x, sid))
    return out


def _xml(p):
    doi = title = ""; authors, ps = [], []
    for el in ET.fromstring(p.read_text("utf-8", "replace")).iter():
        tag, t = el.tag.rsplit("}", 1)[-1], " ".join("".join(el.itertext()).split())
        if tag == "article-id" and el.attrib.get("pub-id-type") == "doi" and not doi: doi = t
        elif tag == "article-title" and not title: title = t
        elif tag == "contrib" and el.attrib.get("contrib-type", "author") == "author" and t: authors.append(t)
        elif tag == "p" and t: ps.append(("", el.attrib.get("id") or f"p{len(ps)+1}", t))
    return {"file": p.name, "doi": doi, "title": title, "authors": authors, "paragraphs": len(ps)}, ps


def collect(inp):
    files = sorted(p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in {".json", ".xml"})
    papers, ps, case, xmls = {}, [], {}, []
    mk = lambda s: {"source_id": s, **{k: "" for k in META}, "authors": [], "files": [], "pids": []}

    def add(sid, info, rel):
        r = papers.setdefault(sid, mk(sid))
        for k in META: r[k] = r[k] or info.get(k, "")
        if not r["authors"] and info.get("authors"):
            a = info["authors"]; r["authors"] = a if isinstance(a, list) else [str(a)]
        fn = _pick(info, "file", "path", default=rel)
        if fn and fn not in r["files"]: r["files"].append(fn)

    for p in files:
        rel, nm = p.relative_to(inp).as_posix(), p.name.lower()
        if p.suffix.lower() == ".xml":
            try: xm, xp = _xml(p); xmls.append(xm); ps.extend(xp)
            except ET.ParseError: pass
            continue
        try: d = json.loads(p.read_text("utf-8"))
        except Exception: continue
        if nm == "case.json" and isinstance(d, dict):
            oc = d.get("output_contract")
            case = {"case_id": d.get("case_id", ""), "contract_keys": list(oc) if isinstance(oc, dict) else [], "warn": "Root=paper 1 only"}
        elif "manifest" in nm:
            its = d if isinstance(d, list) else next((d[k] for k in ("documents", "papers", "sources", "items", "corpus") if isinstance(d.get(k), list)), [])
            if not its and isinstance(d, dict): its = [dict(v, role=k) for k, v in d.items() if isinstance(v, dict)]
            for i, it in enumerate(its, 1):
                if isinstance(it, dict):
                    add(str(_pick(it, "source_id", "id", "doc_id", "role", default=f"paper_{i}")), {**it, "sha256": _pick(it, "sha256", "hash", "source_hash")}, rel)
        elif "material" in nm:
            role = "primary" if "primary" in nm else ("secondary" if "secondary" in nm else "")
            sid = str(_pick(d, "source_id", "doc_id", "paper_id", default=role)) if isinstance(d, dict) else role
            if isinstance(d, dict) and sid: add(sid, {**d, "role": role}, rel)
            ps.extend(_paras(d, sid))

    for sid, pid, _ in ps:
        if sid and pid not in papers.setdefault(sid, mk(sid))["pids"]: papers[sid]["pids"].append(pid)
    summary = [{**{k: r[k] for k in ("source_id", *META, "authors", "files")}, "paragraphs": len(r["pids"]), "pid_range": [r["pids"][0], r["pids"][-1]] if r["pids"] else []} for r in papers.values()]
    return {"input_dir": str(inp), "files": [f.relative_to(inp).as_posix() for f in files], "case": case, "papers": summary, "xml_sources": xmls, "_ps": ps}


def _col(d, ks, keyed=False):
    for b in (d, *(d.get(c) for c in BOXES if isinstance(d.get(c), dict))):
        for k in ks:
            v = b.get(k)
            if isinstance(v, list): return v
            if isinstance(v, dict): return [dict(x, id=x.get("id", m)) if isinstance(x, dict) else {"id": str(m), "label": str(x)} for m, x in v.items()] if keyed else list(v.values())
    return []


def _evs(raw):
    cs = _pick(raw, "evidence", "evidences", "provenance", "sources", default=[raw])
    cs = [cs] if isinstance(cs, dict) else (cs if isinstance(cs, list) else [raw])
    return [e for e in ({"sid": str(_pick(c, "source_id", "paper_id", "doc_id", default=raw.get("source_id", ""))), "pid": str(_pick(c, "paragraph_id", "para_id", "locator", default=raw.get("paragraph_id", ""))), "q": str(_pick(c, "quote", "snippet", "text", default=raw.get("quote", "")))} for c in cs if isinstance(c, dict)) if any(e.values())]


def _write_gml(path, nodes, edges):
    uri = "http://graphml.graphdrawing.org/xmlns"; ns = f"{{{uri}}}"; ET.register_namespace("", uri)
    root = ET.Element(f"{ns}graphml"); sub = ET.SubElement
    for k, dom, nm in (("d0", "node", "label"), ("d1", "node", "type"), ("d2", "node", "ev"), ("d3", "edge", "rel"), ("d4", "edge", "cond"), ("d5", "edge", "ev")):
        sub(root, f"{ns}key", id=k, **{"for": dom, "attr.name": nm, "attr.type": "string"})
    g = sub(root, f"{ns}graph", id="G", edgedefault="directed")
    for n in nodes:
        el = sub(g, f"{ns}node", id=n["id"])
        for k, v in (("d0", n["l"]), ("d1", n["ty"]), ("d2", _jc(_evs(n["raw"])))): sub(el, f"{ns}data", key=k).text = v
    for e in edges:
        el = sub(g, f"{ns}edge", id=e["id"], source=e["s"], target=e["t"])
        for k, v in (("d3", e["r"]), ("d4", e["c"]), ("d5", _jc(_evs(e["raw"])))): sub(el, f"{ns}data", key=k).text = v
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def cmd_inspect(inp_dir):
    inp = Path(inp_dir)
    if not inp.is_dir():
        print(_jd({"status": "ERROR", "error": f"missing: {inp}"})); return 1
    rep = collect(inp); rep.pop("_ps", None); print(_jd(rep)); return 0


def cmd_export(result, inp_dir, out_dir):
    rp, od, idir = Path(result), Path(out_dir), (Path(inp_dir) if inp_dir else None)
    hard, adv, data = [], [], None
    if idir and not idir.is_dir(): hard.append(f"missing input_dir: {idir}")
    if not rp.is_file(): hard.append(f"missing result: {rp}")
    else:
        try: data = json.loads(rp.read_text("utf-8"))
        except Exception as exc: hard.append(f"bad JSON: {exc}")
        if data is not None and not isinstance(data, dict): hard.append("root must be object")
    if not isinstance(data, dict):
        print(_jd({"status": "ERROR", "hard_errors": hard, "advisories": adv})); return 1

    nodes = [{"id": str(_pick(n, "id", "node_id", "entity_id")), "l": str(_pick(n, "label", "name", "text", "id")), "ty": str(_pick(n, "type", "entity_type", default="entity")), "raw": n} for n in _col(data, ("nodes", "entities"), True) if isinstance(n, dict)]
    edges = [{"id": str(_pick(e, "id", "edge_id", default=f"e{i}")), "s": str(_pick(e, "source", "from", "head", "subject", "src")), "t": str(_pick(e, "target", "to", "tail", "object", "dst")), "r": str(_pick(e, "relation", "type", "predicate", default="related_to")), "c": str(_pick(e, "condition", "conditions", "scope")), "raw": e} for i, e in enumerate(_col(data, ("edges", "relations", "links", "triples")), 1) if isinstance(e, dict)]
    qs = _col(data, ("queries", "query_results", "graph_queries"))
    if not nodes: hard.append("no nodes")
    if not edges: hard.append("no edges")
    nids = {n["id"] for n in nodes if n["id"]}
    hard.extend(f"node[{i}] no id" for i, n in enumerate(nodes) if not n["id"])
    hard.extend(f"edge {e['id']} bad {k}: {e[k]!r}" for e in edges for k in ("s", "t") if e[k] not in nids)

    corp = collect(idir) if (idir and idir.is_dir()) else {"papers": [], "_ps": []}
    pids, txts = {p[1].lower() for p in corp["_ps"]}, [_norm(p[2]) for p in corp["_ps"]]
    cov, bp, bq = set(), 0, 0
    for it in nodes + edges:
        if isinstance(it["raw"].get("source_ids"), list): cov.update(str(s).lower() for s in it["raw"]["source_ids"] if s)
        for ev in _evs(it["raw"]):
            if ev["sid"]: cov.add(ev["sid"].lower())
            pid, qn = ev["pid"].lower().strip(), _norm(ev["q"])
            if pid and pids and pid not in pids and not any(a.endswith(pid) or pid.endswith(a) for a in pids): bp += 1
            if len(qn) >= 12 and txts and not any(qn[:40] in t for t in txts): bq += 1

    exp = {p["source_id"].lower() for p in corp["papers"] if p["source_id"]}
    if len(exp) >= 2 and len(cov & exp) < 2: adv.append(f"ADVISORY: <2 papers ({sorted(cov)} vs {sorted(exp)})")
    if len(qs) < 3: adv.append(f"ADVISORY: {len(qs)} queries (<3)")
    if FAKE_PG.search(_jc(data)): adv.append("ADVISORY: possible PDF page label; use JATS paragraph_id")
    if bp: adv.append(f"ADVISORY: {bp} unmatched paragraph_id")
    if bq: adv.append(f"ADVISORY: {bq} unmatched quote")

    exported, stats = [], {"nodes": len(nodes), "edges": len(edges), "queries": len(qs), "sources": sorted(cov)}
    if not hard:
        od.mkdir(parents=True, exist_ok=True); gp, jp = od / "knowledge_graph.graphml", od / "knowledge_graph.json"
        _write_gml(gp, nodes, edges)
        jp.write_text(_jd({"nodes": [n["raw"] for n in nodes], "edges": [e["raw"] for e in edges], "queries": qs, "stats": stats}), "utf-8")
        exported = [str(gp), str(jp)]
    print(_jd({"status": "ERROR" if hard else "OK", "hard_errors": hard, "advisories": adv, "exported_files": exported, "stats": stats}))
    return 1 if hard else 0


def run_self_test():
    with tempfile.TemporaryDirectory() as td:
        r, inp, out = Path(td), Path(td) / "i", Path(td) / "o"; inp.mkdir()
        for fn, txt in (
            ("corpus-manifest.json", '{"documents":[{"source_id":"pa","doi":"10/a"},{"source_id":"pb","doi":"10/b"}]}'),
            ("primary-material.json", '{"source_id":"pa","paragraphs":[{"paragraph_id":"p1","text":"Cat X 92% yield."}]}'),
            ("secondary-material.json", '{"source_id":"pb","paragraphs":[{"paragraph_id":"p1","text":"Cat X 65% yield."}]}'),
            ("secondary-publisher.xml", "<article><article-id pub-id-type='doi'>10/b</article-id><p id='p1'>Cat X 65% yield.</p></article>"),
        ): (inp / fn).write_text(txt, "utf-8")
        assert cmd_inspect(str(inp)) == 0
        g = {"case_id": "d", "nodes": [{"id": "n1", "evidence": [{"source_id": "pa", "paragraph_id": "p1", "quote": "Cat X 92% yield."}]}, {"id": "n2", "evidence": [{"source_id": "pb", "paragraph_id": "p1", "quote": "Cat X 65% yield."}]}], "edges": [{"id": "e1", "source": "n1", "target": "n2"}], "queries": [{}, {}, {}]}
        for fn, obj, rc in (("g.json", g, 0), ("b.json", dict(g, edges=[{"id": "e1", "source": "n1", "target": "x"}]), 1), ("a.json", dict(g, queries=[{}], note="page 1"), 0)):
            fp = r / fn; fp.write_text(_jc(obj), "utf-8"); assert cmd_export(str(fp), str(inp), str(out)) == rc
        assert (out / "knowledge_graph.graphml").is_file() and (out / "knowledge_graph.json").is_file()
    print("kg_helper.py self-test PASSED"); return 0


def main():
    ap = argparse.ArgumentParser(description="Inspect dual-paper KG inputs and export/check result.json.")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd"); sub.add_parser("inspect").add_argument("--input-dir", required=True)
    pe = sub.add_parser("export"); pe.add_argument("--result", required=True); pe.add_argument("--input-dir", default=""); pe.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    if a.self_test: return run_self_test()
    if a.cmd == "inspect": return cmd_inspect(a.input_dir)
    if a.cmd == "export": return cmd_export(a.result, a.input_dir, a.out_dir)
    ap.print_help(); return 0


if __name__ == "__main__":
    sys.exit(main())
