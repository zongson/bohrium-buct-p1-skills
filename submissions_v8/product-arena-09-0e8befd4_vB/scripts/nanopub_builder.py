#!/usr/bin/env python3
"""Deterministic 4-Graph Trusty Nanopublication Compiler (TriG, JSON-LD, Markdown Summary) (vB).

Maps predicates & evidence types to verified standard CURIEs (RO/SIO/ECO/CiTO/PROV-O),
deduplicates exact semantic tuples while merging multi-evidence provenance,
and emits valid RDF 1.1 TriG + JSON-LD + human-auditable Markdown summary.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Any


DICT_PATH = Path(__file__).resolve().parent.parent / "references" / "ontology_curies.json"


def _load_dict() -> dict[str, Any]:
    if DICT_PATH.exists():
        try:
            return json.loads(DICT_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {"prefixes": {}, "predicates": {}, "evidence_types": {}}


def _slug(s: str, max_len: int = 44) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (s or "entity").strip()).strip("_")
    return cleaned[:max_len] or "entity"


def _esc(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def _field(rec: dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _find_assertions(doc: dict[str, Any]) -> list[dict[str, Any]]:
    for k in ("nanopublications", "assertions", "claims", "items", "records"):
        v = doc.get(k)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    for box_k in ("result", "data", "output"):
        box = doc.get(box_k)
        if isinstance(box, dict):
            for k in ("nanopublications", "assertions", "claims", "items"):
                v = box.get(k)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
    return []


def _resolve_pred(pred: str, raw_curie: str, vocab: dict[str, Any]) -> tuple[str, str, str]:
    preds = vocab.get("predicates", {})
    key = re.sub(r"[^a-z0-9]+", "_", (pred or "").lower()).strip("_")
    if key in preds:
        p = preds[key]
        return p["curie"], p["trig"], p.get("polarity", "neutral")
    for _, info in preds.items():
        if raw_curie and raw_curie.upper() == info["curie"].upper():
            return info["curie"], info["trig"], info.get("polarity", "neutral")
        if key in [re.sub(r"[^a-z0-9]+", "_", a.lower()) for a in info.get("aliases", [])]:
            return info["curie"], info["trig"], info.get("polarity", "neutral")
    return "SIO:000001", "sio:000001", "neutral"


def _resolve_ev(ev_type: str, vocab: dict[str, Any]) -> tuple[str, str]:
    evs = vocab.get("evidence_types", {})
    key = re.sub(r"[^a-z0-9]+", "_", (ev_type or "").lower()).strip("_")
    if key in evs:
        return evs[key]["curie"], evs[key]["trig"]
    if "cited" in key or "secondary" in key:
        return "ECO:0000313", "eco:0000313"
    if "infer" in key or "indirect" in key:
        return "ECO:0000305", "eco:0000305"
    if "comput" in key:
        return "ECO:0007673", "eco:0007673"
    return "ECO:0000269", "eco:0000269"


def main() -> int:
    ap = argparse.ArgumentParser(description="Compile deduplicated 4-graph Trusty Nanopublications (TriG + JSON-LD + Summary).")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--out-dir", default="/app/output", help="Output directory")
    args = ap.parse_args()

    res = Path(args.result_json)
    out_dir = Path(args.out_dir)
    if not res.exists():
        print(json.dumps({"error": f"File not found: {res}"}, ensure_ascii=False))
        return 1
    try:
        doc = json.loads(res.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(json.dumps({"error": f"Invalid JSON: {exc}"}, ensure_ascii=False))
        return 1
    if not isinstance(doc, dict):
        print(json.dumps({"error": "Root JSON must be an object"}, ensure_ascii=False))
        return 1

    vocab = _load_dict()
    raw_assertions = _find_assertions(doc)
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Deduplicate exact semantic tuples (subject, pred_curie, object, conditions) while merging evidence
    merged: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    dedup_merges = 0

    for idx, rec in enumerate(raw_assertions, start=1):
        aid = _field(rec, "id", "assertion_id", "nanopub_id") or f"np_{idx:02d}"
        stmt = _field(rec, "assertion_text", "assertion", "claim", "statement")
        subj = _field(rec, "subject", "entity_subject", "source") or f"subject_{idx}"
        pred = _field(rec, "predicate", "relation", "relation_type") or "related_to"
        pred_curie_raw = _field(rec, "predicate_curie", "relation_curie")
        obj = _field(rec, "object", "entity_object", "target") or f"object_{idx}"
        cond = _field(rec, "conditions", "condition", "scope", "qualifier")
        quote = _field(rec, "evidence_quote", "quote", "evidence_snippet", "snippet")
        loc = _field(rec, "evidence_location", "location", "paragraph_id", "source_location")
        ev_type = _field(rec, "evidence_type", "evidence_strength") or "direct_evidence"

        prov_box = rec.get("provenance") if isinstance(rec.get("provenance"), dict) else {}
        doi = _field(prov_box, "doi", "identifier") or _field(rec, "doi")
        year = str(prov_box.get("year") or rec.get("year") or "")
        authors = prov_box.get("authors") or rec.get("authors") or []
        authors_str = ", ".join(str(a) for a in authors) if isinstance(authors, list) else str(authors)
        source_ref = doi or _field(prov_box, "paper_id", "source_id", "title") or "unspecified_source"

        pred_curie, pred_trig, polarity = _resolve_pred(pred, pred_curie_raw, vocab)
        ev_curie, ev_trig = _resolve_ev(ev_type, vocab)

        sig = (subj.lower(), pred_curie, obj.lower(), cond.lower())
        ev_entry = {
            "assertion_id": aid,
            "evidence_curie": ev_curie,
            "evidence_trig": ev_trig,
            "quote": quote,
            "location": loc,
            "source_ref": source_ref,
            "authors": authors_str,
            "year": year,
        }

        if sig in merged:
            merged[sig]["evidences"].append(ev_entry)
            dedup_merges += 1
        else:
            digest = hashlib.sha256(f"{subj}|{pred_curie}|{obj}|{cond}".encode("utf-8")).hexdigest()[:16]
            merged[sig] = {
                "trusty_hash": f"RA{digest}",
                "np_uri": f"https://example.org/nanopub/RA{digest}",
                "primary_id": aid,
                "statement": stmt or f"{subj} {pred} {obj}",
                "subject": subj,
                "predicate": pred,
                "predicate_curie": pred_curie,
                "predicate_trig": pred_trig,
                "polarity": polarity,
                "object": obj,
                "conditions": cond,
                "evidences": [ev_entry],
            }

    trig_lines = [
        "@prefix np: <http://www.nanopub.org/nschema#> .",
        "@prefix prov: <http://www.w3.org/ns/prov#> .",
        "@prefix pav: <http://purl.org/pav/> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix ro: <http://purl.obolibrary.org/obo/RO_> .",
        "@prefix sio: <http://semanticscience.org/resource/SIO_> .",
        "@prefix eco: <http://purl.obolibrary.org/obo/ECO_> .",
        "@prefix cito: <http://purl.org/spar/cito/> .",
        "@prefix schema: <https://schema.org/> .",
        "@prefix local: <https://example.org/nanopub/entity/> .",
        "",
    ]

    jsonld_nodes: list[dict[str, Any]] = []
    md_rows = [
        "# Nanopublication Verification Summary",
        "",
        f"- **Case ID**: `{doc.get('case_id', 'unknown')}`",
        f"- **Input Assertions**: {len(raw_assertions)} | **Unique Compiled Nanopublications**: {len(merged)} (merged {dedup_merges} exact duplicate(s))",
        "",
        "| ID | Trusty Hash | Subject | Predicate (CURIE) | Object | Evidence (ECO) | Location |",
        "|---|---|---|---|---|---|---|",
    ]

    for item in merged.values():
        np_uri = item["np_uri"]
        s_uri = f"local:{_slug(item['subject'])}"
        o_uri = f"local:{_slug(item['object'])}"
        primary_ev = item["evidences"][0]

        trig_lines.extend([
            f"<{np_uri}#Head> {{",
            f"  <{np_uri}> a np:Nanopublication ;",
            f"    np:hasAssertion <{np_uri}#assertion> ;",
            f"    np:hasProvenance <{np_uri}#provenance> ;",
            f"    np:hasPublicationInfo <{np_uri}#pubinfo> .",
            "}",
            f"<{np_uri}#assertion> {{",
            f"  {s_uri} rdfs:label \"{_esc(item['subject'])}\" ;",
            f"    {item['predicate_trig']} {o_uri} .",
            f"  {o_uri} rdfs:label \"{_esc(item['object'])}\" .",
            f"  <{np_uri}#assertion> rdfs:comment \"{_esc(item['statement'])}\" .",
        ])
        if item["conditions"]:
            trig_lines.append(f"  <{np_uri}#assertion> schema:description \"Condition: {_esc(item['conditions'])}\" .")
        trig_lines.extend(["}", f"<{np_uri}#provenance> {{"])
        for ev in item["evidences"]:
            bib = f"{ev['authors']} ({ev['year']}) {ev['source_ref']}".strip()
            trig_lines.extend([
                f"  <{np_uri}#assertion> prov:wasDerivedFrom \"{_esc(ev['source_ref'])}\" ;",
                f"    sio:000255 {ev['evidence_trig']} ;",
                f"    dcterms:bibliographicCitation \"{_esc(bib)}\" ;",
                f"    schema:citation \"{_esc(ev['location'])}\" ;",
                f"    prov:value \"{_esc(ev['quote'][:300])}\" .",
            ])
        trig_lines.extend([
            "}",
            f"<{np_uri}#pubinfo> {{",
            f"  <{np_uri}> prov:generatedAtTime \"{now_iso}\"^^xsd:dateTime ;",
            f"    pav:createdBy \"nanopub-engineering-suite\" ;",
            f"    dcterms:identifier \"{_esc(item['primary_id'])}\" .",
            "}",
            "",
        ])

        jsonld_nodes.append({
            "@id": np_uri,
            "@type": "np:Nanopublication",
            "trusty_hash": item["trusty_hash"],
            "assertion_id": item["primary_id"],
            "assertion": {
                "subject": item["subject"],
                "predicate": item["predicate"],
                "predicate_curie": item["predicate_curie"],
                "object": item["object"],
                "conditions": item["conditions"],
                "statement": item["statement"],
            },
            "provenance": item["evidences"],
            "pubinfo": {"generatedAtTime": now_iso, "createdBy": "nanopub-engineering-suite"},
        })

        def _md_cell(s: str) -> str:
            return (s or "").replace("|", "\\|").replace("\n", " ")[:60]

        md_rows.append(
            f"| `{_md_cell(item['primary_id'])}` | `{item['trusty_hash']}` | {_md_cell(item['subject'])} | "
            f"`{item['predicate_curie']}` | {_md_cell(item['object'])} | `{primary_ev['evidence_curie']}` | {_md_cell(primary_ev['location'])} |"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    p_trig = out_dir / "nanopublications.trig"
    p_jld = out_dir / "nanopublications.jsonld"
    p_md = out_dir / "nanopub_summary.md"

    p_trig.write_text("\n".join(trig_lines), encoding="utf-8")
    p_jld.write_text(json.dumps({
        "@context": vocab.get("prefixes", {}),
        "@id": f"https://example.org/nanopub/case/{doc.get('case_id', 'unknown')}",
        "@graph": jsonld_nodes,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    p_md.write_text("\n".join(md_rows) + "\n", encoding="utf-8")

    print(json.dumps({
        "status": "COMPILED",
        "input_assertions": len(raw_assertions),
        "unique_nanopubs": len(merged),
        "dedup_merges": dedup_merges,
        "exports": {"trig": str(p_trig), "jsonld": str(p_jld), "summary_md": str(p_md)},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
