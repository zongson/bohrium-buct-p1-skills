#!/usr/bin/env python3
"""Deterministic Cross-Paper Entity Disambiguation, Non-Merge Guard & Incremental Diff Analyzer.

Heuristic findings are emitted as ADVISORY with exit code 0.
Non-zero exit code is reserved strictly for missing/unreadable or invalid JSON input.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


def _norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def _acronym_of(s: str) -> str:
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", s or "")
    if len(words) < 2:
        return ""
    return "".join(w[0].upper() for w in words if w.lower() not in ("of", "the", "and", "in", "for", "on", "to", "a", "an"))


def _get_list(doc: dict[str, Any], names: tuple[str, ...]) -> list[dict[str, Any]]:
    for n in names:
        v = doc.get(n)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    for box_k in ("knowledge_graph", "graph", "kg", "result"):
        box = doc.get(box_k)
        if isinstance(box, dict):
            for n in names:
                v = box.get(n)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
    return []


def _node_sources(node: dict[str, Any]) -> list[str]:
    sids: set[str] = set()
    raw = node.get("source_ids") or node.get("sources") or []
    if isinstance(raw, list):
        for x in raw:
            if isinstance(x, str) and x.strip():
                sids.add(x.strip())
    for k in ("mentions", "evidence", "evidences", "provenance"):
        v = node.get(k)
        if isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    sid = item.get("source_id") or item.get("paper_id")
                    if isinstance(sid, str) and sid.strip():
                        sids.add(sid.strip())
    if isinstance(node.get("source_id"), str) and node["source_id"].strip():
        sids.add(node["source_id"].strip())
    return sorted(sids)


def analyze_alignment_and_diff(doc: dict[str, Any]) -> dict[str, Any]:
    nodes = _get_list(doc, ("nodes", "entities", "vertices"))
    edges = _get_list(doc, ("edges", "relations", "relationships", "links"))
    non_merges = _get_list(doc, ("non_merges", "entity_conflicts", "unmerged_candidates", "do_not_merge"))

    by_norm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_acronym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_sources: set[str] = set()

    node_records: list[dict[str, Any]] = []
    for idx, n in enumerate(nodes):
        nid = str(n.get("id") or n.get("node_id") or f"n_{idx}")
        label = str(n.get("canonical_name") or n.get("name") or n.get("label") or nid)
        etype = str(n.get("entity_type") or n.get("type") or "entity")
        aliases = [str(a) for a in (n.get("aliases") or []) if isinstance(a, str)]
        sids = _node_sources(n)
        all_sources.update(sids)
        rec = {"id": nid, "label": label, "entity_type": etype, "aliases": aliases, "source_ids": sids}
        node_records.append(rec)

        for surf in [label] + aliases:
            nk = _norm_key(surf)
            if len(nk) >= 3:
                by_norm[nk].append(rec)
            acr = _acronym_of(surf)
            if len(acr) >= 2:
                by_acronym[acr].append(rec)
            if surf.isupper() and 2 <= len(surf) <= 8:
                by_acronym[surf].append(rec)

    advisories: list[str] = []
    duplicate_candidates: list[dict[str, Any]] = []
    for nk, grp in by_norm.items():
        uniq_ids = list(dict.fromkeys(g["id"] for g in grp))
        if len(uniq_ids) >= 2:
            duplicate_candidates.append({
                "norm_key": nk,
                "node_ids": uniq_ids,
                "labels": [g["label"] for g in grp[:4]],
                "sources": sorted({s for g in grp for s in g["source_ids"]}),
            })

    acronym_candidates: list[dict[str, Any]] = []
    for acr, grp in by_acronym.items():
        uniq_ids = list(dict.fromkeys(g["id"] for g in grp))
        if len(uniq_ids) >= 2:
            acronym_candidates.append({
                "acronym": acr,
                "node_ids": uniq_ids,
                "labels": list(dict.fromkeys(g["label"] for g in grp))[:4],
            })

    if duplicate_candidates:
        advisories.append(
            f"ADVISORY: Detected {len(duplicate_candidates)} normalized-surface duplicate node pair(s); verify whether they should be merged or documented in non_merges."
        )
    if acronym_candidates:
        advisories.append(
            f"ADVISORY: Detected {len(acronym_candidates)} acronym/expansion candidate group(s); confirm alignment or homonym conflict."
        )

    # Incremental update view: treat lexicographically first source as baseline, subsequent sources as incremental additions
    sorted_sources = sorted(all_sources)
    baseline_src = sorted_sources[0] if sorted_sources else None
    added_srcs = sorted_sources[1:] if len(sorted_sources) > 1 else []

    baseline_only = [r["id"] for r in node_records if baseline_src and r["source_ids"] == [baseline_src]]
    merged_cross = [r["id"] for r in node_records if len(r["source_ids"]) >= 2]
    incremental_only = [r["id"] for r in node_records if added_srcs and set(r["source_ids"]).issubset(set(added_srcs))]

    # Condition-aware non-merge guard: check if merged method/material nodes have condition-scoped edges
    merged_method_material = [
        r for r in node_records
        if len(r["source_ids"]) >= 2 and r["entity_type"].lower() in ("method", "material", "dataset", "model")
    ]
    unscoped_edges = 0
    for e in edges:
        if not (e.get("conditions") or e.get("condition") or e.get("scope")):
            unscoped_edges += 1
    if merged_method_material and not non_merges:
        advisories.append(
            f"ADVISORY: {len(merged_method_material)} method/material node(s) span multiple papers but non_merges is empty; document why experimental instances/conditions are not collapsed."
        )
    if unscoped_edges > 0 and len(edges) > 0:
        advisories.append(
            f"ADVISORY: {unscoped_edges}/{len(edges)} edge(s) omit explicit 'conditions' field; verify applicability scope is captured."
        )

    return {
        "status": "ADVISORY_COMPLETE",
        "sources_detected": sorted_sources,
        "incremental_diff": {
            "baseline_source": baseline_src,
            "incremental_sources": added_srcs,
            "baseline_only_nodes": len(baseline_only),
            "cross_paper_merged_nodes": len(merged_cross),
            "incremental_added_nodes": len(incremental_only),
            "non_merge_records": len(non_merges),
            "merged_node_ids": merged_cross[:20],
        },
        "duplicate_candidates": duplicate_candidates[:15],
        "acronym_candidates": acronym_candidates[:15],
        "advisory_count": len(advisories),
        "advisories": advisories,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyze cross-paper entity alignment, non-merge guards, and incremental diff.")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--out", help="Optional path to write incremental diff JSON")
    args = ap.parse_args()

    res_p = Path(args.result_json)
    if not res_p.exists():
        print(json.dumps({"error": f"File not found: {res_p}"}, ensure_ascii=False))
        return 1
    try:
        doc = json.loads(res_p.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(json.dumps({"error": f"Invalid JSON: {exc}"}, ensure_ascii=False))
        return 1
    if not isinstance(doc, dict):
        print(json.dumps({"error": "Root JSON must be an object"}, ensure_ascii=False))
        return 1

    report = analyze_alignment_and_diff(doc)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote incremental alignment diff -> {out_p} (advisories={report['advisory_count']})")
        for adv in report["advisories"]:
            print(adv)
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
