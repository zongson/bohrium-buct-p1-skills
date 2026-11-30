#!/usr/bin/env python3
"""Zero-dependency V5-red Nanopublication validator/exporter/auditor (Reading-14).

Direct ``result.json -> export/build -> audit`` workflow with per-claim isolation.
Unlike V4, quote grounding requires an exact normalized passage or a local ordered
window; global bag-of-words overlap is never sufficient. Source discovery excludes
generated artifacts, publication timestamps are deterministic/input-derived, and
both TriG and JSON-LD carry four distinct, role-checked named graphs per claim.
Compound/optional-field findings are warnings; malformed structure, role leakage,
and unavailable/ungrounded evidence are errors. Export returns 0 for an honestly
partial batch with at least one valid claim, and 1 for global failure/no valid claims.
"""

from __future__ import annotations

import argparse
import base64
import difflib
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
# Never ground a claim against prompts, prior answers, exports, or audit reports.
# These generated artifacts can otherwise make an unsupported quote self-grounding.
_SKIP_DIR_FILES = {
    "case.json", "task.md", "result.json", "readme.md", "skill.md",
    "claims.json", "nanopubs.json", "nanopubs.jsonld", "nanopubs.trig",
    "rejected_claims.json", "validation_report.json", "export_report.json",
    "trig_audit_report.json", "benchmark_results.json", "benchmark_summary.json",
}
GRAPH_ORDER = ("Head", "assertion", "provenance", "pubinfo")


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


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


def valid_entity(val: Any) -> bool:
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, dict):
        chosen = val.get("label") or val.get("name") or val.get("id")
        return isinstance(chosen, str) and bool(chosen.strip())
    return False


def normalize_author_names(raw_authors: Any) -> list[str]:
    if isinstance(raw_authors, str):
        raw_authors = [x.strip() for x in re.split(r"[;,]", raw_authors) if x.strip()]
    if not isinstance(raw_authors, list):
        return []
    names: list[str] = []
    for author in raw_authors:
        if isinstance(author, dict):
            candidate = author.get("name") or author.get("orcid") or author.get("id") or ""
        else:
            candidate = author
        if isinstance(candidate, str) and candidate.strip():
            names.append(candidate.strip())
    return names


def canonical_created_at(*values: Any) -> str | None:
    """Return an input-derived UTC timestamp; never inject the wall clock."""
    raw = next((v.strip() for v in values if isinstance(v, str) and v.strip()), "")
    if not raw or raw.lower() == "not_reported":
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid_publication_timestamp: {raw!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"invalid_publication_timestamp_timezone: {raw!r}")
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalized_field_names(value: dict[str, Any]) -> set[str]:
    return {re.sub(r"[^a-z0-9]", "", str(k).lower()) for k in value}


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
    raw_assertion = np_item.get("assertion")
    a = raw_assertion if isinstance(raw_assertion, dict) else {}
    cond = a.get("conditions", "")
    cond_str = "; ".join(str(x) for x in cond) if isinstance(cond, list) else str(cond)
    payload = "|".join([
        norm_ws(str(a.get("statement", ""))),
        norm_ws(extract_entity_label(a.get("subject"))),
        norm_ws(resolve_predicate_curie(str(a.get("predicate", ""))) or str(a.get("predicate", ""))),
        norm_ws(extract_entity_label(a.get("object"))),
        norm_ws(str(a.get("polarity", "positive"))),
        norm_ws(cond_str),
    ])
    digest = hashlib.sha256(payload.encode("utf-8")).digest()
    b64 = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")[:16]
    return f"RA{b64}"


def ttl_escape(val: str) -> str:
    """Escape every Turtle short-string control character deterministically."""
    short = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r",
             "\t": "\\t", "\b": "\\b", "\f": "\\f"}
    return "".join(short.get(ch, ch if ord(ch) >= 0x20 and ord(ch) != 0x7F else f"\\u{ord(ch):04X}") for ch in str(val))


