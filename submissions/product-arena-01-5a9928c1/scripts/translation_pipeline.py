#!/usr/bin/env python3
"""Zero-dependency academic literature translation pipeline (V5) for Reading-03.

V5 keeps V4's direct 3-step workflow and adds a one-command source quality/risk report,
collision/lock adversarial tests, and consumptive numeric matching (duplicate quantities
cannot share one target occurrence).  The only mandatory runtime is Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from typing import Any

# Protected token patterns (applied in non-overlapping priority order)
MATH_RE = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)")
CODE_RE = re.compile(r"```[\s\S]+?```|`[^`\n]+`")
URL_RE = re.compile(r"(?:https?://[^\s)\]>]+|doi:\s*10\.\d{4,9}/[^\s)\]>]+)", re.IGNORECASE)
CITE_RE = re.compile(
    r"\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\]"
    r"|\([A-Z][A-Za-z-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?(?:;\s*[A-Z][A-Za-z-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?)*\)"
)
REF_RE = re.compile(r"\b(?:Fig(?:ure)?s?\.?|Table|Eq(?:uation)?s?\.?|Section|Scheme)\s*\(?[S]?\d+(?:\.\d+)?[a-z]?\)?", re.IGNORECASE)
NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:p\s*[<>=≤≥]\s*0?\.\d+"
    r"|[+-]?\d+(?:\.\d+)?(?:\s*[±]\s*\d+(?:\.\d+)?)?"
    r"(?:\s*%|(?:\s*(?:pg|ng|ug|µg|μg|mg|kg|g|nL|nl|uL|µL|μL|ul|mL|ml|L|nm|um|µm|μm|mm|cm|km|m|us|µs|μs|ms|min|hr|h|sec|s|uV|µV|μV|mV|kV|V|uA|µA|μA|mA|A|uW|µW|μW|mW|kW|W|kPa|MPa|GPa|Pa|kJ|MJ|J|nmol|umol|µmol|μmol|mmol|mol|nM|uM|µM|μM|mM|M|°C|℃|K|eV|wt%|at%)"
    r"(?:\s*cm\^?-?\d)?(?![A-Za-z0-9_]))))"
)

ACRONYM_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9\- ]{4,65}?)\s*\(([A-Z][A-Z0-9\-]{1,12}s?)\)")
CHEM_FORMULA_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:(?:[A-Z][a-z]?\d*){2,}(?:/[A-Z][a-z]?\d*)*|[A-Z][a-z]?\d+/[A-Z][a-z]?\d*)(?![A-Za-z0-9])"
)
CHEM_WHITELIST_ELEMENTS = {
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Na", "Mg", "Al", "Si", "P", "S", "Cl",
    "K", "Ca", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br",
    "Sr", "Y", "Zr", "Nb", "Mo", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I",
    "Ba", "La", "Ce", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Pb", "Bi",
}

NEG_EN_RE = re.compile(
    r"\b(not|no|neither|nor|never|fails?\s+to|without|lack(?:s|ing)?|hardly|barely|non-?significant|did\s+not|does\s+not|do\s+not|cannot|can't)\b",
    re.IGNORECASE,
)
NEG_ZH_RE = re.compile(r"(并未|未|不|没有|并非|缺乏|未能|无显著|几乎不|既不|无法|不能|无)")
HEDGE_EN_RE = re.compile(r"\b(may|might|could|suggests?|indicates?|appears?\s+to|potentially|likely|possibly|presumably)\b", re.IGNORECASE)
CERTAINTY_ZH_RE = re.compile(r"(?<![未并不没])(确凿证明|充分证实|完全证明|必然导致|必然证明|必然|证明|证实|毫无疑问|完全确定|必定)")
CID_RE = re.compile(r"\(cid:\d+\)")

GENERIC_FILLERS = {
    "the", "and", "for", "with", "from", "that", "this", "these", "those", "have", "been", "were",
    "also", "such", "into", "than", "then", "more", "most", "other", "their", "which", "while",
    "model", "case", "method", "result", "results", "paper", "study", "data", "group", "value",
    "figure", "table", "section", "using", "based", "between", "through", "during", "after", "before",
}

BILINGUAL_ARRAY_KEYS = (
    "aligned_paragraphs",
    "bilingual_pairs",
    "translations",
    "paragraphs",
    "segments",
    "pairs",
    "translated_paragraphs",
    "items",
    "blocks",
)
PARA_ID_KEYS = ("para_id", "id", "segment_id", "paragraph_id", "pid")
TARGET_TEXT_KEYS = ("translated_text", "target_text", "target", "translation", "zh", "chinese", "cn", "output")
SINGLE_TEXT_KEYS = ("translated_text", "full_translation", "translation", "target_text", "content")

# Exact rational SI unit table: unit_norm -> (family, exact Fraction multiplier to base unit)
SI_UNITS: dict[str, tuple[str, Fraction]] = {
    # Mass (base: g)
    "pg": ("mass", Fraction(1, 10**12)),
    "ng": ("mass", Fraction(1, 10**9)),
    "ug": ("mass", Fraction(1, 10**6)),
    "mg": ("mass", Fraction(1, 1000)),
    "g": ("mass", Fraction(1, 1)),
    "kg": ("mass", Fraction(1000, 1)),
    # Volume (base: L)
    "nl": ("volume", Fraction(1, 10**9)),
    "ul": ("volume", Fraction(1, 10**6)),
    "ml": ("volume", Fraction(1, 1000)),
    "l": ("volume", Fraction(1, 1)),
    # Length (base: m)
    "nm": ("length", Fraction(1, 10**9)),
    "um": ("length", Fraction(1, 10**6)),
    "mm": ("length", Fraction(1, 1000)),
    "cm": ("length", Fraction(1, 100)),
    "m": ("length", Fraction(1, 1)),
    "km": ("length", Fraction(1000, 1)),
    # Time (base: s)
    "us": ("time", Fraction(1, 10**6)),
    "ms": ("time", Fraction(1, 1000)),
    "s": ("time", Fraction(1, 1)),
    "sec": ("time", Fraction(1, 1)),
    "min": ("time", Fraction(60, 1)),
    "h": ("time", Fraction(3600, 1)),
    "hr": ("time", Fraction(3600, 1)),
    # Voltage (base: V)
    "uv": ("voltage", Fraction(1, 10**6)),
    "mv": ("voltage", Fraction(1, 1000)),
    "v": ("voltage", Fraction(1, 1)),
    "kv": ("voltage", Fraction(1000, 1)),
    # Current (base: A)
    "ua": ("current", Fraction(1, 10**6)),
    "ma": ("current", Fraction(1, 1000)),
    "a": ("current", Fraction(1, 1)),
    # Power (base: W)
    "uw": ("power", Fraction(1, 10**6)),
    "mw": ("power", Fraction(1, 1000)),
    "w": ("power", Fraction(1, 1)),
    "kw": ("power", Fraction(1000, 1)),
    # Pressure (base: Pa)
    "pa": ("pressure", Fraction(1, 1)),
    "kpa": ("pressure", Fraction(1000, 1)),
    "mpa": ("pressure", Fraction(10**6, 1)),
    "gpa": ("pressure", Fraction(10**9, 1)),
    # Energy (base: J)
    "j": ("energy", Fraction(1, 1)),
    "kj": ("energy", Fraction(1000, 1)),
    "mj": ("energy", Fraction(10**6, 1)),
    # Amount (base: mol)
    "nmol": ("amount", Fraction(1, 10**9)),
    "umol": ("amount", Fraction(1, 10**6)),
    "mmol": ("amount", Fraction(1, 1000)),
    "mol": ("amount", Fraction(1, 1)),
    # Concentration (base: M)
    "nm_conc": ("concentration", Fraction(1, 10**9)),
    "um_conc": ("concentration", Fraction(1, 10**6)),
    "mm_conc": ("concentration", Fraction(1, 1000)),
    "m_conc": ("concentration", Fraction(1, 1)),
    # Percentage
    "%": ("percent", Fraction(1, 1)),
}

QTY_SCAN_RE = re.compile(
    r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)\s*"
    r"(pg|ng|ug|µg|μg|mg|kg|g|nL|nl|uL|µL|μL|ul|mL|ml|L|nm|um|µm|μm|mm|cm|km|m|us|µs|μs|ms|min|hr|h|sec|s|uV|µV|μV|mV|kV|V|uA|µA|μA|mA|A|uW|µW|μW|mW|kW|W|kPa|MPa|GPa|Pa|kJ|MJ|J|nmol|umol|µmol|μmol|mmol|mol|nM|uM|µM|μM|mM|M|°C|℃|K|%)"
    r"(\s*cm\^?-?\d)?(?![A-Za-z0-9_])"
)

KELVIN_OFFSET = Fraction(5463, 20)  # exact 273.15


def _normalize_unit_key(raw_unit: str, compound_suffix: str = "") -> tuple[str, str]:
    """Normalize a raw unit string into (canonical_display, lookup_key)."""
    u = raw_unit.strip().replace("\u00b5", "u").replace("\u03bc", "u").replace("℃", "°C")
    suf = re.sub(r"\s+", " ", compound_suffix.strip()) if compound_suffix else ""
    if suf:
        disp = f"{u} {suf}"
        return disp, f"compound:{disp.lower()}"
    if u in ("nM", "uM", "mM", "M"):
        return u, f"{u.lower()}_conc"
    if u in ("°C", "K"):
        return u, u
    return u, u.lower()


def quantity_to_base(val_str: str, raw_unit: str, compound_suffix: str = "") -> dict[str, Any]:
    """Convert numeric value + unit into exact Fraction representation in base SI unit."""
    clean_val = val_str.replace("−", "-").replace("–", "-").strip()
    frac = Fraction(clean_val)
    disp_unit, key = _normalize_unit_key(raw_unit, compound_suffix)
    if key == "°C":
        return {
            "raw": f"{clean_val} {disp_unit}".strip(),
            "value": frac,
            "unit": disp_unit,
            "unit_key": key,
            "family": "temperature",
            "base_value": frac + KELVIN_OFFSET,
        }
    if key == "K":
        return {
            "raw": f"{clean_val} {disp_unit}".strip(),
            "value": frac,
            "unit": disp_unit,
            "unit_key": key,
            "family": "temperature",
            "base_value": frac,
        }
    if key in SI_UNITS:
        fam, factor = SI_UNITS[key]
        return {
            "raw": f"{clean_val} {disp_unit}".strip(),
            "value": frac,
            "unit": disp_unit,
            "unit_key": key,
            "family": fam,
            "base_value": frac * factor,
        }
    return {
        "raw": f"{clean_val} {disp_unit}".strip(),
        "value": frac,
        "unit": disp_unit,
        "unit_key": key,
        "family": key,
        "base_value": frac,
    }


def extract_quantities(text: str) -> list[dict[str, Any]]:
    """Extract all numeric quantities with SI units or % from text using exact Fractions."""
    out: list[dict[str, Any]] = []
    norm = text.replace("−", "-").replace("–", "-")
    for m in QTY_SCAN_RE.finditer(norm):
        val_s, unit_s, suf_s = m.group(1), m.group(2), m.group(3) or ""
        try:
            out.append(quantity_to_base(val_s, unit_s, suf_s))
        except Exception:
            continue
    return out


def compare_quantity_to_targets(src_q: dict[str, Any], tgt_qs: list[dict[str, Any]]) -> str:
    """Classify source quantity against target quantities: 'exact' | 'unit_conversion_review' | 'mismatch'."""
    for tq in tgt_qs:
        if tq["unit_key"] == src_q["unit_key"] and tq["value"] == src_q["value"]:
            return "exact"
    for tq in tgt_qs:
        if tq["family"] == src_q["family"] and tq["base_value"] == src_q["base_value"]:
            return "unit_conversion_review"
    return "mismatch"


def match_quantities_consumptively(
    src_qs: list[dict[str, Any]], tgt_qs: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], str, dict[str, Any] | None]]:
    """Match each source quantity to one unused target, preferring exact over SI-equivalent.

    V4 searched the whole target list independently for every source item; consequently two
    source occurrences of ``5 mg`` could both consume one target ``5 mg``.  Two-pass matching
    preserves the V4 equivalence policy while making occurrence cardinality observable.
    """
    unused = set(range(len(tgt_qs)))
    verdicts: list[tuple[dict[str, Any], str, dict[str, Any] | None]] = [
        (sq, "pending", None) for sq in src_qs
    ]
    for mode in ("exact", "unit_conversion_review"):
        for idx, (sq, verdict, _) in enumerate(verdicts):
            if verdict != "pending":
                continue
            for tidx in sorted(unused):
                tq = tgt_qs[tidx]
                is_match = (
                    tq["unit_key"] == sq["unit_key"] and tq["value"] == sq["value"]
                    if mode == "exact"
                    else tq["family"] == sq["family"] and tq["base_value"] == sq["base_value"]
                )
                if is_match:
                    verdicts[idx] = (sq, mode, tq)
                    unused.remove(tidx)
                    break
    return [(sq, "mismatch" if verdict == "pending" else verdict, tq) for sq, verdict, tq in verdicts]


# Group binding extraction for cross-group swap detection
GROUP_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:Group|Cohort|Sample|Condition|Arm|Batch|Set|Treatment)\s+([A-Z]|\d+|[IVX]+)\b", re.IGNORECASE), "EN_LABELED"),
    (re.compile(r"\b(Control|Treated|Vehicle|Placebo|Wild[- ]?type|Mutant)\b", re.IGNORECASE), "EN_NAMED"),
    (re.compile(r"([A-Z]|\d+|[甲乙丙丁])\s*(?:组|队列|样品|样本|条件|批次)"), "ZH_SUFFIX"),
    (re.compile(r"(?:第\s*)?(?:组|队列|样品|样本|条件|批次)\s*([A-Z]|\d+)"), "ZH_PREFIX"),
    (re.compile(r"(对照组|空白组|实验组|处理组|给药组|野生型|突变型|突变体)"), "ZH_NAMED"),
]
ZH_LETTER_MAP = {"甲": "A", "乙": "B", "丙": "C", "丁": "D"}
NAMED_GROUP_MAP = {
    "control": "CONTROL",
    "对照组": "CONTROL",
    "空白组": "CONTROL",
    "treated": "TREATED",
    "实验组": "TREATED",
    "处理组": "TREATED",
    "给药组": "TREATED",
    "vehicle": "VEHICLE",
    "placebo": "PLACEBO",
    "wild-type": "WT",
    "wild type": "WT",
    "wildtype": "WT",
    "野生型": "WT",
    "mutant": "MUTANT",
    "突变型": "MUTANT",
    "突变体": "MUTANT",
}
FIRST_NUM_RE = re.compile(
    r"([+-]?\d+(?:\.\d+)?)\s*"
    r"(nmol|umol|µmol|μmol|mmol|mol|kPa|MPa|GPa|Pa|mL|ml|nL|nl|uL|µL|μL|ul|L|"
    r"pg|ng|ug|µg|μg|mg|kg|g|nm|um|µm|μm|mm|cm|km|min|ms|us|µs|μs|sec|hr|h|s|m|"
    r"uV|µV|μV|mV|kV|V|uA|µA|μA|mA|A|uW|µW|μW|mW|kW|W|kJ|MJ|J|"
    r"nM|uM|µM|μM|mM|M|°C|℃|K|%)?(?![A-Za-z0-9_])"
)


def _extract_group_bindings(text: str) -> dict[str, dict[str, Any]]:
    """Extract canonical group label -> first associated numeric value in the same clause."""
    norm = text.replace("−", "-").replace("–", "-")
    mentions: list[tuple[int, int, str, str]] = []
    for pat, kind in GROUP_PATTERNS:
        for m in pat.finditer(norm):
            raw_lbl = m.group(1).strip()
            if kind in ("EN_NAMED", "ZH_NAMED"):
                canon = NAMED_GROUP_MAP.get(raw_lbl.lower(), raw_lbl.upper())
            else:
                mapped = ZH_LETTER_MAP.get(raw_lbl, raw_lbl.upper())
                canon = f"GROUP:{mapped}"
            mentions.append((m.start(), m.end(), canon, m.group(0)))

    mentions.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    filtered: list[tuple[int, int, str, str]] = []
    for item in mentions:
        if filtered and item[0] < filtered[-1][1]:
            continue
        filtered.append(item)

    bindings: dict[str, dict[str, Any]] = {}
    for idx, (st, en, canon, raw_grp) in enumerate(filtered):
        next_st = filtered[idx + 1][0] if idx + 1 < len(filtered) else len(norm)
        window = norm[en : min(next_st, en + 65)]
        cut = re.search(r"[。！？!?;\n]", window)
        if cut:
            window = window[: cut.start()]
        nm = FIRST_NUM_RE.search(window)
        if nm:
            val_s = nm.group(1)
            unit_s = nm.group(2) or ""
            try:
                q = quantity_to_base(val_s, unit_s) if unit_s else {"base_value": Fraction(val_s), "family": "dim", "raw": val_s}
                if canon not in bindings:
                    bindings[canon] = {"label": raw_grp, "raw_val": q["raw"], "base_value": q["base_value"], "family": q["family"]}
            except Exception:
                continue
    return bindings


def detect_cross_group_swaps(source_text: str, target_text: str) -> list[dict[str, Any]]:
    """Detect cross-group numeric swaps (e.g. Group A: 12.4%, Group B: 8.1% -> A组 8.1%, B组 12.4%)."""
    src_b = _extract_group_bindings(source_text)
    tgt_b = _extract_group_bindings(target_text)
    common = [g for g in src_b if g in tgt_b]
    if len(common) < 2:
        return []

    mismatched = [
        g for g in common
        if not (src_b[g]["family"] == tgt_b[g]["family"] and src_b[g]["base_value"] == tgt_b[g]["base_value"])
    ]
    if not mismatched:
        return []

    src_vals = {src_b[g]["base_value"] for g in common}
    swapped_evidence = [g for g in mismatched if tgt_b[g]["base_value"] in src_vals]
    if swapped_evidence:
        summary = "; ".join(f"{g}: src={src_b[g]['raw_val']} vs tgt={tgt_b[g]['raw_val']}" for g in mismatched)
        return [
            {
                "severity": "HARD_ERROR",
                "type": "cross_group_number_swap",
                "detail": f"Cross-group numeric swap detected ({summary})",
            }
        ]
    return []


def protect_text(text: str) -> tuple[str, dict[str, str]]:
    """Replace math, code, URLs, citations, refs, and numbers with collision-free placeholders."""
    mapping: dict[str, str] = {}
    out = text

    def sub_kind(pattern: re.Pattern[str], prefix: str, s: str) -> str:
        idx = 1

        def repl(m: re.Match[str]) -> str:
            nonlocal idx
            raw = m.group(0)
            while True:
                tok = f"[[{prefix}_{idx}]]"
                idx += 1
                if tok not in s and tok not in mapping:
                    mapping[tok] = raw
                    return tok

        return pattern.sub(repl, s)

    out = sub_kind(CODE_RE, "CODE", out)
    out = sub_kind(MATH_RE, "MATH", out)
    out = sub_kind(URL_RE, "URL", out)
    out = sub_kind(CITE_RE, "CITE", out)
    out = sub_kind(REF_RE, "REF", out)
    out = sub_kind(NUM_UNIT_RE, "NUM", out)
    return out, mapping


def _make_paragraph_record(
    idx: int,
    text: str,
    page: int,
    section: str,
    block_type: str,
    char_start: int,
    char_end: int,
    extra_anchor: str | None = None,
) -> dict[str, Any]:
    s = text.strip()
    pid = f"P{idx:03d}"
    protected, tokens = protect_text(s)
    cont = bool(block_type == "body" and s and s[-1] not in ".!?;:。！？；：" and len(s) > 40)
    rec: dict[str, Any] = {
        "para_id": pid,
        "page": page,
        "section": section,
        "block_type": block_type,
        "char_start": char_start,
        "char_end": char_end,
        "source_text": s,
        "protected_text": protected,
        "protected_tokens": tokens,
        "continuation_hint": cont,
    }
    if extra_anchor:
        rec["source_anchor"] = extra_anchor
    return rec


def _infer_block_type(text: str, current_section: str) -> tuple[str, str]:
    s = text.strip()
    if s.startswith("#"):
        sec = s.lstrip("#").strip()
        btype = "title" if s.startswith("# ") and current_section == "Document" else "heading"
        return btype, sec
    if re.match(r"^(?:Fig(?:ure)?\.?|Table|Scheme|图|表)\s*[S]?\d+", s, re.IGNORECASE):
        return "caption", current_section
    if s.startswith("|") and "\n|" in s:
        return "table", current_section
    if current_section.lower() in ("abstract", "摘要"):
        return "abstract", current_section
    return "body", current_section


def segment_text(raw: str, source_name: str = "input", source_format: str = "markdown") -> dict[str, Any]:
    """Segment Markdown or plain text with deterministic para_id and character offsets."""
    norm = raw.replace("\r\n", "\n")
    section = "Document"
    page = 1
    paragraphs: list[dict[str, Any]] = []
    warnings: list[str] = []
    idx = 0

    for m in re.finditer(r"(?:[^\n]|\n(?!\s*\n))+", norm):
        raw_chunk = m.group(0)
        start, end = m.start(), m.end()
        if "\f" in raw_chunk:
            parts = raw_chunk.split("\f")
            local_pos = start
            for p_i, part in enumerate(parts):
                if p_i > 0:
                    page += 1
                    local_pos += 1
                s = part.strip()
                if s:
                    btype, section = _infer_block_type(s, section)
                    idx += 1
                    paragraphs.append(_make_paragraph_record(idx, s, page, section, btype, local_pos, local_pos + len(part)))
                local_pos += len(part)
            continue

        s = raw_chunk.strip()
        if not s:
            continue
        btype, section = _infer_block_type(s, section)
        idx += 1
        paragraphs.append(_make_paragraph_record(idx, s, page, section, btype, start, end))

    if CID_RE.search(norm):
        warnings.append("Source contains (cid:N) garbled tokens; verify original PDF before translating.")

    return {
        "schema_version": "reading-academic-translator/segments-v4",
        "source_file": source_name,
        "source_format": source_format,
        "paragraph_count": len(paragraphs),
        "warnings": warnings,
        "paragraphs": paragraphs,
    }


def segment_json_object(obj: Any, source_name: str = "input.json") -> dict[str, Any]:
    """Schema-adaptive JSON segmenter supporting list, paragraphs, blocks, sections, and pages."""
    items: list[tuple[str, int, str, str, str | None]] = []

    def add_item(txt: Any, page: int = 1, section: str = "Document", btype: str = "body", anchor: str | None = None) -> None:
        s = str(txt or "").strip()
        if s:
            items.append((s, page, section, btype, anchor))

    if isinstance(obj, list):
        for i, el in enumerate(obj, start=1):
            if isinstance(el, str):
                add_item(el, anchor=f"item_{i}")
            elif isinstance(el, dict):
                txt = el.get("source_text") or el.get("text") or el.get("content") or el.get("paragraph")
                add_item(
                    txt,
                    page=int(el.get("page", 1) or 1),
                    section=str(el.get("section", "Document") or "Document"),
                    btype=str(el.get("block_type") or el.get("type") or "body"),
                    anchor=str(el.get("para_id") or el.get("block_id") or f"item_{i}"),
                )
    elif isinstance(obj, dict):
        if obj.get("title") and not isinstance(obj.get("blocks"), list):
            add_item(obj["title"], page=1, section="Title", btype="title", anchor="title")
        if obj.get("abstract") and not isinstance(obj.get("blocks"), list):
            add_item(obj["abstract"], page=1, section="Abstract", btype="abstract", anchor="abstract")

        if isinstance(obj.get("paragraphs"), list):
            for i, p in enumerate(obj["paragraphs"], start=1):
                if isinstance(p, str):
                    add_item(p, anchor=f"para_{i}")
                elif isinstance(p, dict):
                    txt = p.get("source_text") or p.get("text") or p.get("content")
                    add_item(
                        txt,
                        page=int(p.get("page", 1) or 1),
                        section=str(p.get("section", "Document") or "Document"),
                        btype=str(p.get("block_type") or p.get("type") or "body"),
                        anchor=str(p.get("para_id") or p.get("id") or f"para_{i}"),
                    )
        elif isinstance(obj.get("blocks"), list):
            cur_sec = "Document"
            for i, b in enumerate(obj["blocks"], start=1):
                if not isinstance(b, dict):
                    continue
                txt = str(b.get("text") or b.get("source_text") or b.get("content") or "").strip()
                bt = str(b.get("type") or b.get("block_type") or "body")
                if bt == "heading" and txt:
                    cur_sec = txt
                add_item(
                    txt,
                    page=int(b.get("page", 1) or 1),
                    section=str(b.get("section") or cur_sec),
                    btype="body" if bt == "paragraph" else bt,
                    anchor=str(b.get("block_id") or b.get("id") or f"blk_{i}"),
                )
        elif isinstance(obj.get("sections"), list):
            for s_i, sec in enumerate(obj["sections"], start=1):
                if not isinstance(sec, dict):
                    continue
                stitle = str(sec.get("title") or sec.get("heading") or f"Section {s_i}").strip()
                spage = int(sec.get("page", 1) or 1)
                if stitle:
                    add_item(stitle, page=spage, section=stitle, btype="heading", anchor=f"sec_{s_i}_title")
                if isinstance(sec.get("paragraphs"), list):
                    for p_i, p in enumerate(sec["paragraphs"], start=1):
                        ptxt = p if isinstance(p, str) else (p.get("text") or p.get("source_text") or p.get("content") if isinstance(p, dict) else "")
                        add_item(ptxt, page=spage, section=stitle, btype="body", anchor=f"sec_{s_i}_p{p_i}")
                elif isinstance(sec.get("text") or sec.get("content"), str):
                    for p_i, chunk in enumerate(re.split(r"\n\s*\n", str(sec.get("text") or sec.get("content"))), start=1):
                        add_item(chunk, page=spage, section=stitle, btype="body", anchor=f"sec_{s_i}_p{p_i}")
        elif isinstance(obj.get("pages"), list):
            for pg in obj["pages"]:
                if not isinstance(pg, dict):
                    continue
                pno = int(pg.get("page", 1) or 1)
                if isinstance(pg.get("text"), str):
                    for p_i, chunk in enumerate(re.split(r"\n\s*\n", pg["text"]), start=1):
                        add_item(chunk, page=pno, section="Document", btype="body", anchor=f"p{pno}_p{p_i}")
        elif isinstance(obj.get("text") or obj.get("content"), str):
            return segment_text(str(obj.get("text") or obj.get("content")), source_name=source_name, source_format="json_text")

    paragraphs: list[dict[str, Any]] = []
    offset = 0
    for idx, (s, page, section, btype, anchor) in enumerate(items, start=1):
        paragraphs.append(_make_paragraph_record(idx, s, page, section, btype, offset, offset + len(s), extra_anchor=anchor))
        offset += len(s) + 2

    return {
        "schema_version": "reading-academic-translator/segments-v4",
        "source_file": source_name,
        "source_format": "json",
        "paragraph_count": len(paragraphs),
        "warnings": [] if paragraphs else ["No extractable text segments found in JSON input."],
        "paragraphs": paragraphs,
    }


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def segment_jats_xml(xml_str: str, source_name: str = "article.xml") -> dict[str, Any]:
    """Segment JATS XML academic articles preserving titles, abstracts, sections, and captions."""
    root = ET.fromstring(xml_str)
    items: list[tuple[str, str, str, str]] = []

    def elem_text(el: ET.Element) -> str:
        return re.sub(r"\s+", " ", "".join(el.itertext())).strip()

    for el in root.iter():
        tag = _strip_ns(el.tag).lower()
        if tag == "article-title":
            t = elem_text(el)
            if t:
                items.append((t, "Title", "title", "article-title"))

    for ab in root.iter():
        if _strip_ns(ab.tag).lower() == "abstract":
            ps = [c for c in ab.iter() if _strip_ns(c.tag).lower() == "p"]
            if ps:
                for i, p in enumerate(ps, start=1):
                    t = elem_text(p)
                    if t:
                        items.append((t, "Abstract", "abstract", f"abstract_p{i}"))
            else:
                t = elem_text(ab)
                if t:
                    items.append((t, "Abstract", "abstract", "abstract"))

    sec_counter = 0
    for body in root.iter():
        if _strip_ns(body.tag).lower() != "body":
            continue
        for sec in body.iter():
            stag = _strip_ns(sec.tag).lower()
            if stag == "sec":
                sec_counter += 1
                sec_title = f"Section {sec_counter}"
                for child in list(sec):
                    ctag = _strip_ns(child.tag).lower()
                    if ctag == "title":
                        t = elem_text(child)
                        if t:
                            sec_title = t
                            items.append((t, sec_title, "heading", f"sec{sec_counter}_title"))
                    elif ctag == "p":
                        t = elem_text(child)
                        if t:
                            items.append((t, sec_title, "body", f"sec{sec_counter}_p"))
                    elif ctag in ("fig", "table-wrap"):
                        lbl = ""
                        cap = ""
                        for sub in list(child):
                            subtag = _strip_ns(sub.tag).lower()
                            if subtag == "label":
                                lbl = elem_text(sub)
                            elif subtag == "caption":
                                cap = elem_text(sub)
                        full_cap = f"{lbl} {cap}".strip() if lbl and cap and not cap.startswith(lbl) else (cap or lbl)
                        if full_cap:
                            items.append((full_cap, sec_title, "caption", f"sec{sec_counter}_{ctag}"))

    paragraphs: list[dict[str, Any]] = []
    offset = 0
    for idx, (s, sec, btype, anchor) in enumerate(items, start=1):
        paragraphs.append(_make_paragraph_record(idx, s, 1, sec, btype, offset, offset + len(s), extra_anchor=anchor))
        offset += len(s) + 2

    return {
        "schema_version": "reading-academic-translator/segments-v4",
        "source_file": source_name,
        "source_format": "jats_xml",
        "paragraph_count": len(paragraphs),
        "warnings": [] if paragraphs else ["JATS XML parsed 0 segments."],
        "paragraphs": paragraphs,
    }


def segment_pdf_file(path: Path) -> dict[str, Any]:
    """Extract and segment PDF using fitz (PyMuPDF) or pdftotext fallback."""
    warnings: list[str] = []
    paragraphs: list[dict[str, Any]] = []
    offset = 0
    idx = 0

    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        if doc.is_encrypted and not doc.authenticate(""):
            return {
                "schema_version": "reading-academic-translator/segments-v4",
                "source_file": path.name,
                "source_format": "pdf",
                "paragraph_count": 0,
                "warnings": ["PDF is encrypted and cannot be read without password."],
                "paragraphs": [],
            }
        section = "Document"
        for pno, page in enumerate(doc, start=1):
            blks = sorted(page.get_text("blocks") or [], key=lambda b: (round(float(b[1]), 1), round(float(b[0]), 1)))
            page_chars = 0
            for b_i, rb in enumerate(blks, start=1):
                if len(rb) < 5:
                    continue
                txt = re.sub(r"([A-Za-z]{2,})-\n([a-z]{2,})", r"\1\2", str(rb[4]).strip())
                if not txt:
                    continue
                page_chars += len(txt)
                btype, section = _infer_block_type(txt, section)
                idx += 1
                paragraphs.append(
                    _make_paragraph_record(idx, txt, pno, section, btype, offset, offset + len(txt), extra_anchor=f"p{pno}_b{b_i}")
                )
                offset += len(txt) + 2
            if page_chars < 40:
                warnings.append(f"Page {pno} has <40 native characters (possible scanned page); OCR or visual inspection required.")
        return {
            "schema_version": "reading-academic-translator/segments-v4",
            "source_file": path.name,
            "source_format": "pdf_pymupdf",
            "paragraph_count": len(paragraphs),
            "warnings": warnings,
            "paragraphs": paragraphs,
        }
    except ImportError:
        pass

    if shutil.which("pdftotext"):
        proc = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, errors="replace")
        res = segment_text(proc.stdout, source_name=path.name, source_format="pdf_pdftotext")
        if res["paragraph_count"] == 0:
            res["warnings"].append("pdftotext extracted 0 paragraphs; PDF may be scanned or image-only.")
        return res

    return {
        "schema_version": "reading-academic-translator/segments-v4",
        "source_file": path.name,
        "source_format": "pdf_unavailable",
        "paragraph_count": 0,
        "warnings": ["Neither fitz (PyMuPDF) nor pdftotext is available to extract PDF text."],
        "paragraphs": [],
    }


def segment_file(path: Path) -> dict[str, Any]:
    """Dispatch input file to the appropriate schema-adaptive segmenter."""
    suf = path.suffix.lower()
    if suf == ".pdf":
        return segment_pdf_file(path)
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    if suf == ".json" or raw.lstrip().startswith(("{", "[")):
        try:
            return segment_json_object(json.loads(raw), source_name=path.name)
        except Exception:
            pass
    if suf in (".xml", ".nxml") or raw.lstrip().startswith("<article") or raw.lstrip().startswith("<?xml"):
        try:
            return segment_jats_xml(raw, source_name=path.name)
        except Exception:
            pass
    return segment_text(raw, source_name=path.name, source_format="markdown" if suf == ".md" else "text")


def _is_plausible_chem_formula(tok: str) -> bool:
    """Validate candidate chemical formula token (e.g. TiO2, Fe3O4, Pt/C, H2O2) against element symbols."""
    if len(tok) < 3 or tok.isdigit():
        return False
    if not re.search(r"[\d/]", tok):
        return False
    for part in tok.split("/"):
        elems = re.findall(r"[A-Z][a-z]?", part)
        if not elems or not all(e in CHEM_WHITELIST_ELEMENTS for e in elems):
            return False
    return True


def _normalize_glossary_entries(glossary_obj: Any) -> list[dict[str, Any]]:
    if isinstance(glossary_obj, dict):
        if isinstance(glossary_obj.get("entries"), list):
            return [e for e in glossary_obj["entries"] if isinstance(e, dict)]
        if isinstance(glossary_obj.get("glossary"), list):
            return [e for e in glossary_obj["glossary"] if isinstance(e, dict)]
        if isinstance(glossary_obj.get("terms"), list):
            return [e for e in glossary_obj["terms"] if isinstance(e, dict)]
    elif isinstance(glossary_obj, list):
        return [e for e in glossary_obj if isinstance(e, dict)]
    return []


def extract_glossary_candidates(
    seg_doc: dict[str, Any],
    existing_glossary: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Extract acronyms, repeated domain terms, and chemical formulas with lock=true template."""
    entries: dict[str, dict[str, Any]] = {}
    phrase_counts: Counter[str] = Counter()
    phrase_sections: dict[str, set[str]] = {}
    chem_counts: Counter[str] = Counter()
    chem_anchor: dict[str, str] = {}

    for p in seg_doc.get("paragraphs", []):
        txt = p["source_text"]
        pid = p["para_id"]
        sec = str(p.get("section", "Document"))

        for m in ACRONYM_RE.finditer(txt):
            full = re.sub(r"\s+", " ", m.group(1).strip())
            full = re.sub(
                r"^(?:although|though|while|whereas|however|the|a|an|of|for|in|with|using|by|that|this|these|those|and|or)\s+",
                "",
                full,
                flags=re.IGNORECASE,
            ).strip()
            acr = m.group(2).strip()
            key = full.lower()
            if not full or len(full.split()) > 6:
                continue
            if key not in entries:
                entries[key] = {
                    "source": full,
                    "aliases": [acr],
                    "target": "",
                    "lock": True,
                    "preserve_verbatim": False,
                    "priority": "extracted",
                    "first_anchor": pid,
                    "sections_seen": [sec],
                    "count": 1,
                }
            else:
                entries[key]["count"] += 1
                if acr not in entries[key]["aliases"]:
                    entries[key]["aliases"].append(acr)
                if sec not in entries[key]["sections_seen"]:
                    entries[key]["sections_seen"].append(sec)

        for m in re.finditer(r"\b([a-z][a-z\-]+(?:\s+[a-z][a-z\-]+){1,2})\b", txt):
            ph = m.group(1).lower()
            words = ph.split()
            if len(ph) >= 12 and not any(w in GENERIC_FILLERS for w in words):
                phrase_counts[ph] += 1
                phrase_sections.setdefault(ph, set()).add(sec)

        for m in CHEM_FORMULA_RE.finditer(txt):
            tok = m.group(0)
            if _is_plausible_chem_formula(tok):
                chem_counts[tok] += 1
                chem_anchor.setdefault(tok, pid)

    for ph, cnt in phrase_counts.most_common(30):
        if cnt >= 2 and ph not in entries:
            entries[ph] = {
                "source": ph,
                "aliases": [],
                "target": "",
                "lock": True,
                "preserve_verbatim": False,
                "priority": "extracted",
                "first_anchor": "multiple",
                "sections_seen": sorted(phrase_sections.get(ph, set())),
                "count": cnt,
            }

    for formula, cnt in chem_counts.most_common(20):
        key = f"chem:{formula.lower()}"
        if formula.lower() not in entries and key not in entries:
            entries[key] = {
                "source": formula,
                "aliases": [],
                "target": formula,
                "lock": True,
                "preserve_verbatim": True,
                "priority": "extracted_chemical",
                "first_anchor": chem_anchor[formula],
                "sections_seen": [],
                "count": cnt,
            }

    if existing_glossary:
        for ge in _normalize_glossary_entries(existing_glossary):
            src = str(ge.get("source") or ge.get("en") or ge.get("term") or "").strip()
            if not src:
                continue
            key = src.lower()
            tgt = str(ge.get("target") or ge.get("zh") or ge.get("translation") or "").strip()
            entries[key] = {
                "source": src,
                "aliases": list(ge.get("aliases", [])),
                "target": tgt,
                "lock": bool(ge.get("lock", True)),
                "preserve_verbatim": bool(ge.get("preserve_verbatim", False)),
                "priority": "case_provided",
                "first_anchor": str(ge.get("first_anchor", "case_glossary")),
                "sections_seen": list(ge.get("sections_seen", [])),
                "count": int(entries.get(key, {}).get("count", 1)),
            }

    ranked = sorted(
        entries.values(),
        key=lambda x: (0 if x["priority"] == "case_provided" else 1, -x["count"], x["source"].lower()),
    )
    return {"schema_version": "reading-academic-translator/glossary-v4", "entries": ranked}


