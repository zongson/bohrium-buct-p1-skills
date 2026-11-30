#!/usr/bin/env python3
"""Zero-dependency V5 structured paper-notes engine (Reading-10).

Direct-on-output workflow: outline -> author result.json/structured_notes.md -> audit-notes.
V5 adds structured evidence checks, requested-field-scoped optional audits, condition coverage,
quote-local author/cited-work attribution review, and explicitly disclosed cross-section conflicts.
Objective anchor/quote/contract failures return rc=1; semantic heuristics remain rc=0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
NUM_HEADING_RE = re.compile(
    r"^(\d+(?:\.\d+){0,3}|[IVXLCDM]+\.|[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）)\s+(.+)$"
)
PAGE_MARKER_RE = re.compile(r"^(?:\[PAGE\s+(\d+)\]|---\s*Page\s+(\d+)\s*---)$", re.IGNORECASE)
FLOAT_REF_RE = re.compile(
    r"\b((?:Fig(?:ure)?|Table|Tab|Eq(?:uation)?|Scheme|Algorithm)\.?\s*S?\d+[a-z]?)\b",
    re.IGNORECASE,
)
ACRONYM_DEF_RE = re.compile(r"([A-Za-z][A-Za-z0-9\- ]{3,60}?)\s*\(([A-Z][A-Z0-9\-]{1,12}s?)\)")
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])([+-]?\d+(?:,\d{3})*(?:\.\d+)?%?)(?![A-Za-z0-9_])")
ANCHOR_ID_RE = re.compile(r"\b(P\d+-[A-Za-z0-9_]+-Para\d+)\b")
QUOTED_SNIPPET_RE = re.compile(r'["“]([^"”\n]{8,300})["”]')
CITED_MARKER_RE = re.compile(
    r"(\[\d+(?:\s*[-,]\s*\d+)*\]|\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*(?:19|20)\d{2}[a-z]?\)|\b(?:prior\s+work|previous\s+stud(?:y|ies)|earlier\s+work|[A-Z][A-Za-z\-]+\s+et\s+al\.?)\b|先前研究|已有研究|文献\s*\[\d+\])",
    re.IGNORECASE,
)
AUTHOR_WORK_MARKER_RE = re.compile(
    r"\b(?:we|our|us|this\s+(?:work|study|paper)|in\s+this\s+(?:work|study))\b|本文|本研究|我们",
    re.IGNORECASE,
)
CONDITION_PATTERNS = {
    "temperature": re.compile(r"(?<![\w.])(?:T\s*=\s*)?[+-]?\d+(?:\.\d+)?\s*(?:K|°C|℃|deg\s*C)\b", re.I),
    "pressure": re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?\s*(?:Pa|kPa|MPa|GPa|bar|atm)\b", re.I),
    "ph": re.compile(r"\bpH\s*(?:=|of|:)?\s*\d+(?:\.\d+)?", re.I),
    "sample_or_run": re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s*(?:samples?|runs?|participants?|patients?|cycles?|replicates?)\b", re.I),
    "concentration": re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s*(?:mM|M|mol\s*/\s*L)\s+[A-Za-z0-9][A-Za-z0-9+\-]*", re.I),
}

ROLE_RULES = [
    ("abstract", re.compile(r"\b(abstract|summary)\b|摘要", re.I)),
    ("background", re.compile(r"\b(introduction|background|related\s+work|literature)\b|引言|背景|相关工作", re.I)),
    ("method", re.compile(r"\b(method|methodology|approach|model|architecture|material|experimental|framework|algorithm|setup|protocol)\b|方法|实验|材料|模型|方案", re.I)),
    ("result", re.compile(r"\b(result|finding|evaluation|experiment|performance|ablation|table)\b|结果|评估|消融|发现", re.I)),
    ("discussion", re.compile(r"\b(discussion|analysis|implication)\b|讨论|分析", re.I)),
    ("limitation", re.compile(r"\b(limitation|threat|future\s+work|conclusion)\b|局限|限制|结论|展望", re.I)),
    ("appendix", re.compile(r"\b(appendix|supplement|supporting|reference)\b|附录|补充|参考文献", re.I)),
]

DEFAULT_REQUIRED_CARD_FIELDS = (
    "research_question",
    "methodology_and_preconditions",
    "quantitative_findings",
    "limitations_and_failure_modes",
)

FIELD_ALIAS_MAP = {
    "research_question": "research_question",
    "question": "research_question",
    "rq": "research_question",
    "problem": "research_question",
    "objective": "research_question",
    "hypotheses": "hypotheses",
    "hypothesis": "hypotheses",
    "data": "data_and_samples",
    "dataset": "data_and_samples",
    "samples": "data_and_samples",
    "data_and_samples": "data_and_samples",
    "method": "methodology_and_preconditions",
    "methods": "methodology_and_preconditions",
    "methodology": "methodology_and_preconditions",
    "preconditions": "methodology_and_preconditions",
    "methodology_and_preconditions": "methodology_and_preconditions",
    "result": "quantitative_findings",
    "results": "quantitative_findings",
    "finding": "quantitative_findings",
    "findings": "quantitative_findings",
    "quantitative_findings": "quantitative_findings",
    "baseline": "baselines_and_comparisons",
    "baselines": "baselines_and_comparisons",
    "baselines_and_comparisons": "baselines_and_comparisons",
    "limitation": "limitations_and_failure_modes",
    "limitations": "limitations_and_failure_modes",
    "limitations_and_failure_modes": "limitations_and_failure_modes",
    "reproducibility": "reproducibility_artifacts",
    "reproducibility_artifacts": "reproducibility_artifacts",
}

VALID_REPORTING_STATUSES = {
    "reported",
    "partially_reported",
    "not_reported",
    "not_applicable",
    "inferred",
}

VALID_PROVENANCE_ROLES = {
    "author_work",
    "cited_prior_work",
    "inferred",
}

METRIC_KEYWORDS = (
    "accuracy", "selectivity", "precision", "recall", "f1", "auc", "auroc", "yield",
    "conversion", "overpotential", "efficiency", "latency", "throughput", "error",
    "loss", "mae", "rmse", "r2", "sensitivity", "specificity", "mortality", "survival",
    "准确率", "选择性", "收率", "转化率", "召回率", "精确率", "过电位", "效率",
)

SECTION_CONTAINER_KEYS = (
    "section_summaries", "sections", "summary", "summaries", "chapter_summaries",
    "section_notes", "outline_summary",
)
CARD_CONTAINER_KEYS = (
    "paper_card", "card", "fields", "structured_card", "metadata_card",
    "extracted_fields", "structured_fields", "extraction",
)
KNOWLEDGE_CONTAINER_KEYS = (
    "knowledge_units", "atomic_knowledge", "atomic_units", "findings",
    "key_findings", "claims", "facts", "takeaways",
)

JSON_TYPES: dict[str, Any] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "null": type(None),
}


def infer_role(title: str) -> str:
    for role, pat in ROLE_RULES:
        if pat.search(title):
            return role
    return "body"


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def sha256_prefix(text: str, length: int = 12) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def extract_numbers(text: str) -> list[str]:
    return [m.group(1) for m in NUM_TOKEN_RE.finditer(text)]


def _normalize_num_str(raw: str) -> str:
    s = raw.strip().lstrip("+").replace(",", "")
    if s.endswith("%"):
        s = s[:-1]
    return s


def _digits_only(raw: str) -> str:
    return re.sub(r"\D", "", raw)


def _tokenize_for_grounding(text: str) -> list[str]:
    """Tokenize mixed Latin/numeric words and individual CJK characters for accurate overlap scoring."""
    return re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", normalize_ws(text))


def quote_overlap_ratio(quote: str, source_text: str) -> float:
    """Compute grounding score in [0.0, 1.0] between a quote and source text."""
    nq = normalize_ws(quote)
    ns = normalize_ws(source_text)
    if not nq or not ns:
        return 0.0
    if nq in ns:
        return 1.0
    q_toks = set(_tokenize_for_grounding(nq))
    s_toks = set(_tokenize_for_grounding(ns))
    if not q_toks:
        return 0.0
    return len(q_toks & s_toks) / len(q_toks)


def quote_grounds_in(quote: str, source_text: str, threshold: float = 0.78) -> bool:
    return quote_overlap_ratio(quote, source_text) >= threshold


def extract_condition_cues(text: str) -> list[dict[str, str]]:
    """Return exact source condition spans; these are review cues, never inferred requirements."""
    cues: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for kind, pattern in CONDITION_PATTERNS.items():
        for match in pattern.finditer(text):
            value = match.group(0).strip()
            sig = (kind, normalize_ws(value))
            if sig not in seen:
                seen.add(sig)
                cues.append({"kind": kind, "value": value})
    return cues


def _condition_cue_covered(cue: str, destination: str) -> bool:
    """Conservative coverage test: exact normalized span or its numeric/unit tokens suffice for review."""
    norm_cue = normalize_ws(cue).replace(" ", "")
    norm_dest = normalize_ws(destination).replace(" ", "")
    if norm_cue and norm_cue in norm_dest:
        return True
    numbers = [_normalize_num_str(x) for x in extract_numbers(cue)]
    dest_numbers = {_normalize_num_str(x) for x in extract_numbers(destination)}
    unit = re.sub(r"[+\-\d.,\s=T:=]", "", cue, flags=re.I).lower()
    return bool(numbers and set(numbers) <= dest_numbers and (not unit or unit in normalize_ws(destination)))


def _quote_local_context(statement: str, quote: str, source_text: str) -> str:
    """Scope attribution heuristics to the quote, or the source sentence closest to the statement.

    This prevents a cited sentence elsewhere in a paragraph from contaminating an author's own claim.
    """
    if quote.strip():
        return quote.strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", source_text) if s.strip()]
    if not sentences:
        return source_text
    return max(sentences, key=lambda s: quote_overlap_ratio(statement, s))


def detect_digit_transpositions(note_text: str, source_text: str) -> list[dict[str, str]]:
    """Detect numbers in note_text absent from source_text that are digit transpositions of source numbers."""
    note_nums = extract_numbers(note_text)
    src_nums = extract_numbers(source_text)
    if not note_nums or not src_nums:
        return []

    src_norm_set = {_normalize_num_str(x) for x in src_nums}
    findings: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for n_raw in note_nums:
        n_norm = _normalize_num_str(n_raw)
        if n_norm in src_norm_set:
            continue
        n_digits = _digits_only(n_norm)
        if len(n_digits) < 2:
            continue
        n_sorted = sorted(n_digits)
        n_has_dot = "." in n_norm
        n_dot_pos = n_norm.find(".") if n_has_dot else -1

        for s_raw in src_nums:
            s_norm = _normalize_num_str(s_raw)
            s_digits = _digits_only(s_norm)
            if len(s_digits) != len(n_digits) or s_digits == n_digits:
                continue
            if sorted(s_digits) != n_sorted:
                continue
            s_has_dot = "." in s_norm
            if n_has_dot != s_has_dot:
                continue
            if n_has_dot and s_norm.find(".") != n_dot_pos:
                continue
            if n_norm.startswith("-") != s_norm.startswith("-"):
                continue
            pair = (n_raw, s_raw)
            if pair not in seen:
                seen.add(pair)
                findings.append({"note_value": n_raw, "source_value": s_raw})
    return findings


def _extract_pdf_text(path: Path) -> tuple[str, str]:
    """Extract page-delimited text from PDF using available local backends."""
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        pages = [page.get_text("text") or "" for page in doc]
        doc.close()
        return "\f".join(pages), "pdf:pymupdf"
    except Exception:
        pass

    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(str(path)) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        return "\f".join(pages), "pdf:pdfplumber"
    except Exception:
        pass

    try:
        import pypdf  # type: ignore

        reader = pypdf.PdfReader(str(path))
        pages = [p.extract_text() or "" for p in reader.pages]
        return "\f".join(pages), "pdf:pypdf"
    except Exception:
        pass

    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        proc = subprocess.run(
            [pdftotext, "-enc", "UTF-8", str(path), "-"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout, "pdf:pdftotext"

    return "", "pdf:unavailable_backend"


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _elem_text(el: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _build_outline_from_records(
    records: list[dict[str, Any]],
    source_name: str,
    input_format: str,
) -> dict[str, Any]:
    """Build deterministic canonical text, exact [char_start, char_end) spans, and SHA-256 prefixes."""
    sections: list[dict[str, Any]] = []
    seen_sec: dict[str, dict[str, Any]] = {}
    anchors: dict[str, dict[str, Any]] = {}
    para_counters: dict[str, int] = {}
    canonical_parts: list[str] = []
    cursor = 0

    for rec in records:
        text = str(rec.get("text", "")).strip()
        if not text:
            continue
        sec_id = str(rec.get("section_id") or "S0")
        sec_title = str(rec.get("section_title") or "Front Matter").strip()
        level = int(rec.get("level") or 2)
        page = int(rec.get("page") or 1)

        if sec_id not in seen_sec:
            sec_entry = {
                "section_id": sec_id,
                "level": min(max(level, 1), 6),
                "verbatim_title": sec_title,
                "canonical_role": infer_role(sec_title),
                "page": page,
            }
            seen_sec[sec_id] = sec_entry
            sections.append(sec_entry)

        para_counters[sec_id] = para_counters.get(sec_id, 0) + 1
        para_idx = para_counters[sec_id]
        para_id = f"Para{para_idx}"
        aid = f"P{page}-{sec_id}-{para_id}"

        if canonical_parts:
            canonical_parts.append("\n\n")
            cursor += 2
        char_start = cursor
        canonical_parts.append(text)
        cursor += len(text)
        char_end = cursor

        floats = sorted(set(m.group(1) for m in FLOAT_REF_RE.finditer(text)))
        entry: dict[str, Any] = {
            "anchor_id": aid,
            "page": page,
            "section_id": sec_id,
            "para_id": para_id,
            "section_title": sec_title,
            "canonical_role": seen_sec[sec_id]["canonical_role"],
            "char_start": char_start,
            "char_end": char_end,
            "sha256": sha256_prefix(text, 12),
            "floats": floats,
            "numbers": extract_numbers(text),
            "text": text,
        }
        if rec.get("native_para_id"):
            entry["native_para_id"] = str(rec["native_para_id"])
        anchors[aid] = entry

    canonical_text = "".join(canonical_parts)
    low_text_warning = len(canonical_text.strip()) < 80
    return {
        "source_file": source_name,
        "input_format": input_format,
        "source_sha256": sha256_prefix(canonical_text, 16),
        "char_length": len(canonical_text),
        "low_text_warning": low_text_warning,
        "section_count": len(sections),
        "anchor_count": len(anchors),
        "sections": sections,
        "anchors": anchors,
        "canonical_text": canonical_text,
    }


def build_outline_from_text(raw: str, source_name: str = "paper", input_format: str = "text") -> dict[str, Any]:
    """Extract verbatim section skeleton, paragraph anchors, exact Unicode char spans, and SHA-256 prefixes."""
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    sections: list[dict[str, Any]] = []
    anchors: dict[str, dict[str, Any]] = {}
    page = 1
    sec_idx = 0
    para_in_sec = 0
    cur_sec_id = "S0"
    cur_sec_title = "Front Matter"
    cur_role = "body"

    pos = 0
    length = len(normalized)
    while pos < length:
        while pos < length and normalized[pos] in " \t\n":
            pos += 1
        if pos >= length:
            break
        if normalized[pos] == "\f":
            page += 1
            pos += 1
            continue

        m_sep = re.search(r"(?:\n[ \t]*\n|\f)", normalized[pos:])
        end_pos = pos + m_sep.start() if m_sep else length
        chunk_raw = normalized[pos:end_pos]
        chunk_start = pos
        pos = end_pos

        stripped = chunk_raw.strip()
        if not stripped:
            continue

        pm = PAGE_MARKER_RE.match(stripped)
        if pm:
            page = int(pm.group(1) or pm.group(2))
            continue

        lead_trim = len(chunk_raw) - len(chunk_raw.lstrip())
        first_nl = chunk_raw.find("\n", lead_trim)
        first_line = (chunk_raw[lead_trim:first_nl] if first_nl != -1 else chunk_raw[lead_trim:]).strip()

        hm = MD_HEADING_RE.match(first_line)
        nm = NUM_HEADING_RE.match(first_line) if (not hm and len(first_line) < 120) else None
        body_start = chunk_start + lead_trim
        body_text = stripped

        if hm or nm:
            sec_idx += 1
            para_in_sec = 0
            cur_sec_id = f"S{sec_idx}"
            cur_sec_title = (hm.group(2) if hm else first_line).strip()
            cur_role = infer_role(cur_sec_title)
            lvl = len(hm.group(1)) if hm else (2 + first_line.split()[0].count("."))
            sections.append({
                "section_id": cur_sec_id,
                "level": min(lvl, 6),
                "verbatim_title": cur_sec_title,
                "canonical_role": cur_role,
                "page": page,
            })
            if first_nl == -1:
                continue
            rest_raw = chunk_raw[first_nl + 1:]
            if not rest_raw.strip():
                continue
            rest_lead = len(rest_raw) - len(rest_raw.lstrip())
            body_start = chunk_start + first_nl + 1 + rest_lead
            body_text = rest_raw.strip()

        char_start = body_start
        char_end = char_start + len(body_text)
        para_in_sec += 1
        para_id = f"Para{para_in_sec}"
        aid = f"P{page}-{cur_sec_id}-{para_id}"
        floats = sorted(set(m.group(1) for m in FLOAT_REF_RE.finditer(body_text)))
        anchors[aid] = {
            "anchor_id": aid,
            "page": page,
            "section_id": cur_sec_id,
            "para_id": para_id,
            "section_title": cur_sec_title,
            "canonical_role": cur_role,
            "char_start": char_start,
            "char_end": char_end,
            "sha256": sha256_prefix(body_text, 12),
            "floats": floats,
            "numbers": extract_numbers(body_text),
            "text": body_text,
        }

    return {
        "source_file": source_name,
        "input_format": input_format,
        "source_sha256": sha256_prefix(normalized, 16),
        "char_length": len(normalized),
        "low_text_warning": len(normalized.strip()) < 80,
        "section_count": len(sections),
        "anchor_count": len(anchors),
        "sections": sections,
        "anchors": anchors,
        "canonical_text": normalized,
    }


def build_outline_from_json(data: Any, source_name: str = "paper.json") -> dict[str, Any]:
    """Schema-adaptive JSON outline builder (flat list, paragraphs, blocks, nested sections -> paragraphs)."""
    records: list[dict[str, Any]] = []
    sec_counter = [0]

    def add_section_paras(
        title: str,
        items: list[Any],
        level: int = 2,
        page_default: int = 1,
        sec_id_override: str | None = None,
    ) -> None:
        sec_counter[0] += 1
        sid = sec_id_override or f"S{sec_counter[0]}"
        for p in items:
            if isinstance(p, str):
                records.append({"section_id": sid, "section_title": title, "level": level, "page": page_default, "text": p})
            elif isinstance(p, dict):
                txt = p.get("text") or p.get("content") or p.get("body") or ""
                if txt:
                    records.append({
                        "section_id": str(p.get("section_id") or sid),
                        "section_title": str(p.get("section") or p.get("section_title") or title),
                        "level": int(p.get("level") or level),
                        "page": int(p.get("page") or page_default),
                        "native_para_id": p.get("para_id") or p.get("paragraph_id") or p.get("id"),
                        "text": str(txt),
                    })

    def walk_sections(secs: list[Any], level: int = 2) -> None:
        for s in secs:
            if not isinstance(s, dict):
                continue
            title = str(s.get("title") or s.get("heading") or s.get("section_title") or s.get("name") or f"Section {sec_counter[0] + 1}")
            page_def = int(s.get("page") or 1)
            sid_ov = str(s["section_id"]) if s.get("section_id") else None
            paras = s.get("paragraphs") or s.get("blocks") or s.get("content_blocks")
            if isinstance(paras, list) and paras:
                add_section_paras(title, paras, level=level, page_default=page_def, sec_id_override=sid_ov)
            elif isinstance(s.get("text"), str) and s["text"].strip():
                add_section_paras(title, [s["text"]], level=level, page_default=page_def, sec_id_override=sid_ov)
            subsecs = s.get("subsections") or s.get("sections") or s.get("children")
            if isinstance(subsecs, list) and subsecs:
                walk_sections(subsecs, level=min(level + 1, 6))

    if isinstance(data, list):
        sec_map: dict[str, str] = {}
        for item in data:
            if isinstance(item, str):
                records.append({"section_id": "S1", "section_title": "Document Body", "level": 2, "page": 1, "text": item})
            elif isinstance(item, dict):
                st = str(item.get("section") or item.get("section_title") or item.get("heading") or "Document Body")
                if st not in sec_map:
                    sec_counter[0] += 1
                    sec_map[st] = str(item.get("section_id") or f"S{sec_counter[0]}")
                txt = item.get("text") or item.get("content") or item.get("body") or ""
                if txt:
                    records.append({
                        "section_id": sec_map[st],
                        "section_title": st,
                        "level": int(item.get("level") or 2),
                        "page": int(item.get("page") or 1),
                        "native_para_id": item.get("para_id") or item.get("paragraph_id") or item.get("id"),
                        "text": str(txt),
                    })
    elif isinstance(data, dict):
        if isinstance(data.get("abstract"), str) and data["abstract"].strip():
            add_section_paras("Abstract", [data["abstract"]], level=2, page_default=1)
        elif isinstance(data.get("abstract"), list):
            add_section_paras("Abstract", data["abstract"], level=2, page_default=1)

        if isinstance(data.get("sections"), list):
            walk_sections(data["sections"], level=2)
        elif isinstance(data.get("body"), dict) and isinstance(data["body"].get("sections"), list):
            walk_sections(data["body"]["sections"], level=2)
        elif isinstance(data.get("paragraphs"), list):
            add_section_paras("Document Body", data["paragraphs"], level=2, page_default=1)
        elif isinstance(data.get("blocks"), list):
            add_section_paras("Document Body", data["blocks"], level=2, page_default=1)
        elif isinstance(data.get("text"), str):
            return build_outline_from_text(data["text"], source_name, input_format="json:text")

    return _build_outline_from_records(records, source_name, input_format="json")


def build_outline_from_xml(raw_xml: str, source_name: str = "paper.xml") -> dict[str, Any]:
    """Parse JATS / TEI XML into deterministic section/paragraph records with char spans and SHA-256."""
    root = ET.fromstring(raw_xml)
    records: list[dict[str, Any]] = []
    sec_counter = [0]

    def walk_sec(el: ET.Element, level: int = 2) -> None:
        title_el = next((c for c in el if _strip_ns(c.tag) in ("title", "head")), None)
        title = _elem_text(title_el) if title_el is not None else f"Section {sec_counter[0] + 1}"
        sec_counter[0] += 1
        sid = el.attrib.get("id") or f"S{sec_counter[0]}"
        for child in el:
            tag = _strip_ns(child.tag)
            if tag == "p":
                txt = _elem_text(child)
                if txt:
                    records.append({
                        "section_id": sid,
                        "section_title": title,
                        "level": level,
                        "page": 1,
                        "native_para_id": child.attrib.get("id"),
                        "text": txt,
                    })
            elif tag in ("fig", "table-wrap"):
                cap = _elem_text(child)
                if cap:
                    records.append({
                        "section_id": sid,
                        "section_title": title,
                        "level": level,
                        "page": 1,
                        "native_para_id": child.attrib.get("id"),
                        "text": cap,
                    })
            elif tag in ("sec", "div"):
                walk_sec(child, level=min(level + 1, 6))

    for elem in root.iter():
        tag = _strip_ns(elem.tag)
        if tag == "abstract":
            sec_counter[0] += 1
            sid = elem.attrib.get("id") or f"S{sec_counter[0]}"
            ps = [c for c in elem.iter() if _strip_ns(c.tag) == "p"]
            if ps:
                for p in ps:
                    txt = _elem_text(p)
                    if txt:
                        records.append({
                            "section_id": sid,
                            "section_title": "Abstract",
                            "level": 2,
                            "page": 1,
                            "native_para_id": p.attrib.get("id"),
                            "text": txt,
                        })
            else:
                txt = _elem_text(elem)
                if txt:
                    records.append({"section_id": sid, "section_title": "Abstract", "level": 2, "page": 1, "text": txt})
        elif tag == "body":
            for child in elem:
                ctag = _strip_ns(child.tag)
                if ctag in ("sec", "div"):
                    walk_sec(child, level=2)
                elif ctag == "p":
                    txt = _elem_text(child)
                    if txt:
                        records.append({
                            "section_id": "S0",
                            "section_title": "Body",
                            "level": 2,
                            "page": 1,
                            "native_para_id": child.attrib.get("id"),
                            "text": txt,
                        })

    if not records:
        return build_outline_from_text(_elem_text(root), source_name, input_format="xml:fallback")
    return _build_outline_from_records(records, source_name, input_format="jats_xml")


def build_outline(raw_or_path: str | Path, source_name: str | None = None) -> dict[str, Any]:
    """Unified entry point supporting file paths (MD/TXT/JSON/XML/PDF) or raw text strings."""
    if isinstance(raw_or_path, Path):
        p = raw_or_path
        sname = source_name or p.name
        ext = p.suffix.lower()
        if ext == ".pdf":
            txt, fmt = _extract_pdf_text(p)
            return build_outline_from_text(txt, sname, input_format=fmt)
        raw = p.read_text(encoding="utf-8-sig", errors="replace")
        if ext == ".json":
            return build_outline_from_json(json.loads(raw), sname)
        if ext in (".xml", ".nxml", ".jats", ".tei"):
            return build_outline_from_xml(raw, sname)
        return build_outline_from_text(raw, sname, input_format=ext.lstrip(".") or "text")

    raw = str(raw_or_path)
    sname = source_name or "paper"
    stripped = raw.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            return build_outline_from_json(json.loads(raw), sname)
        except Exception:
            pass
    if stripped.startswith("<") and ("</sec>" in raw or "</article>" in raw or "</TEI>" in raw or "<p" in raw):
        try:
            return build_outline_from_xml(raw, sname)
        except Exception:
            pass
    return build_outline_from_text(raw, sname, input_format="text")


def canonical_key(term: str, alias_map: dict[str, str]) -> str:
    low = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", term.strip().lower()).strip()
    if low in alias_map:
        return alias_map[low]
    if low.endswith("s") and low[:-1] in alias_map:
        return alias_map[low[:-1]]
    return low[:-1] if (len(low) > 4 and low.endswith("s") and not low.endswith("ss")) else low


def _norm_condition(val: Any) -> str:
    if isinstance(val, list):
        parts = sorted(normalize_ws(str(x)) for x in val if str(x).strip())
        return "; ".join(parts)
    s = normalize_ws(str(val or ""))
    return "" if s in ("", "not_reported", "unspecified", "none", "n/a") else s


def dedup_knowledge(notes: dict[str, Any]) -> dict[str, Any]:
    """Normalize acronyms/synonyms, preserve distinct experimental conditions, and audit card completeness.

    Adapts automatically to knowledge_units / atomic_knowledge / atomic_units / findings / key_findings.
    """
    target_key = "knowledge_units"
    for k in KNOWLEDGE_CONTAINER_KEYS:
        if isinstance(notes.get(k), list):
            target_key = k
            break
    units = list(notes.get(target_key) or [])
    alias_map: dict[str, str] = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        ct = str(u.get("canonical_term") or u.get("term") or u.get("concept") or u.get("title") or "").strip()
        base = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", ct.lower()).strip()
        if not base:
            continue
        target_base = alias_map.get(base, base)
        alias_map[base] = target_base
        for al in u.get("aliases") or []:
            ak = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(al).lower()).strip()
            if ak:
                alias_map[ak] = target_base
        stmt = str(u.get("statement") or u.get("claim") or u.get("content") or u.get("summary") or "")
        for m in ACRONYM_DEF_RE.finditer(f"{ct} {stmt}"):
            full_k = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", m.group(1).lower()).strip()
            acr_k = m.group(2).lower().strip()
            target = alias_map.get(full_k, full_k)
            alias_map[full_k] = target
            alias_map[acr_k] = target

    merged: dict[tuple[str, str], dict[str, Any]] = {}
    term_conditions: dict[str, list[str]] = {}
    contradictions: list[dict[str, Any]] = []
    merges: list[dict[str, Any]] = []
    preserved_variants: list[dict[str, Any]] = []
    quality_warnings: list[str] = []

    for idx, u in enumerate(units, start=1):
        if not isinstance(u, dict):
            continue
        term = str(u.get("canonical_term") or u.get("term") or u.get("concept") or u.get("title") or "").strip()
        k = canonical_key(term, alias_map)
        cond_raw = u.get("preconditions") if u.get("preconditions") is not None else u.get("conditions")
        cond_key = _norm_condition(cond_raw)
        prov_role = str(u.get("provenance_role", "")).strip()
        u_anchors = [str(a) for a in (u.get("anchors") or []) if str(a).strip()]
        for ak in ("evidence_anchor", "anchor_id", "anchor"):
            if u.get(ak) and str(u[ak]) not in u_anchors:
                u_anchors.append(str(u[ak]))

        if not u_anchors:
            quality_warnings.append(f"{target_key}[{idx}]({term!r}): missing evidence_anchor/anchors")
        if prov_role not in VALID_PROVENANCE_ROLES:
            quality_warnings.append(
                f"{target_key}[{idx}]({term!r}): missing or invalid provenance_role {prov_role!r} (expected author_work|cited_prior_work|inferred)"
            )
        if not cond_key and str(cond_raw or "").strip().lower() not in ("not_reported", "unspecified_in_source"):
            quality_warnings.append(f"{target_key}[{idx}]({term!r}): missing applicable preconditions/conditions")

        bucket_key = (k, cond_key)
        if bucket_key not in merged:
            item = dict(u)
            item["aliases"] = sorted(set(item.get("aliases") or []))
            item["anchors"] = sorted(set(u_anchors))
            item["cluster_key"] = k
            if k in term_conditions and cond_key not in term_conditions[k]:
                preserved_variants.append({
                    "cluster_key": k,
                    "canonical_term": term,
                    "distinct_conditions": sorted(set(term_conditions[k] + [cond_key])),
                })
            term_conditions.setdefault(k, []).append(cond_key)
            merged[bucket_key] = item
        else:
            prev = merged[bucket_key]
            prev_stmt = str(prev.get("statement") or prev.get("claim") or prev.get("content") or "")
            cur_stmt = str(u.get("statement") or u.get("claim") or u.get("content") or "")
            prev_nums = set(extract_numbers(prev_stmt))
            cur_nums = set(extract_numbers(cur_stmt))
            if prev_nums and cur_nums and prev_nums != cur_nums:
                contradictions.append({
                    "canonical_term": prev.get("canonical_term") or term,
                    "condition_key": cond_key or "unspecified",
                    "prev_statement": prev_stmt,
                    "new_statement": cur_stmt,
                    "anchors": sorted(set(prev["anchors"]) | set(u_anchors)),
                })
            kept_term = str(prev.get("canonical_term") or prev.get("term") or prev.get("concept") or "")
            extra_alias = {term} if term and term != kept_term else set()
            prev["aliases"] = sorted(set(prev["aliases"]) | set(u.get("aliases") or []) | extra_alias)
            prev["anchors"] = sorted(set(prev["anchors"]) | set(u_anchors))
            merges.append({"kept": kept_term, "merged": term, "key": k, "condition_key": cond_key})

    out = dict(notes)
    out[target_key] = list(merged.values())
    out["dedup_merges"] = merges
    out["distinct_condition_variants"] = preserved_variants
    out["contradictions"] = contradictions
    out["quality_warnings"] = quality_warnings
    return out


def detect_cross_section_conflicts(anchor_doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect numeric contradictions across distinct sections sharing the same metric keyword."""
    anchors = anchor_doc.get("anchors") or {}
    observations: dict[str, list[dict[str, Any]]] = {}

    for aid, info in anchors.items():
        text = str(info.get("text", ""))
        nums = extract_numbers(text)
        if not nums:
            continue
        for sent in re.split(r"(?<=[.!?。！？])\s+", text):
            s_low = sent.lower()
            s_nums = extract_numbers(sent)
            if not s_nums:
                continue
            pct_nums = [n for n in s_nums if n.endswith("%")]
            target_nums = pct_nums if pct_nums else s_nums
            for mk in METRIC_KEYWORDS:
                if mk in s_low:
                    for val in target_nums:
                        observations.setdefault(mk, []).append({
                            "section_id": info.get("section_id"),
                            "section_title": info.get("section_title"),
                            "canonical_role": info.get("canonical_role"),
                            "anchor_id": aid,
                            "value": val,
                            "norm_value": _normalize_num_str(val),
                            "is_percent": val.endswith("%"),
                            "snippet": sent.strip()[:160],
                        })

    conflicts: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()
    for mk, obs_list in observations.items():
        for i in range(len(obs_list)):
            for j in range(i + 1, len(obs_list)):
                a, b = obs_list[i], obs_list[j]
                if a["section_id"] == b["section_id"]:
                    continue
                if a["is_percent"] != b["is_percent"]:
                    continue
                if a["norm_value"] == b["norm_value"]:
                    continue
                roles = {a["canonical_role"], b["canonical_role"]}
                if not ({"abstract", "result"} <= roles or {"abstract", "discussion"} <= roles or {"abstract", "limitation"} <= roles or a["is_percent"]):
                    continue
                sig = (mk, min(a["anchor_id"], b["anchor_id"]), max(a["anchor_id"], b["anchor_id"]))
                if sig in seen_pairs:
                    continue
                seen_pairs.add(sig)
                conflicts.append({
                    "metric": mk,
                    "first": {
                        "section_id": a["section_id"],
                        "section_title": a["section_title"],
                        "anchor_id": a["anchor_id"],
                        "value": a["value"],
                        "snippet": a["snippet"],
                    },
                    "second": {
                        "section_id": b["section_id"],
                        "section_title": b["section_title"],
                        "anchor_id": b["anchor_id"],
                        "value": b["value"],
                        "snippet": b["snippet"],
                    },
                })
    return conflicts