def format_rdf_term(val: str) -> str:
    """Format a URI as <uri> if valid IRI without whitespace, else as escaped string literal."""
    s = val.strip()
    if re.match(r"^(https?://|urn:|doi:)\S+$", s) and not any(ch in s for ch in '<>" {}|\\^`'):
        if s.startswith("doi:"):
            return f"<https://doi.org/{s[4:]}>"
        return f"<{s}>"
    return f'"{ttl_escape(s)}"'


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
    """Load real source material; never silently disable a requested grounding check."""
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        raise ValueError(f"source_path_not_found: {p}")
    if p.is_file() and p.name.lower() in _SKIP_DIR_FILES:
        raise ValueError(f"source_artifact_pollution: refusing generated/non-source file {p.name}")
    if p.is_dir():
        chunks: list[str] = []
        accepted: list[str] = []  # deterministic inventory retained for debugging only
        for f in sorted(p.rglob("*")):
            if not f.is_file() or f.name.lower() in _SKIP_DIR_FILES:
                continue
            if any(part.lower() in {"__pycache__", ".git", "output"} for part in f.parts):
                continue
            if f.suffix.lower() in {".txt", ".md", ".json", ".xml", ".pdf"}:
                txt = _read_single_source(f)
                if txt.strip():
                    chunks.append(txt)
                    accepted.append(str(f.relative_to(p)))
        if not chunks:
            raise ValueError(f"source_no_eligible_material: {p}")
        return "\n\n".join(chunks)
    return _read_single_source(p)