def build_quality_report(
    seg_doc: dict[str, Any], glossary_doc: dict[str, Any] | list[Any] | None = None
) -> dict[str, Any]:
    """Build a source-only preflight ledger; every item is an anchor, never a draft answer."""
    paragraphs = list(seg_doc.get("paragraphs", []))
    token_counts: Counter[str] = Counter()
    protected_anchors: list[dict[str, Any]] = []
    numeric_anchors: list[dict[str, Any]] = []
    group_anchors: list[dict[str, Any]] = []
    stance_anchors: list[dict[str, Any]] = []

    for p in paragraphs:
        pid, sec = str(p.get("para_id", "")), str(p.get("section", "Document"))
        source = str(p.get("source_text", ""))
        for tok, raw in (p.get("protected_tokens") or {}).items():
            kind = str(tok).split("_", 1)[0].strip("[")
            token_counts[kind] += 1
            item = {"para_id": pid, "section": sec, "token": tok, "source_text": raw}
            protected_anchors.append(item)
            if kind == "NUM":
                numeric_anchors.append(item)
        bindings = _extract_group_bindings(source)
        for group, binding in sorted(bindings.items()):
            group_anchors.append({
                "para_id": pid, "section": sec, "group": group, "label": binding["label"],
                "quantity": binding["raw_val"], "family": binding["family"],
                "base_value_exact": str(binding["base_value"]),
            })
        neg_hits = [m.group(0) for m in NEG_EN_RE.finditer(source)]
        hedge_hits = [m.group(0) for m in HEDGE_EN_RE.finditer(source)]
        if neg_hits or hedge_hits:
            stance_anchors.append({
                "para_id": pid, "section": sec, "negation_cues": neg_hits,
                "hedge_cues": hedge_hits, "source_text": source,
            })

    locked_terms: list[dict[str, Any]] = []
    for entry in _normalize_glossary_entries(glossary_doc):
        source = str(entry.get("source") or entry.get("en") or entry.get("term") or "").strip()
        if not source:
            continue
        occurrences = [
            str(p.get("para_id", "")) for p in paragraphs
            if source.lower() in str(p.get("source_text", "")).lower()
        ]
        locked_terms.append({
            "source": source,
            "aliases": list(entry.get("aliases", [])),
            "target": str(entry.get("target") or entry.get("zh") or "").strip(),
            "lock": bool(entry.get("lock", True)),
            "preserve_verbatim": bool(entry.get("preserve_verbatim", False)),
            "priority": str(entry.get("priority", "extracted")),
            "occurrences": occurrences,
        })

    review: list[dict[str, str]] = [
        {"severity": "ADVISORY_WARN", "type": "source_extraction", "detail": w}
        for w in seg_doc.get("warnings", [])
    ]
    for term in locked_terms:
        if term["lock"] and not term["target"] and not term["preserve_verbatim"]:
            review.append({
                "severity": "ADVISORY_WARN", "type": "glossary_target_unset",
                "detail": f"Choose and lock a target for {term['source']!r} before drafting.",
            })
    continuations = [str(p.get("para_id")) for p in paragraphs if p.get("continuation_hint")]
    if continuations:
        review.append({
            "severity": "ADVISORY_WARN", "type": "continuation_context",
            "detail": f"Carry context across paragraphs without merging IDs: {continuations}",
        })

    block_counts = Counter(str(p.get("block_type", "body")) for p in paragraphs)
    section_counts = Counter(str(p.get("section", "Document")) for p in paragraphs)
    pages = [int(p.get("page", 1) or 1) for p in paragraphs]
    return {
        "schema_version": "reading-academic-translator/preflight-v5",
        "source_file": seg_doc.get("source_file"),
        "source_format": seg_doc.get("source_format"),
        "status": "source_review_required" if review else "ready_for_locked_translation",
        "severity_policy": "Preflight findings are ADVISORY_WARN and never block drafting; verify owns HARD_ERROR.",
        "paragraph_count": len(paragraphs),
        "page_range": [min(pages), max(pages)] if pages else [],
        "sections": dict(section_counts),
        "block_types": dict(block_counts),
        "protected_token_counts": dict(token_counts),
        "protected_anchors": protected_anchors,
        "numeric_anchors": numeric_anchors,
        "cross_group_baseline": group_anchors,
        "negation_hedge_anchors": stance_anchors,
        "locked_terms": locked_terms,
        "review_warnings": review,
        "meaning_check": "NEEDS-LLM",
    }


