#!/usr/bin/env python3
"""Zero-dependency V5 Nanopublication validator, fault-tolerant exporter & TriG auditor (Reading-14).

V5 preserves V4 direct result.json loading, tolerant grounding, per-claim isolation and 4-graph TriG export,
while adding numeric-token grounding guards, structured conditions, ISO dateTime checks, exact graph-role
anchors, and standards-shaped JSON-LD 1.1 named graphs. Optional PDF/RDF libraries are auto-detected only.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONTROLLED_PREDICATE_MAP: dict[str, str] = {
    # Causal / Directional (OBO Relation Ontology & Biolink)
    "increases": "ro:RO_0002213",
    "decreases": "ro:RO_0002212",
    "causes": "ro:RO_0002410",
    "activates": "ro:RO_0002406",
    "inhibits": "ro:RO_0002408",
    "suppresses": "ro:RO_0002408",
    "regulates": "ro:RO_0002211",
    "induces": "ro:RO_0002506",
    "prevents": "ro:RO_0002559",
    "catalyzes": "ro:RO_0002327",
    "affects": "ro:RO_0002566",
    "has_no_significant_effect_on": "biolink:does_not_affect",
    "improves": "biolink:ameliorates",
    "degrades": "biolink:exacerbates",
    "requires_condition": "ro:RO_0002502",
    "depends_on": "ro:RO_0002502",
    # Molecular / Physical
    "binds_to": "ro:RO_0002436",
    "interacts_with": "ro:RO_0002434",
    "converts_to": "ro:RO_0002234",
    "composed_of": "ro:BFO_0000051",
    "located_in": "ro:RO_0001025",
    "expresses": "ro:RO_0002292",
    # Associative / Statistical (SIO & Biolink)
    "correlates_with": "sio:SIO_001403",
    "positively_correlates_with": "sio:SIO_001404",
    "negatively_correlates_with": "sio:SIO_001405",
    "associated_with": "biolink:associated_with",
    "predicts": "biolink:biomarker_for",
    "measures": "sio:SIO_000215",
    # Comparative / Discourse / Citation (CiTO, Biolink, Schema)
    "outperforms": "biolink:has_superior_performance_to",
    "underperforms": "biolink:has_inferior_performance_to",
    "comparable_to": "schema:isSimilarTo",
    "differs_from": "sio:SIO_000735",
    "supports": "cito:supports",
    "contradicts": "cito:disagreesWith",
    "refutes": "cito:refutes",
    # Property / Clinical / General
    "has_property": "sio:SIO_000008",
    "treats": "biolink:treats",
    "related_to": "biolink:related_to",
}

ALLOWED_ONTOLOGY_PREFIXES = ("ro:", "biolink:", "cito:", "sio:", "schema:")
CURIE_VALID_RE = re.compile(r"^(ro|biolink|cito|sio|schema):[A-Za-z0-9_.\-]+$")

EVIDENCE_TYPE_TO_TIER: dict[str, str] = {
    "direct_evidence": "direct_evidence",
    "inferred_from_data": "inferred_from_data",
    "cited_background": "cited_background",
    "direct_experimental": "direct_evidence",
    "observational": "direct_evidence",
    "computational_simulation": "direct_evidence",
    "theoretical_derivation": "inferred_from_data",
    "indirect_inference": "inferred_from_data",
    "cited_prior_work": "cited_background",
}

VALID_POLARITIES = {"positive", "negative", "neutral", "no_effect"}

COMPOUND_CONNECTOR_RE = re.compile(
    r"\b(whereas|while|moreover|furthermore|respectively|in\s+addition|however|nevertheless|on\s+the\s+other\s+hand)\b|;|同时|而且|此外|然而|分别",
    re.IGNORECASE,
)
COORDINATED_VERB_RE = re.compile(
    r"\b(?:increases?|decreases?|causes?|inhibits?|activates?|suppresses?|improves?|reduces?|achieves?|achieved|outperforms?|binds?|catalyzes?|elevates?|lowers?|enhances?)\b"
    r".{3,90}?\band\b.{1,35}?"
    r"\b(?:increases?|decreases?|causes?|inhibits?|activates?|suppresses?|improves?|reduces?|achieves?|achieved|outperforms?|binds?|catalyzes?|elevates?|lowers?|enhances?)\b",
    re.IGNORECASE,
)

TRIG_PREFIXES: dict[str, str] = {
    "np": "http://www.nanopub.org/nschema#",
    "npx": "http://purl.org/nanopub/x/",
    "prov": "http://www.w3.org/ns/prov#",
    "pav": "http://purl.org/pav/",
    "hycl": "http://purl.org/petapico/o/hycl#",
    "dct": "http://purl.org/dc/terms/",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "ro": "http://purl.obolibrary.org/obo/",
    "biolink": "https://w3id.org/biolink/vocab/",
    "cito": "http://purl.org/spar/cito/",
    "sio": "http://semanticscience.org/resource/",
    "schema": "https://schema.org/",
    "sci": "https://w3id.org/sci-nanopub/vocab/",
}

DEFAULT_CURATOR = "urn:agent:reading-nanopublication-skill"

SCIENTIFIC_CHAR_MAP: dict[str, str] = {
    "α": " alpha ", "Α": " alpha ",
    "β": " beta ", "Β": " beta ",
    "γ": " gamma ", "Γ": " gamma ",
    "δ": " delta ", "Δ": " delta ",
    "ε": " epsilon ", "Ε": " epsilon ",
    "ζ": " zeta ", "Ζ": " zeta ",
    "η": " eta ", "Η": " eta ",
    "θ": " theta ", "Θ": " theta ",
    "κ": " kappa ", "Κ": " kappa ",
    "λ": " lambda ", "Λ": " lambda ",
    "μ": " mu ", "µ": " mu ", "Μ": " mu ",
    "ν": " nu ", "Ν": " nu ",
    "π": " pi ", "Π": " pi ",
    "ρ": " rho ", "Ρ": " rho ",
    "σ": " sigma ", "Σ": " sigma ",
    "τ": " tau ", "Τ": " tau ",
    "φ": " phi ", "Φ": " phi ",
    "χ": " chi ", "Χ": " chi ",
    "ψ": " psi ", "Ψ": " psi ",
    "ω": " omega ", "Ω": " omega ",
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁻": "-", "⁺": "+",
    "–": "-", "—": "-", "−": "-", "‑": "-", "‐": "-",
    "’": "'", "‘": "'", "“": '"', "”": '"',
    "×": " x ", "·": " ", "±": " +- ", "≤": " <= ", "≥": " >= ", "°": " deg ",
}
_SCI_CHAR_RE = re.compile("|".join(re.escape(k) for k in SCIENTIFIC_CHAR_MAP))
_LINE_HYPHEN_RE = re.compile(r"([A-Za-z])-\s*[\r\n]+\s*([A-Za-z])")
_SKIP_DIR_FILES = {"case.json", "task.md", "result.json", "readme.md", "skill.md"}


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def normalize_conditions(value: Any) -> tuple[list[str], str | None]:
    """Return stable condition literals without silently dropping structured qualifiers."""
    if value is None:
        return [], None
    if isinstance(value, str):
        return ([value.strip()] if value.strip() else []), None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [str(value)], None
    if isinstance(value, list):
        if all(isinstance(c, (str, int, float)) and not isinstance(c, bool) for c in value):
            return [str(c).strip() for c in value if str(c).strip()], None
        return [json.dumps(value, ensure_ascii=False, sort_keys=True)], "conditions_list_items_should_be_scalars"
    if isinstance(value, dict):
        parts = [f"{k}={value[k]}" for k in sorted(value) if str(value[k]).strip()]
        return parts, None
    return [str(value)], "unsupported_conditions_type_preserved_as_text"


def valid_xsd_datetime(value: str) -> bool:
    """Validate the xsd:dateTime lexical shape and calendar value without external libraries."""
    raw = str(value or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$", raw):
        return False
    try:
        datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def normalize_quote_text(s: str) -> str:
    """Normalize line-end hyphenation, Unicode dashes/quotes, Greek letters, subscripts/superscripts & whitespace."""
    raw = str(s or "")
    # Repair PDF/JATS line-end hyphenation: "photo-\ncatalyst" -> "photocatalyst"
    repaired = _LINE_HYPHEN_RE.sub(r"\1\2", raw)
    # Normalize linearized superscript carets like "cm^-2" or "g^-1" -> "cm-2" / "g-1"
    repaired = re.sub(r"\^\s*([+-]?\d+)", r"\1", repaired)
    replaced = _SCI_CHAR_RE.sub(lambda m: SCIENTIFIC_CHAR_MAP[m.group(0)], repaired)
    return re.sub(r"\s+", " ", replaced.strip().lower())


def norm_person(s: str) -> str:
    """Normalize a person name or ORCID for curator/author conflation detection."""
    cleaned = str(s or "").strip().lower()
    m_orcid = re.search(r"(\d{4}-\d{4}-\d{4}-\d{3}[0-9x])", cleaned)
    if m_orcid:
        return f"orcid:{m_orcid.group(1)}"
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", cleaned).strip()


def extract_entity_label(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("label") or val.get("name") or val.get("id") or "").strip()
    return str(val or "").strip()


def extract_claims_bundle(raw_doc: Any) -> tuple[dict[str, Any], list[Any]]:
    """Load claims directly from /app/output/result.json OR /app/work/claims.json.

    Supports top-level keys (`nanopublications`, `claims`, `assertions`, `items`, `records`),
    nested wrappers (`result`, `data`, `bundle`, `nanopub_bundle`), or a bare JSON array.
    """
    if isinstance(raw_doc, list):
        return {"nanopublications": raw_doc}, raw_doc
    if not isinstance(raw_doc, dict):
        return {}, []

    claim_keys = ("nanopublications", "claims", "assertions", "nanopubs", "items", "records")
    for k in claim_keys:
        if isinstance(raw_doc.get(k), list):
            return raw_doc, raw_doc[k]

    for wrap_k in ("result", "data", "bundle", "nanopub_bundle", "output"):
        sub = raw_doc.get(wrap_k)
        if isinstance(sub, dict):
            for k in claim_keys:
                if isinstance(sub.get(k), list):
                    merged = dict(sub)
                    for meta_k in ("case_id", "curator", "created_by", "paper_authors", "self_curated_by_author"):
                        if meta_k in raw_doc and meta_k not in merged:
                            merged[meta_k] = raw_doc[meta_k]
                    return merged, sub[k]
    return raw_doc, []


def resolve_predicate_curie(raw_pred: str) -> str | None:
    p = raw_pred.strip()
    if not p:
        return None
    low = p.lower()
    if low in CONTROLLED_PREDICATE_MAP:
        return CONTROLLED_PREDICATE_MAP[low]
    if CURIE_VALID_RE.match(p):
        return p
    return None


def resolve_curator(doc: dict[str, Any], item: dict[str, Any], cli_curator: str | None = None) -> str:
    if cli_curator and cli_curator.strip():
        return cli_curator.strip()
    pub = item.get("pubinfo") if isinstance(item.get("pubinfo"), dict) else {}
    for candidate in (
        pub.get("curator"),
        pub.get("created_by"),
        item.get("curator"),
        item.get("created_by"),
        doc.get("curator"),
        doc.get("created_by"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return DEFAULT_CURATOR


def content_hash(np_item: dict[str, Any]) -> str:
    a = np_item.get("assertion") or {}
    cond_list, _ = normalize_conditions(a.get("conditions"))
    cond_str = "; ".join(cond_list)
    payload = "|".join([
        norm_ws(extract_entity_label(a.get("subject"))),
        norm_ws(str(a.get("predicate", ""))),
        norm_ws(extract_entity_label(a.get("object"))),
        norm_ws(str(a.get("polarity", "positive"))),
        norm_ws(cond_str),
    ])
    digest = hashlib.sha256(payload.encode("utf-8")).digest()
    b64 = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")[:16]
    return f"RA{b64}"


def ttl_escape(val: str) -> str:
    return (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "")
        .replace("\n", "\\n")
    )


def format_rdf_term(val: str) -> str:
    """Format a URI as <uri> if valid IRI without whitespace, else as escaped string literal."""
    s = val.strip()
    if re.match(r"^(https?://|urn:|doi:)\S+$", s) and not any(ch in s for ch in '<>" {}|\\^`'):
        if s.startswith("doi:"):
            return f"<https://doi.org/{s[4:]}>"
        return f"<{s}>"
    return f'"{ttl_escape(s)}"'


def provenance_source_value(prov: dict[str, Any]) -> str:
    """Resolve one source identifier without inventing metadata; shared by TriG and JSON-LD."""
    ids_obj = prov.get("identifiers") if isinstance(prov.get("identifiers"), dict) else {}
    raw_doi = str(prov.get("doi") or ids_obj.get("doi") or "").strip()
    if raw_doi and raw_doi.lower() != "not_reported":
        if raw_doi.lower().startswith("doi:"):
            return f"https://doi.org/{raw_doi[4:]}"
        if raw_doi.startswith(("http://", "https://")):
            return raw_doi
        return f"https://doi.org/{raw_doi}"
    return str(
        prov.get("paper_id") or ids_obj.get("local_file") or prov.get("source_title")
        or prov.get("title") or "not_reported"
    )


def jsonld_iri_or_value(value: str) -> Any:
    return {"@id": value} if re.match(r"^(https?://|urn:)\S+$", value) else value


def _flatten_json_strings(obj: Any, acc: list[str]) -> None:
    if isinstance(obj, str):
        if obj.strip():
            acc.append(obj)
    elif isinstance(obj, list):
        for item in obj:
            _flatten_json_strings(item, acc)
    elif isinstance(obj, dict):
        for v in obj.values():
            _flatten_json_strings(v, acc)


def _read_single_source(p: Path) -> str:
    suf = p.suffix.lower()
    if suf == ".pdf":
        for mod_name in ("fitz", "pdfplumber", "pypdf"):
            try:
                if mod_name == "fitz":
                    import fitz  # type: ignore

                    doc = fitz.open(str(p))
                    txt = "\n".join(page.get_text("text") or "" for page in doc)
                    doc.close()
                    return txt
                if mod_name == "pdfplumber":
                    import pdfplumber  # type: ignore

                    with pdfplumber.open(str(p)) as pdf:
                        return "\n".join(page.extract_text() or "" for page in pdf.pages)
                if mod_name == "pypdf":
                    import pypdf  # type: ignore

                    reader = pypdf.PdfReader(str(p))
                    return "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception:
                continue
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            proc = subprocess.run([pdftotext, "-enc", "UTF-8", str(p), "-"], capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                return proc.stdout
        return ""
    raw = p.read_text(encoding="utf-8-sig", errors="replace")
    if suf == ".xml":
        # Strip JATS inline tags (<sub>, <sup>, <italic>, <xref>) so verbatim quotes remain contiguous
        return re.sub(r"<[^>]+>", "", raw) + "\n" + re.sub(r"<[^>]+>", " ", raw)
    if suf == ".json":
        try:
            data = json.loads(raw)
            parts: list[str] = []
            _flatten_json_strings(data, parts)
            return "\n".join(parts)
        except Exception:
            return raw
    return raw


def load_source_text(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    if p.is_dir():
        chunks: list[str] = []
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.name.lower() not in _SKIP_DIR_FILES and f.suffix.lower() in {".txt", ".md", ".json", ".xml", ".pdf"}:
                txt = _read_single_source(f)
                if txt:
                    chunks.append(txt)
        return "\n\n".join(chunks)
    return _read_single_source(p)


def quote_grounds(quote: str, source_text: str) -> bool:
    """Whitespace, line-end hyphenation, Greek & linearized-math resilient quote grounding.

    Returns True if normalized quote is a substring of normalized source text OR has >= 80%
    normalized token overlap; returns False for truly fabricated quotes (< 80%).
    """
    nq = normalize_quote_text(quote)
    ns = normalize_quote_text(source_text)
    if not nq:
        return False
    if nq in ns:
        return True

    # Punctuation/hyphen-spaced exact substring check (handles "mu mol" vs "mumol", "cm-2" vs "cm -2")
    nq_sp = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", nq).strip()
    ns_sp = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", ns).strip()
    if nq_sp and nq_sp in ns_sp:
        return True

    nq_compact = re.sub(r"\s+", "", nq_sp)
    ns_compact = re.sub(r"\s+", "", ns_sp)
    if len(nq_compact) >= 12 and nq_compact in ns_compact:
        return True

    # Fuzzy fallback must never launder a changed measurement through high lexical overlap.
    # Exact normalized substring matches above remain untouched; this guard applies only to fallback matching.
    def numeric_tokens(text: str) -> list[str]:
        return re.findall(r"(?<![A-Za-z0-9.])[+-]?\d+(?:\.\d+)?", text)

    q_numbers = numeric_tokens(nq)
    remaining = numeric_tokens(ns)
    if q_numbers:
        for token in q_numbers:
            if token not in remaining:
                return False
            remaining.remove(token)

    # Fallback: >= 80% normalized token overlap
    qt = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", nq_sp))
    st = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", ns_sp))
    if not qt:
        return False
    # Also handle glued Greek-unit tokens like "mumol" vs "mu" + "mol"
    matched = 0
    for tok in qt:
        if tok in st or (len(tok) >= 4 and tok in ns_compact):
            matched += 1
    return (matched / len(qt)) >= 0.80


def detect_compound_assertion(stmt: str) -> list[str]:
    reasons: list[str] = []
    if len(stmt) > 280:
        reasons.append(f"length>{280} ({len(stmt)} chars)")
    if len(re.findall(r"[.!?。！？]\s+\S", stmt)) >= 1:
        reasons.append("multiple_sentences")
    m_conn = COMPOUND_CONNECTOR_RE.search(stmt)
    if m_conn:
        reasons.append(f"compound_connector({m_conn.group(0)!r})")
    if COORDINATED_VERB_RE.search(stmt):
        reasons.append("multiple_coordinated_finite_verbs")
    return reasons


def evaluate_claim(
    doc: dict[str, Any],
    np_item: dict[str, Any],
    idx: int,
    source_text: str | None = None,
    cli_curator: str | None = None,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """Evaluate a single Nanopublication claim with 2-tier severity (ERROR vs WARNING)."""
    nid = str(np_item.get("id") or np_item.get("nanopub_id") or np_item.get("claim_id") or f"np_{idx:03d}")
    a = np_item.get("assertion") if isinstance(np_item.get("assertion"), dict) else {}
    ev = np_item.get("evidence") if isinstance(np_item.get("evidence"), dict) else {}
    prov = np_item.get("provenance") if isinstance(np_item.get("provenance"), dict) else {}
    pub = np_item.get("pubinfo") if isinstance(np_item.get("pubinfo"), dict) else {}

    item_errors: list[str] = []
    item_warnings: list[str] = []

    stmt = str(a.get("statement", "")).strip()
    subj = extract_entity_label(a.get("subject"))
    raw_pred = str(a.get("predicate", "")).strip()
    pred_curie = resolve_predicate_curie(raw_pred)
    obj = extract_entity_label(a.get("object"))
    pol = str(a.get("polarity", "positive")).strip().lower()
    conditions = a.get("conditions")

    # 1. Core assertion completeness & controlled ontology predicate (ERROR)
    if not stmt or not subj or not obj:
        item_errors.append(f"{nid}: missing assertion statement, subject, or object.")
    if pred_curie is None:
        item_errors.append(
            f"{nid}: uncontrolled_predicate {raw_pred!r} (must use controlled vocabulary or ro:/biolink:/cito:/sio:/schema: CURIE)."
        )
    if pol not in VALID_POLARITIES:
        item_errors.append(f"{nid}: invalid polarity {pol!r} (expected {sorted(VALID_POLARITIES)}).")

    # 2. Compound-sentence atomicity guard (WARNING — never crashes export)
    comp_reasons = detect_compound_assertion(stmt)
    if comp_reasons:
        item_warnings.append(
            f"{nid}: compound_assertion_warning ({', '.join(comp_reasons)}): consider splitting into separate atomic triples."
        )

    # 3. Conditions are qualifiers, not discardable prose. Preserve scalar lists and sorted mappings.
    condition_values, condition_warning = normalize_conditions(conditions)
    if not condition_values:
        item_warnings.append(f"{nid}: missing assertion.conditions qualifiers (use ['unspecified_in_source'] if absent in paper).")
    if condition_warning:
        item_warnings.append(f"{nid}: {condition_warning}; qualifiers were preserved for review.")

    # 4. Evidence type, resilient verbatim quote grounding & locator (ERROR)
    ev_type_raw = str(ev.get("evidence_type", "")).strip()
    ev_type = re.sub(r"[\s-]+", "_", ev_type_raw.lower())
    ev_tier = EVIDENCE_TYPE_TO_TIER.get(ev_type)
    quote = str(ev.get("quote", "")).strip()
    locator = ev.get("locator")

    if ev_tier is None:
        item_errors.append(
            f"{nid}: invalid evidence_type {ev_type!r} (expected direct_evidence|inferred_from_data|cited_background or granular sub-type)."
        )
    if not quote:
        item_errors.append(f"{nid}: missing verbatim evidence quote.")
    else:
        if len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", quote)) < 4:
            item_warnings.append(f"{nid}: evidence_quote_minimality_review (fewer than 4 content tokens; verify sufficient context).")
        if source_text is not None and not quote_grounds(quote, source_text):
            item_errors.append(f"{nid}: evidence_quote_grounding_failed (numeric guard or < 80% normalized overlap with source text).")
    missing_locator_values = {"", "not_reported", "unknown", "n/a", "none"}
    locator_missing = not locator or (
        isinstance(locator, str) and locator.strip().lower() in missing_locator_values
    ) or (
        isinstance(locator, dict) and all(str(v or "").strip().lower() in missing_locator_values for v in locator.values())
    )
    if locator_missing:
        item_errors.append(f"{nid}: missing concrete evidence locator (page/section/paragraph/table/figure/source anchor).")

    # 5. Provenance completeness (ERROR)
    ids_obj = prov.get("identifiers") if isinstance(prov.get("identifiers"), dict) else {}
    has_paper_id = any(
        bool(str(x or "").strip())
        for x in (
            prov.get("paper_id"),
            prov.get("doi"),
            prov.get("title"),
            prov.get("source_title"),
            ids_obj.get("doi"),
            ids_obj.get("pmid"),
            ids_obj.get("arxiv"),
            ids_obj.get("local_file"),
        )
    )
    if not has_paper_id:
        item_errors.append(f"{nid}: provenance missing paper identifier (doi/paper_id/source_title/identifiers).")

    # 6. Strict Curator vs Paper-Author Isolation and publication timestamp typing (ERROR)
    created_at = str(pub.get("created_at") or "").strip()
    if created_at and not valid_xsd_datetime(created_at):
        item_errors.append(f"{nid}: invalid pubinfo.created_at xsd:dateTime lexical value {created_at!r}.")

    curator = resolve_curator(doc, np_item, cli_curator=cli_curator)
    self_curated = bool(doc.get("self_curated_by_author") or np_item.get("self_curated_by_author") or pub.get("self_curated_by_author"))

    raw_authors = prov.get("authors") or doc.get("paper_authors") or []
    if isinstance(raw_authors, str):
        raw_authors = [x.strip() for x in re.split(r"[;,]", raw_authors) if x.strip()]
    if not isinstance(raw_authors, list):
        raw_authors = [raw_authors]
    norm_authors = {
        norm_person(extract_entity_label(au))
        for au in raw_authors
        if extract_entity_label(au) and extract_entity_label(au).lower() != "not_reported"
    }

    if not self_curated:
        nc = norm_person(curator)
        if nc and nc in norm_authors:
            item_errors.append(
                f"{nid}: curator_author_conflation — curator {curator!r} matches paper author in provenance.authors; "
                f"pubinfo pav:createdBy must identify the curator/agent, strictly isolated from paper authors."
            )

    leaked_in_prov = set(prov.keys()) & {"curator", "created_by", "pav_created_by"}
    if leaked_in_prov:
        item_errors.append(
            f"{nid}: provenance_pubinfo_role_leak — curator key(s) {sorted(leaked_in_prov)} found inside provenance; move to top-level curator or pubinfo.created_by."
        )
    leaked_in_pub = set(pub.keys()) & {"paper_authors", "authors", "wasDerivedFrom", "paper_doi"}
    if leaked_in_pub:
        item_errors.append(
            f"{nid}: provenance_pubinfo_role_leak — paper-source key(s) {sorted(leaked_in_pub)} found inside pubinfo; move to provenance."
        )

    meta = {
        "id": nid,
        "predicate_curie": pred_curie,
        "evidence_tier": ev_tier,
        "curator": curator,
        "content_hash": content_hash(np_item),
        "spo": (norm_ws(subj), pred_curie or raw_pred.lower(), norm_ws(obj)),
        "polarity": pol,
    }
    return item_errors, item_warnings, meta


def validate_nanopubs(
    raw_doc: Any,
    source_text: str | None = None,
    case_doc: dict[str, Any] | None = None,
    cli_curator: str | None = None,
) -> dict[str, Any]:
    """Validate batch of Nanopublications with per-claim isolation into valid_claims[] and rejected_claims[]."""
    doc, nps = extract_claims_bundle(raw_doc)
    global_errors: list[str] = []
    warnings: list[str] = []
    valid_claims: list[dict[str, Any]] = []
    rejected_claims: list[dict[str, Any]] = []
    all_errors: list[str] = []

    seen_hashes: dict[str, str] = {}
    spo_polarity: dict[tuple[str, str, str], tuple[str, str]] = {}

    if not nps:
        global_errors.append("nanopublications/claims list is empty.")

    for idx, np_item in enumerate(nps, start=1):
        if not isinstance(np_item, dict):
            msg = f"np_{idx:03d}: item must be a JSON object."
            all_errors.append(msg)
            rejected_claims.append({"id": f"np_{idx:03d}", "index": idx, "reasons": [msg], "claim": np_item})
            continue

        item_errors, item_warnings, meta = evaluate_claim(
            doc, np_item, idx, source_text=source_text, cli_curator=cli_curator
        )
        warnings.extend(item_warnings)

        nid = meta["id"]
        ch = meta["content_hash"]
        if ch in seen_hashes:
            warnings.append(f"{nid}: duplicate semantic assertion of {seen_hashes[ch]} ({ch}).")
        else:
            seen_hashes[ch] = nid

        spo = meta["spo"]
        pol = meta["polarity"]
        if spo in spo_polarity and spo_polarity[spo][0] != pol:
            warnings.append(f"{nid}: polarity contradiction with {spo_polarity[spo][1]} on {spo}.")
        else:
            spo_polarity[spo] = (pol, nid)

        if item_errors:
            all_errors.extend(item_errors)
            rejected_claims.append({
                "id": nid,
                "index": idx,
                "reasons": item_errors,
                "claim": np_item,
            })
        else:
            enriched = dict(np_item)
            enriched["_resolved_predicate_curie"] = meta["predicate_curie"]
            enriched["_resolved_evidence_tier"] = meta["evidence_tier"]
            enriched["_resolved_curator"] = meta["curator"]
            enriched["_content_hash"] = ch
            valid_claims.append(enriched)

    if case_doc:
        oc = case_doc.get("output_contract")
        reqs = oc.get("required_fields", []) if isinstance(oc, dict) else []
        root_check = raw_doc if isinstance(raw_doc, dict) else doc
        for rf in reqs:
            if rf not in root_check and rf not in doc:
                global_errors.append(f"Missing output_contract field: {rf}")

    all_errors = global_errors + all_errors
    if len(all_errors) == 0 and len(valid_claims) > 0:
        status = "completed"
    elif len(valid_claims) > 0:
        status = "partial"
    else:
        status = "failed"

    return {
        "passed": len(all_errors) == 0,
        "status": status,
        "total_count": len(nps),
        "valid_count": len(valid_claims),
        "rejected_count": len(rejected_claims),
        "error_count": len(all_errors),
        "warning_count": len(warnings),
        "errors": all_errors,
        "global_errors": global_errors,
        "warnings": warnings,
        "rejected_claims": [{"id": r["id"], "index": r["index"], "reasons": r["reasons"]} for r in rejected_claims],
        "_doc": doc,
        "_valid_claims": valid_claims,
        "_rejected_claims_full": rejected_claims,
    }


def compile_trig(
    nps: list[dict[str, Any]],
    doc: dict[str, Any] | None = None,
    cli_curator: str | None = None,
) -> str:
    """Emit canonical 4-named-graph RDF TriG matching nanopub-py's Head/assertion/provenance/pubinfo order."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    root_doc = doc or {}
    blocks = [f"@prefix {pfx}: <{iri}> ." for pfx, iri in TRIG_PREFIXES.items()]
    blocks.append("")

    for idx, item in enumerate(nps, start=1):
        ch = item.get("_content_hash") or content_hash(item)
        base = f"https://w3id.org/np/{ch}#"
        a = item.get("assertion") or {}
        ev = item.get("evidence") or {}
        prov = item.get("provenance") or {}
        pub = item.get("pubinfo") or {}

        subj_lbl = extract_entity_label(a.get("subject"))
        obj_lbl = extract_entity_label(a.get("object"))
        raw_pred = str(a.get("predicate", "")).strip()
        pred_curie = item.get("_resolved_predicate_curie") or resolve_predicate_curie(raw_pred) or "biolink:related_to"
        ev_type = str(ev.get("evidence_type", "direct_evidence"))
        ev_tier = item.get("_resolved_evidence_tier") or EVIDENCE_TYPE_TO_TIER.get(ev_type, "direct_evidence")

        cond_list, _ = normalize_conditions(a.get("conditions"))
        cond_list = cond_list or ["unspecified_in_source"]
        cond_literals = " , ".join(f'"{ttl_escape(c)}"' for c in cond_list)

        derived_term = format_rdf_term(provenance_source_value(prov))

        source_title = str(prov.get("source_title") or prov.get("title") or prov.get("paper_id") or "not_reported")
        authors = prov.get("authors") or []
        if isinstance(authors, str):
            authors = [authors]
        author_lits = " , ".join(f'"{ttl_escape(str(au))}"' for au in authors if str(au).strip()) or '"not_reported"'
        loc_str = json.dumps(ev.get("locator", {}), ensure_ascii=False)

        curator = item.get("_resolved_curator") or resolve_curator(root_doc, item, cli_curator=cli_curator)
        created_at = str(pub.get("created_at") or now)

        blocks.extend([
            f"# --- Nanopublication {idx}: {item.get('id') or item.get('nanopub_id') or item.get('claim_id') or ch} ---",
            f"<{base}Head> {{",
            f"  <{base}> a np:Nanopublication ;",
            f"    np:hasAssertion <{base}assertion> ;",
            f"    np:hasProvenance <{base}provenance> ;",
            f"    np:hasPublicationInfo <{base}pubinfo> .",
            "}",
            f"<{base}assertion> {{",
            f"  <{base}claim> a hycl:Statement ;",
            f'    rdfs:label "{ttl_escape(str(a.get("statement", "")))}" ;',
            f'    sci:polarity "{ttl_escape(str(a.get("polarity", "positive")))}" ;',
            f"    sci:conditions {cond_literals} .",
            f"  <{base}subject> {pred_curie} <{base}object> ;",
            f'    rdfs:label "{ttl_escape(subj_lbl)}" .',
            f'  <{base}object> rdfs:label "{ttl_escape(obj_lbl)}" .',
            "}",
            f"<{base}provenance> {{",
            f"  <{base}assertion> prov:wasDerivedFrom {derived_term} ;",
            f'    dct:source "{ttl_escape(source_title)}" ;',
            f"    dct:creator {author_lits} ;",
            f'    sci:evidenceType "{ttl_escape(ev_type)}" ;',
            f'    sci:evidenceTier "{ttl_escape(ev_tier)}" ;',
            f'    sci:evidenceQuote "{ttl_escape(str(ev.get("quote", "")))}" ;',
            f'    sci:evidenceLocator "{ttl_escape(loc_str)}" .',
            "}",
            f"<{base}pubinfo> {{",
            f'  <{base}> dct:created "{ttl_escape(created_at)}"^^xsd:dateTime ;',
            f"    pav:createdBy {format_rdf_term(curator)} ;",
            f'    npx:hasContentHash "{ch}" .',
            "}",
            "",
        ])
    return "\n".join(blocks)


