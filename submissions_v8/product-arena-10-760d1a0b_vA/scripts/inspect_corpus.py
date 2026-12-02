#!/usr/bin/env python3
"""Zero-dependency Harbor input corpus & output_contract profiler for Literature KG."""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _safe_load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"_read_error": str(exc)}


def _extract_paragraph_samples(obj: Any, limit: int = 8) -> dict[str, Any]:
    """Discover paragraph IDs and total paragraph count from common JSON layouts."""
    ids: list[str] = []
    sources_seen: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            pid = node.get("paragraph_id") or node.get("para_id") or node.get("pid")
            sid = node.get("source_id") or node.get("paper_id") or node.get("doc_id")
            if isinstance(sid, str) and sid.strip():
                sources_seen.add(sid.strip())
            if isinstance(pid, str) and pid.strip():
                ids.append(pid.strip())
            for v in node.values():
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    _walk(item)

    _walk(obj)
    unique_ids = list(dict.fromkeys(ids))
    return {
        "paragraph_count": len(unique_ids),
        "sample_paragraph_ids": unique_ids[:limit],
        "tail_paragraph_ids": unique_ids[-3:] if len(unique_ids) > limit else [],
        "source_ids_seen": sorted(sources_seen),
    }


def _inspect_xml(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"file": path.name, "size_bytes": path.stat().st_size}
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        p_ids: list[str] = []
        formula_count = 0
        sub_sup_count = 0
        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            eid = elem.attrib.get("id")
            if tag == "p" and eid:
                p_ids.append(eid)
            if "formula" in tag:
                formula_count += 1
            if tag in ("sub", "sup"):
                sub_sup_count += 1
        info["xml_root_tag"] = root.tag.split("}")[-1]
        info["xml_p_id_count"] = len(p_ids)
        info["sample_xml_p_ids"] = p_ids[:8]
        info["formula_elements"] = formula_count
        info["sub_sup_elements"] = sub_sup_count
    except Exception as exc:
        info["xml_parse_warning"] = str(exc)
    return info


def _summarize_contract(case_doc: Any) -> dict[str, Any]:
    if not isinstance(case_doc, dict):
        return {"warning": "case.json is not a JSON object"}
    contract = case_doc.get("output_contract")
    top_keys: list[str] = []
    if isinstance(contract, dict):
        for k in ("required", "required_fields", "result_json_fields", "fields"):
            v = contract.get(k)
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        top_keys.append(item)
                    elif isinstance(item, dict) and item.get("name"):
                        top_keys.append(str(item["name"]))
            elif isinstance(v, dict):
                top_keys.extend(list(v.keys()))
        for box_key in ("result_json", "schema"):
            sub = contract.get(box_key)
            if isinstance(sub, dict):
                if isinstance(sub.get("required"), list):
                    top_keys.extend([str(x) for x in sub["required"]])
                if isinstance(sub.get("properties"), dict):
                    top_keys.extend(list(sub["properties"].keys()))
        if isinstance(contract.get("properties"), dict):
            top_keys.extend(list(contract["properties"].keys()))
    elif isinstance(contract, list):
        top_keys = [str(x) for x in contract if isinstance(x, str)]

    return {
        "case_id": case_doc.get("case_id"),
        "case_id_type": type(case_doc.get("case_id")).__name__,
        "contract_keys_detected": list(dict.fromkeys(top_keys)),
        "raw_output_contract": contract,
    }


def profile_corpus(input_dir: Path) -> dict[str, Any]:
    files = sorted([p for p in input_dir.rglob("*") if p.is_file()])
    inventory: list[dict[str, Any]] = []
    manifest_summary: Any = None
    contract_summary: dict[str, Any] = {}
    json_profiles: dict[str, Any] = {}
    xml_profiles: list[dict[str, Any]] = []
    pdf_files: list[str] = []

    for f in files:
        rel = str(f.relative_to(input_dir)).replace("\\", "/")
        ext = f.suffix.lower()
        inventory.append({"path": rel, "size_bytes": f.stat().st_size, "ext": ext})

        if f.name == "case.json":
            contract_summary = _summarize_contract(_safe_load_json(f))
        elif "manifest" in f.name.lower() and ext == ".json":
            manifest_summary = _safe_load_json(f)
        elif ext == ".json":
            doc = _safe_load_json(f)
            prof = _extract_paragraph_samples(doc)
            if isinstance(doc, dict):
                prof["top_keys"] = list(doc.keys())[:20]
                for meta_k in ("source_id", "paper_id", "doi", "title", "year", "license"):
                    if meta_k in doc and not isinstance(doc[meta_k], (dict, list)):
                        prof[meta_k] = doc[meta_k]
            json_profiles[rel] = prof
        elif ext == ".xml":
            xml_profiles.append(_inspect_xml(f))
        elif ext == ".pdf":
            pdf_files.append(rel)

    advisories: list[str] = []
    if not pdf_files:
        advisories.append("ADVISORY: No PDF files detected in /input; use exact JATS paragraph_id / section anchors and DO NOT fabricate PDF page numbers.")
    if manifest_summary is not None:
        advisories.append("ADVISORY: corpus-manifest.json detected; strictly isolate each paper's source_id, DOI, title, and authors (never apply Paper 1 root metadata to Paper 2).")
    if xml_profiles:
        advisories.append("ADVISORY: XML source(s) present; cross-check linearized formulas/subscripts/superscripts against XML when citing quantitative expressions.")

    return {
        "input_dir": str(input_dir),
        "file_count": len(files),
        "files": inventory,
        "contract": contract_summary,
        "manifest": manifest_summary,
        "json_profiles": json_profiles,
        "xml_profiles": xml_profiles,
        "pdf_files": pdf_files,
        "advisories": advisories,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Profile /input corpus, manifest, JATS IDs, and output_contract.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("--out", help="Optional path to write JSON profile (e.g. /app/work/corpus_profile.json)")
    args = ap.parse_args()

    inp = Path(args.input_dir)
    if not inp.exists() or not inp.is_dir():
        print(json.dumps({"error": f"Input directory not found: {inp}"}, ensure_ascii=False))
        return 1

    profile = profile_corpus(inp)
    rendered = json.dumps(profile, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Wrote corpus profile ({profile['file_count']} files) to {out_path}")
        for adv in profile["advisories"]:
            print(adv)
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
