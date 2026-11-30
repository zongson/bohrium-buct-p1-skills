#!/usr/bin/env python3
"""Zero-dependency multi-paper JATS/JSON/XML Literature Knowledge Graph engine (V5-red-candidate, Reading-15).

Synthesizes architectural invariants from HKUDS/LightRAG, microsoft/graphrag, and Future-House/paper-qa:
- Schema-adaptive multi-paper corpus ingestion (nested JSON, JATS XML, MD/TXT fallback) with strict metadata isolation
- Direct-on-output flexible KG extraction (accepts standalone kg.json OR /app/output/result.json directly,
  auto-unwrapping knowledge_graph/graph/kg and normalizing nodes/entities, edges/relations/triples,
  alignment_decisions/alignments, queries/query_results)
- Conservative cross-paper alignment candidate detection (separating concept merges from non-mergeable samples/conditions)
- 5-mode deterministic graph query engine (neighborhood, path, compare, verify_relation, alias) PLUS
  1-command `query --auto` generating 4 real evidence-backed queries with zero manual query_specs.json friction
- Smart normalized entity-mention grounding (Greek/subscript/hyphen/plural/scope-suffix aware;
  >=75% PASS, 50-75% REVIEW_WARN: partial_mention_match, <50% HARD_ERROR: unmentioned_hallucinated_node)
- Full-graph provenance & isolation audit (catching DOI leakage, fabricated PDF pages, self-loops,
  same-paper duplicate-format claims) and rich GraphML (with source_ids & evidence_anchors) + JSON export
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

ENTITY_TYPES = {
    "Researcher", "Material", "Method", "Task", "Metric",
    "Finding", "Condition", "Dataset", "Concept",
}
RELATION_TYPES = {
    "uses", "compares", "outperforms", "supports", "contradicts",
    "measured_by", "under_condition", "evaluated_on", "evaluates_on",
    "reports", "cites", "cites_as_prior_work", "produces", "part_of",
}
STOPWORDS = {
    "the", "of", "in", "on", "at", "for", "with", "by", "to", "and",
    "or", "a", "an", "is", "are", "was", "were", "be", "as", "from",
    "that", "this", "these", "those", "it", "its", "via", "into",
}
SCOPE_SUFFIX_RE = re.compile(
    r"\s*[\(\[（【]\s*(?:paper\s*\d+|primary|secondary|p\d+|s\d+|doc\s*\d+|study\s*\d+)[^\)\]）】]*[\)\]）】]\s*$",
    re.IGNORECASE,
)
FAKE_PAGE_PID_RE = re.compile(r"^(?:pdf[_\s-]*)?(?:page|pg|p\.)[_\s-]*\d+$", re.IGNORECASE)
MERGE_DECISIONS = {"merge", "merged", "canonical_merge"}
NON_MERGE_DECISIONS = {"do_not_merge", "conflict_kept_separate", "kept_separate", "distinct_condition"}
SKIP_JSON_NAMES = {"case.json", "corpus-manifest.json", "result.json", "audit_report.json"}
SKIP_TEXT_NAMES = {"task.md", "readme.md", "skill.md", "github_url.txt"}

GREEK_AND_SUBSUP_MAP: dict[str, str] = {
    "α": "alpha", "Α": "alpha",
    "β": "beta", "Β": "beta",
    "γ": "gamma", "Γ": "gamma",
    "δ": "delta", "Δ": "delta",
    "ε": "epsilon", "Ε": "epsilon",
    "ζ": "zeta", "Ζ": "zeta",
    "η": "eta", "Η": "eta",
    "θ": "theta", "Θ": "theta",
    "κ": "kappa", "Κ": "kappa",
    "λ": "lambda", "Λ": "lambda",
    "μ": "mu", "µ": "mu", "Μ": "mu",
    "ν": "nu", "Ν": "nu",
    "π": "pi", "Π": "pi",
    "ρ": "rho", "Ρ": "rho",
    "σ": "sigma", "Σ": "sigma",
    "τ": "tau", "Τ": "tau",
    "φ": "phi", "Φ": "phi",
    "χ": "chi", "Χ": "chi",
    "ψ": "psi", "Ψ": "psi",
    "ω": "omega", "Ω": "omega",
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁻": "-", "⁺": "+",
    "–": "-", "—": "-", "−": "-", "‑": "-", "‐": "-",
    "’": "'", "‘": "'", "“": '"', "”": '"',
}
_GREEK_SUBSUP_RE = re.compile("|".join(re.escape(k) for k in GREEK_AND_SUBSUP_MAP))


def normalize_scientific_text(s: str) -> str:
    """Normalize Greek symbols, Unicode subscripts/superscripts, dashes, quotes, and whitespace."""
    raw = str(s or "")
    replaced = _GREEK_SUBSUP_RE.sub(lambda m: GREEK_AND_SUBSUP_MAP[m.group(0)], raw)
    return re.sub(r"\s+", " ", replaced.strip().lower())


def norm_text(s: str) -> str:
    return normalize_scientific_text(s)


def norm_spaced(s: str) -> str:
    """Normalize scientific text replacing hyphens/punctuation with spaces for hyphen-agnostic matching."""
    t = normalize_scientific_text(s)
    t = re.sub(r"[-_/.,;:()\[\]{}]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", normalize_scientific_text(s))


def strip_scope_suffix(name: str) -> str:
    return SCOPE_SUFFIX_RE.sub("", str(name or "").strip()).strip()


def canonical_doi(value: Any) -> str:
    """DOI comparison key; prevents syntactic variants from hiding cross-paper leakage."""
    doi = norm_text(str(value or ""))
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi)
    return doi.strip().rstrip(".")


def numeric_tokens(value: Any) -> tuple[str, ...]:
    """Numeric spellings used to detect objective quote/value conflicts, never unit equivalence."""
    vals = []
    for match in re.finditer(r"(?<![a-z0-9])[-+]?\d[\d,]*(?:\.\d+)?", norm_text(str(value or ""))):
        vals.append(match.group(0).replace(",", "").lstrip("+"))
    return tuple(vals)


def _stem_token(tok: str) -> str:
    """Lightweight English singular/plural normalizer for scientific terms."""
    if len(tok) >= 4 and tok.isalpha():
        if tok.endswith("ies") and len(tok) >= 5:
            return tok[:-3] + "y"
        if tok.endswith(("ses", "xes", "zes", "ches", "shes")) and len(tok) >= 5:
            return tok[:-2]
        if tok.endswith("s") and not tok.endswith(("ss", "us", "is", "as")):
            return tok[:-1]
    return tok


def content_tokens(s: str, stem: bool = True) -> list[str]:
    raw = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]{1,}", norm_spaced(s))
    out: list[str] = []
    for tok in raw:
        if re.fullmatch(r"[\u4e00-\u9fff]+", tok):
            out.append(tok)
            if len(tok) > 2:
                for i in range(len(tok) - 1):
                    out.append(tok[i : i + 2])
        elif len(tok) >= 2 and tok not in STOPWORDS:
            out.append(_stem_token(tok) if stem else tok)
    return list(dict.fromkeys(out))


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _node_type(node: dict[str, Any]) -> str:
    return str(node.get("type") or node.get("entity_type") or "").strip()


def _node_sources(node: dict[str, Any]) -> list[str]:
    srcs = {str(e.get("source_id")).strip() for e in (node.get("evidence") or []) if isinstance(e, dict) and e.get("source_id")}
    for pid in (node.get("paper_ids") or []):
        if pid:
            srcs.add(str(pid).strip())
    if node.get("source_id"):
        srcs.add(str(node["source_id"]).strip())
    return sorted(srcs)


def _edge_anchors(ev_list: list[dict[str, Any]]) -> list[str]:
    anchors: list[str] = []
    seen: set[str] = set()
    for ev in ev_list:
        if not isinstance(ev, dict):
            continue
        sid = str(ev.get("source_id") or "").strip()
        pid = str(ev.get("paragraph_id") or "").strip()
        if sid or pid:
            a = f"{sid}:{pid}"
            if a not in seen:
                seen.add(a)
                anchors.append(a)
    return anchors


def _normalize_edge(edge: dict[str, Any]) -> dict[str, Any]:
    e = dict(edge)
    if "source" not in e:
        for alias in ("from", "head", "subject", "source_node", "src"):
            if alias in e and e[alias] is not None:
                e["source"] = e[alias]
                break
    if "target" not in e:
        for alias in ("to", "tail", "object", "target_node", "dst"):
            if alias in e and e[alias] is not None:
                e["target"] = e[alias]
                break
    if "relation_type" not in e:
        for alias in ("relation", "predicate", "type", "label", "rel_type"):
            if alias in e and e[alias] is not None:
                e["relation_type"] = e[alias]
                break
    return e


def _normalize_node(node: dict[str, Any]) -> dict[str, Any]:
    n = dict(node)
    if "id" not in n:
        for alias in ("node_id", "entity_id"):
            if alias in n and n[alias] is not None:
                n["id"] = n[alias]
                break
    if "name" not in n:
        for alias in ("label", "title", "canonical_name", "entity_name"):
            if alias in n and n[alias] is not None:
                n["name"] = n[alias]
                break
    if "type" not in n and "entity_type" in n:
        n["type"] = n["entity_type"]
    return n


def _extract_list_alias(containers: list[dict[str, Any]], keys: tuple[str, ...]) -> list[Any]:
    for box in containers:
        if not isinstance(box, dict):
            continue
        for k in keys:
            val = box.get(k)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                # Support dict wrapper like alignment: {"decisions": [...]} or papers: {"primary": {...}}
                for sub_k in ("decisions", "records", "items", "list", "results"):
                    if isinstance(val.get(sub_k), list):
                        return val[sub_k]
                if k in ("papers", "documents") and val and all(isinstance(v, dict) for v in val.values()):
                    out = []
                    for sid, pinfo in val.items():
                        rec = dict(pinfo)
                        rec.setdefault("source_id", str(sid))
                        out.append(rec)
                    return out
    return []


def extract_kg_view(raw_doc: Any) -> dict[str, Any]:
    """Unwrap standalone kg.json OR /app/output/result.json directly into a canonical KG dict view.

    Supports wrapper keys (`knowledge_graph`, `graph`, `kg`, `literature_kg`, `result`, `data`)
    and field aliases (`nodes`/`entities`, `edges`/`relations`/`triples`,
    `alignment_decisions`/`alignments`/`entity_alignment`, `queries`/`query_results`).
    """
    if not isinstance(raw_doc, dict):
        return {"papers": [], "nodes": [], "edges": [], "alignment_decisions": [], "queries": []}

    node_keys = ("nodes", "entities", "vertices")
    edge_keys = ("edges", "relations", "triples", "links", "relationships")

    inner = raw_doc
    has_direct_graph = any(isinstance(raw_doc.get(k), list) for k in node_keys + edge_keys)
    if not has_direct_graph:
        for wrap_k in ("knowledge_graph", "graph", "kg", "literature_kg", "result", "data"):
            cand = raw_doc.get(wrap_k)
            if isinstance(cand, dict) and any(isinstance(cand.get(k), list) for k in node_keys + edge_keys):
                inner = cand
                break

    containers = [inner, raw_doc] if inner is not raw_doc else [raw_doc]

    raw_nodes = _extract_list_alias(containers, node_keys)
    raw_edges = _extract_list_alias(containers, edge_keys)
    raw_decisions = _extract_list_alias(
        containers,
        ("alignment_decisions", "alignments", "entity_alignment", "entity_alignments", "alignment"),
    )
    raw_queries = _extract_list_alias(
        containers,
        ("queries", "query_results", "graph_queries", "executed_queries"),
    )
    raw_papers = _extract_list_alias(containers, ("papers", "documents", "sources"))
    papers = [p for p in raw_papers if isinstance(p, dict) and any(k in p for k in ("source_id", "paper_id", "doi", "title"))]

    out: dict[str, Any] = {}
    if "case_id" in raw_doc:
        out["case_id"] = raw_doc["case_id"]
    elif "case_id" in inner:
        out["case_id"] = inner["case_id"]
    out["papers"] = papers
    out["nodes"] = [_normalize_node(n) for n in raw_nodes if isinstance(n, dict)]
    out["edges"] = [_normalize_edge(e) for e in raw_edges if isinstance(e, dict)]
    out["alignment_decisions"] = [d for d in raw_decisions if isinstance(d, dict)]
    out["queries"] = [q for q in raw_queries if isinstance(q, dict)]
    return out


def _write_queries_back(raw_doc: dict[str, Any], query_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Update queries in-place inside standalone kg.json or /app/output/result.json cleanly."""
    updated = dict(raw_doc)
    for k in ("queries", "query_results", "graph_queries", "executed_queries"):
        if k in updated:
            updated[k] = query_results
            return updated
    for wrap_k in ("knowledge_graph", "graph", "kg", "literature_kg"):
        sub = updated.get(wrap_k)
        if isinstance(sub, dict):
            for k in ("queries", "query_results"):
                if k in sub:
                    new_sub = dict(sub)
                    new_sub[k] = query_results
                    updated[wrap_k] = new_sub
                    return updated
    updated["queries"] = query_results
    return updated


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return ""