def compile_jsonld(
    nps: list[dict[str, Any]],
    doc: dict[str, Any] | None = None,
    cli_curator: str | None = None,
) -> dict[str, Any]:
    """Compile actual JSON-LD 1.1 named graphs in the same Head/assertion/provenance/pubinfo order as TriG."""
    root_doc = doc or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    graph: list[dict[str, Any]] = []
    for item in nps:
        ch = item.get("_content_hash") or content_hash(item)
        base = f"https://w3id.org/np/{ch}#"
        head_id, assertion_id = base + "Head", base + "assertion"
        provenance_id, pubinfo_id = base + "provenance", base + "pubinfo"
        subject_id, object_id = base + "subject", base + "object"
        curator = item.get("_resolved_curator") or resolve_curator(root_doc, item, cli_curator=cli_curator)
        a = item.get("assertion") or {}
        ev = item.get("evidence") or {}
        prov = item.get("provenance") or {}
        pub = item.get("pubinfo") if isinstance(item.get("pubinfo"), dict) else {}
        raw_pred = str(a.get("predicate", ""))
        predicate = item.get("_resolved_predicate_curie") or resolve_predicate_curie(raw_pred) or "biolink:related_to"
        ev_type = str(ev.get("evidence_type", "direct_evidence"))
        ev_tier = item.get("_resolved_evidence_tier") or EVIDENCE_TYPE_TO_TIER.get(ev_type, "direct_evidence")
        conditions, _ = normalize_conditions(a.get("conditions"))
        authors = prov.get("authors") or ["not_reported"]
        if not isinstance(authors, list):
            authors = [authors]
        created_at = str(pub.get("created_at") or now)

        graph.extend([
            {
                "@id": head_id,
                "@graph": [{
                    "@id": base,
                    "@type": "np:Nanopublication",
                    "np:hasAssertion": {"@id": assertion_id},
                    "np:hasProvenance": {"@id": provenance_id},
                    "np:hasPublicationInfo": {"@id": pubinfo_id},
                }],
            },
            {
                "@id": assertion_id,
                "@graph": [
                    {
                        "@id": base + "claim",
                        "@type": "hycl:Statement",
                        "rdfs:label": str(a.get("statement", "")),
                        "sci:polarity": str(a.get("polarity", "positive")),
                        "sci:conditions": conditions or ["unspecified_in_source"],
                    },
                    {
                        "@id": subject_id,
                        "rdfs:label": extract_entity_label(a.get("subject")),
                        predicate: {"@id": object_id},
                    },
                    {"@id": object_id, "rdfs:label": extract_entity_label(a.get("object"))},
                ],
            },
            {
                "@id": provenance_id,
                "@graph": [{
                    "@id": assertion_id,
                    "prov:wasDerivedFrom": jsonld_iri_or_value(provenance_source_value(prov)),
                    "dct:source": str(prov.get("source_title") or prov.get("title") or prov.get("paper_id") or "not_reported"),
                    "dct:creator": [extract_entity_label(au) for au in authors],
                    "sci:evidenceType": ev_type,
                    "sci:evidenceTier": ev_tier,
                    "sci:evidenceQuote": str(ev.get("quote", "")),
                    "sci:evidenceLocator": json.dumps(ev.get("locator", {}), ensure_ascii=False, sort_keys=True),
                }],
            },
            {
                "@id": pubinfo_id,
                "@graph": [{
                    "@id": base,
                    "dct:created": {"@value": created_at, "@type": "xsd:dateTime"},
                    "pav:createdBy": jsonld_iri_or_value(curator),
                    "npx:hasContentHash": ch,
                }],
            },
        ])
    return {"@context": dict(TRIG_PREFIXES), "@graph": graph}