def _extract_target_text_from_item(item: dict[str, Any], src_hint: str = "") -> str:
    """Adaptively extract translated target text from a bilingual pair dict."""
    for k in TARGET_TEXT_KEYS:
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    # Direction-aware fallback when keys are en/zh or source/text
    if isinstance(item.get("en"), str) and item["en"].strip():
        # If source looks Chinese, en is the target
        if re.search(r"[\u4e00-\u9fff]", src_hint):
            return item["en"].strip()
    for k in ("text", "content"):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _parse_bilingual_markdown_or_text(raw: str, src_pids: list[str]) -> tuple[list[dict[str, Any]], str]:
    """Parse bilingual Markdown table, P001-tagged side-by-side blocks, or plain-text paragraphs."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Strip YAML frontmatter if present
    if text.startswith("---\n"):
        end_fm = text.find("\n---", 4)
        if end_fm != -1:
            text = text[end_fm + 4:]

    # Mode A: Bilingual Markdown pipe table
    lines = text.splitlines()
    table_rows: list[list[str]] = []
    header_cells: list[str] = []
    i = 0
    while i < len(lines) - 1:
        ln = lines[i].strip()
        nxt = lines[i + 1].strip()
        if ln.startswith("|") and ln.endswith("|") and re.match(r"^\|[\s:\-|]+\|$", nxt):
            header_cells = [c.strip().lower() for c in ln.strip("|").split("|")]
            i += 2
            while i < len(lines):
                rln = lines[i].strip()
                if not (rln.startswith("|") and rln.endswith("|")):
                    break
                cells = [c.strip().replace("\\|", "|") for c in rln.strip("|").split("|")]
                if any(cells):
                    table_rows.append(cells)
                i += 1
            continue
        i += 1

    if table_rows and header_cells:
        id_col = next(
            (idx for idx, h in enumerate(header_cells) if any(k in h for k in ("para", "id", "段", "编号"))),
            None,
        )
        tgt_col = next(
            (idx for idx, h in enumerate(header_cells) if any(k in h for k in ("target", "translat", "zh", "译文", "中文", "目标"))),
            None,
        )
        if tgt_col is None:
            tgt_col = len(header_cells) - 1
        items: list[dict[str, Any]] = []
        for r_idx, row in enumerate(table_rows):
            pid = ""
            if id_col is not None and id_col < len(row):
                m_pid = re.search(r"\b(P\d{3,})\b", row[id_col])
                pid = m_pid.group(1) if m_pid else row[id_col].strip("` ")
            if not pid and r_idx < len(src_pids):
                pid = src_pids[r_idx]
            tgt = row[tgt_col] if tgt_col < len(row) else ""
            items.append({"para_id": pid, "translated_text": tgt})
        return items, "markdown_table"

    # Mode B: P001-tagged side-by-side / anchored Markdown blocks
    pid_markers = list(re.finditer(r"(?m)^(?:#{1,6}\s*|\*\*|\[|<!--\s*)?(P\d{3,})(?:\*\*|\]|\s*-->|:)?\b.*$", text))
    if pid_markers:
        items = []
        for idx_m, m in enumerate(pid_markers):
            pid = m.group(1)
            start = m.end()
            end = pid_markers[idx_m + 1].start() if idx_m + 1 < len(pid_markers) else len(text)
            block = text[start:end].strip()
            # Prefer explicit Target/Translation/译文 line or block if present
            tm = re.search(
                r"(?im)^(?:\*\*|-\s*)?(?:target|translation|translated|zh|译文|中文)(?:\*\*)?\s*[:：]\s*([\s\S]+?)(?=\n(?:\*\*|-\s*)?(?:source|original|en|原文|rationale|notes|备注)|\Z)",
                block,
            )
            if tm:
                tgt = tm.group(1).strip()
            else:
                # If two paragraphs exist (source then target), take the last non-empty paragraph
                chunks = [c.strip() for c in re.split(r"\n\s*\n", block) if c.strip()]
                tgt = chunks[-1] if chunks else ""
            items.append({"para_id": pid, "translated_text": tgt})
        return items, "markdown_anchored"

    # Mode C: Plain-text / single-language Markdown sequential paragraph alignment
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text.strip()) if c.strip()]
    items = []
    for c_idx, ch in enumerate(chunks):
        pid = src_pids[c_idx] if c_idx < len(src_pids) else f"P{c_idx + 1:03d}"
        items.append({"para_id": pid, "translated_text": ch})
    return items, "plain_text"


def load_target_document(
    target_or_path: dict[str, Any] | list[Any] | str | Path,
    seg_doc: dict[str, Any],
) -> tuple[list[dict[str, Any]], str, str, dict[str, Any] | None]:
    """Adaptively load target translation from result.json, bilingual MD table, or plain text.

    Returns: (normalized_items, target_mode, detected_key, embedded_glossary_or_None)
    """
    src_paras_list = seg_doc.get("paragraphs") or []
    src_pids = [str(p["para_id"]) for p in src_paras_list]
    src_text_map = {str(p["para_id"]): str(p.get("source_text", "")) for p in src_paras_list}

    parsed_obj: Any = None
    raw_text: str | None = None

    if isinstance(target_or_path, (dict, list)):
        parsed_obj = target_or_path
    elif isinstance(target_or_path, Path):
        raw_text = target_or_path.read_text(encoding="utf-8-sig", errors="replace")
        if target_or_path.suffix.lower() == ".json" or raw_text.lstrip().startswith(("{", "[")):
            try:
                parsed_obj = json.loads(raw_text)
            except Exception:
                parsed_obj = None
    else:
        raw_text = str(target_or_path)
        if raw_text.lstrip().startswith(("{", "[")):
            try:
                parsed_obj = json.loads(raw_text)
            except Exception:
                parsed_obj = None

    if parsed_obj is not None:
        embedded_glossary: dict[str, Any] | None = None
        arr: list[Any] | None = None
        det_key = "root_list"

        if isinstance(parsed_obj, list):
            arr = parsed_obj
        elif isinstance(parsed_obj, dict):
            # Extract embedded locked glossary if present
            if parsed_obj.get("glossary"):
                g_entries = _normalize_glossary_entries(parsed_obj["glossary"])
                if any(str(e.get("target") or e.get("zh") or "").strip() for e in g_entries):
                    embedded_glossary = {"entries": g_entries}

            for k in BILINGUAL_ARRAY_KEYS:
                if isinstance(parsed_obj.get(k), list):
                    arr = parsed_obj[k]
                    det_key = k
                    break

            if arr is None:
                for sk in SINGLE_TEXT_KEYS:
                    if isinstance(parsed_obj.get(sk), str) and parsed_obj[sk].strip():
                        items, _ = _parse_bilingual_markdown_or_text(parsed_obj[sk], src_pids)
                        return items, "json_text", sk, embedded_glossary

        if arr is not None:
            items: list[dict[str, Any]] = []
            for idx, entry in enumerate(arr):
                if isinstance(entry, str):
                    pid = src_pids[idx] if idx < len(src_pids) else f"P{idx + 1:03d}"
                    items.append({"para_id": pid, "translated_text": entry.strip()})
                elif isinstance(entry, dict):
                    pid = ""
                    for pk in PARA_ID_KEYS:
                        if entry.get(pk) is not None and str(entry[pk]).strip():
                            pid = str(entry[pk]).strip()
                            break
                    if not pid:
                        pid = src_pids[idx] if idx < len(src_pids) else f"P{idx + 1:03d}"
                    src_hint = str(entry.get("source_text") or entry.get("source") or src_text_map.get(pid, ""))
                    tgt = _extract_target_text_from_item(entry, src_hint=src_hint)
                    items.append({"para_id": pid, "translated_text": tgt})
            return items, "json", det_key, embedded_glossary

    assert raw_text is not None
    items, md_mode = _parse_bilingual_markdown_or_text(raw_text, src_pids)
    return items, md_mode, md_mode, None


def _is_mostly_protected_or_nonprose(sp: dict[str, Any]) -> bool:
    """Return True if a paragraph is purely formulas/code/URLs/citations/numbers so verbatim copy is expected."""
    protected = str(sp.get("protected_text", sp.get("source_text", "")))
    stripped = re.sub(r"\[\[(?:MATH|CODE|URL|CITE|REF|NUM)_\d+\]\]", "", protected)
    alpha_chars = re.findall(r"[A-Za-z\u4e00-\u9fff]", stripped)
    return len(alpha_chars) < 15


def verify_translation(
    seg_doc: dict[str, Any],
    trans_doc: dict[str, Any] | list[Any] | str | Path,
    glossary_doc: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Audit translation (result.json, bilingual MD table, or plain text) with calibrated 2-tier severity.

    - HARD_ERROR (rc=1): paragraph count/ID mismatch, empty/untranslated copy, true numeric mismatch,
      cross-group A/B number swap, dropped MATH/CITE/URL/CODE placeholder, locked glossary drift.
    - REVIEW_WARN (rc=0 default, rc=2 under --strict): exact Fraction SI unit equivalence
      (5 mg <-> 0.005 g, 25 °C <-> 298.15 K), negation polarity / hedge phrasing nuance, ref check.
    """
    src_paras = {p["para_id"]: p for p in seg_doc.get("paragraphs", [])}
    tgt_list, target_mode, detected_key, embedded_glossary = load_target_document(trans_doc, seg_doc)

    tgt_map: dict[str, dict[str, Any]] = {}
    dup_ids: list[str] = []
    for item in tgt_list:
        if not isinstance(item, dict):
            continue
        pid = item.get("para_id")
        if pid in tgt_map:
            dup_ids.append(str(pid))
        if pid:
            tgt_map[str(pid)] = item

    missing_ids = [pid for pid in src_paras if pid not in tgt_map]
    extra_ids = [pid for pid in tgt_map if pid not in src_paras]

    errors: list[str] = []
    checklist: list[dict[str, Any]] = []
    unit_conversion_review: list[dict[str, Any]] = []

    if missing_ids:
        errors.append(f"Missing translated paragraphs: {missing_ids}")
    if dup_ids:
        errors.append(f"Duplicate paragraph IDs: {dup_ids}")
    if extra_ids:
        errors.append(f"Unexpected extra paragraph IDs: {extra_ids}")

    effective_glossary = glossary_doc if glossary_doc is not None else embedded_glossary
    g_entries = _normalize_glossary_entries(effective_glossary)
    g_checks = 0
    g_hits = 0
    num_checks = 0
    num_hits = 0
    cite_checks = 0
    cite_hits = 0

    for pid, sp in src_paras.items():
        tp = tgt_map.get(pid)
        if not tp:
            continue
        stxt = str(sp["source_text"])
        ttxt = str(tp.get("translated_text", "")).strip()
        sec = str(sp.get("section", "Document"))

        if not ttxt:
            errors.append(f"{pid}: empty translation")
            continue
        if len(stxt) > 40 and stxt.lower() == ttxt.lower() and not _is_mostly_protected_or_nonprose(sp):
            errors.append(f"{pid}: untranslated verbatim copy detected")

        # 1) Protected tokens: MATH, CODE, URL, CITE, REF
        for tok, raw_val in sp.get("protected_tokens", {}).items():
            if tok.startswith("[[CITE_"):
                cite_checks += 1
                if raw_val in ttxt:
                    cite_hits += 1
                else:
                    checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "citation_mismatch", "detail": f"Missing citation {raw_val}"})
            elif tok.startswith("[[MATH_"):
                if raw_val.strip() not in ttxt:
                    checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "math_placeholder_loss", "detail": f"Formula missing or altered: {raw_val}"})
            elif tok.startswith("[[URL_"):
                if raw_val not in ttxt:
                    checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "url_loss", "detail": f"URL/DOI missing: {raw_val}"})
            elif tok.startswith("[[CODE_"):
                if raw_val not in ttxt:
                    checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "code_loss", "detail": f"Code span missing: {raw_val}"})
            elif tok.startswith("[[REF_"):
                ref_num = re.search(r"[S]?\d+(?:\.\d+)?[a-z]?", raw_val)
                if ref_num and ref_num.group(0) not in ttxt:
                    checklist.append({"para_id": pid, "section": sec, "severity": "REVIEW_WARN", "type": "ref_number_missing", "detail": f"Reference number missing for {raw_val}"})
            elif tok.startswith("[[NUM_"):
                if re.match(r"^p\s*[<>=≤≥]", raw_val, re.IGNORECASE):
                    num_checks += 1
                    pval = re.search(r"0?\.\d+", raw_val)
                    if pval and pval.group(0) in ttxt:
                        num_hits += 1
                    else:
                        checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "numeric_mismatch", "detail": f"Missing p-value {raw_val}"})
                elif "±" in raw_val:
                    num_checks += 1
                    nums = re.findall(r"[+-]?\d+(?:\.\d+)?", raw_val)
                    if all(n in ttxt for n in nums):
                        num_hits += 1
                    else:
                        checklist.append({"para_id": pid, "section": sec, "severity": "HARD_ERROR", "type": "numeric_mismatch", "detail": f"Tolerance value altered: {raw_val}"})

        # 2) Exact Fraction SI unit quantity verification (one target per source occurrence)
        src_qs = extract_quantities(stxt)
        tgt_qs = extract_quantities(ttxt)
        for sq, verdict, matched_tq in match_quantities_consumptively(src_qs, tgt_qs):
            num_checks += 1
            if verdict == "exact":
                num_hits += 1
            elif verdict == "unit_conversion_review":
                num_hits += 1
                equiv_tgt = matched_tq["raw"] if matched_tq else ""
                item = {
                    "para_id": pid,
                    "section": sec,
                    "severity": "REVIEW_WARN",
                    "type": "unit_conversion_review",
                    "source_quantity": sq["raw"],
                    "target_quantity": equiv_tgt,
                    "detail": f"Exact SI equivalent unit conversion ({sq['raw']} <-> {equiv_tgt}); verify policy & significant figures.",
                }
                unit_conversion_review.append(item)
                checklist.append(item)
            else:
                checklist.append(
                    {
                        "para_id": pid,
                        "section": sec,
                        "severity": "HARD_ERROR",
                        "type": "numeric_mismatch",
                        "detail": f"Numeric/unit mismatch or omission for '{sq['raw']}'",
                    }
                )

        # 3) Cross-group numeric swap detection
        for swap_item in detect_cross_group_swaps(stxt, ttxt):
            checklist.append({"para_id": pid, "section": sec, **swap_item})

        # 4) Locked glossary consistency across title/abstract/body/captions
        low_src = stxt.lower()
        for ge in g_entries:
            if not ge.get("lock", True):
                continue
            target_term = str(ge.get("target") or ge.get("zh") or "").strip()
            if not target_term:
                continue
            src_term = str(ge.get("source") or ge.get("en") or "").strip()
            aliases = [str(a).strip() for a in ge.get("aliases", []) if str(a).strip()]
            matched_full = bool(src_term and re.search(rf"(?<![A-Za-z0-9]){re.escape(src_term.lower())}(?![A-Za-z0-9])", low_src))
            matched_alias = any(
                re.search(rf"(?<![A-Za-z0-9]){re.escape(a.lower())}(?![A-Za-z0-9])", low_src) for a in aliases
            )
            if matched_full or matched_alias:
                g_checks += 1
                if matched_full:
                    ok = target_term in ttxt
                else:
                    ok = (target_term in ttxt) or any(a in ttxt for a in aliases)
                if ok:
                    g_hits += 1
                else:
                    checklist.append(
                        {
                            "para_id": pid,
                            "section": sec,
                            "severity": "HARD_ERROR",
                            "type": "glossary_drift",
                            "detail": f"Locked term '{src_term}' missing required target '{target_term}' in section '{sec}'",
                        }
                    )

        # 5) Negation polarity drift & hedge inflation -> REVIEW_WARN (rc=0 default, rc=2 under --strict)
        if NEG_EN_RE.search(stxt) and not NEG_ZH_RE.search(ttxt):
            checklist.append(
                {
                    "para_id": pid,
                    "section": sec,
                    "severity": "REVIEW_WARN",
                    "type": "negation_polarity_drift",
                    "detail": "Source contains negation cue; verify negation polarity is preserved in target.",
                }
            )
        if HEDGE_EN_RE.search(stxt) and CERTAINTY_ZH_RE.search(ttxt):
            checklist.append(
                {
                    "para_id": pid,
                    "section": sec,
                    "severity": "REVIEW_WARN",
                    "type": "hedge_inflation",
                    "detail": "Hedged source claim (may/might/suggests) translated with strong certainty wording.",
                }
            )

    hard_errs = list(errors) + [c["detail"] for c in checklist if c["severity"] in ("HARD_ERROR", "ERROR")]
    review_warns = [c for c in checklist if c["severity"] not in ("HARD_ERROR", "ERROR")]

    return {
        "passed": len(hard_errs) == 0,
        "strict_passed": len(hard_errs) == 0 and len(review_warns) == 0,
        "target_mode": target_mode,
        "detected_key": detected_key,
        "bijection_ok": not (missing_ids or dup_ids or extra_ids),
        "hard_error_count": len(hard_errs),
        "review_warn_count": len(review_warns),
        "error_count": len(hard_errs),
        "warning_count": len(review_warns),
        "glossary_consistency_rate": round(g_hits / g_checks, 4) if g_checks else 1.0,
        "numeric_fidelity_rate": round(num_hits / num_checks, 4) if num_checks else 1.0,
        "citation_fidelity_rate": round(cite_hits / cite_checks, 4) if cite_checks else 1.0,
        "hard_errors": hard_errs,
        "review_warnings": review_warns,
        "errors": errors,
        "unit_conversion_review": unit_conversion_review,
        "human_review_checklist": checklist,
    }


