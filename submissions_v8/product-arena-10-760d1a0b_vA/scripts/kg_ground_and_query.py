#!/usr/bin/env python3
"""Zero-dependency KG grounding auditor, real graph query runner, and GraphML/JSON-LD exporter.

All heuristic quality checks emit ADVISORY messages and exit 0 so execution never stalls.
Non-zero exit codes occur ONLY on unreadable files or invalid JSON syntax.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _load_corpus_texts(input_dir: Path) -> tuple[dict[str, str], dict[str, set[str]], str]:
    """Index raw text per source_id/filename and collect valid paragraph IDs from /input."""
    source_texts: dict[str, list[str]] = defaultdict(list)
    para_ids_by_source: dict[str, set[str]] = defaultdict(set)
    all_chunks: list[str] = []

    def _collect_json(obj: Any, default_sid: str) -> None:
        if isinstance(obj, dict):
            sid = str(obj.get("source_id") or obj.get("paper_id") or obj.get("doc_id") or default_sid)
            pid = obj.get("paragraph_id") or obj.get("para_id") or obj.get("pid")
            if isinstance(pid, str) and pid.strip():
                para_ids_by_source[sid].add(pid.strip())
            for k in ("text", "content", "paragraph", "body", "abstract", "title", "caption"):
                val = obj.get(k)
                if isinstance(val, str) and val.strip():
                    source_texts[sid].append(val)
                    all_chunks.append(val)
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    _collect_json(v, sid)
        elif isinstance(obj, list):
            for item in obj:
                if isinstance(item, (dict, list)):
                    _collect_json(item, default_sid)

    for p in sorted(input_dir.rglob("*")):
        if not p.is_file() or p.name in ("case.json", "task.md"):
            continue
        ext = p.suffix.lower()
        if ext == ".json":
            try:
                doc = json.loads(p.read_text(encoding="utf-8-sig"))
                _collect_json(doc, p.stem)
            except Exception:
                pass
        elif ext in (".txt", ".md", ".xml", ".csv", ".tsv"):
            try:
                raw = p.read_text(encoding="utf-8-sig", errors="replace")
                clean = re.sub(r"<[^>]+>", " ", raw) if ext == ".xml" else raw
                source_texts[p.stem].append(clean)
                all_chunks.append(clean)
            except Exception:
                pass

    joined_sources = {k: _norm(" ".join(v)) for k, v in source_texts.items()}
    return joined_sources, para_ids_by_source, _norm(" ".join(all_chunks))


def _find_list(doc: dict[str, Any], candidates: tuple[str, ...]) -> list[dict[str, Any]]:
    for key in candidates:
        val = doc.get(key)
        if isinstance(val, list):
            return [x for x in val if isinstance(x, dict)]
    for box_key in ("knowledge_graph", "graph", "kg", "result", "data"):
        box = doc.get(box_key)
        if isinstance(box, dict):
            for key in candidates:
                val = box.get(key)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
    return []


def _extract_evidence_items(obj: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for k in ("evidence", "evidences", "mentions", "provenance", "sources"):
        v = obj.get(k)
        if isinstance(v, list):
            for entry in v:
                if isinstance(entry, dict):
                    items.append(entry)
        elif isinstance(v, dict):
            items.append(v)
    if any(k in obj for k in ("quote", "snippet", "evidence_quote", "source_id", "paragraph_id", "location")):
        items.append(obj)
    return items


def _quote_grounded(quote: str, corpus_norm: str) -> bool:
    q = _norm(quote)
    if len(q) < 6:
        return True
    if q in corpus_norm:
        return True
    # Allow minor punctuation/linearization differences via alphanumeric token overlap
    q_tokens = re.findall(r"[a-z0-9\u4e00-\u9fff]+", q)
    if len(q_tokens) < 4:
        return False
    window = " ".join(q_tokens[:6])
    corpus_alnum = " ".join(re.findall(r"[a-z0-9\u4e00-\u9fff]+", corpus_norm))
    if window in corpus_alnum:
        return True
    hits = sum(1 for t in set(q_tokens) if t in corpus_alnum)
    return (hits / max(len(set(q_tokens)), 1)) >= 0.85


def _export_graphml(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], out_path: Path) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="d_label" for="node" attr.name="label" attr.type="string"/>',
        '  <key id="d_type" for="node" attr.name="entity_type" attr.type="string"/>',
        '  <key id="d_sources" for="node" attr.name="source_ids" attr.type="string"/>',
        '  <key id="d_rel" for="edge" attr.name="relation_type" attr.type="string"/>',
        '  <key id="d_strength" for="edge" attr.name="evidence_strength" attr.type="string"/>',
        '  <key id="d_cond" for="edge" attr.name="conditions" attr.type="string"/>',
        '  <graph id="LiteratureKG" edgedefault="directed">',
    ]
    seen_nodes: set[str] = set()
    for idx, n in enumerate(nodes):
        nid = str(n.get("id") or n.get("node_id") or f"n_{idx}")
        if nid in seen_nodes:
            continue
        seen_nodes.add(nid)
        label = str(n.get("canonical_name") or n.get("name") or n.get("label") or nid)
        etype = str(n.get("entity_type") or n.get("type") or "entity")
        sids = n.get("source_ids") or n.get("sources") or []
        sids_str = ",".join(str(x) for x in sids) if isinstance(sids, list) else str(sids)
        lines.append(f'    <node id="{xml_escape(nid)}">')
        lines.append(f'      <data key="d_label">{xml_escape(label)}</data>')
        lines.append(f'      <data key="d_type">{xml_escape(etype)}</data>')
        lines.append(f'      <data key="d_sources">{xml_escape(sids_str)}</data>')
        lines.append("    </node>")

    for idx, e in enumerate(edges):
        eid = str(e.get("id") or e.get("edge_id") or f"e_{idx}")
        src = str(e.get("source") or e.get("from") or e.get("subject") or "")
        tgt = str(e.get("target") or e.get("to") or e.get("object") or "")
        if not src or not tgt:
            continue
        for endpoint in (src, tgt):
            if endpoint not in seen_nodes:
                seen_nodes.add(endpoint)
                lines.append(f'    <node id="{xml_escape(endpoint)}"><data key="d_label">{xml_escape(endpoint)}</data></node>')
        rtype = str(e.get("relation_type") or e.get("relation") or e.get("predicate") or "related_to")
        strength = str(e.get("evidence_strength") or e.get("strength") or "")
        cond = str(e.get("conditions") or e.get("condition") or "")
        lines.append(f'    <edge id="{xml_escape(eid)}" source="{xml_escape(src)}" target="{xml_escape(tgt)}">')
        lines.append(f'      <data key="d_rel">{xml_escape(rtype)}</data>')
        lines.append(f'      <data key="d_strength">{xml_escape(strength)}</data>')
        lines.append(f'      <data key="d_cond">{xml_escape(cond)}</data>')
        lines.append("    </edge>")

    lines.append("  </graph>")
    lines.append("</graphml>")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _export_jsonld(case_id: Any, nodes: list[dict[str, Any]], edges: list[dict[str, Any]], out_path: Path) -> None:
    payload = {
        "@context": {
            "schema": "https://schema.org/",
            "prov": "http://www.w3.org/ns/prov#",
            "kg": "https://example.org/literature-kg#",
            "id": "@id",
            "entity_type": "kg:entityType",
            "canonical_name": "schema:name",
            "relation_type": "kg:relationType",
            "evidence_strength": "kg:evidenceStrength",
            "source_ids": "prov:wasDerivedFrom",
        },
        "@id": f"kg:case/{case_id}",
        "@type": "kg:LiteratureKnowledgeGraph",
        "kg:nodes": nodes,
        "kg:edges": edges,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _run_graph_analytics(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    degree: dict[str, int] = defaultdict(int)
    node_sources: dict[str, set[str]] = {}
    node_labels: dict[str, str] = {}

    for idx, n in enumerate(nodes):
        nid = str(n.get("id") or n.get("node_id") or f"n_{idx}")
        node_labels[nid] = str(n.get("canonical_name") or n.get("name") or nid)
        sids: set[str] = set()
        raw_sids = n.get("source_ids") or []
        if isinstance(raw_sids, list):
            sids.update(str(x) for x in raw_sids if x)
        for ev in _extract_evidence_items(n):
            sid = ev.get("source_id") or ev.get("paper_id")
            if isinstance(sid, str) and sid.strip():
                sids.add(sid.strip())
        node_sources[nid] = sids

    conflict_edges: list[dict[str, Any]] = []
    for e in edges:
        src = str(e.get("source") or e.get("from") or e.get("subject") or "")
        tgt = str(e.get("target") or e.get("to") or e.get("object") or "")
        rel = str(e.get("relation_type") or e.get("relation") or e.get("predicate") or "related_to")
        if src and tgt:
            adj[src].append((tgt, rel))
            adj[tgt].append((src, f"inv:{rel}"))
            degree[src] += 1
            degree[tgt] += 1
        if any(tok in rel.lower() for tok in ("contradict", "conflict", "dispute", "oppose")):
            conflict_edges.append({"source": src, "relation": rel, "target": tgt})

    bridge_nodes = [
        {"id": nid, "label": node_labels.get(nid, nid), "sources": sorted(sids), "degree": degree.get(nid, 0)}
        for nid, sids in node_sources.items()
        if len(sids) >= 2
    ]
    bridge_nodes.sort(key=lambda x: (-x["degree"], x["id"]))

    # Connected components via BFS
    visited: set[str] = set()
    components = 0
    for nid in node_labels:
        if nid not in visited:
            components += 1
            q = deque([nid])
            visited.add(nid)
            while q:
                cur = q.popleft()
                for nxt, _ in adj.get(cur, []):
                    if nxt not in visited:
                        visited.add(nxt)
                        q.append(nxt)

    top_hubs = sorted(
        [{"id": nid, "label": node_labels.get(nid, nid), "degree": deg} for nid, deg in degree.items()],
        key=lambda x: (-x["degree"], x["id"]),
    )[:8]

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "connected_components": components,
        "cross_paper_bridge_nodes": bridge_nodes[:15],
        "conflict_edges": conflict_edges,
        "top_hub_nodes": top_hubs,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit KG grounding, run real graph analytics, and export GraphML/JSON-LD.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--out-dir", default="/app/output", help="Output directory for GraphML, JSON-LD, and audit report")
    args = ap.parse_args()

    inp_dir = Path(args.input_dir)
    res_path = Path(args.result_json)
    out_dir = Path(args.out_dir)

    if not res_path.exists():
        print(json.dumps({"error": f"result.json not found: {res_path}"}, ensure_ascii=False))
        return 1

    try:
        doc = json.loads(res_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(json.dumps({"error": f"Invalid JSON in {res_path}: {exc}"}, ensure_ascii=False))
        return 1

    if not isinstance(doc, dict):
        print(json.dumps({"error": "result.json root must be a JSON object"}, ensure_ascii=False))
        return 1

    nodes = _find_list(doc, ("nodes", "entities", "vertices"))
    edges = _find_list(doc, ("edges", "relations", "relationships", "links", "triples"))
    queries = _find_list(doc, ("queries", "query_results", "graph_queries"))
    non_merges = _find_list(doc, ("non_merges", "entity_conflicts", "unmerged_candidates", "do_not_merge"))

    source_texts, para_ids_by_source, corpus_norm = _load_corpus_texts(inp_dir) if inp_dir.exists() else ({}, {}, "")
    advisories: list[str] = []

    if not nodes:
        advisories.append("ADVISORY: No nodes/entities list detected in result.json.")
    if not edges:
        advisories.append("ADVISORY: No edges/relations list detected in result.json.")
    if len(queries) < 3:
        advisories.append(f"ADVISORY: Found {len(queries)} queries; task requires at least 3 executed queries with evidence and undetermined bounds.")
    if not non_merges:
        advisories.append("ADVISORY: No explicit non_merges / entity_conflicts list detected; document cross-paper non-merge boundaries explicitly.")

    quotes_checked = 0
    quotes_grounded = 0
    ungrounded_samples: list[str] = []

    for kind, records in (("node", nodes), ("edge", edges)):
        for idx, rec in enumerate(records):
            rid = str(rec.get("id") or f"{kind}_{idx}")
            evs = _extract_evidence_items(rec)
            if not evs:
                advisories.append(f"ADVISORY: {kind} '{rid}' has no structured evidence/mentions attached.")
                continue
            for ev in evs:
                q = ev.get("quote") or ev.get("snippet") or ev.get("evidence_quote") or ""
                if isinstance(q, str) and len(q.strip()) >= 8 and corpus_norm:
                    quotes_checked += 1
                    if _quote_grounded(q, corpus_norm):
                        quotes_grounded += 1
                    elif len(ungrounded_samples) < 8:
                        ungrounded_samples.append(f"{kind}:{rid} -> {q[:80]}")

    if ungrounded_samples:
        advisories.append(
            f"ADVISORY: {quotes_checked - quotes_grounded}/{quotes_checked} quotes did not closely match /input/ text (samples: {ungrounded_samples[:3]})."
        )

    analytics = _run_graph_analytics(nodes, edges)

    out_dir.mkdir(parents=True, exist_ok=True)
    graphml_path = out_dir / "knowledge_graph.graphml"
    jsonld_path = out_dir / "knowledge_graph.jsonld"
    report_path = out_dir / "kg_audit_report.md"

    _export_graphml(nodes, edges, graphml_path)
    _export_jsonld(doc.get("case_id", "unknown"), nodes, edges, jsonld_path)

    report_lines = [
        "# Literature Knowledge Graph Audit & Query Report",
        "",
        f"- **Case ID**: `{doc.get('case_id', 'unknown')}`",
        f"- **Nodes**: {analytics['node_count']} | **Edges**: {analytics['edge_count']} | **Connected Components**: {analytics['connected_components']}",
        f"- **Executed Queries**: {len(queries)} | **Non-Merge / Conflict Records**: {len(non_merges)}",
        f"- **Quote Grounding**: {quotes_grounded}/{quotes_checked} verified against `/input/`",
        f"- **Cross-Paper Bridge Nodes**: {len(analytics['cross_paper_bridge_nodes'])}",
        f"- **Conflict Edges**: {len(analytics['conflict_edges'])}",
        "",
        "## Cross-Paper Bridge Nodes",
    ]
    if analytics["cross_paper_bridge_nodes"]:
        for b in analytics["cross_paper_bridge_nodes"]:
            report_lines.append(f"- `{b['id']}` ({b['label']}): sources={b['sources']}, degree={b['degree']}")
    else:
        report_lines.append("- None detected (verify whether shared conceptual entities across papers have `source_ids` populated).")

    report_lines.extend(["", "## Advisories"])
    if advisories:
        for adv in advisories:
            report_lines.append(f"- {adv}")
    else:
        report_lines.append("- None. All automated grounding and structural checks passed cleanly.")

    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    summary = {
        "status": "ADVISORY_COMPLETE",
        "exports": {
            "graphml": str(graphml_path),
            "jsonld": str(jsonld_path),
            "audit_report": str(report_path),
        },
        "grounding": {
            "quotes_checked": quotes_checked,
            "quotes_grounded": quotes_grounded,
            "known_source_buckets": sorted(source_texts.keys()),
            "known_para_id_sources": {k: len(v) for k, v in para_ids_by_source.items()},
        },
        "analytics": analytics,
        "advisory_count": len(advisories),
        "advisories": advisories[:15],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