def audit_jsonld(doc: dict[str, Any]) -> dict[str, Any]:
    """Audit JSON-LD 1.1 dataset shape, four named graphs, Head links and role isolation."""
    errors: list[str] = []
    graphs = doc.get("@graph") if isinstance(doc, dict) else None
    if not isinstance(doc.get("@context"), dict):
        errors.append("JSON-LD @context must be an object with prefix mappings.")
    if not isinstance(graphs, list) or not graphs:
        return {"passed": False, "graph_count": 0, "nanopub_count": 0, "error_count": 1, "errors": errors + ["JSON-LD @graph must be a non-empty array."]}
    if len(graphs) % 4:
        errors.append(f"Expected four JSON-LD named graphs per Nanopublication, found {len(graphs)} graph objects.")
    for start in range(0, len(graphs) - 3, 4):
        group = graphs[start:start + 4]
        ids = [g.get("@id", "") if isinstance(g, dict) else "" for g in group]
        base = ids[0][:-4] if ids[0].endswith("Head") else ""
        expected = [base + suffix for suffix in ("Head", "assertion", "provenance", "pubinfo")] if base else []
        if ids != expected:
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: invalid graph IDs/order {ids}.")
            continue
        bodies = [g.get("@graph") for g in group]
        if not all(isinstance(body, list) and body for body in bodies):
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: every named graph needs a non-empty @graph array.")
            continue
        head, assertion, provenance, pubinfo = (body[0] for body in bodies)
        if head.get("@id") != base or head.get("np:hasAssertion", {}).get("@id") != ids[1] or head.get("np:hasProvenance", {}).get("@id") != ids[2] or head.get("np:hasPublicationInfo", {}).get("@id") != ids[3]:
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: Head subject or graph links are inconsistent.")
        if not any(node.get("@type") == "hycl:Statement" for node in bodies[1] if isinstance(node, dict)):
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: assertion graph lacks hycl:Statement.")
        if provenance.get("@id") != ids[1] or "prov:wasDerivedFrom" not in provenance or "dct:creator" not in provenance:
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: provenance is not anchored on the assertion or lacks source/authors.")
        if pubinfo.get("@id") != base or "pav:createdBy" not in pubinfo or "dct:created" not in pubinfo:
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: pubinfo is not anchored on the Nanopublication or lacks curator/time.")
        if "pav:createdBy" in provenance or "dct:creator" in pubinfo:
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: curator/paper-author role leakage.")
        created = pubinfo.get("dct:created")
        if isinstance(created, dict) and (created.get("@type") != "xsd:dateTime" or not valid_xsd_datetime(str(created.get("@value", "")))):
            errors.append(f"JSON-LD NP block #{start // 4 + 1}: invalid typed dct:created value.")
    ids_all = [g.get("@id") for g in graphs if isinstance(g, dict)]
    if len(ids_all) != len(set(ids_all)):
        errors.append("JSON-LD named graph IDs must be pairwise distinct.")
    return {"passed": not errors, "graph_count": len(graphs), "nanopub_count": len(graphs) // 4, "error_count": len(errors), "errors": errors}


def _strip_trig_comments_and_strings(trig_text: str) -> tuple[str, list[str]]:
    """Scan TriG text verifying valid string/IRI escaping and returning a mask with strings/IRIs/comments neutralized."""
    errors: list[str] = []
    out: list[str] = []
    i = 0
    n = len(trig_text)
    line_no = 1
    while i < n:
        ch = trig_text[i]
        if ch == "\n":
            line_no += 1
            out.append("\n")
            i += 1
        elif ch == "#":
            while i < n and trig_text[i] != "\n":
                i += 1
        elif ch == '"':
            if trig_text[i:i + 3] == '"""':
                end = trig_text.find('"""', i + 3)
                if end == -1:
                    errors.append(f"line {line_no}: unterminated triple-quoted string literal.")
                    break
                line_no += trig_text[i:end + 3].count("\n")
                out.append(" __STR__ ")
                i = end + 3
            else:
                i += 1
                closed = False
                while i < n:
                    c = trig_text[i]
                    if c == "\\":
                        i += 2
                        continue
                    if c == "\n":
                        errors.append(f"line {line_no}: unescaped raw newline inside string literal.")
                        line_no += 1
                        break
                    if c == '"':
                        closed = True
                        i += 1
                        break
                    i += 1
                if not closed:
                    errors.append(f"line {line_no}: unterminated string literal.")
                out.append(" __STR__ ")
        elif ch == "<":
            end = trig_text.find(">", i + 1)
            if end == -1:
                errors.append(f"line {line_no}: unterminated IRI starting with '<'.")
                break
            iri = trig_text[i + 1:end]
            if any(ws in iri for ws in (" ", "\t", "\n", "\r")):
                errors.append(f"line {line_no}: invalid whitespace inside IRI <{iri[:60]}>.")
            out.append(f" <{iri}> ")
            i = end + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out), errors