def _parse_manifest(manifest_path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    papers: dict[str, dict[str, Any]] = {}
    file_to_sid: dict[str, str] = {}
    if not manifest_path.exists():
        return papers, file_to_sid

    mdata = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    raw_entries: list[tuple[str | None, dict[str, Any]]] = []
    if isinstance(mdata, list):
        for item in mdata:
            if isinstance(item, dict):
                raw_entries.append((None, item))
    elif isinstance(mdata, dict):
        found_list = None
        for k in ("papers", "documents", "sources", "articles", "entries", "items"):
            v = mdata.get(k)
            if isinstance(v, list):
                found_list = v
                break
            if isinstance(v, dict):
                for sid_k, sub_v in v.items():
                    if isinstance(sub_v, dict):
                        raw_entries.append((str(sid_k), sub_v))
                found_list = []
                break
        if found_list is not None:
            for item in found_list:
                if isinstance(item, dict):
                    raw_entries.append((None, item))
        elif not raw_entries:
            for sid_k, sub_v in mdata.items():
                if isinstance(sub_v, dict) and any(x in sub_v for x in ("doi", "title", "file", "files", "path", "sha256")):
                    raw_entries.append((str(sid_k), sub_v))

    for idx, (hint_sid, item) in enumerate(raw_entries, start=1):
        sid = str(item.get("source_id") or item.get("paper_id") or item.get("id") or hint_sid or f"paper_{idx}")
        files: list[str] = []
        for fk in ("file", "path", "filename", "source_file", "json_file", "xml_file", "publisher_xml"):
            fv = item.get(fk)
            if isinstance(fv, str) and fv.strip():
                files.append(Path(fv).name)
        for fk in ("files", "paths", "artifacts", "formats"):
            fv = item.get(fk)
            if isinstance(fv, list):
                for entry in fv:
                    if isinstance(entry, str) and entry.strip():
                        files.append(Path(entry).name)
                    elif isinstance(entry, dict):
                        p = entry.get("file") or entry.get("path") or entry.get("filename")
                        if isinstance(p, str) and p.strip():
                            files.append(Path(p).name)
        files = list(dict.fromkeys(files))
        for fn in files:
            file_to_sid[fn.lower()] = sid
        papers[sid] = {
            "source_id": sid,
            "doi": item.get("doi"),
            "title": item.get("title"),
            "authors": item.get("authors"),
            "file": files[0] if files else (item.get("file") or item.get("path")),
            "files": files,
            "license": item.get("license"),
            "sha256": item.get("sha256") or item.get("hash") or item.get("source_hash"),
        }
    return papers, file_to_sid


def _infer_sid_from_filename(fpath: Path, file_to_sid: dict[str, str], default_primary: str) -> str:
    low = fpath.name.lower()
    if low in file_to_sid:
        return file_to_sid[low]
    if "secondary" in low or "paper2" in low or "paper_2" in low:
        return "secondary"
    if "primary" in low or "paper1" in low or "paper_1" in low:
        return default_primary
    if low == "material.json":
        return default_primary
    return fpath.stem


CANDIDATE_NGRAM_STOP = STOPWORDS | {
    "however", "therefore", "thus", "moreover", "furthermore", "using", "used",
    "show", "shows", "shown", "showed", "reported", "results", "result", "study",
    "figure", "fig", "table", "section", "respectively", "compared", "based",
}
CANDIDATE_TOKEN_RE = re.compile(r"[a-zα-ωµ]+(?:[-–][a-z0-9α-ωµ]+)*|[a-z]*\d+[a-z0-9+\-/]*", re.IGNORECASE)


def _candidate_surface_forms(text: str) -> list[tuple[str, int, int]]:
    """Conservative lexical recall aid with exact source spans, not NER/merge decisions."""
    tokens = list(CANDIDATE_TOKEN_RE.finditer(text))
    forms: dict[str, tuple[str, int, int]] = {}
    for n in (1, 2, 3, 4):
        for i in range(0, len(tokens) - n + 1):
            parts = tokens[i : i + n]
            raw_parts = [p.group(0) for p in parts]
            low = [p.lower() for p in raw_parts]
            if low[0] in CANDIDATE_NGRAM_STOP or low[-1] in CANDIDATE_NGRAM_STOP:
                continue
            if any(p in {"et", "al", "vs", "ca"} for p in low):
                continue
            if n == 1:
                p = raw_parts[0]
                # Lowercase generic single words are deliberately excluded; retain acronyms,
                # chemical formulae, Greek symbols, and alphanumeric scientific names.
                if not (len(p) >= 2 and (any(ch.isupper() for ch in p[1:]) or p.isupper() or any(ch.isdigit() for ch in p) or any(ch in "αβγδεζηθκλμνπρστφχψωµ" for ch in p.lower()))):
                    continue
            start, end = parts[0].start(), parts[-1].end()
            display = text[start:end].strip()
            if len(display) > 100:
                continue
            key = " ".join(content_tokens(" ".join(raw_parts), stem=True))
            if len(key) >= 3:
                forms.setdefault(key, (display, start, end))
    return list(forms.values())


def build_cross_paper_candidate_entities(paragraphs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One-step ingest output consumed by both extraction passes.

    Every mention remains bound to one independent source_id. Multiple formats of that source do
    not increase paper_count. Shared normalized text is a review candidate only—never an alias merge.
    """
    buckets: dict[str, dict[str, Any]] = {}
    for anchor, para in sorted(paragraphs.items()):
        sid = str(para.get("source_id") or "")
        text = str(para.get("text") or "")
        if not sid or not text:
            continue
        seen_here: set[str] = set()
        for surface, span_start, span_end in _candidate_surface_forms(text)[:240]:
            key = " ".join(content_tokens(surface, stem=True))
            if key in seen_here:
                continue
            seen_here.add(key)
            bucket = buckets.setdefault(key, {"normalized_form": key, "mentions": {}, "surface_forms": set()})
            bucket["surface_forms"].add(surface)
            mention = bucket["mentions"].setdefault(sid, {"source_id": sid, "anchors": [], "surface_forms": set()})
            mention["surface_forms"].add(surface)
            if len(mention["anchors"]) < 4:
                raw_start = max(0, span_start - 70)
                raw_end = min(len(text), span_end + 70)
                quote = text[raw_start:raw_end].strip()
                # Quote stripping cannot remove surface because the exact regex span stays interior.
                assert surface in quote and quote in text, "Candidate evidence must preserve its exact source surface span"
                mention["anchors"].append({
                    "source_id": sid,
                    "paragraph_id": str(para.get("paragraph_id") or ""),
                    "locator_type": "jats_paragraph_id",
                    "quote": quote,
                    "surface_form": surface,
                })
    out: list[dict[str, Any]] = []
    for key, bucket in buckets.items():
        if len(bucket["mentions"]) < 2:
            continue
        mentions = []
        for sid, mention in sorted(bucket["mentions"].items()):
            mentions.append({
                "source_id": sid,
                "surface_forms": sorted(mention["surface_forms"], key=str.lower),
                "evidence": mention["anchors"],
            })
        out.append({
            "candidate_id": f"shared_{len(out) + 1:04d}",
            "normalized_form": key,
            "surface_forms": sorted(bucket["surface_forms"], key=str.lower),
            "source_count_independent": len(mentions),
            "source_mentions": mentions,
            "status": "REVIEW_REQUIRED",
            "recommended_use": "Pass-1 entity recall and Pass-2 alias/condition adjudication; not a merge decision.",
            "merge_prohibited_without_semantic_review": True,
        })
    out.sort(key=lambda c: (-c["source_count_independent"], -sum(len(m["evidence"]) for m in c["source_mentions"]), c["normalized_form"]))
    for idx, cand in enumerate(out, start=1):
        cand["candidate_id"] = f"shared_{idx:04d}"
    return out


def ingest_corpus(input_dir: Path) -> dict[str, Any]:
    """Adaptive isolated ingest plus paragraph variants and cross-paper extraction candidates."""
    input_dir = Path(input_dir)
    papers, file_to_sid = _parse_manifest(input_dir / "corpus-manifest.json")
    default_primary = next(iter(papers.keys()), "primary")
    paragraphs: dict[str, dict[str, Any]] = {}
    paragraph_variants: dict[str, list[dict[str, Any]]] = {}
    has_pdf_pages = False
    file_sources_seen: dict[str, set[str]] = {}
    ingested_files: list[str] = []

    def ensure_paper(sid: str, meta: dict[str, Any] | None = None, fname: str | None = None, allow_meta: bool = True) -> None:
        entry = papers.setdefault(sid, {
            "source_id": sid, "doi": None, "title": None, "authors": None,
            "file": fname, "files": [], "license": None, "sha256": None,
        })
        if fname:
            if not entry.get("file"):
                entry["file"] = fname
            if fname not in entry["files"]:
                entry["files"].append(fname)
            file_sources_seen.setdefault(sid, set()).add(fname)
        if allow_meta and isinstance(meta, dict):
            for k in ("doi", "title", "authors", "license", "sha256"):
                val = meta.get(k)
                if val and not entry.get(k):
                    entry[k] = val
            if not entry.get("sha256") and meta.get("hash"):
                entry["sha256"] = meta["hash"]

    def add_para(sid: str, pid: str, text: str, fname: str, section: str = "", overwrite: bool = False) -> None:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return
        key = f"{sid}::{pid}"
        rec = {"source_id": sid, "paragraph_id": pid, "text": clean, "file": fname, "section": section}
        variants = paragraph_variants.setdefault(key, [])
        if not any(norm_spaced(v["text"]) == norm_spaced(clean) for v in variants):
            variants.append(rec)
        if overwrite or key not in paragraphs:
            paragraphs[key] = rec
        ensure_paper(sid, fname=fname, allow_meta=False)

    def walk_json(
        obj: Any,
        fname: str,
        cur_sid: str,
        cur_sec: str,
        counter: list[int],
        is_combined_file: bool,
        at_root: bool = False,
    ) -> None:
        nonlocal has_pdf_pages
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, str) and len(item.strip()) >= 10:
                    counter[0] += 1
                    add_para(cur_sid, f"p_{counter[0]}", item, fname, cur_sec)
                else:
                    walk_json(item, fname, cur_sid, cur_sec, counter, is_combined_file, at_root=False)
            return

        if not isinstance(obj, dict):
            return

        explicit_sid = obj.get("source_id") or obj.get("paper_id") or obj.get("doc_id") or obj.get("article_id")
        node_sid = str(explicit_sid).strip() if explicit_sid else cur_sid

        # Metadata isolation: root metadata in combined material.json belongs ONLY to primary paper, NEVER secondary!
        if any(obj.get(k) for k in ("doi", "title", "authors", "license", "sha256")):
            is_section_title_only = (
                "title" in obj
                and not any(obj.get(k) for k in ("doi", "authors", "license", "sha256"))
                and any(k in obj for k in ("paragraphs", "subsections", "blocks", "text", "content"))
            )
            if not is_section_title_only:
                if at_root and is_combined_file:
                    ensure_paper(default_primary, meta=obj, fname=fname, allow_meta=True)
                elif explicit_sid or (at_root and not is_combined_file):
                    ensure_paper(node_sid, meta=obj, fname=fname, allow_meta=True)

        sec = cur_sec
        for sk in ("section", "section_title", "heading", "sec_title"):
            if isinstance(obj.get(sk), str) and obj[sk].strip():
                sec = obj[sk].strip()
                break
        if isinstance(obj.get("title"), str) and any(k in obj for k in ("paragraphs", "subsections", "blocks", "chunks")):
            if not any(obj.get(k) for k in ("doi", "authors")):
                sec = obj["title"].strip()

        if obj.get("locator_type") == "pdf_page" or (isinstance(obj.get("pdf_pages"), list) and obj["pdf_pages"]):
            has_pdf_pages = True

        text_val = None
        for tk in ("text", "content", "body", "paragraph", "caption", "abstract_text"):
            if isinstance(obj.get(tk), str) and obj[tk].strip():
                text_val = obj[tk]
                break

        if text_val is not None:
            pid = obj.get("paragraph_id") or obj.get("para_id") or obj.get("chunk_id") or obj.get("block_id") or obj.get("id")
            if not pid:
                counter[0] += 1
                pid = f"p_{counter[0]}"
            add_para(node_sid, str(pid).strip(), text_val, fname, sec)

        container_keys = (
            "papers", "documents", "sources", "articles",
            "sections", "subsections", "body_sections",
            "paragraphs", "body_paragraphs", "blocks", "chunks",
            "passages", "segments", "units", "items", "records",
            "abstract", "abstracts", "captions", "figures", "tables", "body", "content",
        )
        visited_keys: set[str] = set()
        for ck in container_keys:
            if ck not in obj or ck in visited_keys:
                continue
            visited_keys.add(ck)
            val = obj[ck]
            if isinstance(val, list):
                child_sec = ck if ck in ("abstract", "captions") and not sec else sec
                walk_json(val, fname, node_sid, child_sec, counter, is_combined_file, at_root=False)
            elif isinstance(val, dict):
                if ck in ("paragraphs", "body_paragraphs", "blocks", "chunks", "passages", "captions"):
                    for k_pid, v_para in val.items():
                        if isinstance(v_para, str) and v_para.strip():
                            add_para(node_sid, str(k_pid).strip(), v_para, fname, sec)
                        elif isinstance(v_para, dict):
                            sub = dict(v_para)
                            sub.setdefault("paragraph_id", str(k_pid))
                            walk_json(sub, fname, node_sid, sec, counter, is_combined_file, at_root=False)
                else:
                    walk_json(val, fname, node_sid, sec, counter, is_combined_file, at_root=False)
            elif isinstance(val, str) and ck in ("abstract",) and val.strip():
                add_para(node_sid, "abstract", val, fname, "abstract")

        if at_root and text_val is None and not visited_keys:
            str_entries = [
                (k, v) for k, v in obj.items()
                if isinstance(v, str) and len(v.strip()) >= 15 and k not in ("doi", "title", "license", "sha256")
            ]
            if len(str_entries) >= 2:
                for k_pid, v_txt in str_entries:
                    add_para(node_sid, str(k_pid).strip(), v_txt, fname, sec)
            else:
                for k_pid, v_sub in obj.items():
                    if isinstance(v_sub, dict) and any(tk in v_sub for tk in ("text", "content")):
                        sub = dict(v_sub)
                        sub.setdefault("paragraph_id", str(k_pid))
                        walk_json(sub, fname, node_sid, sec, counter, is_combined_file, at_root=False)

    manifest_candidates = list(input_dir.rglob("corpus-manifest.json"))
    if manifest_candidates and not (input_dir / "corpus-manifest.json").exists():
        papers_sub, f2s_sub = _parse_manifest(manifest_candidates[0])
        papers.update(papers_sub)
        file_to_sid.update(f2s_sub)
        if papers and default_primary == "primary":
            default_primary = next(iter(papers.keys()), "primary")

    all_jsons = [p for p in sorted(input_dir.rglob("*.json")) if p.name.lower() not in SKIP_JSON_NAMES]
    priority = {"primary-material.json": 0, "secondary-material.json": 1, "material.json": 2}
    all_jsons.sort(key=lambda p: (priority.get(p.name.lower(), 3), len(p.parts), p.name.lower()))

    for jf in all_jsons:
        try:
            data = json.loads(jf.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        ingested_files.append(str(jf.relative_to(input_dir)))
        is_combined = jf.name.lower() == "material.json"
        default_sid = _infer_sid_from_filename(jf, file_to_sid, default_primary)
        walk_json(data, jf.name, default_sid, "", [0], is_combined_file=is_combined, at_root=True)

    # Parse JATS / generic XML files (<p>, <sec>, <abstract>, <caption>)
    for xml_path in sorted(input_dir.rglob("*.xml")):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception:
            continue
        ingested_files.append(str(xml_path.relative_to(input_dir)))
        sid = _infer_sid_from_filename(xml_path, file_to_sid, default_primary)
        ensure_paper(sid, fname=xml_path.name, allow_meta=False)

        xml_doi = None
        xml_title = None
        for el in root.iter():
            ltag = _local_tag(el.tag)
            if ltag == "article-id" and el.attrib.get("pub-id-type") == "doi" and not xml_doi:
                xml_doi = "".join(el.itertext()).strip()
            elif ltag == "article-title" and not xml_title:
                xml_title = "".join(el.itertext()).strip()
        if xml_doi or xml_title:
            ensure_paper(sid, meta={"doi": xml_doi, "title": xml_title}, fname=xml_path.name, allow_meta=True)

        p_counter = 0

        def walk_xml(el: ET.Element, sec_title: str) -> None:
            nonlocal p_counter
            ltag = _local_tag(el.tag)
            cur_sec = sec_title
            if ltag == "sec":
                for ch in el:
                    if _local_tag(ch.tag) == "title":
                        t = "".join(ch.itertext()).strip()
                        if t:
                            cur_sec = t
                        break
            elif ltag == "abstract":
                cur_sec = "abstract"
            elif ltag == "caption":
                cur_sec = sec_title or "caption"
                has_p_child = any(_local_tag(ch.tag) == "p" for ch in el)
                if not has_p_child:
                    txt = "".join(el.itertext()).strip()
                    if txt:
                        p_counter += 1
                        pid = el.attrib.get("id") or f"xml_cap_{p_counter}"
                        add_para(sid, pid, txt, xml_path.name, cur_sec, overwrite=False)
                        return

            if ltag == "p":
                txt = "".join(el.itertext()).strip()
                if txt:
                    p_counter += 1
                    pid = el.attrib.get("id") or f"xml_p{p_counter}"
                    add_para(sid, pid, txt, xml_path.name, cur_sec, overwrite=False)
                return

            for ch in el:
                walk_xml(ch, cur_sec)

        walk_xml(root, "")

    # Plain .md / .txt fallback
    text_files = [
        p for p in sorted(list(input_dir.rglob("*.md")) + list(input_dir.rglob("*.txt")))
        if p.name.lower() not in SKIP_TEXT_NAMES
    ]
    for tf in text_files:
        if paragraphs and tf.name.lower() not in file_to_sid:
            continue
        try:
            raw_txt = tf.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            continue
        ingested_files.append(tf.name)
        sid = _infer_sid_from_filename(tf, file_to_sid, default_primary)
        cur_sec = ""
        p_idx = 0
        for block in re.split(r"\n\s*\n", raw_txt.replace("\r\n", "\n")):
            b = block.strip()
            if not b:
                continue
            if b.startswith("#"):
                cur_sec = b.lstrip("#").strip()
                continue
            p_idx += 1
            add_para(sid, f"md_p{p_idx}", b, tf.name, cur_sec, overwrite=False)

    duplicate_format_groups: list[dict[str, Any]] = []
    for sid, pinfo in papers.items():
        all_f = sorted(set((pinfo.get("files") or []) + list(file_sources_seen.get(sid, set()))))
        pinfo["files"] = all_f
        if len(all_f) >= 2:
            duplicate_format_groups.append({
                "source_id": sid,
                "files": all_f,
                "note": "Same-paper multi-format files; NOT independent cross-paper evidence.",
            })

    identity_buckets: dict[str, list[str]] = {}
    for sid, pinfo in papers.items():
        h = str(pinfo.get("sha256") or "").strip().lower()
        doi = canonical_doi(pinfo.get("doi"))
        if h:
            identity_buckets.setdefault(f"sha256:{h}", []).append(sid)
        if doi:
            identity_buckets.setdefault(f"doi:{doi}", []).append(sid)
    identity_warnings: list[str] = []
    identity_parent = {sid: sid for sid in papers}
    def identity_root(sid: str) -> str:
        while identity_parent[sid] != sid:
            identity_parent[sid] = identity_parent[identity_parent[sid]]
            sid = identity_parent[sid]
        return sid
    for identity, sids in identity_buckets.items():
        if len(sids) >= 2:
            first = sids[0]
            for other in sids[1:]:
                ra, rb = identity_root(first), identity_root(other)
                if ra != rb:
                    identity_parent[rb] = ra
            duplicate_format_groups.append({
                "source_ids": sorted(sids),
                "identity": identity,
                "note": "Same DOI/hash across source_ids; not independent papers until proven otherwise.",
            })
            identity_warnings.append(f"same_paper_identity_across_source_ids: {identity} -> {sorted(sids)}")

    format_variant_count = 0
    numeric_variant_conflicts: list[dict[str, Any]] = []
    compact_variants: dict[str, list[dict[str, Any]]] = {}
    for key, variants in paragraph_variants.items():
        if len(variants) < 2:
            continue
        format_variant_count += 1
        compact_variants[key] = variants
        numeric_sets = {numeric_tokens(v["text"]) for v in variants}
        if len(numeric_sets) > 1:
            numeric_variant_conflicts.append({
                "anchor": key,
                "files": [v["file"] for v in variants],
                "note": "Same-paper format variants disagree numerically; inspect source XML, never average values.",
            })

    shared_candidates = build_cross_paper_candidate_entities(paragraphs)
    locator_mode = "pdf_page" if has_pdf_pages else "jats_paragraph_id"
    return {
        "locator_type": locator_mode,
        "has_pdf_pages": has_pdf_pages,
        "paper_count": len(papers),
        "independent_paper_count": len({identity_root(sid) for sid in papers}),
        "paragraph_count": len(paragraphs),
        "ingested_files": ingested_files,
        "file_to_source_id": file_to_sid,
        "duplicate_format_groups": duplicate_format_groups,
        "identity_warnings": identity_warnings,
        "paragraph_variants": compact_variants,
        "same_paper_format_variant_count": format_variant_count,
        "same_paper_numeric_variant_conflicts": numeric_variant_conflicts,
        "cross_paper_shared_candidate_entities": shared_candidates,
        "cross_paper_shared_candidate_count": len(shared_candidates),
        "candidate_entity_semantics": "Lexical recall only: every candidate requires two-pass semantic and condition review; same-paper formats never increase source_count_independent.",
        "papers": papers,
        "paragraphs": paragraphs,
        "enhancement_coverage": {
            "dual_independent_paper_isolation": {"implemented": True, "evidence": "manifest DOI/hash identity groups and independent_paper_count", "local_test": "covered by tests/run_red_blue.py clean_case; see RED_BLUE_REPORT.md"},
            "shared_candidates_for_two_pass_extraction": {"implemented": True, "evidence": "cross_paper_shared_candidate_entities with independent source_mentions", "local_test": "covered by tests/run_red_blue.py clean_case; see RED_BLUE_REPORT.md"},
            "same_paper_format_deduplication": {"implemented": True, "evidence": "paragraph_variants and duplicate_format_groups", "local_test": "covered by tests/run_red_blue.py clean_case; see RED_BLUE_REPORT.md"},
        },
    }


def propose_alignments(kg_raw: dict[str, Any], corpus: dict[str, Any] | None = None) -> dict[str, Any]:
    """Conservative cross-paper candidate alignment detector flagging merge vs do_not_merge review items."""
    kg = extract_kg_view(kg_raw)
    nodes = kg.get("nodes") or []
    dup_file_to_sid: dict[str, str] = {}
    if corpus:
        for grp in corpus.get("duplicate_format_groups") or []:
            sid = grp.get("source_id")
            if sid:
                for fn in grp.get("files") or []:
                    dup_file_to_sid[Path(fn).stem.lower()] = str(sid)
                    dup_file_to_sid[str(fn).lower()] = str(sid)

    def canonical_sid(s: str) -> str:
        return dup_file_to_sid.get(s.lower(), s)

    buckets: dict[str, list[dict[str, Any]]] = {}
    for n in nodes:
        names = [str(n.get("name", "")), strip_scope_suffix(str(n.get("name", "")))]
        names += [str(a) for a in (n.get("aliases") or [])]
        seen_keys: set[str] = set()
        for nm in names:
            k = norm_key(nm)
            if len(k) >= 2 and k not in seen_keys:
                seen_keys.add(k)
                buckets.setdefault(k, []).append(n)

    candidates: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for k, group in buckets.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                id_a, id_b = str(a.get("id")), str(b.get("id"))
                if id_a == id_b:
                    continue
                pair = (min(id_a, id_b), max(id_a, id_b))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                raw_src_a = _node_sources(a)
                raw_src_b = _node_sources(b)
                can_a = {canonical_sid(s) for s in raw_src_a}
                can_b = {canonical_sid(s) for s in raw_src_b}
                same_paper_multi_format = bool(raw_src_a and raw_src_b and set(raw_src_a) != set(raw_src_b) and can_a == can_b)
                cross_paper = bool(can_a and can_b and can_a != can_b)
                type_a, type_b = _node_type(a), _node_type(b)
                same_type = type_a == type_b

                if same_paper_multi_format:
                    rec = "same_paper_duplicate_format"
                elif not same_type:
                    rec = "type_conflict_do_not_merge"
                elif cross_paper and type_a in {"Material", "Condition", "Dataset", "Finding", "Method"}:
                    rec = "requires_condition_check_do_not_auto_merge"
                else:
                    rec = "candidate_concept_merge"

                candidates.append({
                    "node_a": id_a, "name_a": a.get("name"), "type_a": type_a, "sources_a": raw_src_a,
                    "node_b": id_b, "name_b": b.get("name"), "type_b": type_b, "sources_b": raw_src_b,
                    "matched_key": k, "cross_paper": cross_paper,
                    "same_paper_multi_format": same_paper_multi_format,
                    "recommendation": rec,
                })
    return {"candidate_count": len(candidates), "candidates": candidates}


def _match_nodes_by_alias(
    nodes_list: list[dict[str, Any]],
    term: str,
    source_filter: str | None = None,
) -> list[dict[str, Any]]:
    t_norm = norm_spaced(term)
    t_key = norm_key(term)
    if not t_key:
        return []

    exact: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    for n in nodes_list:
        if source_filter:
            nsrcs = _node_sources(n)
            if source_filter not in nsrcs:
                continue
        cands = [str(n.get("name", "")), strip_scope_suffix(str(n.get("name", "")))]
        cands += [str(a) for a in (n.get("aliases") or [])]
        exact_hit = False
        partial_hit = False
        for c in cands:
            cn, ck = norm_spaced(c), norm_key(c)
            if not ck:
                continue
            if cn == t_norm or ck == t_key:
                exact_hit = True
                break
            if len(t_key) >= 3 and (t_key in ck or t_norm in cn):
                partial_hit = True
        if exact_hit:
            exact.append(n)
        elif partial_hit:
            partial.append(n)
    return exact if exact else partial


def generate_auto_query_specs(kg_raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Automatically generate 4 deterministic, evidence-backed queries directly from a KG.

    - Q1 (`compare`): cross-paper comparison on the top shared/aligned concept across Paper 1 vs Paper 2
    - Q2 (`path`): longest/most informative multi-hop evidence path (Material/Method -> Metric/Finding)
    - Q3 (`neighborhood`): highest-degree hub entity neighborhood with all verbatim evidence quotes
    - Q4 (`alias` or `verify_relation`): explicit cross-paper homonym/ambiguity check (`ambiguous`)
      OR unsupported cross-paper relation probe (`indeterminate`)
    """
    kg = extract_kg_view(kg_raw)
    nodes_list = [n for n in (kg.get("nodes") or []) if "id" in n]
    nodes = {str(n["id"]): n for n in nodes_list}
    edges = list(kg.get("edges") or [])
    if not nodes_list:
        return []

    adj: dict[str, list[dict[str, Any]]] = {nid: [] for nid in nodes}
    for e in edges:
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        if s in adj:
            adj[s].append(e)
        if t in adj:
            adj[t].append(e)

    # --- Q1: compare on top shared/aligned cross-paper concept ---
    term_buckets: dict[str, dict[str, Any]] = {}
    for n in nodes_list:
        nid = str(n["id"])
        nsrcs = _node_sources(n)
        ntype = _node_type(n)
        deg = len(adj.get(nid, []))
        cand_terms = [strip_scope_suffix(str(n.get("name") or ""))] + [str(a) for a in (n.get("aliases") or []) if isinstance(a, str)]
        seen_k: set[str] = set()
        for ct in cand_terms:
            ct = ct.strip()
            ck = norm_key(ct)
            if len(ck) < 2 or ck in seen_k:
                continue
            seen_k.add(ck)
            b = term_buckets.setdefault(ck, {"display": ct, "node_ids": set(), "sources": set(), "deg_sum": 0, "pref_type": 0})
            if len(ct) > len(b["display"]) and len(ct) <= 40:
                b["display"] = ct
            b["node_ids"].add(nid)
            b["sources"].update(nsrcs)
            b["deg_sum"] += deg
            if ntype in {"Material", "Method", "Metric", "Task", "Concept"}:
                b["pref_type"] = 1

    best_compare_term = strip_scope_suffix(str(nodes_list[0].get("name") or nodes_list[0]["id"]))
    if term_buckets:
        best_ck = max(
            term_buckets.items(),
            key=lambda kv: (
                1 if len(kv[1]["sources"]) >= 2 else 0,
                1 if len(kv[1]["node_ids"]) >= 2 else 0,
                kv[1]["pref_type"],
                kv[1]["deg_sum"],
                len(kv[1]["display"]) <= 36,
                kv[1]["display"],
            ),
        )
        best_compare_term = best_ck[1]["display"]

    q1 = {
        "query_id": "Q1",
        "type": "compare",
        "term": best_compare_term,
        "question": f"Compare '{best_compare_term}' across papers while keeping experimental conditions and metrics strictly separated.",
    }

    # --- Q2: longest/most informative shortest evidence path (Material/Method -> Metric/Finding) ---
    start_types = {"Material", "Method", "Dataset", "Researcher"}
    goal_types = {"Metric", "Finding", "Condition", "Task"}

    best_path_score: tuple[int, int, int, str, str] = (-1, -1, -1, "", "")
    best_pair: tuple[str, str] | None = None
    for s_id, s_node in nodes.items():
        s_type = _node_type(s_node)
        dist: dict[str, int] = {s_id: 0}
        q_bfs: deque[str] = deque([s_id])
        while q_bfs:
            cur = q_bfs.popleft()
            if dist[cur] >= 5:
                continue
            for e in adj.get(cur, []):
                nxt = str(e.get("target")) if str(e.get("source")) == cur else str(e.get("source"))
                if nxt in nodes and nxt not in dist:
                    dist[nxt] = dist[cur] + 1
                    q_bfs.append(nxt)
        for t_id, d in dist.items():
            if d < 1:
                continue
            t_type = _node_type(nodes[t_id])
            role_match = 2 if (s_type in start_types and t_type in goal_types) else (
                1 if (s_type in start_types or t_type in goal_types) else 0
            )
            multi_hop = 1 if d >= 2 else 0
            score = (role_match, multi_hop, min(d, 4), s_id, t_id)
            if score > best_path_score:
                best_path_score = score
                best_pair = (s_id, t_id)

    if best_pair is None:
        s_id = str(nodes_list[0]["id"])
        t_id = str(nodes_list[-1]["id"])
    else:
        s_id, t_id = best_pair
    q2 = {
        "query_id": "Q2",
        "type": "path",
        "start_id": s_id,
        "target_id": t_id,
        "question": f"Trace the evidence path from '{nodes[s_id].get('name', s_id)}' ({s_id}) to '{nodes[t_id].get('name', t_id)}' ({t_id}).",
    }

    # --- Q3: highest-degree hub entity neighborhood ---
    hub_node = max(
        nodes_list,
        key=lambda n: (
            len(adj.get(str(n["id"]), [])),
            len(n.get("evidence") or []),
            len(_node_sources(n)),
            str(n["id"]),
        ),
    )
    hub_id = str(hub_node["id"])
    q3 = {
        "query_id": "Q3",
        "type": "neighborhood",
        "node_id": hub_id,
        "max_hops": 1,
        "question": f"Inspect the 1-hop evidence neighborhood of hub entity '{hub_node.get('name', hub_id)}' ({hub_id}) with verbatim quotes.",
    }

    # --- Q4: explicit cross-paper homonym/ambiguity alias check OR unsupported cross-paper relation probe ---
    ambig_alias: str | None = None
    best_alias_score: tuple[int, int, int, str] = (-1, -1, -1, "")
    candidate_aliases: list[str] = []
    for n in nodes_list:
        for a in (n.get("aliases") or []):
            if isinstance(a, str) and a.strip():
                candidate_aliases.append(a.strip())
        stripped = strip_scope_suffix(str(n.get("name") or ""))
        if stripped:
            candidate_aliases.append(stripped)

    seen_alias_norm: set[str] = set()
    for al in candidate_aliases:
        ak = norm_key(al)
        if len(ak) < 2 or ak in seen_alias_norm:
            continue
        seen_alias_norm.add(ak)
        hits = _match_nodes_by_alias(nodes_list, al)
        if len(hits) >= 2:
            hit_srcs = {s for h in hits for s in _node_sources(h)}
            is_short_abbrev = 1 if (len(al) <= 6 and al.upper() == al) else 0
            cross_paper_ambig = 1 if len(hit_srcs) >= 2 else 0
            sc = (cross_paper_ambig, is_short_abbrev, len(hits), al)
            if sc > best_alias_score:
                best_alias_score = sc
                ambig_alias = al

    if ambig_alias is not None:
        q4 = {
            "query_id": "Q4",
            "type": "alias",
            "alias": ambig_alias,
            "question": f"Check whether term/alias '{ambig_alias}' is ambiguous across unmerged nodes (requires disambiguation instead of silent folding).",
        }
    else:
        # Unsupported cross-paper outperforms relation probe -> status: indeterminate
        existing_outperforms = {
            (str(e.get("source")), str(e.get("target")))
            for e in edges
            if e.get("relation_type") == "outperforms"
        }
        probe_pair: tuple[str, str] | None = None
        for i in range(len(nodes_list)):
            for j in range(len(nodes_list)):
                if i == j:
                    continue
                na, nb = nodes_list[i], nodes_list[j]
                ia, ib = str(na["id"]), str(nb["id"])
                if (ia, ib) in existing_outperforms:
                    continue
                sa, sb = set(_node_sources(na)), set(_node_sources(nb))
                if sa and sb and sa != sb and _node_type(na) == _node_type(nb):
                    probe_pair = (ia, ib)
                    break
            if probe_pair:
                break
        if probe_pair is None:
            for i in range(len(nodes_list)):
                for j in range(len(nodes_list)):
                    if i == j:
                        continue
                    ia, ib = str(nodes_list[i]["id"]), str(nodes_list[j]["id"])
                    if (ia, ib) not in existing_outperforms:
                        probe_pair = (ia, ib)
                        break
                if probe_pair:
                    break
        p_src, p_tgt = probe_pair or (s_id, t_id)
        q4 = {
            "query_id": "Q4",
            "type": "verify_relation",
            "source_id": p_src,
            "target_id": p_tgt,
            "relation_type": "outperforms",
            "question": f"Verify whether corpus evidence supports '{nodes[p_src].get('name', p_src)}' outperforms '{nodes[p_tgt].get('name', p_tgt)}' under shared conditions.",
        }

    return [q1, q2, q3, q4]


def _collect_evidence_quotes(sub_nodes: list[dict[str, Any]], sub_edges: list[dict[str, Any]]) -> list[dict[str, str]]:
    quotes: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for item in list(sub_nodes) + list(sub_edges):
        for ev in (item.get("evidence") or []):
            if not isinstance(ev, dict):
                continue
            sid = str(ev.get("source_id") or "").strip()
            pid = str(ev.get("paragraph_id") or "").strip()
            q = str(ev.get("quote") or "").strip()
            key = (sid, pid, q)
            if q and key not in seen:
                seen.add(key)
                quotes.append({"source_id": sid, "paragraph_id": pid, "quote": q})
    return quotes


def execute_queries(kg_raw: dict[str, Any], query_specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Execute 5 deterministic graph query modes: neighborhood, path, compare, verify_relation, alias."""
    kg = extract_kg_view(kg_raw)
    nodes_list = [n for n in (kg.get("nodes") or []) if "id" in n]
    nodes = {str(n["id"]): n for n in nodes_list}
    edges = list(kg.get("edges") or [])
    adj: dict[str, list[dict[str, Any]]] = {}
    out_adj: dict[str, list[dict[str, Any]]] = {}
    for e in edges:
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        adj.setdefault(s, []).append(e)
        adj.setdefault(t, []).append(e)
        out_adj.setdefault(s, []).append(e)

    def resolve_single_id(val: str | None, source_filter: str | None = None) -> tuple[str | None, list[dict[str, Any]]]:
        if not val:
            return None, []
        sval = str(val).strip()
        if sval in nodes:
            return sval, [nodes[sval]]
        hits = _match_nodes_by_alias(nodes_list, sval, source_filter=source_filter)
        if len(hits) == 1:
            return str(hits[0]["id"]), hits
        return None, hits

    results: list[dict[str, Any]] = []
    for q in query_specs:
        qtype = str(q.get("type") or q.get("mode") or "neighborhood").strip().lower()
        qid = str(q.get("query_id") or f"q_{len(results) + 1}")
        question = str(q.get("question") or "")
        src_filter = str(q.get("source_id")).strip() if q.get("source_id") and qtype in ("alias", "neighborhood") else None

        if qtype == "alias":
            term = str(q.get("alias") or q.get("term") or q.get("name") or q.get("entity") or "").strip()
            hits = _match_nodes_by_alias(nodes_list, term, source_filter=src_filter)
            cand_ids = [str(n["id"]) for n in hits]
            if len(hits) >= 2:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "ambiguous",
                    "candidate_node_ids": cand_ids,
                    "nodes": hits,
                    "edges": [],
                    "note": "Disambiguate with source_id or exact node_id",
                })
            elif len(hits) == 1:
                nid = cand_ids[0]
                sub_edges = adj.get(nid, [])
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "resolved",
                    "candidate_node_ids": cand_ids,
                    "nodes": hits,
                    "edges": sub_edges,
                    "evidence_quotes": _collect_evidence_quotes(hits, sub_edges),
                    "note": "Uniquely resolved alias.",
                })
            else:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "indeterminate",
                    "candidate_node_ids": [],
                    "nodes": [],
                    "edges": [],
                    "note": "No node matches the queried alias in the graph.",
                })

        elif qtype == "neighborhood":
            raw_target = q.get("node_id") or q.get("entity") or q.get("name")
            nid, hits = resolve_single_id(str(raw_target or ""), source_filter=src_filter)
            if nid is None and len(hits) >= 2:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "neighborhood",
                    "status": "ambiguous",
                    "candidate_node_ids": [str(n["id"]) for n in hits],
                    "nodes": hits,
                    "edges": [],
                    "note": "Disambiguate with source_id or exact node_id",
                })
                continue
            max_hops = max(1, min(3, int(q.get("max_hops") or 1)))
            if nid is None or nid not in nodes:
                results.append({
                    "query_id": qid, "question": question, "type": "neighborhood",
                    "status": "indeterminate", "nodes": [], "edges": [], "evidence_quotes": [],
                    "note": "Target node not found in graph.",
                })
                continue
            visited_nodes = {nid}
            frontier = {nid}
            collected_edges: list[dict[str, Any]] = []
            seen_edge_idx: set[int] = set()
            for _ in range(max_hops):
                nxt_frontier: set[str] = set()
                for idx_e, e in enumerate(edges):
                    s, t = str(e.get("source")), str(e.get("target"))
                    if s in frontier or t in frontier:
                        if idx_e not in seen_edge_idx:
                            seen_edge_idx.add(idx_e)
                            collected_edges.append(e)
                        if s not in visited_nodes:
                            visited_nodes.add(s)
                            nxt_frontier.add(s)
                        if t not in visited_nodes:
                            visited_nodes.add(t)
                            nxt_frontier.add(t)
                frontier = nxt_frontier
            sub_nodes = [nodes[i] for i in sorted(visited_nodes) if i in nodes]
            results.append({
                "query_id": qid, "question": question, "type": "neighborhood",
                "status": "answered" if collected_edges else "indeterminate",
                "nodes": sub_nodes, "edges": collected_edges,
                "evidence_quotes": _collect_evidence_quotes(sub_nodes, collected_edges),
                "note": "" if collected_edges else "Node has no incident evidence edges.",
            })

        elif qtype == "path":
            start, _ = resolve_single_id(str(q.get("start_id") or q.get("source") or ""))
            goal, _ = resolve_single_id(str(q.get("target_id") or q.get("target") or ""))
            directed = bool(q.get("directed", False))
            max_hops = max(1, min(8, int(q.get("max_hops") or 6)))
            if not start or not goal:
                results.append({
                    "query_id": qid, "question": question, "type": "path",
                    "status": "indeterminate", "path_nodes": [], "path_edges": [],
                    "note": "Start or target node could not be uniquely resolved.",
                })
                continue
            vis = {start}
            queue: deque[tuple[str, list[str], list[dict[str, Any]]]] = deque([(start, [start], [])])
            found_nodes: list[str] | None = None
            found_edges: list[dict[str, Any]] | None = None
            while queue:
                cur, p_nodes, p_edges = queue.popleft()
                if cur == goal:
                    found_nodes, found_edges = p_nodes, p_edges
                    break
                if len(p_edges) >= max_hops:
                    continue
                cand_edges = out_adj.get(cur, []) if directed else adj.get(cur, [])
                for e in cand_edges:
                    nxt = str(e["target"]) if str(e["source"]) == cur else str(e["source"])
                    if nxt not in vis:
                        vis.add(nxt)
                        queue.append((nxt, p_nodes + [nxt], p_edges + [e]))
            p_node_objs = [nodes[i] for i in (found_nodes or []) if i in nodes]
            results.append({
                "query_id": qid, "question": question, "type": "path",
                "status": "answered" if found_edges is not None else "indeterminate",
                "hop_count": len(found_edges) if found_edges is not None else 0,
                "path_nodes": p_node_objs,
                "path_edges": found_edges or [],
                "evidence_quotes": _collect_evidence_quotes(p_node_objs, found_edges or []),
                "note": "" if found_edges is not None else "No evidence-backed path exists between nodes.",
            })

        elif qtype == "compare":
            term = str(q.get("term") or q.get("entity") or "").strip()
            matched = _match_nodes_by_alias(nodes_list, term)
            m_ids = {str(n["id"]) for n in matched}
            rel_edges = [e for e in edges if str(e.get("source")) in m_ids or str(e.get("target")) in m_ids]
            by_paper: dict[str, dict[str, Any]] = {}
            for n in matched:
                for sid in (_node_sources(n) or ["unknown"]):
                    grp = by_paper.setdefault(sid, {"nodes": [], "edges": [], "conditions": []})
                    if n not in grp["nodes"]:
                        grp["nodes"].append(n)
            for e in rel_edges:
                ev_sids = sorted({str(ev.get("source_id", "unknown")) for ev in (e.get("evidence") or []) if isinstance(ev, dict)}) or ["unknown"]
                for sid in ev_sids:
                    grp = by_paper.setdefault(sid, {"nodes": [], "edges": [], "conditions": []})
                    if e not in grp["edges"]:
                        grp["edges"].append(e)
                    cond = str(e.get("condition") or "").strip()
                    if cond and cond not in grp["conditions"]:
                        grp["conditions"].append(cond)
            results.append({
                "query_id": qid,
                "question": question,
                "type": "compare",
                "term": term,
                "status": "answered" if matched else "indeterminate",
                "papers_covered": sorted(by_paper.keys()),
                "matched_nodes": matched,
                "by_paper": by_paper,
                "edges_by_paper": {k: v["edges"] for k, v in by_paper.items()},
                "evidence_quotes": _collect_evidence_quotes(matched, rel_edges),
                "note": "Conditions and metrics preserved separately per source_id; do not merge cross-paper results without shared conditions." if len(by_paper) >= 2 else "",
            })

        else:
            src_id, _ = resolve_single_id(str(q.get("source_id") or q.get("source") or ""))
            tgt_id, _ = resolve_single_id(str(q.get("target_id") or q.get("target") or ""))
            rtype = str(q.get("relation_type") or q.get("relation") or "").strip()
            hits = [
                e for e in edges
                if str(e.get("source")) == str(src_id)
                and str(e.get("target")) == str(tgt_id)
                and (not rtype or e.get("relation_type") == rtype)
            ]
            contradictions = [
                e for e in edges
                if {str(e.get("source")), str(e.get("target"))} == {str(src_id), str(tgt_id)}
                and e.get("relation_type") == "contradicts"
            ]
            if hits:
                status = "supported"
                note = ""
            elif contradictions and rtype != "contradicts":
                status = "contradicted"
                note = "Corpus contains an explicit contradicting relation."
            else:
                status = "indeterminate"
                note = "Relation is not reported or unsupported under corpus evidence."
            results.append({
                "query_id": qid,
                "question": question,
                "type": "verify_relation",
                "status": status,
                "supporting_edges": hits,
                "contradicting_edges": contradictions,
                "note": note,
            })
    return results


def execute_auto_queries(kg_raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Auto-generate and execute 4 real deterministic queries on a KG."""
    specs = generate_auto_query_specs(kg_raw)
    return execute_queries(kg_raw, specs)


def export_graphml(kg_raw: dict[str, Any]) -> str:
    """Export standards-compliant GraphML with node source_ids and edge evidence_anchors."""
    kg = extract_kg_view(kg_raw)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="d_name" for="node" attr.name="name" attr.type="string"/>',
        '  <key id="d_type" for="node" attr.name="type" attr.type="string"/>',
        '  <key id="d_aliases" for="node" attr.name="aliases" attr.type="string"/>',
        '  <key id="d_sources" for="node" attr.name="source_ids" attr.type="string"/>',
        '  <key id="d_n_anchors" for="node" attr.name="evidence_anchors" attr.type="string"/>',
        '  <key id="d_n_quotes" for="node" attr.name="evidence_quotes_json" attr.type="string"/>',
        '  <key id="d_rel" for="edge" attr.name="relation_type" attr.type="string"/>',
        '  <key id="d_cond" for="edge" attr.name="condition" attr.type="string"/>',
        '  <key id="d_attr" for="edge" attr.name="attribution" attr.type="string"/>',
        '  <key id="d_strength" for="edge" attr.name="evidence_strength" attr.type="string"/>',
        '  <key id="d_e_anchors" for="edge" attr.name="evidence_anchors" attr.type="string"/>',
        '  <key id="d_e_quotes" for="edge" attr.name="evidence_quotes_json" attr.type="string"/>',
        '  <graph id="LiteratureKG" edgedefault="directed">',
    ]
    for n in kg.get("nodes") or []:
        nid = xml_escape(str(n.get("id", "")))
        n_name = xml_escape(str(n.get("name", "")))
        n_type = xml_escape(_node_type(n))
        n_aliases = xml_escape(";".join(str(a) for a in (n.get("aliases") or [])))
        n_sources = xml_escape(";".join(_node_sources(n)))
        n_anchors = xml_escape(";".join(_edge_anchors(n.get("evidence") or [])))
        n_quotes = xml_escape(json.dumps(n.get("evidence") or [], ensure_ascii=False, separators=(",", ":")))
        lines.append(
            f'    <node id="{nid}">'
            f'<data key="d_name">{n_name}</data>'
            f'<data key="d_type">{n_type}</data>'
            f'<data key="d_aliases">{n_aliases}</data>'
            f'<data key="d_sources">{n_sources}</data>'
            f'<data key="d_n_anchors">{n_anchors}</data>'
            f'<data key="d_n_quotes">{n_quotes}</data>'
            f'</node>'
        )
    for idx, e in enumerate(kg.get("edges") or [], start=1):
        eid = xml_escape(str(e.get("id") or f"e{idx}"))
        src = xml_escape(str(e.get("source", "")))
        tgt = xml_escape(str(e.get("target", "")))
        rel = xml_escape(str(e.get("relation_type", "")))
        cond = xml_escape(str(e.get("condition", "")))
        attr = xml_escape(str(e.get("attribution", "")))
        strength = xml_escape(str(e.get("evidence_strength", "")))
        e_anchors = xml_escape(";".join(_edge_anchors(e.get("evidence") or [])))
        e_quotes = xml_escape(json.dumps(e.get("evidence") or [], ensure_ascii=False, separators=(",", ":")))
        lines.append(
            f'    <edge id="{eid}" source="{src}" target="{tgt}">'
            f'<data key="d_rel">{rel}</data>'
            f'<data key="d_cond">{cond}</data>'
            f'<data key="d_attr">{attr}</data>'
            f'<data key="d_strength">{strength}</data>'
            f'<data key="d_e_anchors">{e_anchors}</data>'
            f'<data key="d_e_quotes">{e_quotes}</data>'
            f'</edge>'
        )
    lines.extend(["  </graph>", "</graphml>", ""])
    return "\n".join(lines)


def evaluate_mention_grounding(node: dict[str, Any], para_texts: list[str]) -> tuple[str, float]:
    """Smart normalized entity-mention grounding with 3-tier outcome.

    Normalizes hyphens/punctuation/Greek (α<->alpha, β<->beta, μ<->mu, CO2<->CO₂),
    singular/plural (-s/-es/-ies), and paper-scope suffixes ((Paper 1) / [primary]).

    Returns:
      - ("PASS", ratio) if full normalized name/alias is substring-present OR token overlap >= 0.75
      - ("WARN", ratio) if 0.50 <= overlap < 0.75 (REVIEW_WARN: partial_mention_match)
      - ("FAIL", ratio) if overlap < 0.50 (HARD_ERROR: unmentioned_hallucinated_node)
    """
    if not para_texts:
        return "FAIL", 0.0

    raw_name = str(node.get("name") or "").strip()
    candidates: list[str] = []
    for item in [raw_name] + [str(a).strip() for a in (node.get("aliases") or []) if isinstance(a, str) and a.strip()]:
        if item and item not in candidates:
            candidates.append(item)
        stripped = strip_scope_suffix(item)
        if stripped and stripped not in candidates:
            candidates.append(stripped)

    best_ratio = 0.0
    for text in para_texts:
        tn = norm_text(text)
        ts = norm_spaced(text)
        tk = norm_key(text)
        t_toks = set(content_tokens(text, stem=True))
        t_toks_raw = set(content_tokens(text, stem=False))
        t_all = t_toks | t_toks_raw

        for cand in candidates:
            cn = norm_text(cand)
            cs = norm_spaced(cand)
            ck = norm_key(cand)
            if not ck:
                continue

            # Short ASCII acronyms (<=3 chars) require word-boundary match (tolerant of trailing plural 's')
            if re.fullmatch(r"[a-z0-9]+", ck) and len(ck) <= 3:
                if re.search(rf"(?<![a-z0-9]){re.escape(cs)}s?(?![a-z0-9])", ts) or re.search(
                    rf"(?<![a-z0-9]){re.escape(cn)}s?(?![a-z0-9])", tn
                ):
                    return "PASS", 1.0
                continue

            # Full normalized name/alias substring match
            if len(cs) >= 2 and (cs in ts or cn in tn):
                return "PASS", 1.0
            if len(ck) >= 3 and ck in tk:
                return "PASS", 1.0

            # Core content token overlap (len>=2, stemmed + Greek/sub/superscript normalized)
            c_toks = content_tokens(cand, stem=True)
            if c_toks:
                matched = sum(1 for tok in c_toks if tok in t_all)
                ratio = matched / len(c_toks)
                if ratio > best_ratio:
                    best_ratio = ratio
                if ratio >= 0.75:
                    return "PASS", ratio

    if best_ratio >= 0.50:
        return "WARN", best_ratio
    return "FAIL", best_ratio


def audit_structured_numeric_conflicts(kg: dict[str, Any], edges: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Check only explicit structured finding slots; different conditions remain independent."""
    errors: list[str] = []
    warnings: list[str] = []
    slots: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for node in kg.get("nodes") or []:
        if _node_type(node) != "Finding" or not all(k in node for k in ("subject", "metric", "condition", "value")):
            continue
        for evidence in node.get("evidence") or []:
            if not isinstance(evidence, dict) or not evidence.get("source_id"):
                continue
            key = (
                str(evidence["source_id"]), norm_key(node["subject"]),
                norm_key(node["metric"]), norm_key(node["condition"]),
            )
            slots.setdefault(key, []).append(node)
    contradictions = {
        frozenset((str(e.get("source")), str(e.get("target"))))
        for e in edges if e.get("relation_type") == "contradicts"
    }
    conflict_pairs = {
        frozenset((str(d.get("node_a")), str(d.get("node_b"))))
        for d in decisions if str(d.get("decision") or "").lower() == "conflict_kept_separate"
    }
    for slot, group in slots.items():
        unique_nodes = {str(n.get("id")): n for n in group}
        values = {norm_text(str(n.get("value"))) for n in unique_nodes.values()}
        if len(values) < 2:
            continue
        ids = set(unique_nodes)
        resolved_pair = any(
            frozenset((a, b)) in contradictions and frozenset((a, b)) in conflict_pairs
            for a in ids for b in ids if a != b
        )
        if resolved_pair:
            warnings.append(
                f"REVIEW_WARN: source_numeric_conflict_preserved: {slot[0]} {slot[1]}/{slot[2]} under {slot[3]} "
                f"has values {sorted(values)}; retained as separate contradicting findings"
            )
        else:
            errors.append(
                f"HARD_ERROR: unresolved_source_numeric_conflict: {slot[0]} {slot[1]}/{slot[2]} under {slot[3]} "
                f"has values {sorted(values)} without conflict_kept_separate + contradicts evidence"
            )
    return errors, warnings


def audit_executed_queries(corpus: dict[str, Any], queries: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Reject placeholder query arrays and malformed result shapes, while allowing honest indeterminate/ambiguous."""
    errors: list[str] = []
    warnings: list[str] = []
    if len(queries) < 3:
        return [f"insufficient_queries: expected >=3 executed queries, found {len(queries)}"], warnings
    ids = [str(q.get("query_id") or "") for q in queries]
    if any(not qid for qid in ids) or len(set(ids)) != len(ids):
        errors.append("invalid_query_execution: query_id values must be present and unique")
    modes = {str(q.get("type") or q.get("mode") or "") for q in queries}
    if len(modes) < 3:
        warnings.append(f"REVIEW_WARN: limited_query_mode_coverage: executed modes are {sorted(modes)}; --auto covers four modes")
    paras = corpus.get("paragraphs") or {}
    for idx, q in enumerate(queries, start=1):
        qtype = str(q.get("type") or q.get("mode") or "")
        status = str(q.get("status") or "")
        if qtype not in {"compare", "path", "neighborhood", "verify_relation", "alias"}:
            errors.append(f"invalid_query_execution: query[{idx}] unknown mode {qtype!r}")
        if status not in {"answered", "supported", "contradicted", "indeterminate", "ambiguous", "resolved"}:
            errors.append(f"invalid_query_execution: query[{idx}] missing/invalid status {status!r}")
        if status == "answered":
            if qtype == "path":
                hops = q.get("path_edges") or []
                if not hops or q.get("hop_count") != len(hops):
                    errors.append(f"invalid_query_execution: answered path query[{idx}] lacks consistent path_edges/hop_count")
            elif qtype == "neighborhood" and not (q.get("nodes") and q.get("edges")):
                errors.append(f"invalid_query_execution: answered neighborhood query[{idx}] lacks result subgraph")
            elif qtype == "compare" and not (q.get("matched_nodes") and q.get("by_paper")):
                errors.append(f"invalid_query_execution: answered compare query[{idx}] lacks matched_nodes/by_paper")
        if status == "supported" and qtype == "verify_relation" and not q.get("supporting_edges"):
            errors.append(f"invalid_query_execution: supported relation query[{idx}] lacks supporting_edges")
        if status == "ambiguous" and len(q.get("candidate_node_ids") or []) < 2:
            errors.append(f"invalid_query_execution: ambiguous query[{idx}] lacks >=2 candidates")
        for ev in q.get("evidence_quotes") or []:
            if not isinstance(ev, dict):
                errors.append(f"invalid_query_execution: query[{idx}] malformed evidence quote")
                continue
            key = f"{ev.get('source_id', '')}::{ev.get('paragraph_id', '')}"
            quote = str(ev.get("quote") or "")
            if paras and key not in paras:
                errors.append(f"invalid_query_execution: query[{idx}] evidence missing anchor {key}")
            elif paras and (not quote or norm_spaced(quote) not in norm_spaced(str(paras[key].get("text") or ""))):
                warnings.append(f"REVIEW_WARN: query[{idx}] evidence quote is approximate; inspect {key}")
    return errors, warnings


def audit_kg(corpus: dict[str, Any], kg_raw: dict[str, Any], case_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    """Full-graph provenance, smart mention grounding, anti-self-loop, metadata isolation, alignment & >=3 queries audit."""
    kg = extract_kg_view(kg_raw)
    errors: list[str] = []
    warnings: list[str] = []
    paras = corpus.get("paragraphs") or {}
    corpus_papers = corpus.get("papers") or {}
    jats_only = (corpus.get("locator_type") == "jats_paragraph_id") and not corpus.get("has_pdf_pages", False)

    nodes = kg.get("nodes") or []
    edges = kg.get("edges") or []
    raw_node_ids = [str(n.get("id")) for n in nodes if n.get("id")]
    raw_edge_ids = [str(e.get("id")) for e in edges if e.get("id")]
    node_ids = set(raw_node_ids)
    for nid in sorted({x for x in raw_node_ids if raw_node_ids.count(x) > 1}):
        errors.append(f"duplicate_node_id: {nid!r} is not a closed-world unique identifier")
    for eid in sorted({x for x in raw_edge_ids if raw_edge_ids.count(x) > 1}):
        errors.append(f"duplicate_edge_id: {eid!r} is not a closed-world unique identifier")

    # 1. Paper metadata isolation & same-paper duplicate-format fraud check
    papers = kg.get("papers") or []
    seen_dois: dict[str, str] = {}
    seen_titles: dict[str, str] = {}
    seen_authors: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}
    for p in papers:
        sid = str(p.get("source_id") or p.get("paper_id") or "")
        doi = canonical_doi(p.get("doi"))
        title = norm_text(str(p.get("title") or ""))
        raw_auth = p.get("authors")
        auth_sig = norm_text(",".join(str(a) for a in raw_auth)) if isinstance(raw_auth, list) else norm_text(str(raw_auth or ""))
        shash = str(p.get("sha256") or p.get("hash") or "").strip().lower()
        if doi and doi not in ("not_reported", "none", "null"):
            if doi in seen_dois and seen_dois[doi] != sid:
                errors.append(f"metadata_contamination: DOI {doi!r} duplicated on {seen_dois[doi]} and {sid}")
            seen_dois[doi] = sid
            expected_doi = canonical_doi((corpus_papers.get(sid) or {}).get("doi"))
            if expected_doi and doi != expected_doi:
                errors.append(f"metadata_contamination: paper {sid!r} DOI {doi!r} != manifest DOI {expected_doi!r}")
            for c_sid, c_meta in corpus_papers.items():
                c_doi = canonical_doi(c_meta.get("doi"))
                if c_doi and c_doi == doi and c_sid != sid:
                    errors.append(f"metadata_contamination: paper {sid!r} copied DOI {doi!r} belonging to {c_sid!r}")
        if title and len(title) >= 12:
            if title in seen_titles and seen_titles[title] != sid:
                errors.append(f"metadata_contamination: identical title duplicated on {seen_titles[title]} and {sid}")
            seen_titles[title] = sid
        if auth_sig and len(auth_sig) >= 5:
            if auth_sig in seen_authors and seen_authors[auth_sig] != sid:
                c_a = corpus_papers.get(seen_authors[auth_sig], {}).get("authors")
                c_b = corpus_papers.get(sid, {}).get("authors")
                if c_a and c_b and c_a != c_b:
                    errors.append(f"metadata_contamination: authors list copied from {seen_authors[auth_sig]} onto {sid}")
            seen_authors[auth_sig] = sid
        if shash:
            if shash in seen_hashes and seen_hashes[shash] != sid:
                errors.append(f"same_paper_duplicate_format_claimed_as_cross_paper: identical sha256 on {seen_hashes[shash]} and {sid}")
            seen_hashes[shash] = sid

    dup_format_lookup: dict[str, str] = {}
    for grp in corpus.get("duplicate_format_groups") or []:
        g_sid = str(grp.get("source_id") or "")
        if g_sid:
            for fn in grp.get("files") or []:
                dup_format_lookup[str(fn).lower()] = g_sid
                dup_format_lookup[Path(str(fn)).stem.lower()] = g_sid

    def check_evidence(ev_list: list[dict[str, Any]], owner: str) -> list[str]:
        resolved_texts: list[str] = []
        if not ev_list:
            errors.append(f"missing_evidence: {owner} has empty evidence array.")
            return resolved_texts
        for ev in ev_list:
            if not isinstance(ev, dict):
                continue
            sid = str(ev.get("source_id") or "").strip()
            pid = str(ev.get("paragraph_id") or "").strip()
            quote = str(ev.get("quote") or "").strip()
            key = f"{sid}::{pid}"
            if jats_only and (
                ev.get("pdf_page") is not None
                or ev.get("page") is not None
                or str(ev.get("locator_type") or "").lower() == "pdf_page"
                or (FAKE_PAGE_PID_RE.match(pid) and key not in paras)
            ):
                errors.append(f"HARD_ERROR: fabricated_pdf_page: {owner} emitted PDF page locator on JATS-only corpus.")
            locator = str(ev.get("locator_type") or "").strip().lower()
            if jats_only and key in paras and locator != "jats_paragraph_id":
                errors.append(f"HARD_ERROR: invalid_jats_locator_type: {owner} anchor {key!r} must use jats_paragraph_id")
            ev_doi = canonical_doi(ev.get("doi"))
            expected_doi = canonical_doi((corpus_papers.get(sid) or {}).get("doi"))
            if ev_doi and expected_doi and ev_doi != expected_doi:
                errors.append(f"HARD_ERROR: evidence_doi_contamination: {owner} anchor {key!r} carries DOI {ev_doi!r}, expected {expected_doi!r}")
            if paras and key not in paras:
                errors.append(f"unresolved_corpus_anchor: {owner} references missing anchor {key!r}")
            elif paras:
                ptext = paras[key]["text"]
                resolved_texts.append(ptext)
                if not quote:
                    errors.append(f"missing_quote: {owner} evidence for {key} lacks verbatim quote.")
                elif norm_spaced(quote) not in norm_spaced(ptext) and norm_text(quote) not in norm_text(ptext):
                    qt = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm_spaced(quote)))
                    st = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm_spaced(ptext)))
                    overlap = (len(qt & st) / len(qt)) if qt else 0.0
                    if not qt or overlap < 0.75:
                        errors.append(f"quote_not_grounded: {owner} quote failed verbatim grounding in {key}")
                    else:
                        warnings.append(f"REVIEW_WARN: approximate_quote_match: {owner} quote has {overlap:.0%} token overlap in {key}; verify verbatim text")
                    qnums, pnums = set(numeric_tokens(quote)), set(numeric_tokens(ptext))
                    if qnums and not qnums.issubset(pnums):
                        errors.append(f"HARD_ERROR: quote_numeric_conflict: {owner} quote numbers {sorted(qnums - pnums)} absent from {key}")
        return resolved_texts

    # 2. Node provenance + smart normalized entity-mention grounding audit
    kg_source_ids: set[str] = set()
    for n in nodes:
        nid = str(n.get("id") or "?")
        ntype = _node_type(n)
        if ntype not in ENTITY_TYPES:
            warnings.append(f"Node {nid}: non-standard entity type {ntype!r}")
        ev_list = n.get("evidence") or []
        for ev in ev_list:
            if isinstance(ev, dict) and ev.get("source_id"):
                kg_source_ids.add(str(ev["source_id"]).strip())
        resolved_texts = check_evidence(ev_list, f"node:{nid}")
        # Audit each anchor independently. Aggregating Paper 1 + Paper 2 text can launder an
        # entity mentioned only in Paper 1 through an unrelated Paper 2 evidence anchor.
        if paras and resolved_texts:
            for ev in ev_list:
                if not isinstance(ev, dict):
                    continue
                key = f"{str(ev.get('source_id') or '').strip()}::{str(ev.get('paragraph_id') or '').strip()}"
                if key not in paras:
                    continue
                anchor_text = str(paras[key].get("text") or "")
                status, ratio = evaluate_mention_grounding(n, [anchor_text])
                if status == "FAIL":
                    errors.append(
                        f"HARD_ERROR: unmentioned_hallucinated_node: node:{nid} ({n.get('name')!r}) "
                        f"name/aliases overlap {ratio:.0%} (<50%) in cited anchor {key}"
                    )
                elif status == "WARN":
                    warnings.append(
                        f"REVIEW_WARN: partial_mention_match: node:{nid} ({n.get('name')!r}) "
                        f"matched {ratio:.0%} (50-75%) of tokens in cited anchor {key}"
                    )

    # 3. Closed-world edges, zero self-loops, weight floor & provenance
    for idx, e in enumerate(edges, start=1):
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        if s == t:
            errors.append(f"self_loop_forbidden: edge:{idx} ({s} -> {t})")
        if s not in node_ids or t not in node_ids:
            errors.append(f"dangling_endpoint: edge:{idx} ({s} -> {t})")
        if e.get("relation_type") not in RELATION_TYPES:
            warnings.append(f"edge:{idx}: non-standard relation_type {e.get('relation_type')!r}")
        ev_list = e.get("evidence") or []
        check_evidence(ev_list, f"edge:{idx}")
        if "weight" in e and e["weight"] is not None:
            try:
                w = float(e["weight"])
                uniq_ev = len({(ev.get("source_id"), ev.get("paragraph_id")) for ev in ev_list if isinstance(ev, dict)})
                if not math.isfinite(w) or w < uniq_ev:
                    warnings.append(f"edge:{idx}: weight {w} below distinct evidence anchor count {uniq_ev}")
            except Exception:
                warnings.append(f"edge:{idx}: non-numeric weight {e['weight']!r}")

    # 4. Alignment decisions audit (require both merge AND do_not_merge on multi-paper KGs)
    decisions = kg.get("alignment_decisions") or []
    distinct_paper_count = max(len(kg_source_ids), len({str(p.get("source_id")) for p in papers if p.get("source_id")}))
    for idx, d in enumerate(decisions, start=1):
        dec = str(d.get("decision") or "").strip().lower()
        if dec in MERGE_DECISIONS:
            sa = str(d.get("source_a") or d.get("file_a") or "").lower()
            sb = str(d.get("source_b") or d.get("file_b") or "").lower()
            if sa and sb and sa != sb:
                ca = dup_format_lookup.get(sa, sa)
                cb = dup_format_lookup.get(sb, sb)
                if ca == cb:
                    errors.append(
                        f"same_paper_duplicate_format_claimed_as_cross_paper: alignment_decisions[{idx}] "
                        f"treats {sa!r} and {sb!r} (both paper {ca!r}) as cross-paper merge"
                    )

    if distinct_paper_count >= 2:
        if not decisions:
            errors.append("missing_alignment_decisions: multi-paper KG requires explicit alignment_decisions with merge and do_not_merge entries.")
        else:
            has_merge = any(str(d.get("decision") or "").strip().lower() in MERGE_DECISIONS for d in decisions)
            has_non_merge = any(
                str(d.get("decision") or "").strip().lower() in NON_MERGE_DECISIONS
                or bool(d.get("condition_difference") or d.get("condition_differences"))
                for d in decisions
            )
            if not has_merge:
                errors.append("missing_merge_alignment_decision: multi-paper alignment_decisions must document explicit concept-level merge decision(s).")
            if not has_non_merge:
                errors.append("missing_do_not_merge_alignment_decision: multi-paper alignment_decisions must document explicit do_not_merge / condition-difference decision(s).")

    # 5. Structured numeric conflicts and genuinely shaped executed queries
    conflict_errors, conflict_warnings = audit_structured_numeric_conflicts(kg, edges, decisions)
    errors.extend(conflict_errors)
    warnings.extend(conflict_warnings)
    queries = kg.get("queries") or []
    query_errors, query_warnings = audit_executed_queries(corpus, queries)
    errors.extend(query_errors)
    warnings.extend(query_warnings)

    # 6. Case output_contract quick check (checks original root result.json as well as unwrapped KG)
    if case_doc:
        oc = case_doc.get("output_contract")
        reqs = oc.get("required_fields", []) if isinstance(oc, dict) else []
        for rf in reqs:
            if rf not in (kg_raw if isinstance(kg_raw, dict) else {}) and rf not in kg:
                errors.append(f"missing_output_contract_field: {rf}")

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def run_self_test() -> int:
    """Comprehensive V5-red-candidate self-test: ingestion, direct result.json unwrapping, smart mention grounding,
    query --auto (>=4 real queries), ambiguous alias, DOI/PDF/self-loop adversarial catches & GraphML."""
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)

        # 1. Multi-paper heterogeneous corpus ingestion
        (tdir / "corpus-manifest.json").write_text(json.dumps({
            "papers": [
                {
                    "source_id": "primary",
                    "doi": "10.1000/p1-real",
                    "title": "Acidic ORR on Pt-Co Catalysts",
                    "authors": ["Alice Chen", "Bob Li"],
                    "files": ["primary-material.json"],
                    "license": "CC-BY-4.0",
                    "sha256": "aaa111",
                },
                {
                    "source_id": "secondary",
                    "doi": "10.1000/p2-real",
                    "title": "Sulfuric Acid Stability of Pt-Co Nanoparticles",
                    "authors": ["Carol Wu"],
                    "files": ["secondary-material.json", "secondary-publisher.xml"],
                    "license": "CC-BY-4.0",
                    "sha256": "bbb222",
                },
            ]
        }), encoding="utf-8")

        (tdir / "primary-material.json").write_text(json.dumps({
            "doi": "10.1000/p1-real",
            "title": "Acidic ORR on Pt-Co Catalysts",
            "sections": [
                {
                    "title": "Results",
                    "paragraphs": [
                        {
                            "id": "sec1_p1",
                            "text": "Catalyst Pt–Co (RC) supported on α-Al2O3 achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4 with zero CO₂ poisoning at 5 μm thickness.",
                        }
                    ],
                }
            ],
        }), encoding="utf-8")

        (tdir / "secondary-material.json").write_text(json.dumps({
            "body_paragraphs": [
                {
                    "paragraph_id": "sec2_p3",
                    "text": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4.",
                }
            ],
            "chunks": {
                "sec2_p4": "Rotating disk electrode (RDE) tests revealed stability decay over 5000 cycles."
            },
        }), encoding="utf-8")

        (tdir / "secondary-publisher.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<article><front><article-meta><abstract><p id="sec2_abs">Secondary abstract on Pt-Co mass activity.</p></abstract></article-meta></front>'
            '<body><sec><title>Results</title><p id="sec2_p3">Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4.</p>'
            '<fig id="f1"><caption><p id="sec2_cap1">Figure 1 shows Pt-Co polarization curves.</p></caption></fig></sec></body></article>',
            encoding="utf-8",
        )

        (tdir / "material.json").write_text(json.dumps({
            "doi": "10.1000/p1-real",
            "title": "Acidic ORR on Pt-Co Catalysts",
            "authors": ["Alice Chen", "Bob Li"],
            "paragraphs": [
                {"source_id": "primary", "paragraph_id": "sec1_p1", "text": "Catalyst Pt–Co (RC) supported on α-Al2O3 achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4 with zero CO₂ poisoning at 5 μm thickness."},
                {"source_id": "secondary", "paragraph_id": "sec2_p3", "text": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4."},
            ],
        }), encoding="utf-8")

        corpus = ingest_corpus(tdir)
        assert corpus["paper_count"] == 2
        assert corpus["paragraph_count"] >= 5
        assert corpus["papers"]["primary"]["doi"] == "10.1000/p1-real"
        assert corpus["papers"]["secondary"]["doi"] == "10.1000/p2-real"
        assert corpus["locator_type"] == "jats_paragraph_id" and corpus["has_pdf_pages"] is False
        assert len(corpus["duplicate_format_groups"]) >= 1

        md_dir = tdir / "md_only"
        md_dir.mkdir()
        (md_dir / "paper_a.md").write_text("# Methods\n\nWe evaluated catalyst NiFe at 300 K.\n\nConversion reached 91%.\n", encoding="utf-8")
        assert ingest_corpus(md_dir)["paragraph_count"] == 2

    # 2. Test direct /app/output/result.json unwrapping with aliased keys (knowledge_graph, entities, relations, alignments, query_results)
    #    AND test smart normalized mention grounding (Greek α<->alpha, CO₂<->CO2, plural nanoparticles<->nanoparticle, hyphen Pt–Co<->Pt-Co)
    wrapped_result_json: dict[str, Any] = {
        "case_id": "test-kg-v4",
        "status": "completed",
        "papers": [
            {"source_id": "primary", "doi": "10.1000/p1-real", "title": "Acidic ORR on Pt-Co Catalysts"},
            {"source_id": "secondary", "doi": "10.1000/p2-real", "title": "Sulfuric Acid Stability of Pt-Co Nanoparticles"},
        ],
        "knowledge_graph": {
            "entities": [
                {
                    "id": "n1", "name": "Pt-Co (Paper 1)", "aliases": ["Pt-Co", "RC"], "entity_type": "Material",
                    "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) supported on alpha-Al2O3 achieves 0.85 A mg^-1", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "n2", "name": "Mass Activity", "aliases": ["mass activity"], "entity_type": "Metric",
                    "evidence": [
                        {"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "0.85 A mg^-1 mass activity in 0.1 M HClO4", "locator_type": "jats_paragraph_id"},
                        {"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "0.62 A mg^-1 mass activity under 0.5 M H2SO4", "locator_type": "jats_paragraph_id"},
                    ],
                },
                {
                    "id": "n3", "name": "Pt-Co Nanoparticle [secondary]", "aliases": ["Pt-Co", "RC"], "entity_type": "Material",
                    "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "n4", "name": "alpha-Al2O3 Support", "aliases": ["CO2 resistance"], "entity_type": "Material",
                    "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "supported on α-Al2O3 achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4 with zero CO₂ poisoning at 5 μm thickness", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "n5", "name": "RDE Stability Test", "aliases": ["RDE"], "entity_type": "Method",
                    "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p4", "quote": "Rotating disk electrode (RDE) tests revealed stability decay over 5000 cycles", "locator_type": "jats_paragraph_id"}],
                },
            ],
            "relations": [
                {
                    "id": "e1", "from": "n1", "to": "n2", "predicate": "measured_by",
                    "condition": "0.1 M HClO4", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                    "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) supported on alpha-Al2O3 achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "e2", "from": "n3", "to": "n2", "predicate": "measured_by",
                    "condition": "0.5 M H2SO4", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                    "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "e3", "from": "n1", "to": "n4", "predicate": "uses",
                    "condition": "5 mu m thickness", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                    "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "supported on α-Al2O3 achieves 0.85 A mg^-1", "locator_type": "jats_paragraph_id"}],
                },
                {
                    "id": "e4", "from": "n5", "to": "n3", "predicate": "evaluates_on",
                    "condition": "5000 cycles", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                    "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p4", "quote": "Rotating disk electrode (RDE) tests revealed stability decay over 5000 cycles", "locator_type": "jats_paragraph_id"}],
                },
            ],
        },
        "alignments": [
            {"node_a": "n2", "node_b": "n2", "decision": "merge", "reason": "Both papers measure standardized ORR mass activity in A mg^-1."},
            {"node_a": "n1", "node_b": "n3", "decision": "do_not_merge", "condition_difference": "0.1 M HClO4 vs 0.5 M H2SO4", "reason": "Distinct physical catalyst samples and electrolytes."},
        ],
        "query_results": [],
    }

    # Alignment directly on wrapped result.json
    al = propose_alignments(wrapped_result_json, corpus)
    assert al["candidate_count"] >= 1 and any(c["cross_paper"] for c in al["candidates"]), f"Alignment failed: {al}"

    # 3. 1-command `query --auto` directly on wrapped result.json -> >=4 real evidence-backed queries
    auto_qres = execute_auto_queries(wrapped_result_json)
    assert len(auto_qres) == 4, f"Expected 4 auto queries, got {len(auto_qres)}"
    assert auto_qres[0]["type"] == "compare" and len(auto_qres[0]["papers_covered"]) == 2, auto_qres[0]
    assert auto_qres[1]["type"] == "path" and auto_qres[1]["status"] == "answered" and auto_qres[1]["hop_count"] >= 2, auto_qres[1]
    assert auto_qres[2]["type"] == "neighborhood" and auto_qres[2]["status"] == "answered" and len(auto_qres[2]["evidence_quotes"]) >= 1, auto_qres[2]
    assert auto_qres[3]["type"] == "alias" and auto_qres[3]["status"] == "ambiguous" and len(auto_qres[3]["candidate_node_ids"]) >= 2, auto_qres[3]

    # Also test auto-query Q4 verify_relation (indeterminate) branch when no ambiguous alias exists
    no_ambig = json.loads(json.dumps(wrapped_result_json))
    no_ambig["knowledge_graph"]["entities"][0]["name"] = "Alloy-Alpha"
    no_ambig["knowledge_graph"]["entities"][0]["aliases"] = ["Alloy-Alpha"]
    no_ambig["knowledge_graph"]["entities"][2]["name"] = "Alloy-Beta"
    no_ambig["knowledge_graph"]["entities"][2]["aliases"] = ["Alloy-Beta"]
    auto_qres_indet = execute_auto_queries(no_ambig)
    assert auto_qres_indet[3]["type"] == "verify_relation" and auto_qres_indet[3]["status"] == "indeterminate", auto_qres_indet[3]

    # Write queries back into wrapped result.json and audit directly
    wrapped_result_json = _write_queries_back(wrapped_result_json, auto_qres)
    case_stub = {"case_id": "test-kg-v4", "output_contract": {"required_fields": ["case_id", "status", "knowledge_graph"]}}
    rep = audit_kg(corpus, wrapped_result_json, case_doc=case_stub)
    assert rep["passed"], f"Expected wrapped result.json audit pass, got {rep}"

    # 4. Smart mention grounding: 50-75% partial overlap -> REVIEW_WARN (NOT hard-error!)
    partial_doc = json.loads(json.dumps(wrapped_result_json))
    partial_doc["knowledge_graph"]["entities"].append({
        "id": "n_partial", "name": "Electrochemical Mass Activity", "aliases": [], "entity_type": "Metric",
        "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "0.85 A mg^-1 mass activity in 0.1 M HClO4", "locator_type": "jats_paragraph_id"}],
    })
    rep_partial = audit_kg(corpus, partial_doc)
    assert rep_partial["passed"], f"50-75% partial mention should WARN, not hard-fail: {rep_partial}"
    assert any("REVIEW_WARN: partial_mention_match" in w for w in rep_partial["warnings"]), rep_partial["warnings"]

    # 5. Smart mention grounding: <50% true hallucination -> HARD_ERROR: unmentioned_hallucinated_node
    bad_halluc = json.loads(json.dumps(wrapped_result_json))
    bad_halluc["knowledge_graph"]["entities"].append({
        "id": "n_fake", "name": "Graph Attention Network", "aliases": ["GAT"], "entity_type": "Method",
        "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) supported on alpha-Al2O3", "locator_type": "jats_paragraph_id"}],
    })
    rep_halluc = audit_kg(corpus, bad_halluc)
    assert not rep_halluc["passed"] and any("HARD_ERROR: unmentioned_hallucinated_node" in e for e in rep_halluc["errors"]), rep_halluc

    # 6. GraphML export directly on wrapped result.json
    gml = export_graphml(wrapped_result_json)
    assert "<graphml" in gml and 'attr.name="source_ids"' in gml and 'attr.name="evidence_anchors"' in gml
    assert "primary:sec1_p1" in gml and "secondary:sec2_p3" in gml

    # 7. Adversarial: DOI contamination catch
    bad_doi = json.loads(json.dumps(wrapped_result_json))
    bad_doi["papers"][1]["doi"] = "10.1000/p1-real"
    rep_doi = audit_kg(corpus, bad_doi)
    assert not rep_doi["passed"] and any("metadata_contamination" in e for e in rep_doi["errors"]), rep_doi

    # 8. Adversarial: Fabricated PDF page catch on JATS-only corpus
    bad_pdf = json.loads(json.dumps(wrapped_result_json))
    bad_pdf["knowledge_graph"]["entities"][0]["evidence"][0]["pdf_page"] = 1
    rep_pdf = audit_kg(corpus, bad_pdf)
    assert not rep_pdf["passed"] and any("fabricated_pdf_page" in e for e in rep_pdf["errors"]), rep_pdf

    # 9. Adversarial: Same-paper multi-format fake merge + self-loop + missing do_not_merge
    bad_misc = json.loads(json.dumps(wrapped_result_json))
    bad_misc["knowledge_graph"]["relations"].append({
        "id": "e_self", "from": "n1", "to": "n1", "predicate": "compares",
        "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC)", "locator_type": "jats_paragraph_id"}],
    })
    bad_misc["alignments"] = [
        {"decision": "merge", "source_a": "secondary-material.json", "source_b": "secondary-publisher.xml", "reason": "Fake cross-paper"}
    ]
    rep_misc = audit_kg(corpus, bad_misc)
    assert not rep_misc["passed"]
    assert any("self_loop_forbidden" in e for e in rep_misc["errors"])
    assert any("same_paper_duplicate_format_claimed_as_cross_paper" in e for e in rep_misc["errors"])
    assert any("missing_do_not_merge_alignment_decision" in e for e in rep_misc["errors"])

    print("kg_engine.py V5-red-candidate self-test PASSED (all 9 positive, auto-query, smart-mention & adversarial checks verified)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Literature Knowledge Graph engine V5-red-candidate (Reading-15).")
    sub = ap.add_subparsers(dest="cmd")

    p_in = sub.add_parser("ingest", help="Schema-adaptive multi-paper ingestor (JSON, JATS XML, MD/TXT fallback)")
    p_in.add_argument("--input-dir", required=True)
    p_in.add_argument("--out", required=True)

    p_al = sub.add_parser("align", help="Propose conservative cross-paper alignment candidates (accepts kg.json or result.json)")
    p_al.add_argument("--kg", required=True, help="Path to standalone kg.json OR /app/output/result.json")
    p_al.add_argument("--corpus", help="Optional corpus_index.json for same-paper multi-format detection")
    p_al.add_argument("--out", required=True)

    p_q = sub.add_parser("query", help="Execute deterministic graph queries (use --auto for 4 automatic queries or --queries <file>)")
    p_q.add_argument("--kg", required=True, help="Path to standalone kg.json OR /app/output/result.json")
    p_q.add_argument("--queries", help="Optional query_specs.json path; omit or pass --auto for 4 automatic queries")
    p_q.add_argument("--auto", action="store_true", help="Auto-generate and execute 4 real evidence-backed queries (compare, path, neighborhood, alias/verify_relation)")
    p_q.add_argument("--out", required=True, help="Output query_results.json path")
    p_q.add_argument("--write-back", action="store_true", help="Also write executed queries directly back into the --kg JSON file")

    p_au = sub.add_parser("audit", help="Audit full KG provenance, smart mention grounding & export GraphML/JSON (accepts kg.json or result.json)")
    p_au.add_argument("--corpus", required=True)
    p_au.add_argument("--kg", required=True, help="Path to standalone kg.json OR /app/output/result.json")
    p_au.add_argument("--case")
    p_au.add_argument("--out-graphml")
    p_au.add_argument("--out-json")
    p_au.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in positive & adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if args.cmd == "ingest":
        res = ingest_corpus(Path(args.input_dir))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Ingested {res['paper_count']} paper(s), {res['paragraph_count']} paragraphs ({res['locator_type']}).")
        print(f"Independent papers: {res['independent_paper_count']}; shared review candidates for two-pass extraction: {res['cross_paper_shared_candidate_count']}.")
        return 0
    if args.cmd == "align":
        raw_kg = json.loads(Path(args.kg).read_text(encoding="utf-8-sig"))
        corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8-sig")) if args.corpus and Path(args.corpus).exists() else None
        res = propose_alignments(raw_kg, corpus)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Found {res['candidate_count']} alignment candidate(s).")
        return 0
    if args.cmd == "query":
        kg_path = Path(args.kg)
        raw_kg = json.loads(kg_path.read_text(encoding="utf-8-sig"))
        if args.queries and not args.auto:
            qs = json.loads(Path(args.queries).read_text(encoding="utf-8-sig"))
            res = execute_queries(raw_kg, qs if isinstance(qs, list) else qs.get("queries", []))
        else:
            res = execute_auto_queries(raw_kg)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.write_back and isinstance(raw_kg, dict):
            updated = _write_queries_back(raw_kg, res)
            kg_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Executed {len(res)} queries ({'auto' if (args.auto or not args.queries) else 'custom'}).")
        return 0
    if args.cmd == "audit":
        corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8-sig"))
        raw_kg = json.loads(Path(args.kg).read_text(encoding="utf-8-sig"))
        case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        rep = audit_kg(corpus, raw_kg, case_doc)
        canonical_kg = extract_kg_view(raw_kg)
        if args.out_graphml:
            Path(args.out_graphml).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_graphml).write_text(export_graphml(canonical_kg), encoding="utf-8")
        if args.out_json:
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(canonical_kg, ensure_ascii=False, indent=2), encoding="utf-8")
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
