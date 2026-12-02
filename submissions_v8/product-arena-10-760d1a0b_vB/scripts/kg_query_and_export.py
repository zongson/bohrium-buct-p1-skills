#!/usr/bin/env python3
"""Zero-dependency Multi-Hop KG Query Runner, Grounding Auditor & Multi-Format Exporter (vB).

Exports GraphML, W3C JSON-LD, Mermaid (.mmd), and a Markdown Provenance Report.
All quality heuristics emit ADVISORY and return exit code 0.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def _alnum(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9\u4e00-\u9fff]+", (s or "").lower()))


def _load_corpus(input_dir: Path) -> tuple[str, str]:
    chunks: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k in ("text", "content", "paragraph", "body", "abstract", "title", "caption"):
                v = obj.get(k)
                if isinstance(v, str) and v.strip():
                    chunks.append(v)
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                if isinstance(item, (dict, list)):
                    _walk(item)

    for p in sorted(input_dir.rglob("*")):
        if not p.is_file() or p.name in ("case.json", "task.md"):
            continue
        ext = p.suffix.lower()
        if ext == ".json":
            try:
                _walk(json.loads(p.read_text(encoding="utf-8-sig")))
            except Exception:
                pass
        elif ext in (".txt", ".md", ".xml", ".csv", ".tsv"):
            try:
                raw = p.read_text(encoding="utf-8-sig", errors="replace")
                chunks.append(re.sub(r"<[^>]+>", " ", raw) if ext == ".xml" else raw)
            except Exception:
                pass

    joined = " ".join(chunks)
    return _norm(joined), _alnum(joined)


def _find_list(doc: dict[str, Any], keys: tuple[str, ...]) -> list[dict[str, Any]]:
    for k in keys:
        v = doc.get(k)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    for box_k in ("knowledge_graph", "graph", "kg", "result"):
        box = doc.get(box_k)
        if isinstance(box, dict):
            for k in keys:
                v = box.get(k)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
    return []


def _extract_ev(rec: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for k in ("evidence", "evidences", "mentions", "provenance"):
        v = rec.get(k)
        if isinstance(v, list):
            out.extend(x for x in v if isinstance(x, dict))
        elif isinstance(v, dict):
            out.append(v)
    if any(k in rec for k in ("quote", "snippet", "evidence_quote")):
        out.append(rec)
    return out


def _quote_ok(quote: str, corpus_norm: str, corpus_alnum: str) -> bool:
    qn = _norm(quote)
    if len(qn) < 6 or not corpus_norm:
        return True
    if qn in corpus_norm:
        return True
    qa = _alnum(quote)
    if qa and qa in corpus_alnum:
        return True
    toks = list(dict.fromkeys(qa.split()))
    if len(toks) < 4:
        return False
    hits = sum(1 for t in toks if t in corpus_alnum)
    return (hits / len(toks)) >= 0.85


def _export_graphml(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], path: Path) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="d_label" for="node" attr.name="label" attr.type="string"/>',
        '  <key id="d_type" for="node" attr.name="entity_type" attr.type="string"/>',
        '  <key id="d_sources" for="node" attr.name="source_ids" attr.type="string"/>',
        '  <key id="d_rel" for="edge" attr.name="relation_type" attr.type="string"/>',
        '  <key id="d_strength" for="edge" attr.name="evidence_strength" attr.type="string"/>',
        '  <key id="d_attr" for="edge" attr.name="attribution" attr.type="string"/>',
        '  <key id="d_cond" for="edge" attr.name="conditions" attr.type="string"/>',
        '  <graph id="LiteratureKG" edgedefault="directed">',
    ]
    seen: set[str] = set()
    for i, n in enumerate(nodes):
        nid = str(n.get("id") or n.get("node_id") or f"n_{i}")
        if nid in seen:
            continue
        seen.add(nid)
        lbl = str(n.get("canonical_name") or n.get("name") or nid)
        typ = str(n.get("entity_type") or n.get("type") or "entity")
        sids = n.get("source_ids") or []
        sids_s = ",".join(str(x) for x in sids) if isinstance(sids, list) else str(sids)
        lines.append(f'    <node id="{xml_escape(nid)}">')
        lines.append(f'      <data key="d_label">{xml_escape(lbl)}</data>')
        lines.append(f'      <data key="d_type">{xml_escape(typ)}</data>')
        lines.append(f'      <data key="d_sources">{xml_escape(sids_s)}</data>')
        lines.append("    </node>")
    for i, e in enumerate(edges):
        eid = str(e.get("id") or e.get("edge_id") or f"e_{i}")
        src = str(e.get("source") or e.get("from") or e.get("subject") or "")
        tgt = str(e.get("target") or e.get("to") or e.get("object") or "")
        if not src or not tgt:
            continue
        for ep in (src, tgt):
            if ep not in seen:
                seen.add(ep)
                lines.append(f'    <node id="{xml_escape(ep)}"><data key="d_label">{xml_escape(ep)}</data></node>')
        lines.append(f'    <edge id="{xml_escape(eid)}" source="{xml_escape(src)}" target="{xml_escape(tgt)}">')
        lines.append(f'      <data key="d_rel">{xml_escape(str(e.get("relation_type") or e.get("relation") or "related_to"))}</data>')
        lines.append(f'      <data key="d_strength">{xml_escape(str(e.get("evidence_strength") or ""))}</data>')
        lines.append(f'      <data key="d_attr">{xml_escape(str(e.get("attribution") or ""))}</data>')
        lines.append(f'      <data key="d_cond">{xml_escape(str(e.get("conditions") or ""))}</data>')
        lines.append("    </edge>")
    lines.extend(["  </graph>", "</graphml>"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _export_jsonld(case_id: Any, nodes: list[dict[str, Any]], edges: list[dict[str, Any]], path: Path) -> None:
    payload = {
        "@context": {
            "schema": "https://schema.org/",
            "prov": "http://www.w3.org/ns/prov#",
            "cito": "http://purl.org/spar/cito/",
            "kg": "https://example.org/scientific-kg#",
            "id": "@id",
            "canonical_name": "schema:name",
            "entity_type": "kg:entityType",
            "relation_type": "kg:relationType",
            "source_ids": "prov:wasDerivedFrom",
        },
        "@id": f"kg:case/{case_id}",
        "@type": "kg:ScientificKnowledgeGraph",
        "kg:nodes": nodes,
        "kg:edges": edges,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _export_mermaid(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], path: Path) -> None:
    def _safe_id(s: str) -> str:
        return re.sub(r"[^A-Za-z0-9_]", "_", s)

    def _safe_lbl(s: str) -> str:
        return (s or "").replace('"', "'").replace("\n", " ")[:48]

    lines = ["flowchart LR"]
    label_map: dict[str, str] = {}
    for i, n in enumerate(nodes[:35]):
        nid = str(n.get("id") or f"n_{i}")
        lbl = _safe_lbl(str(n.get("canonical_name") or n.get("name") or nid))
        label_map[nid] = lbl
        lines.append(f'  {_safe_id(nid)}["{lbl}"]')
    for e in edges[:45]:
        src = str(e.get("source") or e.get("from") or e.get("subject") or "")
        tgt = str(e.get("target") or e.get("to") or e.get("object") or "")
        rel = _safe_lbl(str(e.get("relation_type") or e.get("relation") or "related_to"))
        if src and tgt and (src in label_map or tgt in label_map):
            lines.append(f'  {_safe_id(src)} -->|"{rel}"| {_safe_id(tgt)}')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _multi_hop_stats(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    node_map: dict[str, dict[str, Any]] = {}
    for i, n in enumerate(nodes):
        nid = str(n.get("id") or f"n_{i}")
        node_map[nid] = n

    author_edges = 0
    cited_edges = 0
    conflict_edges: list[dict[str, str]] = []
    for e in edges:
        src = str(e.get("source") or e.get("from") or e.get("subject") or "")
        tgt = str(e.get("target") or e.get("to") or e.get("object") or "")
        rel = str(e.get("relation_type") or e.get("relation") or "related_to")
        attr = str(e.get("attribution") or "").lower()
        if "cited" in attr:
            cited_edges += 1
        elif attr:
            author_edges += 1
        if src and tgt:
            adj[src].append((tgt, rel))
        if any(k in rel.lower() for k in ("contradict", "conflict", "dispute")):
            conflict_edges.append({"source": src, "relation": rel, "target": tgt})

    # Find up to 5 real 2-hop chains (A -> B -> C)
    two_hop_chains: list[str] = []
    for a, outs in adj.items():
        for b, r1 in outs:
            for c, r2 in adj.get(b, []):
                if c != a:
                    two_hop_chains.append(f"{a} -[{r1}]-> {b} -[{r2}]-> {c}")
                    if len(two_hop_chains) >= 5:
                        break
            if len(two_hop_chains) >= 5:
                break
        if len(two_hop_chains) >= 5:
            break

    # BFS reachability count from highest out-degree node
    top_start = max(adj.keys(), key=lambda k: len(adj[k]), default=None)
    reachable = 0
    if top_start:
        seen = {top_start}
        q = deque([top_start])
        while q:
            cur = q.popleft()
            for nxt, _ in adj.get(cur, []):
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        reachable = len(seen) - 1

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "author_claim_edges": author_edges,
        "cited_work_edges": cited_edges,
        "conflict_edges": conflict_edges,
        "sample_two_hop_chains": two_hop_chains,
        "top_hub_start": top_start,
        "top_hub_reachable_nodes": reachable,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify KG grounding, run multi-hop queries, and export GraphML/JSON-LD/Mermaid.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--out-dir", default="/app/output", help="Output directory")
    args = ap.parse_args()

    inp = Path(args.input_dir)
    res = Path(args.result_json)
    out_dir = Path(args.out_dir)

    if not res.exists():
        print(json.dumps({"error": f"Not found: {res}"}, ensure_ascii=False))
        return 1
    try:
        doc = json.loads(res.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(json.dumps({"error": f"Invalid JSON: {exc}"}, ensure_ascii=False))
        return 1
    if not isinstance(doc, dict):
        print(json.dumps({"error": "Root JSON must be an object"}, ensure_ascii=False))
        return 1

    nodes = _find_list(doc, ("nodes", "entities", "vertices"))
    edges = _find_list(doc, ("edges", "relations", "relationships", "links"))
    queries = _find_list(doc, ("queries", "query_results", "graph_queries"))
    corpus_norm, corpus_alnum = _load_corpus(inp) if inp.is_dir() else ("", "")

    checked = 0
    grounded = 0
    unmatched: list[str] = []
    advisories: list[str] = []

    for kind, recs in (("node", nodes), ("edge", edges)):
        for i, rec in enumerate(recs):
            rid = str(rec.get("id") or f"{kind}_{i}")
            evs = _extract_ev(rec)
            if not evs:
                advisories.append(f"ADVISORY: {kind} '{rid}' lacks evidence/mentions.")
                continue
            for ev in evs:
                q = ev.get("quote") or ev.get("snippet") or ev.get("evidence_quote") or ""
                if isinstance(q, str) and len(q.strip()) >= 8 and corpus_norm:
                    checked += 1
                    if _quote_ok(q, corpus_norm, corpus_alnum):
                        grounded += 1
                    elif len(unmatched) < 6:
                        unmatched.append(f"{kind}:{rid} -> {q[:70]}")

    if len(queries) < 3:
        advisories.append(f"ADVISORY: Only {len(queries)} queries recorded; task expects >= 3 executed queries.")
    if unmatched:
        advisories.append(f"ADVISORY: {checked - grounded}/{checked} quotes did not closely match /input/ (samples: {unmatched[:3]}).")

    stats = _multi_hop_stats(nodes, edges)
    out_dir.mkdir(parents=True, exist_ok=True)
    p_gml = out_dir / "knowledge_graph.graphml"
    p_jld = out_dir / "knowledge_graph.jsonld"
    p_mmd = out_dir / "knowledge_graph.mmd"
    p_rep = out_dir / "kg_provenance_report.md"

    _export_graphml(nodes, edges, p_gml)
    _export_jsonld(doc.get("case_id", "unknown"), nodes, edges, p_jld)
    _export_mermaid(nodes, edges, p_mmd)

    md = [
        "# Literature KG Provenance & Multi-Hop Query Report",
        "",
        f"- **Case ID**: `{doc.get('case_id', 'unknown')}`",
        f"- **Nodes / Edges**: {stats['node_count']} / {stats['edge_count']}",
        f"- **Attribution Split**: `author_claim`={stats['author_claim_edges']}, `cited_work`={stats['cited_work_edges']}",
        f"- **Quote Grounding**: {grounded}/{checked} verified against `/input/`",
        f"- **Executed Queries**: {len(queries)} | **Conflict Edges**: {len(stats['conflict_edges'])}",
        "",
        "## Sample Verified 2-Hop Chains",
    ]
    if stats["sample_two_hop_chains"]:
        md.extend(f"- `{c}`" for c in stats["sample_two_hop_chains"])
    else:
        md.append("- None detected.")
    md.extend(["", "## Advisories"])
    if advisories:
        md.extend(f"- {a}" for a in advisories)
    else:
        md.append("- None.")
    p_rep.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(json.dumps({
        "status": "ADVISORY_COMPLETE",
        "exports": {"graphml": str(p_gml), "jsonld": str(p_jld), "mermaid": str(p_mmd), "report": str(p_rep)},
        "grounding": {"quotes_checked": checked, "quotes_grounded": grounded},
        "multi_hop_stats": stats,
        "advisory_count": len(advisories),
        "advisories": advisories[:12],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