def resolve_requested_fields(
    cli_requested: list[str] | None,
    case_doc: dict[str, Any] | None,
) -> list[str] | None:
    """Resolve dynamic requested_fields from CLI flag or case.json; returns None if unspecified."""
    raw_list: list[str] = []
    if cli_requested:
        for item in cli_requested:
            raw_list.extend(x.strip() for x in item.split(",") if x.strip())
    elif isinstance(case_doc, dict):
        search_boxes = [case_doc]
        for sub_k in ("input", "output_contract", "task"):
            if isinstance(case_doc.get(sub_k), dict):
                search_boxes.append(case_doc[sub_k])
        for box in search_boxes:
            for key in ("requested_fields", "target_fields", "paper_card_fields"):
                val = box.get(key)
                if isinstance(val, list) and val:
                    raw_list = [str(x).strip() for x in val if str(x).strip()]
                    break
            if raw_list:
                break
    if not raw_list:
        return None
    mapped: list[str] = []
    for f in raw_list:
        canon = FIELD_ALIAS_MAP.get(f.lower(), f)
        if canon not in mapped:
            mapped.append(canon)
    return mapped


def _check_contract_node(spec: Any, val: Any, path: str, hard_errors: list[str]) -> None:
    """Lightweight recursive contract check matching verify_contract.py for JSON outputs."""
    if not isinstance(spec, dict):
        return
    expected_type = spec.get("type")
    if isinstance(expected_type, str) and expected_type in JSON_TYPES:
        ok = isinstance(val, JSON_TYPES[expected_type])
        if expected_type in ("integer", "number") and isinstance(val, bool):
            ok = False
        if not ok:
            hard_errors.append(f"output_contract {path}: expected type '{expected_type}', got {type(val).__name__}")
            return
    if isinstance(spec.get("enum"), list) and val not in spec["enum"]:
        hard_errors.append(f"output_contract {path}: value {val!r} not in allowed enum {spec['enum']}")
    if isinstance(val, list) and isinstance(spec.get("items"), dict):
        for idx, item in enumerate(val):
            _check_contract_node(spec["items"], item, f"{path}[{idx}]", hard_errors)
    if isinstance(val, dict):
        req = spec.get("required")
        if isinstance(req, list):
            for key in req:
                if isinstance(key, str) and key not in val:
                    hard_errors.append(f"output_contract {path}: missing required key '{key}'")
        props = spec.get("properties")
        if isinstance(props, dict):
            for key, sub_spec in props.items():
                if key in val and isinstance(sub_spec, dict):
                    _check_contract_node(sub_spec, val[key], f"{path}.{key}", hard_errors)