def audit_trig(trig_text: str) -> dict[str, Any]:
    """Deterministic TriG syntax, balanced braces, 4-named-graph invariant & prefix completeness auditor."""
    masked, lex_errors = _strip_trig_comments_and_strings(trig_text)
    errors = list(lex_errors)
    warnings: list[str] = []

    for dt_match in re.finditer(r'"((?:\\.|[^"\\])*)"\^\^xsd:dateTime\b', trig_text):
        lexical = re.sub(r"\\(.)", r"\1", dt_match.group(1))
        if not valid_xsd_datetime(lexical):
            errors.append(f"Invalid xsd:dateTime lexical value: {lexical!r}.")

    declared_prefixes: set[str] = set()
    for m in re.finditer(r"@prefix\s+([A-Za-z_][A-Za-z0-9_\-]*):\s*<([^>]+)>\s*\.", masked):
        declared_prefixes.add(m.group(1))

    depth = 0
    graph_bodies: list[tuple[str, str]] = []
    cur_start = -1
    cur_header = ""
    for idx, ch in enumerate(masked):
        if ch == "{":
            if depth == 0:
                prev_chunk = masked[max(0, idx - 200):idx].strip().splitlines()
                cur_header = prev_chunk[-1].strip() if prev_chunk else ""
                cur_start = idx + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                errors.append("Unbalanced braces: unexpected closing '}' in TriG.")
                break
            if depth == 0 and cur_start != -1:
                body = masked[cur_start:idx].strip()
                graph_bodies.append((cur_header, body))
                cur_start = -1
    if depth != 0:
        errors.append(f"Unbalanced braces: {depth} unclosed '{{' block(s) in TriG.")

    if not graph_bodies:
        errors.append("No named graph blocks found in TriG output.")
    else:
        for hdr, body in graph_bodies:
            if not body:
                errors.append(f"Empty named graph body for {hdr!r}.")
        if len(graph_bodies) % 4 != 0:
            errors.append(
                f"Expected multiple of 4 named graphs (Head/assertion/provenance/pubinfo), found {len(graph_bodies)}."
            )
        for i in range(0, len(graph_bodies) - 3, 4):
            h_hdr, h_body = graph_bodies[i]
            a_hdr, a_body = graph_bodies[i + 1]
            p_hdr, p_body = graph_bodies[i + 2]
            u_hdr, u_body = graph_bodies[i + 3]
            if "Head" not in h_hdr or "np:hasAssertion" not in h_body or "np:hasProvenance" not in h_body or "np:hasPublicationInfo" not in h_body:
                errors.append(f"NP block #{i // 4 + 1}: Head graph missing required np:hasAssertion/hasProvenance/hasPublicationInfo links.")
            if "assertion" not in a_hdr or "hycl:Statement" not in a_body:
                errors.append(f"NP block #{i // 4 + 1}: assertion graph missing hycl:Statement.")
            if "provenance" not in p_hdr or "prov:wasDerivedFrom" not in p_body:
                errors.append(f"NP block #{i // 4 + 1}: provenance graph missing prov:wasDerivedFrom.")
            if "pubinfo" not in u_hdr or "pav:createdBy" not in u_body:
                errors.append(f"NP block #{i // 4 + 1}: pubinfo graph missing pav:createdBy.")

            group = [h_hdr, a_hdr, p_hdr, u_hdr]
            ids: list[str] = []
            for hdr in group:
                m_id = re.fullmatch(r"<([^>]+)>", hdr.strip())
                ids.append(m_id.group(1) if m_id else "")
            if not all(ids):
                errors.append(f"NP block #{i // 4 + 1}: every graph header must be one absolute IRI.")
            else:
                base = ids[0][:-4] if ids[0].endswith("Head") else ""
                expected = [base + s for s in ("Head", "assertion", "provenance", "pubinfo")] if base else []
                if ids != expected:
                    errors.append(f"NP block #{i // 4 + 1}: graph IRIs must share one base and use Head/assertion/provenance/pubinfo exactly.")
                elif (
                    f"<{base}>" not in h_body
                    or "np:Nanopublication" not in h_body
                    or f"<{base}assertion>" not in p_body
                    or f"<{base}>" not in u_body
                ):
                    errors.append(f"NP block #{i // 4 + 1}: Head/provenance/pubinfo subject anchors do not match their declared graph IRIs.")
                if "pav:createdBy" in p_body or "dct:creator" in u_body:
                    errors.append(f"NP block #{i // 4 + 1}: curator/paper-author role leaked across provenance/pubinfo graphs.")
        graph_ids = [re.fullmatch(r"<([^>]+)>", hdr.strip()).group(1) for hdr, _ in graph_bodies if re.fullmatch(r"<([^>]+)>", hdr.strip())]
        if len(graph_ids) != len(set(graph_ids)):
            errors.append("Named graph IRIs must be pairwise distinct.")

    body_only = re.sub(r"@prefix\s+[A-Za-z_][A-Za-z0-9_\-]*:\s*<[^>]+>\s*\.", "", masked)
    body_only = re.sub(r"<[^>]*>", " ", body_only)
    used_prefixes: set[str] = set()
    for m in re.finditer(r"(?<![A-Za-z0-9_.\-])([A-Za-z_][A-Za-z0-9_\-]*):([A-Za-z0-9_.\-]+)", body_only):
        used_prefixes.add(m.group(1))
    undeclared = sorted(used_prefixes - declared_prefixes)
    for pfx in undeclared:
        errors.append(f"undeclared_prefix: CURIE prefix '{pfx}:' used without @prefix declaration.")

    rdflib_verified = False
    try:
        import rdflib  # type: ignore

        ds = rdflib.Dataset()
        ds.parse(data=trig_text, format="trig")
        rdflib_verified = True
    except ImportError:
        pass
    except Exception as exc:
        errors.append(f"rdflib TriG parse error: {exc}")

    return {
        "passed": len(errors) == 0,
        "graph_count": len(graph_bodies),
        "nanopub_count": len(graph_bodies) // 4 if len(graph_bodies) % 4 == 0 else 0,
        "declared_prefixes": sorted(declared_prefixes),
        "used_prefixes": sorted(used_prefixes),
        "undeclared_prefixes": undeclared,
        "rdflib_verified": rdflib_verified,
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings,
    }


