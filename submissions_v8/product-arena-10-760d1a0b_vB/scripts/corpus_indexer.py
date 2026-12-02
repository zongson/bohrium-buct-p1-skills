#!/usr/bin/env python3
"""Zero-dependency Corpus, JATS Paragraph & XML Formula Indexer for Literature KG (vB)."""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _safe_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"_error": str(exc)}


def _extract_xml_details(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"file": path.name, "paragraphs_with_id": 0, "formula_snippets": []}
    try:
        root = ET.parse(path).getroot()
        p_ids: list[str] = []
        formulas: list[dict[str, str]] = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            eid = elem.attrib.get("id", "")
            if tag == "p" and eid:
                p_ids.append(eid)
            if tag in ("inline-formula", "disp-formula") and len(formulas) < 25:
                txt = re.sub(r"\s+", " ", "".join(elem.itertext())).strip()
                if txt:
                    formulas.append({"tag": tag, "id": eid, "text": txt[:140]})
        out["paragraphs_with_id"] = len(p_ids)
        out["sample_p_ids"] = p_ids[:10]
        out["formula_snippets"] = formulas
    except Exception as exc:
        out["xml_warning"] = str(exc)
    return out


def _index_json_material(obj: Any) -> dict[str, Any]:
    para_ids: list[str] = []
    source_ids: set[str] = set()
    sections: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for sk in ("source_id", "paper_id", "doc_id"):
                sv = node.get(sk)
                if isinstance(sv, str) and sv.strip():
                    source_ids.add(sv.strip())
            for pk in ("paragraph_id", "para_id", "pid"):
                pv = node.get(pk)
                if isinstance(pv, str) and pv.strip():
                    para_ids.append(pv.strip())
            sec = node.get("section") or node.get("section_title")
            if isinstance(sec, str) and sec.strip():
                sections.add(sec.strip()[:80])
            for v in node.values():
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    _walk(item)

    _walk(obj)
    uniq_pids = list(dict.fromkeys(para_ids))
    meta: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k in ("source_id", "paper_id", "doi", "title", "year", "license"):
            if k in obj and not isinstance(obj[k], (dict, list)):
                meta[k] = obj[k]
    return {
        "meta": meta,
        "source_ids": sorted(source_ids),
        "paragraph_count": len(uniq_pids),
        "sample_paragraph_ids": uniq_pids[:10],
        "sections_preview": sorted(sections)[:15],
    }


def _extract_contract(case_doc: Any) -> dict[str, Any]:
    if not isinstance(case_doc, dict):
        return {}
    return {
        "case_id": case_doc.get("case_id"),
        "case_id_type": type(case_doc.get("case_id")).__name__,
        "output_contract": case_doc.get("output_contract"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Index /input corpus, manifest, XML formulas, and output_contract.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("--out", help="Optional output JSON path")
    args = ap.parse_args()

    inp = Path(args.input_dir)
    if not inp.is_dir():
        print(json.dumps({"error": f"Input directory not found: {inp}"}, ensure_ascii=False))
        return 1

    result: dict[str, Any] = {
        "input_dir": str(inp),
        "files": [],
        "contract": {},
        "manifest": None,
        "materials": {},
        "xml_sources": [],
        "pdf_sources": [],
        "advisories": [],
    }

    for p in sorted(f for f in inp.rglob("*") if f.is_file()):
        rel = str(p.relative_to(inp)).replace("\\", "/")
        ext = p.suffix.lower()
        result["files"].append({"path": rel, "size_bytes": p.stat().st_size, "ext": ext})
        if p.name == "case.json":
            result["contract"] = _extract_contract(_safe_json(p))
        elif "manifest" in p.name.lower() and ext == ".json":
            result["manifest"] = _safe_json(p)
        elif ext == ".json":
            result["materials"][rel] = _index_json_material(_safe_json(p))
        elif ext == ".xml":
            result["xml_sources"].append(_extract_xml_details(p))
        elif ext == ".pdf":
            result["pdf_sources"].append(rel)

    if not result["pdf_sources"]:
        result["advisories"].append("ADVISORY: No PDF files present; anchor all locations with exact JATS paragraph_id / section IDs, never synthetic PDF page numbers.")
    if result["manifest"] is not None:
        result["advisories"].append("ADVISORY: corpus-manifest.json present; isolate each paper's source_id, DOI, title, and authors strictly.")
    if result["xml_sources"]:
        result["advisories"].append("ADVISORY: XML source(s) indexed; cross-check linearized math/subscripts against formula_snippets.")

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered, encoding="utf-8")
        print(f"Indexed {len(result['files'])} files -> {out_p}")
        for adv in result["advisories"]:
            print(adv)
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