def _check_case_contract(case_doc: dict[str, Any], notes_doc: dict[str, Any], hard_errors: list[str]) -> None:
    """Validate case_id exact value/type and output_contract required fields."""
    if "case_id" in case_doc:
        if "case_id" not in notes_doc:
            hard_errors.append("output_contract: result missing 'case_id'")
        elif notes_doc["case_id"] != case_doc["case_id"] or type(notes_doc["case_id"]) is not type(case_doc["case_id"]):
            hard_errors.append(
                f"output_contract: case_id exact value/type mismatch: expected {case_doc['case_id']!r}, got {notes_doc['case_id']!r}"
            )
    contract = case_doc.get("output_contract")
    if isinstance(contract, dict):
        root_schema = (
            contract.get("result_json") if isinstance(contract.get("result_json"), dict)
            else (contract.get("schema") if isinstance(contract.get("schema"), dict) else contract)
        )
        _check_contract_node(root_schema, notes_doc, "result", hard_errors)
        containers = [contract] + ([root_schema] if root_schema is not contract else [])
        for box in containers:
            for field_key in ("required_fields", "result_json_fields", "fields"):
                raw_fields = box.get(field_key)
                names: list[str] = []
                if isinstance(raw_fields, dict):
                    names = list(raw_fields.keys())
                elif isinstance(raw_fields, list):
                    for entry in raw_fields:
                        if isinstance(entry, str):
                            names.append(entry)
                        elif isinstance(entry, dict) and entry.get("name") and entry.get("required", True):
                            names.append(str(entry["name"]))
                for name in names:
                    if name not in notes_doc:
                        hard_errors.append(f"output_contract: missing required field '{name}'")
    elif isinstance(contract, list):
        for entry in contract:
            if isinstance(entry, str) and entry.isidentifier() and entry not in notes_doc:
                hard_errors.append(f"output_contract: missing required field '{entry}'")


