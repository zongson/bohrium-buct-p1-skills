#!/usr/bin/env python3
"""Zero-dependency Source Material & Output Contract Profiler for Nanopublication Suite (vB)."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def _safe_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"_error": str(exc)}


def _extract_bib_and_anchors(text: str) -> dict[str, Any]:
    dois = list(dict.fromkeys(re.findall(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", text)))[:6]
    pmids = list(dict.fromkeys(re.findall(r"\bPMID[:\s]*(\d{6,9})\b", text, flags=re.I)))[:6]
    figs = list(dict.fromkeys(re.findall(r"\b(?:Fig(?:ure)?\.?\s*\d+[A-Za-z]?)\b", text)))[:12]
    tables = list(dict.fromkeys(re.findall(r"\b(?:Table\s*\d+[A-Za-z]?)\b", text)))[:12]
    return {
        "char_count": len(text),
        "dois": dois,
        "pmids": pmids,
        "figure_refs": figs,
        "table_refs": tables,
    }


def _profile_json(obj: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    anchors: list[str] = []
    if isinstance(obj, dict):
        for k in ("doi", "pmid", "pmcid", "title", "year", "journal", "source_id", "paper_id", "authors"):
            if k in obj:
                v = obj[k]
                meta[k] = v[:6] if isinstance(v, list) else (v if not isinstance(v, dict) else list(v.keys())[:6])

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for ak in ("paragraph_id", "para_id", "section_id", "id"):
                av = node.get(ak)
                if isinstance(av, str) and av.strip():
                    anchors.append(av.strip())
                    break
            for v in node.values():
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    _walk(item)

    _walk(obj)
    uniq = list(dict.fromkeys(anchors))
    return {"metadata": meta, "anchor_count": len(uniq), "sample_anchors": uniq[:12]}


def main() -> int:
    ap = argparse.ArgumentParser(description="Profile /input sources, bibliographic metadata, and output_contract.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("--out", help="Optional output JSON path")
    args = ap.parse_args()

    inp = Path(args.input_dir)
    if not inp.is_dir():
        print(json.dumps({"error": f"Input directory not found: {inp}"}, ensure_ascii=False))
        return 1

    out: dict[str, Any] = {
        "input_dir": str(inp),
        "files": [],
        "contract": {},
        "json_sources": {},
        "text_sources": {},
        "pdf_sources": [],
    }

    for p in sorted(f for f in inp.rglob("*") if f.is_file()):
        rel = str(p.relative_to(inp)).replace("\\", "/")
        ext = p.suffix.lower()
        out["files"].append({"path": rel, "size_bytes": p.stat().st_size, "ext": ext})
        if p.name == "case.json":
            cd = _safe_json(p)
            if isinstance(cd, dict):
                out["contract"] = {
                    "case_id": cd.get("case_id"),
                    "case_id_type": type(cd.get("case_id")).__name__,
                    "output_contract": cd.get("output_contract"),
                }
        elif ext == ".json":
            out["json_sources"][rel] = _profile_json(_safe_json(p))
        elif ext in (".txt", ".md", ".xml"):
            raw = p.read_text(encoding="utf-8-sig", errors="replace")
            out["text_sources"][rel] = _extract_bib_and_anchors(raw)
        elif ext == ".pdf":
            out["pdf_sources"].append(rel)

    rendered = json.dumps(out, ensure_ascii=False, indent=2)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
        print(f"Profiled {len(out['files'])} files -> {out_p}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