def compute_exit_code(report: dict[str, Any], strict: bool = False) -> int:
    """Exit code policy: 1 on HARD_ERROR, 2 on REVIEW_WARN under --strict, 0 when clean (or non-strict with warnings)."""
    if report["error_count"] > 0:
        return 1
    if strict and report["warning_count"] > 0:
        return 2
    return 0


@contextmanager
def _self_test_directory():
    """Use normal mkdir so restricted Windows sandboxes do not inherit mkdtemp-only ACLs."""
    path = Path(tempfile.gettempdir()) / f"reading03_v5_selftest_{os.getpid()}"
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)


def run_self_test() -> int:
    """Adversarial V5 tests for multi-format segmentation, collision-free locks, preflight,
    direct output verification, consumptive quantities, SI warnings, group swaps and exit codes.
    """
    md_sample = (
        "# Abstract\n\n"
        "High-entropy oxides (HEOs) supported on TiO2 with $E = mc^2$ and `calc_rate()` "
        "were evaluated at 5 mg and 25 °C (see doi:10.1038/s41586-024-00001-0) [1, 2].\n\n"
        "Group A reached 12.4% while Group B showed 8.1% (Fig. 1a), and HEOs may suggest improved durability without lowering activity.\n"
    )

    # 1. 1-command segment --out-glossary (plus schema-adaptive JSON & JATS XML)
    with _self_test_directory() as td:
        td_path = Path(td)
        src_md = td_path / "demo.md"
        src_md.write_text(md_sample, encoding="utf-8")
        seg_out = td_path / "segments.json"
        gl_out = td_path / "glossary_template.json"
        segs_md = segment_file(src_md)
        seg_out.write_text(json.dumps(segs_md, ensure_ascii=False), encoding="utf-8")
        gl = extract_glossary_candidates(segs_md)
        gl_out.write_text(json.dumps(gl, ensure_ascii=False), encoding="utf-8")
        assert segs_md["paragraph_count"] == 3 and gl_out.exists()
        assert any(e["source"].lower() == "high-entropy oxides" and e["lock"] is True for e in gl["entries"])
        assert any(e["source"] == "TiO2" and e["preserve_verbatim"] is True for e in gl["entries"])

        p2_tokens = segs_md["paragraphs"][1]["protected_tokens"]
        assert any(k.startswith("[[MATH_") for k in p2_tokens)
        assert any(k.startswith("[[CODE_") for k in p2_tokens)
        assert any(k.startswith("[[URL_") for k in p2_tokens)
        assert any(k.startswith("[[CITE_") for k in p2_tokens)

        # Collision-free placeholder and case-glossary precedence are deterministic.
        collision_text, collision_map = protect_text(r"Literal [[MATH_1]] plus $x_i$")
        assert "Literal [[MATH_1]]" in collision_text and "[[MATH_2]]" in collision_text
        assert collision_map["[[MATH_2]]"] == "$x_i$"
        merged = extract_glossary_candidates(segs_md, {"entries": [{
            "source": "high-entropy oxides", "aliases": ["HEOs"],
            "target": "案例锁定高熵氧化物", "lock": True,
        }]})
        merged_heo = next(e for e in merged["entries"] if e["source"] == "high-entropy oxides")
        assert merged_heo["target"] == "案例锁定高熵氧化物" and merged_heo["priority"] == "case_provided"
        preflight = build_quality_report(segs_md, merged)
        assert len(preflight["cross_group_baseline"]) == 2
        assert preflight["protected_token_counts"]["MATH"] == 1
        assert preflight["negation_hedge_anchors"] and preflight["locked_terms"]
        assert all(x["severity"] == "ADVISORY_WARN" for x in preflight["review_warnings"])
        json.dumps(preflight, ensure_ascii=False)  # exact Fraction baselines must be serializable

        # 2. Direct verify on /app/output/result.json using custom 'bilingual_pairs' + embedded glossary
        result_json_doc = {
            "case_id": "demo-r03-v4",
            "status": "completed",
            "glossary": [
                {"source": "high-entropy oxides", "aliases": ["HEOs"], "target": "高熵氧化物", "lock": True},
                {"source": "TiO2", "aliases": [], "target": "TiO2", "lock": True},
            ],
            "bilingual_pairs": [
                {"id": "P001", "source": "# Abstract", "zh": "摘要"},
                {
                    "id": "P002",
                    "source": segs_md["paragraphs"][1]["source_text"],
                    "zh": "负载于 TiO2 上的高熵氧化物（HEOs）在 $E = mc^2$ 与 `calc_rate()` 条件下于 5 mg 和 25 °C 下评估（见 doi:10.1038/s41586-024-00001-0）[1, 2]。",
                },
                {
                    "id": "P003",
                    "source": segs_md["paragraphs"][2]["source_text"],
                    "zh": "A组达到 12.4%，而B组为 8.1%（图 1a），且高熵氧化物（HEOs）可能提示耐久性改善而未降低活性。",
                },
            ],
        }
        res_path = td_path / "result.json"
        res_path.write_text(json.dumps(result_json_doc, ensure_ascii=False), encoding="utf-8")
        rep_clean = verify_translation(segs_md, res_path)
        assert rep_clean["passed"] and rep_clean["strict_passed"], f"Clean result.json should pass strict: {rep_clean}"
        assert rep_clean["detected_key"] == "bilingual_pairs"
        assert compute_exit_code(rep_clean, strict=True) == 0

        # 2b. Direct verify on a bilingual Markdown table file
        md_table = (
            "| para_id | Source | 译文 |\n"
            "|---|---|---|\n"
            "| P001 | # Abstract | 摘要 |\n"
            "| P002 | ... | 负载于 TiO2 上的高熵氧化物（HEOs）在 $E = mc^2$ 与 `calc_rate()` 条件下于 5 mg 和 25 °C 下评估（见 doi:10.1038/s41586-024-00001-0）[1, 2]。 |\n"
            "| P003 | ... | A组达到 12.4%，而B组为 8.1%（图 1a），且高熵氧化物（HEOs）可能提示耐久性改善而未降低活性。 |\n"
        )
        md_tbl_path = td_path / "bilingual_translation.md"
        md_tbl_path.write_text(md_table, encoding="utf-8")
        locked = {"entries": result_json_doc["glossary"]}
        rep_tbl = verify_translation(segs_md, md_tbl_path, locked)
        assert rep_tbl["passed"] and rep_tbl["strict_passed"] and rep_tbl["target_mode"] == "markdown_table", rep_tbl

    json_blocks = {"blocks": [{"block_id": "p1_b1", "page": 1, "type": "heading", "text": "Introduction"}, {"block_id": "p1_b2", "page": 1, "type": "paragraph", "text": "Catalyst Fe3O4 achieved 1000 nm grain size."}]}
    segs_json = segment_json_object(json_blocks, "doc.json")
    assert segs_json["paragraph_count"] == 2 and segs_json["paragraphs"][1]["section"] == "Introduction"

    jats = "<article><front><article-meta><title-group><article-title>Demo Paper</article-title></title-group><abstract><p>Abstract text.</p></abstract></article-meta></front><body><sec><title>Methods</title><p>Body text.</p><fig><label>Fig. 1</label><caption><p>Caption text.</p></caption></fig></sec></body></article>"
    segs_xml = segment_jats_xml(jats, "demo.xml")
    assert [p["block_type"] for p in segs_xml["paragraphs"]] == ["title", "abstract", "heading", "body", "caption"]

    segs_txt = segment_text("Plain text first paragraph.\n\nSecond paragraph at 120 ms.", "demo.txt", "text")
    assert segs_txt["paragraph_count"] == 2 and segs_txt["paragraphs"][1]["protected_tokens"]
    segs_pages = segment_json_object({"pages": [{"page": 2, "text": "Page two A.\n\nPage two B."}]}, "pages.json")
    assert segs_pages["paragraph_count"] == 2 and all(p["page"] == 2 for p in segs_pages["paragraphs"])

    # 3. Exact Fraction SI unit equivalence (5 mg -> 0.005 g, 25 °C -> 298.15 K) -> REVIEW_WARN (rc=0 default, rc=2 --strict)
    conv_tr = {
        "bilingual_pairs": [
            {"id": "P001", "target": "摘要"},
            {"id": "P002", "target": "负载于 TiO2 上的高熵氧化物（HEOs）在 $E = mc^2$ 与 `calc_rate()` 条件下于 0.005 g 和 298.15 K 下评估（见 doi:10.1038/s41586-024-00001-0）[1, 2]。"},
            {"id": "P003", "target": "A组达到 12.4%，而B组为 8.1%（图 1a），且高熵氧化物（HEOs）可能提示耐久性改善而未降低活性。"},
        ]
    }
    rep_conv = verify_translation(segs_md, conv_tr, locked)
    assert rep_conv["passed"] and len(rep_conv["unit_conversion_review"]) == 2
    assert all(x["severity"] == "REVIEW_WARN" for x in rep_conv["unit_conversion_review"])
    assert compute_exit_code(rep_conv, strict=False) == 0
    assert compute_exit_code(rep_conv, strict=True) == 2

    # Additional exact Fraction SI family checks
    assert compare_quantity_to_targets(extract_quantities("1000 nm")[0], extract_quantities("1 μm")) == "unit_conversion_review"
    assert compare_quantity_to_targets(extract_quantities("120 s")[0], extract_quantities("2 min")) == "unit_conversion_review"
    assert compare_quantity_to_targets(extract_quantities("500 mL")[0], extract_quantities("0.5 L")) == "unit_conversion_review"
    assert compare_quantity_to_targets(extract_quantities("1000 kPa")[0], extract_quantities("1 MPa")) == "unit_conversion_review"
    assert compare_quantity_to_targets(extract_quantities("5 mg")[0], extract_quantities("50 mg")) == "mismatch"
    duplicate_match = match_quantities_consumptively(
        extract_quantities("5 mg and 5 mg"), extract_quantities("5 mg")
    )
    assert [v for _, v, _ in duplicate_match] == ["exact", "mismatch"]
    equivalent_groups = detect_cross_group_swaps(
        "Group A waited 120 ms and Group B waited 3 s.",
        "A组等待 0.12 s，B组等待 0.05 min。",
    )
    assert equivalent_groups == [], f"Exact SI-equivalent group values must not be hard errors: {equivalent_groups}"

    # 4. Hard numeric mismatch (5 mg -> 50 mg) + Cross-group A/B swap + glossary drift + placeholder loss -> HARD_ERROR (rc=1)
    bad_tr = {
        "aligned_paragraphs": [
            {"para_id": "P001", "translated_text": "摘要"},
            {"para_id": "P002", "translated_text": "负载于二氧化钛上的高熵材料于 50 mg 和 25 °C 下评估。"},
            {"para_id": "P003", "translated_text": "A组达到 8.1%，而B组为 12.4%（图 1a），且高熵材料必然证明耐久性改善并降低活性。"},
        ]
    }
    rep_bad = verify_translation(segs_md, bad_tr, locked)
    types = {c["type"] for c in rep_bad["human_review_checklist"]}
    assert not rep_bad["passed"] and compute_exit_code(rep_bad, strict=True) == 1
    assert compute_exit_code(rep_bad, strict=False) == 1
    assert "numeric_mismatch" in types
    assert "cross_group_number_swap" in types
    assert "glossary_drift" in types
    assert "math_placeholder_loss" in types and "citation_mismatch" in types and "url_loss" in types and "code_loss" in types
    assert "negation_polarity_drift" in types and "hedge_inflation" in types

    print("translation_pipeline.py V5 self-test PASSED (multi-format, collision-free locks, preflight, direct verify, consumptive Fraction SI matching, group swaps, exit 0/1/2)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Academic literature translation pipeline (V5) for Reading-03.")
    sub = ap.add_subparsers(dest="cmd")

    p_seg = sub.add_parser("segment", help="Schema-adaptive segmentation (MD/TXT/JSON/JATS XML/PDF) + optional 1-command glossary export")
    p_seg.add_argument("--input", required=True, help="Source document path")
    p_seg.add_argument("--out", required=True, help="Output JSON path for segments")
    p_seg.add_argument("--out-glossary", default=None, help="Optional: also emit initial lock=true glossary template in the same command")
    p_seg.add_argument("--existing-glossary", default=None, help="Optional case/user glossary JSON merged with top precedence when exporting a glossary or quality report")
    p_seg.add_argument("--quality-report", default=None, help="Optional source-only preflight JSON: protected/numeric/group/stance anchors, lock list and nonblocking warnings")

    p_gl = sub.add_parser("glossary-init", help="Standalone glossary extractor (backward-compatible) with lock=true")
    p_gl.add_argument("--segments", required=True, help="Path to segments.json")
    p_gl.add_argument("--existing-glossary", default=None, help="Optional case/user glossary JSON to merge with top precedence")
    p_gl.add_argument("--out", required=True, help="Output JSON path for glossary template")

    p_ver = sub.add_parser("verify", help="Direct-on-output verification of result.json, bilingual MD table, or translated text")
    p_ver.add_argument("--segments", required=True, help="Path to segments.json")
    p_ver.add_argument(
        "--target", "--translated",
        dest="target",
        required=True,
        help="Path to /app/output/result.json, bilingual Markdown table, or translated JSON/text file",
    )
    p_ver.add_argument("--glossary", default=None, help="Optional path to locked glossary JSON (auto-reads embedded glossary from result.json if omitted)")
    p_ver.add_argument("--out", default=None, help="Optional output path for QA report JSON")
    p_ver.add_argument("--strict", action="store_true", help="Exit 2 if any REVIEW_WARN / unit_conversion_review items remain")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial V5 self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "segment":
        inp = Path(args.input)
        res = segment_file(inp)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        msg = f"Segmented {res['paragraph_count']} paragraphs ({res['source_format']}) to {args.out}"
        gl = None
        if args.out_glossary or args.quality_report:
            existing = (
                json.loads(Path(args.existing_glossary).read_text(encoding="utf-8-sig"))
                if args.existing_glossary and Path(args.existing_glossary).exists()
                else None
            )
            gl = extract_glossary_candidates(res, existing_glossary=existing)
        if args.out_glossary and gl is not None:
            Path(args.out_glossary).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_glossary).write_text(json.dumps(gl, ensure_ascii=False, indent=2), encoding="utf-8")
            msg += f" + extracted {len(gl['entries'])} locked glossary candidates to {args.out_glossary}"
        if args.quality_report and gl is not None:
            quality = build_quality_report(res, gl)
            Path(args.quality_report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.quality_report).write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
            msg += f" + wrote {len(quality['review_warnings'])} nonblocking preflight findings to {args.quality_report}"
        print(msg)
        return 0

    if args.cmd == "glossary-init":
        seg = json.loads(Path(args.segments).read_text(encoding="utf-8-sig"))
        existing = (
            json.loads(Path(args.existing_glossary).read_text(encoding="utf-8-sig"))
            if args.existing_glossary and Path(args.existing_glossary).exists()
            else None
        )
        gl = extract_glossary_candidates(seg, existing_glossary=existing)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(gl, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Extracted {len(gl['entries'])} glossary entries (lock=true) to {args.out}")
        return 0

    if args.cmd == "verify":
        seg = json.loads(Path(args.segments).read_text(encoding="utf-8-sig"))
        target_path = Path(args.target)
        gl = json.loads(Path(args.glossary).read_text(encoding="utf-8-sig")) if args.glossary and Path(args.glossary).exists() else None
        rep = verify_translation(seg, target_path, gl)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return compute_exit_code(rep, strict=args.strict)

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