def _extract_anchor_ids_from_dict(d: dict[str, Any]) -> list[str]:
    """Extract any explicitly provided anchor IDs from a JSON dict entry."""
    found: list[str] = []
    for k in ("anchor_id", "evidence_anchor", "source_anchor", "anchor"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            found.append(v.strip())
    for k in ("anchors", "evidence_anchors", "source_anchors"):
        v = d.get(k)
        if isinstance(v, list):
            for x in v:
                if isinstance(x, str) and x.strip():
                    found.append(x.strip())
        elif isinstance(v, str) and v.strip():
            found.extend(ANCHOR_ID_RE.findall(v) or [v.strip()])
    return list(dict.fromkeys(found))


def _extract_statement_from_dict(d: dict[str, Any]) -> str:
    for k in ("statement", "value", "summary", "claim", "finding", "content", "text", "description", "detail"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            return " ".join(x.strip() for x in v if x.strip())
    return ""


def _extract_quote_from_dict(d: dict[str, Any]) -> str:
    for k in ("quote", "verbatim_quote", "evidence_quote", "source_quote"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _parse_markdown_notes(raw_md: str) -> dict[str, Any]:
    """Parse structured Markdown notes (YAML frontmatter + headings + bullets/tables) for direct auditing."""
    text = raw_md.replace("\r\n", "\n").replace("\r", "\n")
    meta: dict[str, Any] = {}
    body = text
    if text.startswith("---\n"):
        end_fm = text.find("\n---", 4)
        if end_fm != -1:
            fm_block = text[4:end_fm]
            body = text[end_fm + 4:]
            for line in fm_block.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")

    cur_heading = "Document"
    items: list[dict[str, Any]] = []
    conflict_text_parts: list[str] = []
    in_uncertainty_sec = False

    for line_no, raw_line in enumerate(body.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        hm = MD_HEADING_RE.match(line)
        if hm:
            cur_heading = hm.group(2).strip()
            in_uncertainty_sec = bool(re.search(r"uncertain|conflict|contradict|limitation|矛盾|不确定|冲突", cur_heading, re.I))
            continue
        if in_uncertainty_sec:
            conflict_text_parts.append(line)

        # Skip markdown table separator rows
        if re.match(r"^\|[\s:\-|]+\|$", line):
            continue

        aids = ANCHOR_ID_RE.findall(line)
        quotes = QUOTED_SNIPPET_RE.findall(line)
        if not aids and not quotes:
            continue

        # Detect provenance_role tags like [author_work] or `author_work`
        pm = re.search(r"\b(author_work|cited_prior_work|inferred)\b", line)
        prole = pm.group(1) if pm else None

        # Strip quotes when building statement so digit-transposition compares note prose against quote/source
        stmt = QUOTED_SNIPPET_RE.sub("", line)
        stmt = ANCHOR_ID_RE.sub("", stmt).strip(" -*|`")
        items.append({
            "context": f"md:{cur_heading}:L{line_no}",
            "anchors": list(dict.fromkeys(aids)),
            "quote": quotes[0] if quotes else "",
            "statement": stmt,
            "provenance_role": prole,
        })

    return {
        "meta": meta,
        "items": items,
        "conflict_text": "\n".join(conflict_text_parts),
        "full_text": body,
    }


def load_notes_input(notes_or_path: str | Path | dict[str, Any]) -> tuple[str, Any]:
    """Load notes from a dict, JSON file, Markdown file, or raw string. Returns (mode, parsed_obj)."""
    if isinstance(notes_or_path, dict):
        return "json", notes_or_path
    if isinstance(notes_or_path, Path):
        raw = notes_or_path.read_text(encoding="utf-8-sig", errors="replace")
        ext = notes_or_path.suffix.lower()
        if ext in (".md", ".markdown", ".txt"):
            return "markdown", raw
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return "json", obj
        except Exception:
            pass
        return "markdown", raw

    raw = str(notes_or_path)
    stripped = raw.lstrip()
    if stripped.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return "json", obj
        except Exception:
            pass
    return "markdown", raw


def audit_notes(
    anchor_doc: dict[str, Any],
    notes_doc: dict[str, Any] | str | Path,
    case_doc: dict[str, Any] | None = None,
    requested_fields: list[str] | None = None,
) -> dict[str, Any]:
    """V5 Adaptive Direct-on-Output Auditor with 2-Tier Severity Separation.

    - Accepts /app/output/result.json (any schema), /app/output/structured_notes.md, or draft JSON.
    - HARD_ERROR (rc=1, passed=False):
        1) Broken/nonexistent anchor_id (when anchor IDs are provided/referenced)
        2) Fabricated quote (<35% token overlap on non-empty quote vs anchored paragraph)
        3) case_id mismatch or output_contract required-field/type failure (when --case is provided on JSON)
    - CRITICAL_REVIEW & ADVISORY (rc=0, passed=True):
        - CRITICAL_REVIEW: possible_digit_transposition, cross_section_conflicts not disclosed in uncertainty,
          cited_prior_work potentially mislabeled as author_work, missing explicitly requested_fields
        - ADVISORY: optional missing subfields (provenance_role, preconditions, anchors), loose quote paraphrase (35%-78%)
    """
    anchors = anchor_doc.get("anchors") or {}
    hard_errors: list[str] = []
    critical_review: list[str] = []
    advisory: list[str] = []
    transpositions: list[dict[str, Any]] = []
    evidence_checks: list[dict[str, Any]] = []
    condition_reviews: list[dict[str, Any]] = []
    provenance_reviews: list[dict[str, Any]] = []
    requested_field_audit: list[dict[str, Any]] = []
    detected_structure: list[str] = []

    mode, loaded = load_notes_input(notes_doc)
    scoped_fields = resolve_requested_fields(requested_fields, case_doc)

    def check_anchor_item(
        aid: str,
        quote: str,
        statement_text: str,
        ctx: str,
        prov_role: str | None = None,
        preconditions: Any = None,
    ) -> None:
        check: dict[str, Any] = {
            "context": ctx, "anchor_id": aid, "provenance_role": prov_role or "unspecified",
            "quote": quote.strip(), "anchor_exists": aid in anchors,
        }
        evidence_checks.append(check)
        if aid not in anchors:
            hard_errors.append(f"HARD_ERROR: {ctx}: broken/nonexistent anchor_id {aid!r}")
            check["status"] = "HARD_ERROR"
            return
        src_text = str(anchors[aid].get("text", ""))
        check["section_id"] = anchors[aid].get("section_id")
        check["section_title"] = anchors[aid].get("section_title")
        check["source_sha256"] = anchors[aid].get("sha256")
        quote_clean = quote.strip()
        quote_grounded_strong = False
        ratio = quote_overlap_ratio(quote_clean, src_text) if quote_clean else None
        check["quote_overlap"] = ratio
        if quote_clean and len(quote_clean) >= 8:
            if ratio is not None and ratio < 0.35:
                hard_errors.append(
                    f"HARD_ERROR: {ctx}: fabricated quote absent from {aid} (token overlap {ratio:.0%} < 35%)"
                )
                check["status"] = "HARD_ERROR"
            elif ratio is not None and ratio < 0.78:
                advisory.append(
                    f"ADVISORY: {ctx} ({aid}): quote appears paraphrased (token overlap {ratio:.0%}); verify verbatim fidelity"
                )
                check["status"] = "ADVISORY"
            else:
                quote_grounded_strong = True
                check["status"] = "PASS"
        elif not quote_clean:
            check["status"] = "ANCHOR_ONLY"
        else:
            check["status"] = "SHORT_QUOTE_REVIEW"

        # Digit-transposition detection -> CRITICAL_REVIEW (rc=0, never hard-blocks benign paraphrases!)
        ref_text = quote_clean if quote_grounded_strong else src_text
        for tp in detect_digit_transpositions(statement_text, ref_text):
            msg = (
                f"CRITICAL_REVIEW: possible_digit_transposition in {ctx} ({aid}): "
                f"note has {tp['note_value']!r} vs source {tp['source_value']!r} — verify this is not a typo"
            )
            critical_review.append(msg)
            transpositions.append({"context": ctx, "anchor_id": aid, "severity": "CRITICAL_REVIEW", **tp})

        # Preserve source conditions without treating a missing optional condition as an objective error.
        cues = extract_condition_cues(ref_text)
        if cues:
            cond_text = "" if preconditions is None else (
                "; ".join(str(x) for x in preconditions) if isinstance(preconditions, list) else str(preconditions)
            )
            destination = f"{statement_text} {cond_text}"
            uncovered = [c for c in cues if not _condition_cue_covered(c["value"], destination)]
            review = {
                "context": ctx, "anchor_id": aid, "source_conditions": cues,
                "uncovered_conditions": uncovered, "preconditions": cond_text or "not_reported",
                "severity": "CRITICAL_REVIEW" if uncovered else "PASS",
            }
            condition_reviews.append(review)
            if uncovered:
                values = ", ".join(c["value"] for c in uncovered)
                critical_review.append(
                    f"CRITICAL_REVIEW: condition_scope_review in {ctx} ({aid}): source condition(s) {values} "
                    "not explicit in statement/preconditions; preserve them or mark not_reported"
                )

        # Citation attribution is quote-/sentence-local, avoiding whole-paragraph false positives.
        local_context = _quote_local_context(statement_text, quote_clean, src_text)
        citation_hit = CITED_MARKER_RE.search(f"{statement_text} {local_context}")
        author_hit = AUTHOR_WORK_MARKER_RE.search(local_context)
        if prov_role == "author_work" and citation_hit and not author_hit:
            review = {
                "context": ctx, "anchor_id": aid, "declared_role": prov_role,
                "suggested_role": "cited_prior_work", "citation_marker": citation_hit.group(0),
                "evidence_context": local_context[:300], "severity": "CRITICAL_REVIEW",
            }
            provenance_reviews.append(review)
            critical_review.append(
                f"CRITICAL_REVIEW: {ctx} ({aid}): provenance_role='author_work' but quote-local text contains "
                f"citation marker {citation_hit.group(0)!r}; verify if 'cited_prior_work'"
            )

    recorded_conflict_text = ""

    if mode == "markdown":
        detected_structure.append("markdown")
        md_parsed = _parse_markdown_notes(str(loaded))
        recorded_conflict_text = md_parsed["conflict_text"]
        if case_doc and "case_id" in case_doc and md_parsed["meta"].get("case_id"):
            if str(md_parsed["meta"]["case_id"]) != str(case_doc["case_id"]):
                hard_errors.append(
                    f"HARD_ERROR: frontmatter case_id {md_parsed['meta']['case_id']!r} != case.json {case_doc['case_id']!r}"
                )
        for item in md_parsed["items"]:
            for aid in item["anchors"]:
                check_anchor_item(aid, item["quote"], item["statement"], item["context"], item["provenance_role"])
        if not md_parsed["items"]:
            advisory.append("ADVISORY: markdown notes contain no P{page}-S{sec}-Para{n} anchor references to verify.")
    else:
        assert isinstance(loaded, dict)
        # Collect conflict disclosure text across uncertainty/contradictions/limitations/notes
        conflict_bucket = {
            "uncertainty": loaded.get("uncertainty"),
            "contradictions": loaded.get("contradictions"),
            "conflicts": loaded.get("conflicts"),
            "notes": loaded.get("notes"),
            "limitations": loaded.get("limitations"),
        }
        recorded_conflict_text = json.dumps(conflict_bucket, ensure_ascii=False)
        audited_obj_ids: set[int] = set()

        # 1. Adaptive Section Summaries containers
        for sk in SECTION_CONTAINER_KEYS:
            val = loaded.get(sk)
            if isinstance(val, list) and val:
                detected_structure.append(f"sections:{sk}")
                for s_idx, sec in enumerate(val, start=1):
                    if not isinstance(sec, dict):
                        continue
                    sid = str(sec.get("section_id") or sec.get("id") or sec.get("title") or f"S{s_idx}")
                    # Check section-level anchors if present
                    sec_aids = _extract_anchor_ids_from_dict(sec)
                    if sec_aids:
                        audited_obj_ids.add(id(sec))
                        for aid in sec_aids:
                            check_anchor_item(
                                aid,
                                _extract_quote_from_dict(sec),
                                _extract_statement_from_dict(sec),
                                f"{sk}:{sid}",
                                sec.get("provenance_role"),
                                sec.get("preconditions") or sec.get("conditions"),
                            )
                    # Check nested key_points / points / claims / bullets
                    for pk in ("key_points", "points", "claims", "bullets", "highlights", "findings"):
                        pts = sec.get(pk)
                        if not isinstance(pts, list):
                            continue
                        for idx, kp in enumerate(pts, start=1):
                            if not isinstance(kp, dict):
                                continue
                            audited_obj_ids.add(id(kp))
                            ctx = f"{sk}:{sid}.{pk}[{idx}]"
                            aids = _extract_anchor_ids_from_dict(kp)
                            quote = _extract_quote_from_dict(kp)
                            stmt = _extract_statement_from_dict(kp)
                            prole = kp.get("provenance_role")
                            if prole is not None and prole not in VALID_PROVENANCE_ROLES:
                                advisory.append(f"ADVISORY: {ctx}: non-standard provenance_role {prole!r}")
                            if not aids:
                                advisory.append(f"ADVISORY: {ctx}: no anchor_id provided")
                            else:
                                for aid in aids:
                                    check_anchor_item(aid, quote, stmt, ctx, prole, kp.get("preconditions") or kp.get("conditions"))

        # 2. Adaptive Paper Card / Fields containers
        card_container: dict[str, Any] | None = None
        card_key_used = ""
        for ck in CARD_CONTAINER_KEYS:
            if isinstance(loaded.get(ck), dict):
                card_container = loaded[ck]
                card_key_used = ck
                detected_structure.append(f"card:{ck}")
                break

        if card_container is not None:
            for dim_k, slot in card_container.items():
                if not isinstance(slot, dict):
                    continue
                canonical_dim = FIELD_ALIAS_MAP.get(str(dim_k).lower(), str(dim_k))
                if scoped_fields is not None and canonical_dim not in scoped_fields and str(dim_k) not in scoped_fields:
                    audited_obj_ids.add(id(slot))  # Explicitly out of requested scope; do not re-audit in generic sweep.
                    continue
                audited_obj_ids.add(id(slot))
                ctx = f"{card_key_used}.{dim_k}"
                rs = slot.get("reporting_status")
                if rs is not None and rs not in VALID_REPORTING_STATUSES:
                    advisory.append(f"ADVISORY: {ctx}: non-standard reporting_status {rs!r}")
                slot_val = _extract_statement_from_dict(slot)
                slot_quote = _extract_quote_from_dict(slot)
                slot_anchors = _extract_anchor_ids_from_dict(slot)
                prole = slot.get("provenance_role")
                if rs in ("not_reported", "not_applicable"):
                    if rs == "not_reported" and extract_numbers(slot_val):
                        advisory.append(
                            f"ADVISORY: {ctx}: marked 'not_reported' yet contains numeric value(s) in {slot_val!r}"
                        )
                else:
                    if not slot_anchors:
                        advisory.append(f"ADVISORY: {ctx}: no anchor_id attached")
                    for aid in slot_anchors:
                        check_anchor_item(
                            aid, slot_quote, slot_val, ctx, prole,
                            slot.get("preconditions") or slot.get("conditions"),
                        )

        # Dynamic requested_fields: recursively locate real keys and expose a per-field audit trail.
        if scoped_fields is not None:
            def find_requested(obj: Any, wanted: str, path: str = "result") -> tuple[bool, str, str, Any]:
                if isinstance(obj, dict):
                    for raw_k, val in obj.items():
                        mapped = FIELD_ALIAS_MAP.get(str(raw_k).lower(), str(raw_k))
                        if mapped == wanted and val is not None:
                            return True, str(raw_k), f"{path}.{raw_k}", val
                    for raw_k, val in obj.items():
                        found, key, subpath, slot = find_requested(val, wanted, f"{path}.{raw_k}")
                        if found:
                            return found, key, subpath, slot
                elif isinstance(obj, list):
                    for idx, val in enumerate(obj):
                        found, key, subpath, slot = find_requested(val, wanted, f"{path}[{idx}]")
                        if found:
                            return found, key, subpath, slot
                return False, "", "", None

            for req_dim in scoped_fields:
                found_slot, matched_key, matched_path, slot = find_requested(loaded, req_dim)
                status = slot.get("reporting_status") if isinstance(slot, dict) else None
                requested_field_audit.append({
                    "requested_field": req_dim, "found": found_slot, "matched_key": matched_key or None,
                    "path": matched_path or None, "reporting_status": status,
                    "status": "PASS" if found_slot else "CRITICAL_REVIEW",
                })
                if not found_slot:
                    critical_review.append(
                        f"CRITICAL_REVIEW: requested field {req_dim!r} not found under expected keys; verify coverage against case.json"
                    )

        # 3. Adaptive Knowledge Units / Findings containers
        for kk in KNOWLEDGE_CONTAINER_KEYS:
            units = loaded.get(kk)
            if isinstance(units, list) and units:
                detected_structure.append(f"knowledge:{kk}")
                for idx, ku in enumerate(units, start=1):
                    if not isinstance(ku, dict):
                        continue
                    audited_obj_ids.add(id(ku))
                    term = str(ku.get("canonical_term") or ku.get("term") or ku.get("id") or f"{kk}_{idx}")
                    ctx = f"{kk}:{term}"
                    ku_anchors = _extract_anchor_ids_from_dict(ku)
                    prole = ku.get("provenance_role")
                    if prole is not None and prole not in VALID_PROVENANCE_ROLES:
                        advisory.append(f"ADVISORY: {ctx}: non-standard provenance_role {prole!r}")
                    if not ku.get("preconditions") and not ku.get("conditions") and scoped_fields is None:
                        advisory.append(f"ADVISORY: {ctx}: preconditions/conditions not specified")
                    if not ku_anchors:
                        if scoped_fields is None:
                            advisory.append(f"ADVISORY: {ctx}: no anchor_id attached")
                    else:
                        for aid in ku_anchors:
                            check_anchor_item(
                                aid,
                                _extract_quote_from_dict(ku),
                                _extract_statement_from_dict(ku),
                                ctx,
                                str(prole) if prole else None,
                                ku.get("preconditions") or ku.get("conditions"),
                            )

        # 4. Generic recursive sweep for any other custom schema objects carrying anchors or quotes
        def walk_custom(obj: Any, path: str) -> None:
            if isinstance(obj, dict):
                if id(obj) not in audited_obj_ids:
                    aids = _extract_anchor_ids_from_dict(obj)
                    if aids:
                        audited_obj_ids.add(id(obj))
                        if "custom_anchored_nodes" not in detected_structure:
                            detected_structure.append("custom_anchored_nodes")
                        for aid in aids:
                            check_anchor_item(
                                aid,
                                _extract_quote_from_dict(obj),
                                _extract_statement_from_dict(obj),
                                path,
                                obj.get("provenance_role"),
                                obj.get("preconditions") or obj.get("conditions"),
                            )
                for k, v in obj.items():
                    walk_custom(v, f"{path}.{k}")
            elif isinstance(obj, list):
                for idx, item in enumerate(obj):
                    walk_custom(item, f"{path}[{idx}]")

        walk_custom(loaded, "result")

        # 5. Output contract & case_id check (HARD_ERROR when --case is provided)
        if case_doc:
            _check_case_contract(case_doc, loaded, hard_errors)

    # 6. Cross-section numeric conflict detection -> CRITICAL_REVIEW (rc=0, prompts Agent to disclose both values)
    cross_conflicts = detect_cross_section_conflicts(anchor_doc)
    conflict_disclosures: list[dict[str, Any]] = []
    for cf in cross_conflicts:
        v1, v2 = cf["first"]["value"], cf["second"]["value"]
        a1, a2 = cf["first"]["anchor_id"], cf["second"]["anchor_id"]
        values_disclosed = v1 in recorded_conflict_text and v2 in recorded_conflict_text
        anchors_disclosed = a1 in recorded_conflict_text and a2 in recorded_conflict_text
        disclosed = values_disclosed and anchors_disclosed
        cf["disclosed"] = disclosed
        cf["required_uncertainty_record"] = {
            "metric": cf["metric"], "values": [v1, v2], "anchor_ids": [a1, a2],
            "interpretation": "source_conflict_or_context_difference_requires_review",
        }
        conflict_disclosures.append({
            "metric": cf["metric"], "values": [v1, v2], "anchor_ids": [a1, a2],
            "values_disclosed": values_disclosed, "anchors_disclosed": anchors_disclosed,
            "status": "PASS" if disclosed else "CRITICAL_REVIEW",
        })
        if not disclosed:
            critical_review.append(
                f"CRITICAL_REVIEW: cross_section_numeric_conflict ({cf['metric']}): "
                f"{a1} reports {v1} vs {a2} reports {v2} — disclose both values AND both anchors "
                "in uncertainty/contradictions; do not silently choose one"
            )

    # Deduplicate preserving order
    hard_errors = list(dict.fromkeys(hard_errors))
    critical_review = list(dict.fromkeys(critical_review))
    advisory = list(dict.fromkeys(advisory))
    all_warnings = critical_review + advisory

    return {
        "passed": len(hard_errors) == 0,
        "input_mode": mode,
        "detected_structure": detected_structure,
        "scoped_fields": scoped_fields if scoped_fields is not None else list(DEFAULT_REQUIRED_CARD_FIELDS),
        "dynamic_scoping_active": scoped_fields is not None,
        "hard_error_count": len(hard_errors),
        "critical_review_count": len(critical_review),
        "advisory_count": len(advisory),
        "error_count": len(hard_errors),
        "warning_count": len(all_warnings),
        "hard_errors": hard_errors,
        "critical_review": critical_review,
        "advisory": advisory,
        "digit_transpositions": transpositions,
        "evidence_checks": evidence_checks,
        "condition_reviews": condition_reviews,
        "provenance_reviews": provenance_reviews,
        "requested_field_audit": requested_field_audit,
        "conflict_disclosures": conflict_disclosures,
        "cross_section_conflicts": cross_conflicts,
        "errors": hard_errors,
        "warnings": all_warnings,
    }


def render_markdown(notes_doc: dict[str, Any], audit_report: dict[str, Any] | None = None) -> str:
    lines = [
        "---",
        f"case_id: {json.dumps(notes_doc.get('case_id', 'unknown'), ensure_ascii=False)}",
        f"status: {json.dumps(notes_doc.get('status', 'partial'), ensure_ascii=False)}",
        "skill: reading-structured-notes",
        'version: "5.0"',
        "---",
        "",
        f"# Structured Paper Notes ({notes_doc.get('case_id', 'unknown')})",
        "",
    ]

    # Adaptive Paper Card rendering
    card_obj = next((notes_doc[k] for k in CARD_CONTAINER_KEYS if isinstance(notes_doc.get(k), dict)), None)
    if card_obj:
        lines.extend([
            "## Paper Card",
            "| Dimension | Summary & Preconditions | Status | Provenance Role | Anchors |",
            "|---|---|---|---|---|",
        ])
        for k, v in card_obj.items():
            if isinstance(v, dict):
                val = _extract_statement_from_dict(v).replace("|", "\\|")
                rs = str(v.get("reporting_status", ""))
                pr = str(v.get("provenance_role", "author_work"))
                anc = ", ".join(_extract_anchor_ids_from_dict(v))
                lines.append(f"| {k} | {val} | {rs} | {pr} | {anc} |")
            else:
                lines.append(f"| {k} | {str(v).replace('|', chr(92) + '|')} | reported | author_work |  |")

    # Adaptive Section Summaries rendering
    secs = next((notes_doc[k] for k in SECTION_CONTAINER_KEYS if isinstance(notes_doc.get(k), list)), None)
    if secs:
        lines.append("\n## Section-Aligned Summaries")
        for sec in secs:
            if not isinstance(sec, dict):
                continue
            title = sec.get("verbatim_title") or sec.get("title") or sec.get("section_id") or "Section"
            role = sec.get("canonical_role") or sec.get("role") or "body"
            lines.append(f"\n### {title} (`{role}`)")
            if sec.get("purpose"):
                lines.append(f"- **Purpose**: {sec['purpose']}")
            if sec.get("summary") and isinstance(sec["summary"], str):
                aids = ", ".join(_extract_anchor_ids_from_dict(sec))
                lines.append(f"- {sec['summary']}" + (f" (`{aids}`)" if aids else ""))
            for pk in ("key_points", "points", "claims", "findings"):
                for kp in sec.get(pk) or []:
                    if isinstance(kp, dict):
                        prole = kp.get("provenance_role", "unspecified")
                        aids = ", ".join(_extract_anchor_ids_from_dict(kp))
                        q = _extract_quote_from_dict(kp)
                        q_part = f': "{q}"' if q else ""
                        lines.append(f"- [{prole}] {_extract_statement_from_dict(kp)} (`{aids}`{q_part})")
            if sec.get("transition_to_next"):
                lines.append(f"- **Transition**: {sec['transition_to_next']}")

    # Adaptive Knowledge Units rendering
    units = next((notes_doc[k] for k in KNOWLEDGE_CONTAINER_KEYS if isinstance(notes_doc.get(k), list)), None)
    if units:
        lines.append("\n## Atomic Knowledge Units")
        for ku in units:
            if not isinstance(ku, dict):
                continue
            prole = ku.get("provenance_role", "unspecified")
            cond = ku.get("preconditions") or ku.get("conditions") or "not_reported"
            anc = ", ".join(_extract_anchor_ids_from_dict(ku))
            term = ku.get("canonical_term") or ku.get("term") or ku.get("title") or "item"
            lines.append(
                f"- **{term}** ({ku.get('category', 'concept')}, `{prole}`): "
                f"{_extract_statement_from_dict(ku)} | Preconditions: {cond} | Anchors: {anc}"
            )

    conflicts = (audit_report or {}).get("cross_section_conflicts") or []
    uncertainties = notes_doc.get("uncertainty") or []
    if conflicts or uncertainties:
        lines.append("\n## Uncertainty & Cross-Section Conflicts")
        for u in uncertainties:
            lines.append(f"- {u}")
        for cf in conflicts:
            lines.append(
                f"- **Cross-section conflict ({cf['metric']})**: "
                f"`{cf['first']['anchor_id']}` ({cf['first']['value']}) vs `{cf['second']['anchor_id']}` ({cf['second']['value']})"
            )

    return "\n".join(lines) + "\n"


def run_self_test() -> int:
    # 1. Multi-format outline: Markdown, nested JSON, JATS XML with exact char spans & 12-char SHA-256
    md_doc = (
        "# Abstract\n"
        "On BenchmarkX (41 samples), our model reports 92.4% accuracy with loss 2.35.\n\n"
        "# 2. Results\n"
        "In Table 2 (41 samples, T=503 K), actual test accuracy reached 89.1% with loss 2.35. "
        "Prior studies [12] reported 80.0% baseline accuracy.\n\n"
        "# 3. Limitations\n"
        "Performance degrades above 553 K due to catalyst sintering.\n"
    )
    out_md = build_outline(md_doc, "demo.md")
    assert out_md["section_count"] == 3 and out_md["anchor_count"] == 3, out_md
    for aid, info in out_md["anchors"].items():
        cs, ce = info["char_start"], info["char_end"]
        assert out_md["canonical_text"][cs:ce] == info["text"], f"Span mismatch on {aid}"
        assert len(info["sha256"]) == 12 and info["sha256"] == sha256_prefix(info["text"], 12)

    json_sample = {
        "sections": [
            {"title": "1. Intro", "paragraphs": ["Large Language Model (LLM) agents need grounding."]},
            {"title": "2. Method", "paragraphs": [{"id": "p2", "text": "We test 41 samples at 503 K."}]},
        ]
    }
    out_json = build_outline_from_json(json_sample, "demo.json")
    assert out_json["section_count"] == 2 and out_json["anchor_count"] == 2
    for info in out_json["anchors"].values():
        assert out_json["canonical_text"][info["char_start"]:info["char_end"]] == info["text"]

    xml_sample = (
        "<article><front><abstract><p id='abs1'>Accuracy is 92.4%.</p></abstract></front>"
        "<body><sec id='s1'><title>Results</title><p id='p1'>Measured accuracy is 89.1% across 41 samples.</p></sec></body></article>"
    )
    out_xml = build_outline_from_xml(xml_sample, "demo.nxml")
    assert out_xml["section_count"] == 2 and out_xml["anchor_count"] == 2
    assert any(a.get("native_para_id") == "p1" for a in out_xml["anchors"].values())

    # 2. Direct auditing of a CUSTOM result.json schema (non-default top-level keys) + contract pass
    custom_case = {
        "case_id": "custom-r10-v4",
        "output_contract": {
            "type": "object",
            "required": ["case_id", "status", "sections", "fields", "findings"],
        },
    }
    custom_result = {
        "case_id": "custom-r10-v4",
        "status": "completed",
        "sections": [
            {
                "id": "S2",
                "title": "2. Results",
                "points": [
                    {
                        "claim": "Test accuracy reached 89.1% across 41 samples at T=503 K.",
                        "anchor": "P1-S2-Para1",
                        "quote": "actual test accuracy reached 89.1% with loss 2.35",
                        "provenance_role": "author_work",
                    }
                ],
            }
        ],
        "fields": {
            "result": {
                "value": "89.1% accuracy (loss 2.35) on 41 samples.",
                "reporting_status": "reported",
                "anchors": ["P1-S2-Para1"],
            },
            "reproducibility": {
                "value": "not_reported",
                "reporting_status": "not_reported",
                "anchors": [],
            },
        },
        "findings": [
            {
                "term": "Thermal stability",
                "statement": "Sintering degrades performance above 553 K.",
                "preconditions": "T > 553 K",
                "provenance_role": "author_work",
                "anchors": ["P1-S3-Para1"],
            }
        ],
        "uncertainty": ["Abstract reports 92.4% while Table 2 in Results reports 89.1%."],
    }
    rep_custom = audit_notes(out_md, custom_result, case_doc=custom_case, requested_fields=["result", "reproducibility"])
    assert rep_custom["passed"] and rep_custom["hard_error_count"] == 0, f"Custom result.json failed: {rep_custom}"
    assert rep_custom["dynamic_scoping_active"] and len(rep_custom["cross_section_conflicts"]) >= 1
    assert any(s.startswith("sections:sections") for s in rep_custom["detected_structure"])

    # 3. Direct auditing of Markdown notes (valid + digit transposition CRITICAL_REVIEW + fabricated anchor HARD_ERROR)
    good_md_notes = (
        "---\ncase_id: custom-r10-v4\nstatus: completed\n---\n\n"
        "# Structured Paper Notes\n\n"
        "## Section Summaries\n"
        "- [author_work] Achieved 89.1% accuracy across 41 samples (`P1-S2-Para1`: \"actual test accuracy reached 89.1% with loss 2.35\")\n"
        "- [author_work] Over 14 days we observed 89.1% accuracy across 41 samples (`P1-S2-Para1`)\n\n"
        "## Uncertainty\n"
        "- Abstract reports 92.4% while Results Table 2 reports 89.1%.\n"
    )
    rep_md_ok = audit_notes(out_md, good_md_notes)
    assert rep_md_ok["passed"] and rep_md_ok["input_mode"] == "markdown", f"Markdown audit should pass: {rep_md_ok}"
    # Benign paraphrase ("14 days") triggers CRITICAL_REVIEW (rc=0) rather than blocking!
    assert rep_md_ok["critical_review_count"] >= 1, f"Expected CRITICAL_REVIEW for 14 vs 41: {rep_md_ok}"
    assert ("14", "41") in {(x["note_value"], x["source_value"]) for x in rep_md_ok["digit_transpositions"]}

    # 4. CRITICAL_REVIEW digit-transposition alerting (41 vs 14, 2.35 vs 2.53) WITHOUT hard-blocking!
    tp_notes = {
        "case_id": "t-transpose",
        "status": "completed",
        "paper_card": {
            "quantitative_findings": {
                "value": "89.1% accuracy on 14 samples with loss 2.53",
                "reporting_status": "reported",
                "provenance_role": "author_work",
                "anchors": ["P1-S2-Para1"],
                "quote": "In Table 2 (41 samples, T=503 K), actual test accuracy reached 89.1% with loss 2.35.",
            },
        },
    }
    rep_tp = audit_notes(out_md, tp_notes, requested_fields=["result"])
    assert rep_tp["passed"] and rep_tp["hard_error_count"] == 0, f"Digit transposition must be CRITICAL_REVIEW (rc=0), not HARD_ERROR: {rep_tp}"
    tp_pairs = {(x["note_value"], x["source_value"]) for x in rep_tp["digit_transpositions"]}
    assert ("14", "41") in tp_pairs and ("2.53", "2.35") in tp_pairs, f"Expected (14,41) & (2.53,2.35), got {tp_pairs}"
    assert any("cross_section_numeric_conflict" in x for x in rep_tp["critical_review"]), "Expected undisclosed cross-section conflict alert"

    # 5. HARD_ERROR on fabricated/broken anchor AND fabricated quote (<35% overlap) AND case_id mismatch
    bad_notes = {
        "case_id": "wrong-id",
        "status": "completed",
        "section_summaries": [
            {
                "section_id": "S2",
                "key_points": [
                    {
                        "statement": "Fabricated anchor claim.",
                        "anchor_id": "P9-S99-Para9",
                        "quote": "completely nonexistent",
                    },
                    {
                        "statement": "Fabricated quote claim.",
                        "anchor_id": "P1-S2-Para1",
                        "quote": "quantum superconducting graphene battery voltage reached zero",
                    },
                ],
            }
        ],
    }
    rep_bad = audit_notes(out_md, bad_notes, case_doc=custom_case)
    assert not rep_bad["passed"] and rep_bad["hard_error_count"] >= 3, f"Expected >=3 HARD_ERRORs, got {rep_bad}"
    assert any("P9-S99-Para9" in e for e in rep_bad["hard_errors"])
    assert any("fabricated quote" in e for e in rep_bad["hard_errors"])
    assert any("case_id" in e for e in rep_bad["hard_errors"])

    # 6. V5 adversarial regressions: quote-local attribution, condition coverage, scoped fields, conflicts.
    assert not rep_custom["provenance_reviews"], (
        "Author claim must not inherit [12] from a different sentence in the same paragraph"
    )
    cited_mislabel = {
        "case_id": "t-cited",
        "paper_card": {
            "result": {
                "value": "Prior work reported 80.0% baseline accuracy.",
                "reporting_status": "reported", "provenance_role": "author_work",
                "anchors": ["P1-S2-Para1"],
                "quote": "Prior studies [12] reported 80.0% baseline accuracy.",
            }
        },
    }
    rep_cited = audit_notes(out_md, cited_mislabel, requested_fields=["result"])
    assert rep_cited["passed"] and rep_cited["provenance_reviews"], rep_cited
    assert rep_cited["provenance_reviews"][0]["suggested_role"] == "cited_prior_work"

    condition_gap = json.loads(json.dumps(cited_mislabel))
    condition_gap["paper_card"]["result"].update({
        "value": "Accuracy reached 89.1%.", "provenance_role": "author_work",
        "quote": "In Table 2 (41 samples, T=503 K), actual test accuracy reached 89.1% with loss 2.35.",
        "preconditions": "not_reported",
    })
    rep_condition = audit_notes(out_md, condition_gap, requested_fields=["result"])
    uncovered = {c["value"] for r in rep_condition["condition_reviews"] for c in r["uncovered_conditions"]}
    assert rep_condition["passed"] and "41 samples" in uncovered and any("503" in x for x in uncovered), rep_condition

    scoped = {
        "case_id": "t-scope",
        "paper_card": {
            "result": {"value": "89.1% accuracy", "anchors": ["P1-S2-Para1"]},
            "limitations": {"value": "Off scope", "anchors": ["P9-S99-Para9"], "quote": "not in paper"},
        },
    }
    rep_scoped = audit_notes(out_md, scoped, requested_fields=["result"])
    assert rep_scoped["passed"], f"Off-scope optional field must not be hard-audited: {rep_scoped}"
    assert rep_scoped["requested_field_audit"] == [{
        "requested_field": "quantitative_findings", "found": True, "matched_key": "result",
        "path": "result.paper_card.result", "reporting_status": None, "status": "PASS",
    }], rep_scoped["requested_field_audit"]

    disclosed = json.loads(json.dumps(custom_result))
    disclosed["uncertainty"] = [{
        "metric": "accuracy", "values": ["92.4%", "89.1%", "80.0%"],
        "anchor_ids": ["P1-S1-Para1", "P1-S2-Para1"],
    }]
    rep_disclosed = audit_notes(out_md, disclosed, case_doc=custom_case)
    assert rep_disclosed["cross_section_conflicts"], rep_disclosed
    assert all(cf["disclosed"] for cf in rep_disclosed["cross_section_conflicts"]), rep_disclosed["conflict_disclosures"]

    # 7. Condition-preserving dedup-knowledge (adaptive on atomic_knowledge too)
    ku_draft = {
        "case_id": "t-dedup",
        "knowledge_units": [
            {
                "canonical_term": "Large Language Model",
                "aliases": ["LLM"],
                "category": "model",
                "statement": "Achieved 89.1% accuracy",
                "preconditions": "T=503 K, 41 samples",
                "provenance_role": "author_work",
                "anchors": ["P1-S2-Para1"],
                "quote": "actual test accuracy reached 89.1%",
            },
            {
                "canonical_term": "LLM",
                "aliases": [],
                "category": "model",
                "statement": "Achieved 89.1% accuracy",
                "preconditions": "T=503 K, 41 samples",
                "provenance_role": "author_work",
                "anchors": ["P1-S2-Para1"],
                "quote": "actual test accuracy reached 89.1%",
            },
            {
                "canonical_term": "LLM",
                "aliases": [],
                "category": "model",
                "statement": "Degrades due to sintering",
                "preconditions": "T>553 K",
                "provenance_role": "author_work",
                "anchors": ["P1-S3-Para1"],
                "quote": "Performance degrades above 553 K",
            },
        ],
    }
    deduped = dedup_knowledge(ku_draft)
    assert len(deduped["knowledge_units"]) == 2
    assert len(deduped["dedup_merges"]) == 1 and len(deduped["distinct_condition_variants"]) == 1

    md_out = render_markdown(custom_result, rep_custom)
    assert "## Paper Card" in md_out and "Cross-section conflict" in md_out
    print("notes_engine.py V5 self-test PASSED (multi-format anchors, direct output, dynamic scoped fields, quote-local attribution, condition/conflict disclosures, two-tier adversarial regressions, condition-preserving dedup)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Structured paper notes engine V5 (Reading-10).")
    sub = ap.add_subparsers(dest="cmd")

    p_out = sub.add_parser("outline", help="Extract schema-adaptive section skeleton, char spans & SHA-256 anchors")
    p_out.add_argument("--input", required=True, help="Input paper path (.md, .txt, .json, .xml/.nxml, .pdf)")
    p_out.add_argument("--out", required=True, help="Output anchors.json path")

    p_dd = sub.add_parser("dedup-knowledge", help="Optional: cluster synonym knowledge units (>10 cards) preserving distinct conditions")
    p_dd.add_argument("--notes", required=True, help="Input notes JSON path")
    p_dd.add_argument("--out", required=True, help="Output deduplicated notes JSON path")

    p_au = sub.add_parser("audit-notes", help="Direct-on-output audit of result.json, structured_notes.md, or draft JSON")
    p_au.add_argument("--anchors", required=True, help="Path to anchors.json from outline")
    p_au.add_argument("--notes", required=True, help="Path to /app/output/result.json, /app/output/structured_notes.md, or draft JSON")
    p_au.add_argument("--case", help="Optional path to /input/case.json (checks case_id, output_contract & requested_fields)")
    p_au.add_argument(
        "--requested-fields",
        nargs="+",
        help="Optional dynamic field scope (comma- or space-separated, e.g. result,limitation)",
    )
    p_au.add_argument("--out-md", help="Optional path to render searchable structured_notes.md (for JSON input)")
    p_au.add_argument("--report", help="Optional path to write audit_report.json")

    ap.add_argument("--self-test", action="store_true", help="Run built-in V5 positive and adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "outline":
        inp = Path(args.input)
        res = build_outline(inp, inp.name)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"Indexed {res['section_count']} sections and {res['anchor_count']} paragraph anchors "
            f"(format={res['input_format']}, low_text_warning={res['low_text_warning']})."
        )
        return 0

    if args.cmd == "dedup-knowledge":
        notes = json.loads(Path(args.notes).read_text(encoding="utf-8-sig"))
        res = dedup_knowledge(notes)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        unit_cnt = next((len(res[k]) for k in KNOWLEDGE_CONTAINER_KEYS if isinstance(res.get(k), list)), 0)
        print(
            f"Deduplicated to {unit_cnt} units "
            f"({len(res['dedup_merges'])} merges, {len(res['distinct_condition_variants'])} condition-distinct variants, "
            f"{len(res['contradictions'])} contradictions, {len(res['quality_warnings'])} quality warnings)."
        )
        return 0

    if args.cmd == "audit-notes":
        anch = json.loads(Path(args.anchors).read_text(encoding="utf-8-sig"))
        notes_path = Path(args.notes)
        case_doc = (
            json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
            if args.case and Path(args.case).exists()
            else None
        )
        rep = audit_notes(anch, notes_path, case_doc, requested_fields=args.requested_fields)
        if args.out_md and rep["input_mode"] == "json":
            notes_obj = json.loads(notes_path.read_text(encoding="utf-8-sig"))
            Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_md).write_text(render_markdown(notes_obj, rep), encoding="utf-8")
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
