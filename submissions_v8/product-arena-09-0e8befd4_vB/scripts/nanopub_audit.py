#!/usr/bin/env python3
"""Zero-dependency Nanopublication Quality, Grounding, TriG & Conflict Auditor (vB).

All heuristic/quality checks emit ADVISORY and exit 0.
Non-zero exit code is strictly reserved for missing/unreadable or syntactically broken JSON.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


POSITIVE_CURIES = {"RO:0002213", "RO:0002606", "CITO:SUPPORTS"}
NEGATIVE_CURIES = {"RO:0002212", "CITO:DISPUTES"}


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


def _audit_trig(trig_path: Path) -> dict[str, Any]:
    if not trig_path.exists():
        return {"present": False}
    txt = trig_path.read_text(encoding="utf-8-sig", errors="replace")
    depth = 0
    balanced = True
    for ch in txt:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                balanced = False
    if depth != 0:
        balanced = False
    declared_prefixes = set(re.findall(r"@prefix\s+([A-Za-z0-9_-]+):", txt))
    has_required_prefixes = {"np", "prov", "pav", "dcterms", "rdfs", "xsd"}.issubset(declared_prefixes)
    has_4graphs = all(k in txt for k in ("np:hasAssertion", "np:hasProvenance", "np:hasPublicationInfo", "prov:wasDerivedFrom", "prov:generatedAtTime"))
    return {
        "present": True,
        "balanced_braces": balanced,
        "declared_prefixes": sorted(declared_prefixes),
        "has_required_prefixes": has_required_prefixes,
        "has_4graph_structure": has_4graphs,
        "valid_structure": balanced and has_required_prefixes and has_4graphs,
    }


def _field(rec: dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit Nanopublication grounding, atomicity, provenance, TriG validity, and polarity conflicts.")
    ap.add_argument("input_dir", help="Path to /input directory")
    ap.add_argument("result_json", help="Path to /app/output/result.json")
    ap.add_argument("--trig", help="Optional path to /app/output/nanopublications.trig")
    ap.add_argument("--out", help="Optional path to write JSON audit report")
    args = ap.parse_args()

    inp = Path(args.input_dir)
    res = Path(args.result_json)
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

    assertions = _find_assertions(doc)
    corpus_norm, corpus_alnum = _load_corpus(inp) if inp.is_dir() else ("", "")

    advisories: list[str] = []
    quotes_checked = 0
    quotes_grounded = 0
    compound_ids: list[str] = []
    incomplete_prov_ids: list[str] = []
    pair_polarities: dict[tuple[str, str], set[str]] = defaultdict(set)

    for idx, rec in enumerate(assertions, start=1):
        aid = _field(rec, "id", "assertion_id", "nanopub_id") or f"np_{idx:02d}"
        stmt = _field(rec, "assertion_text", "assertion", "claim", "statement")
        subj = _field(rec, "subject", "entity_subject", "source")
        obj = _field(rec, "object", "entity_object", "target")
        pcur = _field(rec, "predicate_curie", "relation_curie").upper()
        quote = _field(rec, "evidence_quote", "quote", "evidence_snippet", "snippet")
        loc = _field(rec, "evidence_location", "location", "paragraph_id", "source_location")
        prov_box = rec.get("provenance") if isinstance(rec.get("provenance"), dict) else {}

        if len(stmt.split()) > 45 or len(re.findall(r"\b(?:whereas|while|furthermore|moreover|in addition)\b", stmt.lower())) >= 2:
            compound_ids.append(aid)

        if not loc or not (prov_box or rec.get("doi") or rec.get("authors")):
            incomplete_prov_ids.append(aid)

        if quote and corpus_norm:
            quotes_checked += 1
            if _quote_ok(quote, corpus_norm, corpus_alnum):
                quotes_grounded += 1
            else:
                advisories.append(f"ADVISORY: Assertion '{aid}' quote not closely matched in /input/: {quote[:70]!r}")
        elif not quote:
            advisories.append(f"ADVISORY: Assertion '{aid}' has no verbatim evidence_quote.")

        if subj and obj:
            pair_key = (_norm(subj), _norm(obj))
            if pcur in POSITIVE_CURIES:
                pair_polarities[pair_key].add("positive")
            elif pcur in NEGATIVE_CURIES:
                pair_polarities[pair_key].add("negative")

    if compound_ids:
        advisories.append(f"ADVISORY: Potential compound assertion(s) detected: {compound_ids[:8]}; consider splitting for strict atomicity.")
    if incomplete_prov_ids:
        advisories.append(f"ADVISORY: Assertion(s) missing location or bibliographic provenance: {incomplete_prov_ids[:8]}.")

    polarity_conflicts = [
        {"subject": s, "object": o, "polarities": sorted(pols)}
        for (s, o), pols in pair_polarities.items()
        if len(pols) >= 2
    ]
    if polarity_conflicts:
        advisories.append(
            f"ADVISORY: Detected {len(polarity_conflicts)} opposing-polarity (subject, object) pair(s); verify experimental conditions distinguish them or document as explicit scientific conflict."
        )

    trig_audit = _audit_trig(Path(args.trig)) if args.trig else {"present": False}
    if trig_audit.get("present") and not trig_audit.get("valid_structure"):
        advisories.append("ADVISORY: TriG 4-graph structural check flagged an issue; inspect nanopublications.trig.")

    report = {
        "status": "ADVISORY_COMPLETE",
        "assertion_count": len(assertions),
        "grounding": {"quotes_checked": quotes_checked, "quotes_grounded": quotes_grounded},
        "compound_candidates": compound_ids,
        "incomplete_provenance": incomplete_prov_ids,
        "polarity_conflicts": polarity_conflicts,
        "trig_audit": trig_audit,
        "advisory_count": len(advisories),
        "advisories": advisories,
    }

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote Nanopublication audit report -> {out_p} (advisories={len(advisories)})")
        for adv in advisories[:10]:
            print(adv)
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