def strip_internal_fields(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]


def run_self_test() -> int:
    src = (
        "In Table 2 (p. 5), the photo-\ncatalyst α-Fe₂O₃/NiFe–LDH decreases the OER overpotential to 210 mV "
        "at 10 mA cm⁻² in 1 M KOH while yielding 4.8 μmol g⁻¹ h⁻¹ CO₂ reduction. "
        "Under the same alkaline conditions, Fe-doping increases active site turnover frequency by 3.2-fold."
    )

    # 1. Direct result.json loading (`claims` key) + hyphenation/Greek/linearized-math resilient quote grounding
    #    + 2-tier severity (compound_assertion_warning stays valid!) + fabricated quote isolation into rejected_claims[]
    result_style_doc = {
        "case_id": "test-np-v4",
        "curator": "urn:agent:harbor-v4-curator",
        "claims": [
            {
                "id": "np_001",
                "assertion": {
                    "statement": "α-Fe2O3/NiFe-LDH photocatalyst decreases OER overpotential to 210 mV at 10 mA cm^-2 in 1 M KOH.",
                    "subject": {"label": "alpha-Fe2O3/NiFe-LDH photocatalyst", "type": "catalyst"},
                    "predicate": "decreases",
                    "object": {"label": "OER overpotential", "type": "metric"},
                    "polarity": "positive",
                    "conditions": ["10 mA cm^-2", "1 M KOH"],
                },
                "evidence": {
                    "evidence_type": "direct_evidence",
                    # Line-end hyphenation repaired ("photocatalyst"), Greek normalized ("alpha", "mu"), subscripts/superscripts ("Fe2O3", "cm^-2", "CO2")!
                    "quote": "the photocatalyst alpha-Fe2O3/NiFe-LDH decreases the OER overpotential to 210 mV at 10 mA cm^-2 in 1 M KOH while yielding 4.8 mu mol g^-1 h^-1 CO2 reduction",
                    "locator": {"page": 5, "table": "Table 2"},
                },
                "provenance": {"doi": "10.1000/demo.2025", "title": "LDH Photocatalyst Study", "authors": ["Wei Zhang", "Li Chen"], "year": 2025},
            },
            {
                "id": "np_002",
                "assertion": {
                    "statement": "Fe-doping increases active site turnover frequency by 3.2-fold and decreases overpotential whereas bare Ni(OH)2 degrades.",
                    "subject": "Fe-doping",
                    "predicate": "biolink:associated_with",
                    "object": "active site turnover frequency",
                    "polarity": "positive",
                    "conditions": "1 M KOH",
                },
                "evidence": {
                    "evidence_type": "inferred_from_data",
                    "quote": "Fe-doping increases active site turnover frequency by 3.2-fold",
                    "locator": {"page": 5, "section": "Results"},
                },
                "provenance": {"doi": "10.1000/demo.2025", "title": "LDH Photocatalyst Study", "authors": ["Wei Zhang", "Li Chen"], "year": 2025},
            },
            {
                "id": "np_bad_quote",
                "assertion": {
                    "statement": "Platinum achieves 99.9% selectivity at 900 K.",
                    "subject": "Platinum",
                    "predicate": "has_property",
                    "object": "99.9% selectivity",
                    "polarity": "positive",
                    "conditions": "900 K",
                },
                "evidence": {
                    "evidence_type": "direct_evidence",
                    "quote": "This completely fabricated quote does not exist anywhere in the source paper.",
                    "locator": {"page": 9},
                },
                "provenance": {"doi": "10.1000/demo.2025", "authors": ["Wei Zhang"], "year": 2025},
            },
        ],
    }

    rep = validate_nanopubs(result_style_doc, src)
    assert rep["status"] == "partial" and rep["valid_count"] == 2 and rep["rejected_count"] == 1, rep
    assert rep["rejected_claims"][0]["id"] == "np_bad_quote"
    assert any("evidence_quote_grounding_failed" in r for r in rep["rejected_claims"][0]["reasons"])
    assert any("compound_assertion_warning" in w for w in rep["warnings"]), rep["warnings"]

    # Also verify `assertions` wrapper key loads directly
    assertions_style_doc = {"case_id": "test-assertions-key", "curator": "urn:agent:harbor-v4-curator", "assertions": [result_style_doc["claims"][0]]}
    rep_a = validate_nanopubs(assertions_style_doc, src)
    assert rep_a["passed"] and rep_a["valid_count"] == 1, rep_a

    # 2. 4-named-graph TriG + JSON-LD compilation verifying strict curator vs paper-author isolation
    valid_claims = rep["_valid_claims"]
    trig = compile_trig(valid_claims, doc=rep["_doc"])
    trig_rep = audit_trig(trig)
    assert trig_rep["passed"] and trig_rep["graph_count"] == 8 and trig_rep["nanopub_count"] == 2, trig_rep
    assert "pav:createdBy <urn:agent:harbor-v4-curator>" in trig
    assert 'dct:creator "Wei Zhang" , "Li Chen"' in trig

    jld = compile_jsonld(valid_claims, doc=rep["_doc"])
    assert len(jld["@graph"]) == 8
    assert [g["@id"].rsplit("#", 1)[1] for g in jld["@graph"][:4]] == ["Head", "assertion", "provenance", "pubinfo"]
    pub_graph = jld["@graph"][3]["@graph"][0]
    prov_graph = jld["@graph"][2]["@graph"][0]
    assert pub_graph["pav:createdBy"] == {"@id": "urn:agent:harbor-v4-curator"}
    assert "Wei Zhang" in prov_graph["dct:creator"]
    jld_audit = audit_jsonld(jld)
    assert jld_audit["passed"] and jld_audit["nanopub_count"] == 2, jld_audit
    broken_jld = json.loads(json.dumps(jld))
    broken_jld["@graph"][3]["@graph"][0]["dct:creator"] = ["Wei Zhang"]
    assert not audit_jsonld(broken_jld)["passed"]

    # Numeric-changing paraphrase must not exploit the 80% lexical-overlap fallback.
    assert not quote_grounds("the overpotential is 210 mV in 1 M KOH", "the overpotential is 120 mV in 1 M KOH")
    structured_conditions, condition_warning = normalize_conditions({"pH": 7, "temperature": "300 K"})
    assert structured_conditions == ["pH=7", "temperature=300 K"] and condition_warning is None

    # 3. Adversarial: Curator vs Paper-Author Conflation + Role Leak + Uncontrolled Predicate
    conflated_doc = {
        "case_id": "test-conflation",
        "curator": "Wei Zhang",
        "nanopublications": [
            {
                "id": "np_conflate",
                "assertion": {
                    "statement": "NiFe-LDH transforms OER overpotential.",
                    "subject": "NiFe-LDH",
                    "predicate": "magic_transforms",
                    "object": "OER overpotential",
                    "polarity": "positive",
                    "conditions": "1 M KOH",
                },
                "evidence": {
                    "evidence_type": "direct_evidence",
                    "quote": "decreases the OER overpotential to 210 mV",
                    "locator": {"page": 5},
                },
                "provenance": {"doi": "10.1000/demo.2025", "authors": ["Wei Zhang"], "year": 2025, "curator": "bad_leak"},
            }
        ],
    }
    rep_conf = validate_nanopubs(conflated_doc, src)
    assert not rep_conf["passed"] and rep_conf["rejected_count"] == 1
    reasons_joined = " ".join(rep_conf["errors"])
    assert "curator_author_conflation" in reasons_joined, rep_conf["errors"]
    assert "provenance_pubinfo_role_leak" in reasons_joined, rep_conf["errors"]
    assert "uncontrolled_predicate" in reasons_joined, rep_conf["errors"]

    # Pubinfo paper-author leakage and invalid xsd:dateTime are isolated per claim.
    role_doc = json.loads(json.dumps(assertions_style_doc))
    role_doc["assertions"][0]["pubinfo"] = {"created_at": "2025-99-99", "authors": ["Wei Zhang"]}
    rep_role = validate_nanopubs(role_doc, src)
    assert rep_role["rejected_count"] == 1 and rep_role["valid_count"] == 0
    assert any("invalid pubinfo.created_at" in e for e in rep_role["errors"])
    assert any("provenance_pubinfo_role_leak" in e for e in rep_role["errors"])

    # A missing concrete locator cannot be hidden behind 'not_reported'.
    locator_doc = json.loads(json.dumps(assertions_style_doc))
    locator_doc["assertions"][0]["evidence"]["locator"] = {"page": "not_reported"}
    assert validate_nanopubs(locator_doc, src)["rejected_count"] == 1

    # 4. Adversarial: TriG corruption detection (undeclared prefix, unbalanced braces, empty named graph)
    bad_trig_undeclared = trig.replace("biolink:associated_with", "foo:unknownPred")
    r_bad_pfx = audit_trig(bad_trig_undeclared)
    assert not r_bad_pfx["passed"] and "foo" in r_bad_pfx["undeclared_prefixes"], r_bad_pfx

    bad_trig_brace = trig + "\n<https://w3id.org/np/broken#Head> {\n"
    r_bad_brace = audit_trig(bad_trig_brace)
    assert not r_bad_brace["passed"] and any("Unbalanced braces" in e for e in r_bad_brace["errors"]), r_bad_brace

    bad_trig_empty = "@prefix np: <http://www.nanopub.org/nschema#> .\n<urn:x#Head> { }\n"
    r_bad_empty = audit_trig(bad_trig_empty)
    assert not r_bad_empty["passed"] and any("Empty named graph" in e for e in r_bad_empty["errors"]), r_bad_empty

    bad_trig_date = re.sub(r'"[^"]*"\^\^xsd:dateTime', '"not-a-date"^^xsd:dateTime', trig, count=1)
    assert not audit_trig(bad_trig_date)["passed"]
    bad_trig_role = trig.replace("pav:createdBy", "dct:creator", 1)
    assert not audit_trig(bad_trig_role)["passed"]

    print(
        f"nanopub_toolkit.py V5 self-test PASSED "
        f"(direct result.json claims/assertions loading, hyphen/Greek/math-tolerant quote grounding vs fabricated isolation, "
        f"2-tier severity, curator/author isolation, 4-graph TriG + JSON-LD, audit-trig corruption catch, "
        f"rdflib_verified={trig_rep['rdflib_verified']})"
    )
    return 0