def quote_grounds(quote: str, source_text: str) -> bool:
    """Ground in a passage, not in the source-wide bag of words.

    Exact normalized text is preferred. For small OCR/JATS token changes, compare
    only bounded windows anchored by a rare token. At least 90% of quote tokens
    must match *in order*, and every numeric/negation token must survive. Merely
    rearranging words already present elsewhere in a paper therefore cannot pass.
    """
    nq = normalize_quote_text(quote)
    ns = normalize_quote_text(source_text)
    if not nq:
        return False
    if nq in ns:
        return True
    nq_sp = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", nq).strip()
    ns_sp = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", ns).strip()
    if nq_sp and nq_sp in ns_sp:
        return True
    # Compact matching addresses glued Greek/unit tokens without allowing reordering.
    if len(nq_sp) >= 12 and nq_sp.replace(" ", "") in ns_sp.replace(" ", ""):
        return True

    qt = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", nq_sp)
    st = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", ns_sp)
    if len(qt) < 4 or not st:
        return False
    counts: dict[str, int] = {}
    for tok in st:
        counts[tok] = counts.get(tok, 0) + 1
    anchor_index = min(range(len(qt)), key=lambda i: (counts.get(qt[i], 0), i))
    anchor = qt[anchor_index]
    positions = [i for i, tok in enumerate(st) if tok == anchor]
    if not positions:
        return False
    critical = {tok for tok in qt if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", tok) or tok in {"no", "not", "never", "neither"}}
    seen_windows: set[tuple[int, int]] = set()
    for pos in positions:
        for shift in (-1, 0, 1):
            start = pos - anchor_index + shift
            for width in range(max(1, len(qt) - 1), len(qt) + 2):
                end = start + width
                if start < 0 or end > len(st) or (start, end) in seen_windows:
                    continue
                seen_windows.add((start, end))
                window = st[start:end]
                matcher = difflib.SequenceMatcher(None, qt, window, autojunk=False)
                blocks = matcher.get_matching_blocks()
                matched = sum(block.size for block in blocks)
                if matched / len(qt) < 0.90 or matcher.ratio() < 0.90:
                    continue
                matched_q = {j for block in blocks for j in range(block.a, block.a + block.size)}
                if any(tok not in {qt[j] for j in matched_q} for tok in critical):
                    continue
                return True
    return False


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

    for container_name, original, normalized in (("assertion", np_item.get("assertion"), a), ("evidence", np_item.get("evidence"), ev), ("provenance", np_item.get("provenance"), prov), ("pubinfo", np_item.get("pubinfo"), pub)):
        if original is not None and not isinstance(original, dict):
            item_errors.append(f"{nid}: malformed_{container_name}_object (expected JSON object).")

    stmt = a.get("statement", "").strip() if isinstance(a.get("statement", ""), str) else ""
    subj = extract_entity_label(a.get("subject"))
    raw_pred = a.get("predicate", "").strip() if isinstance(a.get("predicate", ""), str) else ""
    pred_curie = resolve_predicate_curie(raw_pred)
    obj = extract_entity_label(a.get("object"))
    pol = str(a.get("polarity", "positive")).strip().lower()
    conditions = a.get("conditions")

    # 1. Core assertion completeness & controlled ontology predicate (ERROR)
    if not isinstance(a.get("statement"), str) or not valid_entity(a.get("subject")) or not valid_entity(a.get("object")):
        item_errors.append(f"{nid}: missing_or_malformed_assertion statement, subject, or object.")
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

    # 3. Conditions are recommended, but a malformed container is a structural error.
    if conditions is not None and not isinstance(conditions, (str, list)):
        item_errors.append(f"{nid}: malformed_conditions (expected string or array of strings).")
    elif isinstance(conditions, list) and any(not isinstance(c, str) for c in conditions):
        item_errors.append(f"{nid}: malformed_conditions (every array item must be a string).")
    elif conditions is None or (isinstance(conditions, str) and not conditions.strip()) or (
        isinstance(conditions, list) and len([c for c in conditions if c.strip()]) == 0
    ):
        item_warnings.append(f"{nid}: missing assertion.conditions qualifiers (use ['unspecified_in_source'] if absent in paper).")

    # 4. Evidence type, passage-local verbatim grounding & locator (ERROR)
    ev_type = ev.get("evidence_type", "").strip() if isinstance(ev.get("evidence_type", ""), str) else ""
    ev_tier = EVIDENCE_TYPE_TO_TIER.get(ev_type)
    quote = ev.get("quote", "").strip() if isinstance(ev.get("quote", ""), str) else ""
    locator = ev.get("locator")

    if ev_tier is None:
        item_errors.append(
            f"{nid}: invalid evidence_type {ev_type!r} (expected direct_evidence|inferred_from_data|cited_background or granular sub-type)."
        )
    if not isinstance(ev.get("quote"), str) or not quote:
        item_errors.append(f"{nid}: missing_or_malformed_verbatim_evidence_quote.")
    elif source_text is not None and not quote_grounds(quote, source_text):
        item_errors.append(f"{nid}: evidence_quote_grounding_failed (no exact normalized passage or ordered local match).")
    if not isinstance(locator, (str, dict)) or not locator:
        item_errors.append(f"{nid}: missing_or_malformed_evidence_locator (expected non-empty string/object).")
    elif isinstance(locator, str) and not locator.strip():
        item_errors.append(f"{nid}: empty_evidence_locator.")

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

    # 6. Strict Curator vs Paper-Author Isolation (ERROR). The string "false" is not True.
    curator = resolve_curator(doc, np_item, cli_curator=cli_curator)
    self_curated = any(v is True for v in (doc.get("self_curated_by_author"), np_item.get("self_curated_by_author"), pub.get("self_curated_by_author")))
    raw_authors = normalize_author_names(prov.get("authors") or doc.get("paper_authors") or [])
    norm_authors = {norm_person(au) for au in raw_authors if au.lower() != "not_reported"}
    if not self_curated and curator != DEFAULT_CURATOR:
        nc = norm_person(curator)
        if nc and nc in norm_authors:
            item_errors.append(
                f"{nid}: curator_author_conflation — curator {curator!r} matches paper author in provenance.authors; "
                f"pubinfo pav:createdBy must identify the curator/agent, strictly isolated from paper authors."
            )

    leaked_in_prov = normalized_field_names(prov) & {"curator", "createdby", "pavcreatedby", "publicationinfo"}
    if leaked_in_prov:
        item_errors.append(
            f"{nid}: provenance_pubinfo_role_leak — curator key(s) {sorted(leaked_in_prov)} found inside provenance; move to top-level curator or pubinfo.created_by."
        )
    leaked_in_pub = normalized_field_names(pub) & {"paperauthors", "authors", "dctcreator", "wasderivedfrom", "provwasderivedfrom", "paperdoi", "doi", "dctsource", "sourcetitle", "evidencequote"}
    if leaked_in_pub:
        item_errors.append(
            f"{nid}: provenance_pubinfo_role_leak — paper-source key(s) {sorted(leaked_in_pub)} found inside pubinfo; move to provenance."
        )
    try:
        canonical_created_at(pub.get("created_at"), doc.get("created_at"))
    except ValueError as exc:
        item_errors.append(f"{nid}: {exc}")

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
        root_check = raw_doc if isinstance(raw_doc, dict) else doc
        if "case_id" not in root_check or root_check.get("case_id") != case_doc.get("case_id") or type(root_check.get("case_id")) is not type(case_doc.get("case_id")):
            global_errors.append("case_id exact value/type mismatch.")
        reqs: list[str] = []
        if isinstance(oc, dict):
            if isinstance(oc.get("required_fields"), list):
                reqs.extend(str(x) for x in oc["required_fields"])
            schema = oc.get("result_json") if isinstance(oc.get("result_json"), dict) else (oc.get("schema") if isinstance(oc.get("schema"), dict) else oc)
            if isinstance(schema.get("required"), list):
                reqs.extend(str(x) for x in schema["required"])
        for rf in dict.fromkeys(reqs):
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
        "global_errors": global_errors,
        "warning_count": len(warnings),
        "errors": all_errors,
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
        ids_obj = prov.get("identifiers") if isinstance(prov.get("identifiers"), dict) else {}

        subj_lbl = extract_entity_label(a.get("subject"))
        obj_lbl = extract_entity_label(a.get("object"))
        raw_pred = str(a.get("predicate", "")).strip()
        pred_curie = item.get("_resolved_predicate_curie") or resolve_predicate_curie(raw_pred) or "biolink:related_to"
        ev_type = str(ev.get("evidence_type", "direct_evidence"))
        ev_tier = item.get("_resolved_evidence_tier") or EVIDENCE_TYPE_TO_TIER.get(ev_type, "direct_evidence")

        cond = a.get("conditions")
        if isinstance(cond, list):
            cond_list = [str(c).strip() for c in cond if str(c).strip()] or ["unspecified_in_source"]
        elif isinstance(cond, str) and cond.strip():
            cond_list = [cond.strip()]
        else:
            cond_list = ["unspecified_in_source"]
        cond_literals = " , ".join(f'"{ttl_escape(c)}"' for c in cond_list)

        raw_doi = str(prov.get("doi") or ids_obj.get("doi") or "").strip()
        if raw_doi and raw_doi.lower() != "not_reported":
            if raw_doi.startswith("http://") or raw_doi.startswith("https://") or raw_doi.startswith("doi:"):
                derived_term = format_rdf_term(raw_doi)
            else:
                derived_term = format_rdf_term(f"https://doi.org/{raw_doi}")
        else:
            fallback_src = str(prov.get("paper_id") or ids_obj.get("local_file") or prov.get("source_title") or prov.get("title") or "not_reported")
            derived_term = format_rdf_term(fallback_src)

        source_title = str(prov.get("source_title") or prov.get("title") or prov.get("paper_id") or "not_reported")
        authors = normalize_author_names(prov.get("authors") or [])
        author_lits = " , ".join(f'"{ttl_escape(au)}"' for au in authors) or '"not_reported"'
        loc_str = json.dumps(ev.get("locator", {}), ensure_ascii=False)

        curator = item.get("_resolved_curator") or resolve_curator(root_doc, item, cli_curator=cli_curator)
        created_at = canonical_created_at(pub.get("created_at"), root_doc.get("created_at"))
        created_triple = f'  <{base}> dct:created "{created_at}"^^xsd:dateTime ;' if created_at else f'  <{base}> sci:creationTimeStatus "not_reported" ;'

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
            created_triple,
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
    """Compile actual JSON-LD 1.1 named graphs, not a flattened per-claim proxy."""
    root_doc = doc or {}
    named_graphs: list[dict[str, Any]] = []
    for item in nps:
        ch = item.get("_content_hash") or content_hash(item)
        base = f"https://w3id.org/np/{ch}#"
        curator = item.get("_resolved_curator") or resolve_curator(root_doc, item, cli_curator=cli_curator)
        a = dict(item.get("assertion") or {})
        pred = item.get("_resolved_predicate_curie") or resolve_predicate_curie(str(a.get("predicate", ""))) or "biolink:related_to"
        ev = dict(item.get("evidence") or {})
        ev["evidence_tier"] = item.get("_resolved_evidence_tier") or EVIDENCE_TYPE_TO_TIER.get(str(ev.get("evidence_type", "")), "direct_evidence")
        prov = dict(item.get("provenance") or {})
        pub_in = item.get("pubinfo") if isinstance(item.get("pubinfo"), dict) else {}
        created_at = canonical_created_at(pub_in.get("created_at"), root_doc.get("created_at"))
        head = {"@id": base, "@type": "np:Nanopublication", "np:hasAssertion": {"@id": base + "assertion"}, "np:hasProvenance": {"@id": base + "provenance"}, "np:hasPublicationInfo": {"@id": base + "pubinfo"}}
        assertion_nodes = [
            {"@id": base + "claim", "@type": "hycl:Statement", "rdfs:label": a.get("statement", ""), "sci:polarity": a.get("polarity", "positive"), "sci:conditions": a.get("conditions") or ["unspecified_in_source"]},
            {"@id": base + "subject", "rdfs:label": extract_entity_label(a.get("subject")), pred: {"@id": base + "object"}},
            {"@id": base + "object", "rdfs:label": extract_entity_label(a.get("object"))},
        ]
        prov_node = {"@id": base + "assertion", "prov:wasDerivedFrom": prov.get("doi") or (prov.get("identifiers") or {}).get("doi") or prov.get("paper_id") or prov.get("source_title") or "not_reported", "dct:source": prov.get("source_title") or prov.get("title") or prov.get("paper_id") or "not_reported", "dct:creator": normalize_author_names(prov.get("authors")) or ["not_reported"], "evidence": ev}
        pub_node: dict[str, Any] = {"@id": base, "pav:createdBy": curator, "npx:hasContentHash": ch}
        if created_at:
            pub_node["dct:created"] = {"@type": "xsd:dateTime", "@value": created_at}
        else:
            pub_node["sci:creationTimeStatus"] = "not_reported"
        for suffix, nodes in zip(GRAPH_ORDER, ([head], assertion_nodes, [prov_node], [pub_node])):
            named_graphs.append({"@id": base + suffix, "@graph": nodes})
    return {"@context": {"@version": 1.1, **TRIG_PREFIXES}, "@graph": named_graphs}


def audit_jsonld(doc: dict[str, Any]) -> dict[str, Any]:
    """Check four distinct named graphs and role placement in JSON-LD output."""
    errors: list[str] = []
    graphs = doc.get("@graph") if isinstance(doc, dict) else None
    if not isinstance(graphs, list) or not graphs:
        return {"passed": False, "graph_count": 0, "nanopub_count": 0, "errors": ["JSON-LD @graph must be non-empty."]}
    if len(graphs) % 4:
        errors.append(f"JSON-LD named graph count {len(graphs)} is not a multiple of four.")
    names = [g.get("@id") for g in graphs if isinstance(g, dict)]
    if len(names) != len(graphs) or len(set(names)) != len(names):
        errors.append("JSON-LD graph identifiers are missing or not pairwise distinct.")
    for offset in range(0, len(graphs) - 3, 4):
        group = graphs[offset:offset + 4]
        if not all(isinstance(g, dict) and isinstance(g.get("@graph"), list) and g["@graph"] for g in group):
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: empty/malformed named graph.")
            continue
        bases = []
        for suffix, graph in zip(GRAPH_ORDER, group):
            gid = str(graph.get("@id", ""))
            if not gid.endswith("#" + suffix):
                errors.append(f"JSON-LD NP block #{offset // 4 + 1}: expected #{suffix} graph, got {gid!r}.")
            bases.append(gid.rsplit("#", 1)[0])
        if len(set(bases)) != 1:
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: graph base mismatch.")
        h, a, p, u = [g["@graph"] for g in group]
        if "np:hasAssertion" not in h[0] or "np:hasProvenance" not in h[0] or "np:hasPublicationInfo" not in h[0]:
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: incomplete Head links.")
        if not any(n.get("@type") == "hycl:Statement" for n in a if isinstance(n, dict)):
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: missing hycl:Statement.")
        if "prov:wasDerivedFrom" not in p[0] or "dct:creator" not in p[0] or "evidence" not in p[0]:
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: incomplete source provenance.")
        if "pav:createdBy" not in u[0] or "npx:hasContentHash" not in u[0]:
            errors.append(f"JSON-LD NP block #{offset // 4 + 1}: incomplete pubinfo.")
        for node in p:
            if isinstance(node, dict) and normalized_field_names(node) & {"pavcreatedby", "curator", "createdby"}:
                errors.append(f"JSON-LD NP block #{offset // 4 + 1}: curator predicate leaked into provenance.")
        for node in u:
            if isinstance(node, dict) and normalized_field_names(node) & {"dctcreator", "provwasderivedfrom", "dctsource", "evidence"}:
                errors.append(f"JSON-LD NP block #{offset // 4 + 1}: source/author predicate leaked into pubinfo.")
    return {"passed": not errors, "graph_count": len(graphs), "nanopub_count": len(graphs) // 4 if len(graphs) % 4 == 0 else 0, "error_count": len(errors), "errors": errors}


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
                        if i + 1 >= n:
                            errors.append(f"line {line_no}: dangling backslash in string literal.")
                            i += 1
                            continue
                        esc = trig_text[i + 1]
                        if esc not in "tbnrf\"'\\uU":
                            errors.append(f"line {line_no}: invalid string escape \\{esc}.")
                        digits = 4 if esc == "u" else 8 if esc == "U" else 0
                        if digits and not re.fullmatch(r"[0-9A-Fa-f]{%d}" % digits, trig_text[i + 2:i + 2 + digits]):
                            errors.append(f"line {line_no}: malformed Unicode escape.")
                        i += 2 + digits
                        continue
                    if ord(c) < 0x20 and c != "\t":
                        errors.append(f"line {line_no}: unescaped control character in string literal.")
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
    """Audit lexical safety, graph identity/order/non-emptiness, prefixes and role placement."""
    masked, lex_errors = _strip_trig_comments_and_strings(trig_text)
    errors = list(lex_errors)
    warnings: list[str] = []
    declared_prefixes = {m.group(1) for m in re.finditer(r"@prefix\s+([A-Za-z_][A-Za-z0-9_\-]*):\s*<([^>]+)>\s*\.", masked)}

    depth = 0
    graph_bodies: list[tuple[str, str]] = []
    cur_start = -1
    cur_header = ""
    for idx, ch in enumerate(masked):
        if ch == "{":
            if depth == 0:
                prev_chunk = masked[max(0, idx - 300):idx].strip().splitlines()
                cur_header = prev_chunk[-1].strip() if prev_chunk else ""
                cur_start = idx + 1
            else:
                errors.append("Nested named-graph braces are not supported.")
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                errors.append("Unbalanced braces: unexpected closing '}' in TriG.")
                break
            if depth == 0 and cur_start != -1:
                graph_bodies.append((cur_header, masked[cur_start:idx].strip()))
                cur_start = -1
    if depth != 0:
        errors.append(f"Unbalanced braces: {depth} unclosed '{{' block(s) in TriG.")
    if not graph_bodies:
        errors.append("No named graph blocks found in TriG output.")
    else:
        graph_ids: list[str] = []
        for hdr, body in graph_bodies:
            match = re.fullmatch(r"(?:GRAPH\s+)?<([^>]+)>", hdr, flags=re.IGNORECASE)
            graph_ids.append(match.group(1) if match else "")
            if not match:
                errors.append(f"Malformed named graph header {hdr!r}.")
            if not body:
                errors.append(f"Empty named graph body for {hdr!r}.")
            elif not body.endswith("."):
                errors.append(f"Unterminated triple/graph body for {hdr!r}: final '.' is required.")
        if len(set(graph_ids)) != len(graph_ids):
            errors.append("Named graph IRIs must be pairwise distinct.")
        if len(graph_bodies) % 4 != 0:
            errors.append(f"Expected multiple of 4 named graphs, found {len(graph_bodies)}.")
        for i in range(0, len(graph_bodies) - 3, 4):
            group = graph_bodies[i:i + 4]
            bases: list[str] = []
            for suffix, (hdr, _) in zip(GRAPH_ORDER, group):
                match = re.fullmatch(r"(?:GRAPH\s+)?<([^>]+)>", hdr, flags=re.IGNORECASE)
                gid = match.group(1) if match else ""
                if not gid.endswith("#" + suffix):
                    errors.append(f"NP block #{i // 4 + 1}: expected #{suffix} graph, got {gid!r}.")
                bases.append(gid.rsplit("#", 1)[0])
            if len(set(bases)) != 1:
                errors.append(f"NP block #{i // 4 + 1}: named-graph base mismatch.")
            h_body, a_body, p_body, u_body = [body for _, body in group]
            if any(link not in h_body for link in ("np:Nanopublication", "np:hasAssertion", "np:hasProvenance", "np:hasPublicationInfo")):
                errors.append(f"NP block #{i // 4 + 1}: Head graph missing type/links.")
            if "hycl:Statement" not in a_body or "rdfs:label" not in a_body:
                errors.append(f"NP block #{i // 4 + 1}: assertion graph missing atomic statement content.")
            if any(term not in p_body for term in ("prov:wasDerivedFrom", "dct:creator", "sci:evidenceQuote", "sci:evidenceLocator")):
                errors.append(f"NP block #{i // 4 + 1}: incomplete paper provenance/evidence.")
            if "pav:createdBy" not in u_body or "npx:hasContentHash" not in u_body:
                errors.append(f"NP block #{i // 4 + 1}: incomplete curator pubinfo.")
            if "pav:createdBy" in p_body:
                errors.append(f"NP block #{i // 4 + 1}: provenance_pubinfo_role_leak (pav:createdBy in provenance).")
            if any(term in u_body for term in ("dct:creator", "prov:wasDerivedFrom", "dct:source", "sci:evidenceQuote")):
                errors.append(f"NP block #{i // 4 + 1}: provenance_pubinfo_role_leak (paper source/author in pubinfo).")
            if any(term in h_body for term in ("dct:creator", "pav:createdBy", "sci:evidenceQuote")):
                errors.append(f"NP block #{i // 4 + 1}: role predicates leaked into Head.")

    body_only = re.sub(r"@prefix\s+[A-Za-z_][A-Za-z0-9_\-]*:\s*<[^>]+>\s*\.", "", masked)
    body_only = re.sub(r"<[^>]*>", " ", body_only)
    used_prefixes = {m.group(1) for m in re.finditer(r"(?<![A-Za-z0-9_.\-])([A-Za-z_][A-Za-z0-9_\-]*):([A-Za-z0-9_.\-]+)", body_only)}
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
        "passed": not errors, "graph_count": len(graph_bodies),
        "nanopub_count": len(graph_bodies) // 4 if len(graph_bodies) % 4 == 0 else 0,
        "graph_names": graph_ids if graph_bodies else [],
        "declared_prefixes": sorted(declared_prefixes), "used_prefixes": sorted(used_prefixes),
        "undeclared_prefixes": undeclared, "rdflib_verified": rdflib_verified,
        "error_count": len(errors), "errors": errors, "warnings": warnings,
    }


def strip_internal_fields(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]


def run_self_test() -> int:
    src = ("In Table 2, the photo-\ncatalyst α-Fe₂O₃/NiFe–LDH decreases the OER overpotential to 210 mV "
           "at 10 mA cm⁻² in 1 M KOH. Fe-doping increases active site turnover frequency by 3.2-fold.")
    def claim(nid: str, quote: str, statement: str = "α-Fe2O3/NiFe-LDH photocatalyst decreases OER overpotential to 210 mV.") -> dict[str, Any]:
        return {"id": nid, "assertion": {"statement": statement, "subject": "α-Fe2O3/NiFe-LDH photocatalyst", "predicate": "decreases", "object": "OER overpotential", "polarity": "positive", "conditions": ["10 mA cm^-2", "1 M KOH"]}, "evidence": {"evidence_type": "direct_evidence", "quote": quote, "locator": {"page": 5, "table": "Table 2"}}, "provenance": {"doi": "10.1000/synthetic.demo", "title": "Synthetic fixture", "authors": ["Wei Zhang", "Li Chen"], "year": 2025}}
    good = claim("good", "the photocatalyst alpha-Fe2O3/NiFe-LDH decreases the OER overpotential to 210 mV at 10 mA cm^-2 in 1 M KOH")
    compound = claim("compound", "Fe-doping increases active site turnover frequency by 3.2-fold", "Fe-doping increases active site turnover frequency and decreases overpotential whereas bare Ni(OH)2 degrades.")
    # This forged quote has 100% source-wide token overlap but is not a source passage.
    forged = claim("forged", "210 mV KOH 1 M OER overpotential decreases NiFe-LDH photocatalyst")
    doc = {"case_id": "self", "curator": "urn:agent:self", "created_at": "2026-01-02T03:04:05Z", "claims": [good, compound, forged]}
    rep = validate_nanopubs(doc, src)
    assert rep["valid_count"] == 2 and rep["rejected_count"] == 1 and rep["status"] == "partial", rep
    assert any("compound_assertion_warning" in w for w in rep["warnings"])
    valid = rep["_valid_claims"]
    trig = compile_trig(valid, doc=rep["_doc"])
    at = audit_trig(trig)
    assert at["passed"] and at["graph_count"] == 8 and len(at["graph_names"]) == len(set(at["graph_names"])), at
    assert trig == compile_trig(valid, doc=rep["_doc"]), "wall-clock timestamp broke determinism"
    jld = compile_jsonld(valid, doc=rep["_doc"])
    aj = audit_jsonld(jld)
    assert aj["passed"] and aj["graph_count"] == 8 and aj["nanopub_count"] == 2, aj
    assert jld["@graph"][2]["@id"].endswith("#provenance")
    assert jld["@graph"][2]["@graph"][0]["dct:creator"] == ["Wei Zhang", "Li Chen"]
    assert jld["@graph"][3]["@graph"][0]["pav:createdBy"] == "urn:agent:self"

    escaped = claim("escaped", "Fe-doping increases active site turnover frequency by 3.2-fold", 'Fe-doping "quoted" \\ path\t decreases overpotential\u0001.')
    eref = validate_nanopubs({"curator": "urn:agent:self", "created_at": "2026-01-02T03:04:05Z", "claims": [escaped]}, src)
    assert eref["valid_count"] == 1, eref
    etrig = compile_trig(eref["_valid_claims"], doc=eref["_doc"])
    assert audit_trig(etrig)["passed"]

    conflated = dict(doc)
    conflated.update({"curator": "Wei Zhang", "self_curated_by_author": "false", "claims": [dict(good, provenance=dict(good["provenance"], curator="leak"))]})
    conf = validate_nanopubs(conflated, src)
    joined = " ".join(conf["errors"])
    assert conf["valid_count"] == 0 and "curator_author_conflation" in joined and "provenance_pubinfo_role_leak" in joined, conf
    malformed = dict(doc, claims=[dict(good, assertion=[]), {"atomic": "not-a-nanopublication"}])
    mrep = validate_nanopubs(malformed, src)
    assert mrep["valid_count"] == 0 and mrep["rejected_count"] == 2, mrep

    for corrupted, marker in ((trig + "\n<urn:broken#Head> {\n", "Unbalanced braces"), (trig.replace("ro:RO_0002212", "foo:unknownPred", 1), "undeclared_prefix"), (trig.replace("pav:createdBy", 'dct:creator "role-leak" ; pav:createdBy', 1), "role_leak"), (trig.replace("210 mV", "bad\\q", 1), "invalid string escape")):
        outcome = audit_trig(corrupted)
        assert not outcome["passed"] and any(marker in e for e in outcome["errors"]), outcome
    bad_jld = json.loads(json.dumps(jld))
    bad_jld["@graph"][3]["@graph"][0]["dct:creator"] = ["Wei Zhang"]
    assert not audit_jsonld(bad_jld)["passed"]
    print(f"nanopub_toolkit.py V5-red self-test PASSED (ordered grounding, partial isolation, 4+4 named graphs, roles, escapes, deterministic output, rdflib_verified={at['rdflib_verified']})")
    return 0


def _run_export(args: argparse.Namespace) -> int:
    raw_doc = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    src = load_source_text(args.source)
    case_doc = None
    if getattr(args, "case", None):
        case_path = Path(args.case)
        if not case_path.is_file():
            raise ValueError(f"case_path_not_found: {case_path}")
        case_doc = json.loads(case_path.read_text(encoding="utf-8-sig"))
    rep = validate_nanopubs(raw_doc, src, case_doc=case_doc, cli_curator=args.curator)
    doc = rep["_doc"]
    valid_claims = rep["_valid_claims"]
    rejected_full = rep["_rejected_claims_full"]

    trig_text = compile_trig(valid_claims, doc=doc, cli_curator=args.curator) if valid_claims else ""
    jld_obj = compile_jsonld(valid_claims, doc=doc, cli_curator=args.curator)
    trig_audit = audit_trig(trig_text) if valid_claims else {"passed": False, "graph_count": 0, "errors": ["No valid claims to export."]}
    jsonld_audit = audit_jsonld(jld_obj) if valid_claims else {"passed": False, "graph_count": 0, "errors": ["No valid claims to export."]}
    overall_ok = bool(valid_claims) and not rep["global_errors"] and trig_audit["passed"] and jsonld_audit["passed"]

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
        "status": rep["status"] if overall_ok else "failed",
        "total_count": rep["total_count"],
        "valid_count": rep["valid_count"],
        "rejected_count": rep["rejected_count"],
        "global_errors": rep["global_errors"],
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
    return 0 if overall_ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Nanopublication V5-red direct exporter with ordered grounding and strict 4-graph TriG/JSON-LD audits.")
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
    try:
        _exit_code = main()
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        _exit_code = 1
    raise SystemExit(_exit_code)
