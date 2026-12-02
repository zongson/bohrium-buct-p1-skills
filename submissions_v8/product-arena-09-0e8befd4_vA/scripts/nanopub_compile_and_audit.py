#!/usr/bin/env python3
"""Zero-dependency Nanopublication TriG/JSON-LD Compiler, CURIE Resolver & Grounding Auditor (vA).

All heuristic quality checks emit ADVISORY and return exit code 0.
Non-zero exit codes occur ONLY on missing/unreadable or syntactically invalid JSON.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Any


VOCAB_PATH = Path(__file__).resolve().parent.parent / "references" / "controlled_vocab.json"


def _load_vocab() -> dict[str, Any]:
    if VOCAB_PATH.exists():
        try:
            return json.loads(VOCAB_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {"prefixes": {}, "predicates": {}, "evidence_types": {}}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def _alnum(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9\u4e00-\u9fff]+", (s or "").lower()))


def _slug(s: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (s or "entity").strip()).strip("_")
    return (cleaned[:max_len] or "entity")


def _trig_escape(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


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
        elif ext in (".txt", ".md", ".xml"):
            try:
                raw = p.read_text(encoding="utf-8-sig", errors="replace")
                chunks.append(re.sub(r"<[^>]+>", " ", raw) if ext == ".xml" else raw)
            except Exception:
                pass

    joined = " ".join(chunks)
    return _norm(joined), _alnum(joined)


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


def _resolve_predicate(pred: str, explicit_curie: str, vocab: dict[str, Any]) -> tuple[str, str]:
    preds = vocab.get("predicates", {})
    key = re.sub(r"[^a-z0-9]+", "_", (pred or "").lower()).strip("_")
    if key in preds:
        return preds[key]["curie"], preds[key]["trig"]
    for _, info in preds.items():
        if explicit_curie and explicit_curie.upper() == info["curie"].upper():
            return info["curie"], info["trig"]
        if key in [re.sub(r"[^a-z0-9]+", "_", a.lower()) for a in info.get("aliases", [])]:
            return info["curie"], info["trig"]
    return "SIO:000001", "sio:000001"


def _resolve_evidence(ev_type: str, vocab: dict[str, Any]) -> tuple[str, str]:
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


def _quote_grounded(quote: str, corpus_norm: str, corpus_alnum: str) -> bool:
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


def _validate_trig_text(trig_text: str) -> dict[str, Any]:
    braces = 0
    balanced = True
    for ch in trig_text:
        if ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
            if braces < 0:
                balanced = False
    if braces != 0:
        balanced = False
    has_head = "np:hasAssertion" in trig_text and "np:hasProvenance" in trig_text and "np:hasPublicationInfo" in trig_text
    has_prov = "prov:wasDerivedFrom" in trig_text
    has_pubinfo = "prov:generatedAtTime" in trig_text
    return {
        "balanced_braces": balanced,
        "has_4graph_head_links": has_head,
        "has_provenance_link": has_prov,
        "has_pubinfo_timestamp": has_pubinfo,
        "valid_structure": balanced and has_head and has_prov and has_pubinfo,
    }


def _extract_field(rec: dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Compile 4-graph Nanopublications (TriG/JSON-LD) and audit grounding & atomicity.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--out-dir", default="/app/output", help="Output directory")
    args = ap.parse_args()

    inp = Path(args.input_dir)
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

    vocab = _load_vocab()
    assertions = _find_assertions(doc)
    corpus_norm, corpus_alnum = _load_corpus(inp) if inp.is_dir() else ("", "")

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    advisories: list[str] = []
    if not assertions:
        advisories.append("ADVISORY: No assertions/nanopublications list detected in result.json.")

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
    jsonld_graphs: list[dict[str, Any]] = []

    quotes_checked = 0
    quotes_grounded = 0
    compound_flags = 0
    missing_prov = 0

    for idx, rec in enumerate(assertions, start=1):
        aid = _extract_field(rec, "id", "assertion_id", "nanopub_id") or f"np_{idx:02d}"
        stmt = _extract_field(rec, "assertion_text", "assertion", "claim", "statement")
        subj = _extract_field(rec, "subject", "entity_subject", "source") or f"subject_{idx}"
        pred = _extract_field(rec, "predicate", "relation", "relation_type") or "related_to"
        pred_curie_raw = _extract_field(rec, "predicate_curie", "relation_curie")
        obj = _extract_field(rec, "object", "entity_object", "target") or f"object_{idx}"
        cond = _extract_field(rec, "conditions", "condition", "scope", "qualifier")
        quote = _extract_field(rec, "evidence_quote", "quote", "evidence_snippet", "snippet")
        loc = _extract_field(rec, "evidence_location", "location", "paragraph_id", "source_location")
        ev_type = _extract_field(rec, "evidence_type", "evidence_strength") or "direct_evidence"

        # Handle nested provenance dict if present
        prov_box = rec.get("provenance") if isinstance(rec.get("provenance"), dict) else {}
        doi = _extract_field(prov_box, "doi", "identifier") or _extract_field(rec, "doi")
        year = str(prov_box.get("year") or rec.get("year") or "")
        authors = prov_box.get("authors") or rec.get("authors") or []
        authors_str = ", ".join(str(a) for a in authors) if isinstance(authors, list) else str(authors)
        source_ref = doi or _extract_field(prov_box, "paper_id", "source_id", "title") or "unspecified_source"

        if not doi and not authors_str and not loc:
            missing_prov += 1

        # Atomicity heuristic (advisory only)
        words = stmt.split()
        if len(words) > 45 or len(re.findall(r"\b(?:whereas|while|furthermore|moreover|and also)\b", stmt.lower())) >= 2:
            compound_flags += 1
            advisories.append(f"ADVISORY: Assertion '{aid}' may be compound ({len(words)} words); consider splitting into atomic claims.")

        if quote and corpus_norm:
            quotes_checked += 1
            if _quote_grounded(quote, corpus_norm, corpus_alnum):
                quotes_grounded += 1
            else:
                advisories.append(f"ADVISORY: Assertion '{aid}' quote did not closely match /input/ text: {quote[:70]!r}")
        elif not quote:
            advisories.append(f"ADVISORY: Assertion '{aid}' is missing a verbatim evidence quote.")

        pred_curie, pred_trig = _resolve_predicate(pred, pred_curie_raw, vocab)
        ev_curie, ev_trig = _resolve_evidence(ev_type, vocab)

        digest = hashlib.sha256(f"{aid}|{subj}|{pred_curie}|{obj}|{cond}".encode("utf-8")).hexdigest()[:16]
        np_base = f"https://example.org/nanopub/RA{digest}"
        subj_uri = f"local:{_slug(subj)}"
        obj_uri = f"local:{_slug(obj)}"

        trig_lines.extend([
            f"<{np_base}#Head> {{",
            f"  <{np_base}> a np:Nanopublication ;",
            f"    np:hasAssertion <{np_base}#assertion> ;",
            f"    np:hasProvenance <{np_base}#provenance> ;",
            f"    np:hasPublicationInfo <{np_base}#pubinfo> .",
            "}",
            f"<{np_base}#assertion> {{",
            f"  {subj_uri} rdfs:label \"{_trig_escape(subj)}\" ;",
            f"    {pred_trig} {obj_uri} .",
            f"  {obj_uri} rdfs:label \"{_trig_escape(obj)}\" .",
            f"  <{np_base}#assertion> rdfs:comment \"{_trig_escape(stmt or f'{subj} {pred} {obj}')}\" .",
        ])
        if cond:
            trig_lines.append(f"  <{np_base}#assertion> schema:description \"Condition: {_trig_escape(cond)}\" .")
        trig_lines.extend([
            "}",
            f"<{np_base}#provenance> {{",
            f"  <{np_base}#assertion> prov:wasDerivedFrom \"{_trig_escape(source_ref)}\" ;",
            f"    sio:000255 {ev_trig} ;",
            f"    dcterms:bibliographicCitation \"{_trig_escape(f'{authors_str} ({year}) {source_ref}'.strip())}\" ;",
            f"    schema:citation \"{_trig_escape(loc)}\" ;",
            f"    prov:value \"{_trig_escape(quote[:300])}\" .",
            "}",
            f"<{np_base}#pubinfo> {{",
            f"  <{np_base}> prov:generatedAtTime \"{now_iso}\"^^xsd:dateTime ;",
            f"    pav:createdBy \"nanopub-atomic-compiler-lean\" ;",
            f"    dcterms:identifier \"{_trig_escape(aid)}\" .",
            "}",
            "",
        ])

        jsonld_graphs.append({
            "@id": np_base,
            "@type": "np:Nanopublication",
            "assertion_id": aid,
            "trusty_hash": f"RA{digest}",
            "assertion": {
                "subject": subj,
                "predicate": pred,
                "predicate_curie": pred_curie,
                "object": obj,
                "conditions": cond,
                "statement": stmt,
            },
            "provenance": {
                "evidence_curie": ev_curie,
                "evidence_quote": quote,
                "evidence_location": loc,
                "source_ref": source_ref,
                "authors": authors,
                "year": year,
            },
            "pubinfo": {"generatedAtTime": now_iso, "createdBy": "nanopub-atomic-compiler-lean"},
        })

    if missing_prov > 0:
        advisories.append(f"ADVISORY: {missing_prov} assertion(s) lack DOI/authors/location provenance fields.")

    out_dir.mkdir(parents=True, exist_ok=True)
    trig_path = out_dir / "nanopublications.trig"
    jsonld_path = out_dir / "nanopublications.jsonld"
    audit_path = out_dir / "nanopub_audit.md"

    trig_text = "\n".join(trig_lines)
    trig_path.write_text(trig_text, encoding="utf-8")
    trig_check = _validate_trig_text(trig_text) if assertions else {"valid_structure": True, "note": "No assertions to compile"}

    jsonld_payload = {
        "@context": vocab.get("prefixes", {}),
        "@id": f"https://example.org/nanopub/case/{doc.get('case_id', 'unknown')}",
        "@graph": jsonld_graphs,
    }
    jsonld_path.write_text(json.dumps(jsonld_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Nanopublication Compilation & Audit Report",
        "",
        f"- **Case ID**: `{doc.get('case_id', 'unknown')}`",
        f"- **Compiled Nanopublications**: {len(assertions)}",
        f"- **Quote Grounding**: {quotes_grounded}/{quotes_checked} verified against `/input/`",
        f"- **Compound-Claim Advisories**: {compound_flags}",
        f"- **TriG 4-Graph Validation**: `{trig_check.get('valid_structure')}`",
        "",
        "## Advisories",
    ]
    if advisories:
        md.extend(f"- {a}" for a in advisories)
    else:
        md.append("- None. All grounding, atomicity, provenance, and TriG checks passed cleanly.")
    audit_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(json.dumps({
        "status": "ADVISORY_COMPLETE",
        "compiled_count": len(assertions),
        "exports": {"trig": str(trig_path), "jsonld": str(jsonld_path), "audit_report": str(audit_path)},
        "trig_validation": trig_check,
        "grounding": {"quotes_checked": quotes_checked, "quotes_grounded": quotes_grounded},
        "advisory_count": len(advisories),
        "advisories": advisories[:12],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