def _run_export(args: argparse.Namespace) -> int:
    raw_doc = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    src = load_source_text(args.source)
    case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if getattr(args, "case", None) and Path(args.case).exists() else None
    rep = validate_nanopubs(raw_doc, src, case_doc=case_doc, cli_curator=args.curator)
    doc = rep["_doc"]
    valid_claims = rep["_valid_claims"]
    rejected_full = rep["_rejected_claims_full"]

    trig_text = compile_trig(valid_claims, doc=doc, cli_curator=args.curator) if valid_claims else ""
    jld_obj = compile_jsonld(valid_claims, doc=doc, cli_curator=args.curator)
    trig_audit = audit_trig(trig_text) if valid_claims else {"passed": False, "graph_count": 0, "errors": ["No valid claims to export."]}
    jsonld_audit = audit_jsonld(jld_obj) if valid_claims else {"passed": False, "graph_count": 0, "errors": ["No valid claims to export."]}

    Path(args.out_trig).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_trig).write_text(trig_text, encoding="utf-8")
    Path(args.out_jsonld).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_jsonld).write_text(json.dumps(jld_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(
            json.dumps(strip_internal_fields(valid_claims), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.out_rejected:
        Path(args.out_rejected).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_rejected).write_text(json.dumps(rejected_full, ensure_ascii=False, indent=2), encoding="utf-8")

    export_summary = {
        "status": rep["status"] if trig_audit["passed"] and jsonld_audit["passed"] else "failed",
        "total_count": rep["total_count"],
        "valid_count": rep["valid_count"],
        "rejected_count": rep["rejected_count"],
        "rejected_claims": rep["rejected_claims"],
        "warnings": rep["warnings"],
        "trig_audit": trig_audit,
        "jsonld_audit": jsonld_audit,
    }
    txt = json.dumps(export_summary, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(txt, encoding="utf-8")
    print(txt)
    # Item-level hard errors are isolated and do not block valid exports. Bundle/contract errors still return 1.
    return 0 if (not rep["global_errors"] and rep["valid_count"] > 0 and trig_audit["passed"] and jsonld_audit["passed"]) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Nanopublication V5 validator, fault-tolerant exporter & TriG/JSON-LD named-graph auditor (Reading-14).")
    sub = ap.add_subparsers(dest="cmd")

    p_val = sub.add_parser("validate", help="Validate Nanopublication claims (reads claims.json or /app/output/result.json directly)")
    p_val.add_argument("--input", required=True, help="Input JSON (result.json or claims.json with nanopublications/claims/assertions)")
    p_val.add_argument("--source", help="Optional source paper file or /input directory for resilient verbatim quote grounding")
    p_val.add_argument("--case", help="Optional /input/case.json path")
    p_val.add_argument("--curator", help="Optional curator/agent URI or identifier (strictly for :pubinfo pav:createdBy)")
    p_val.add_argument("--report", help="Optional output validation_report.json path")

    for cmd_name, help_txt in (
        ("export", "1-command validate + partial-isolation + 4-graph TriG & JSON-LD export + automatic audit-trig"),
        ("build", "Alias for export: 1-command validate + partial-isolation + TriG/JSON-LD + audit-trig"),
    ):
        p_exp = sub.add_parser(cmd_name, help=help_txt)
        p_exp.add_argument("--input", required=True, help="Input JSON (/app/output/result.json or /app/work/claims.json)")
        p_exp.add_argument("--out-trig", required=True, help="Output canonical 4-graph .trig path")
        p_exp.add_argument("--out-jsonld", required=True, help="Output JSON-LD 1.1 .jsonld path")
        p_exp.add_argument("--out-json", help="Optional output validated clean nanopubs.json array path")
        p_exp.add_argument("--out-rejected", help="Optional output rejected_claims.json path")
        p_exp.add_argument("--source", help="Optional source paper file or /input directory; isolates bad quotes instead of crashing")
        p_exp.add_argument("--case", help="Optional /input/case.json path")
        p_exp.add_argument("--curator", help="Optional curator/agent URI or identifier for :pubinfo pav:createdBy")
        p_exp.add_argument("--report", help="Optional export summary & TriG audit report JSON path")

    p_at = sub.add_parser("audit-trig", help="Audit a TriG file for balanced braces, 4 non-empty graphs & prefix completeness")
    p_at.add_argument("--trig", required=True, help="Input .trig file to audit")
    p_at.add_argument("--report", help="Optional output trig_audit_report.json path")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "validate":
        raw_doc = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        src = load_source_text(args.source)
        case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        rep = validate_nanopubs(raw_doc, src, case_doc, cli_curator=args.curator)
        public_rep = {k: v for k, v in rep.items() if not k.startswith("_")}
        txt = json.dumps(public_rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    if args.cmd in ("export", "build"):
        return _run_export(args)

    if args.cmd == "audit-trig":
        trig_text = Path(args.trig).read_text(encoding="utf-8-sig")
        rep = audit_trig(trig_text)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
