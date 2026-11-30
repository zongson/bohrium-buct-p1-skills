#!/usr/bin/env python3
"""Zero-dependency academic polishing pre-audit, tokenizer & clause-aware auditor (V5).

V5 adds ``pre-audit``: one source-only command emits sentence IDs plus lockable hedges,
scope/negation windows, numeric/unit, math/citation/reference and explicit glossary anchors.
It never judges source prose or blocks editing.  V4 invariant conservation, legitimate clause
reordering, hard-error/heuristic separation and direct JSON auditing remain intact.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

MATH_RE = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)")
CODE_RE = re.compile(r"```[\s\S]*?```|`[^`\n]+`")
LATEX_CITE_RE = re.compile(r"\\(?:cite[a-z]*|ref|eqref|autoref|cref|Cref|label)\{[^}]+\}")
BRACKET_CITE_RE = re.compile(r"\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\]")
AUTHOR_YEAR_RE = re.compile(r"\([A-Z][A-Za-z-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?\)")
FLOAT_REF_RE = re.compile(
    r"(?:\b(?:Fig(?:ure)?s?\.?|Table|Eq(?:uation)?s?\.?|Section)\s*S?\d+(?:\.\d+)*[a-z]?|(?:图|表|式)\s*\d+(?:\.\d+)*[a-z]?)",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://\S+")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(?:±|[+-])?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*%)?")
NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])((?:±|[+-])?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*"
    r"(°C|℃|K|MPa|kPa|Pa|mL/min|mL|μL|uL|L|mg|μg|ug|g|kg|ms|ns|μs|us|s|min|h|hr|hrs|nm|μm|um|mm|cm|m|GB|MB|KB|TB|M|mM|μM|uM|mol|mmol|eV|meV|V|mV|A|mA|Hz|kHz|MHz|GHz|wt%|vol%|A\s*mg\^-1|mA\s*cm\^-2)(?![A-Za-z0-9_])"
)
ACRONYM_EN_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9\- ]{3,55}?)\s*\(([A-Z][A-Z0-9\-]{1,10}s?)\)")
ACRONYM_ZH_RE = re.compile(r"([\u4e00-\u9fff]{2,18})\s*[（(](?:[A-Za-z][A-Za-z0-9\- ]{2,55}[,，]\s*)?([A-Z][A-Z0-9\-]{1,10})[）)]")

# Protect abbreviations and decimals before clause/sentence splitting
ABBREV_RE = re.compile(r"\b(?:Fig|Figs|Eq|Eqs|Sec|No|Dr|Prof|Mr|Ms|vs|al|approx|ca|e\.g|i\.e)\.", re.IGNORECASE)
DECIMAL_RE = re.compile(r"\d+\.\d+")
CLAUSE_SPLIT_RE = re.compile(
    r"(?:;\s*|；\s*|\.\s+|。\s*|[!?！？]\s+|,\s+(?:whereas|while|but|however|although|though|yet|because|since)\s+|，(?:但|而|尽管|虽然|然而|因为|由于))",
    re.IGNORECASE,
)
FRONTED_EN_SUBORD_RE = re.compile(r"^(?:although|though|while|whereas|because|since|if|unless)\b", re.IGNORECASE)
FRONTED_EN_COMMA_RE = re.compile(r",\s+(?!(?:which|who|whom|whose|that|where|when)\b)", re.IGNORECASE)
FRONTED_ZH_SUBORD_RE = re.compile(r"^(?:虽然|尽管|因为|由于|如果|若)")

# Scientific whitelist (must NEVER trigger overclaim / absolute-wording warnings)
SCIENTIFIC_WHITELIST_RE = re.compile(
    r"(?:绝对误差|绝对值|绝对温度|绝对湿度|绝对压力|绝对坐标|统计显著性?|显著性|显著差异|"
    r"\babsolute\s+(?:error|value|temperature|zero|humidity|pressure)\b|"
    r"\bstatistical(?:ly)?\s+significan(?:ce|t)\b|"
    r"\bp\s*[<≤=]\s*0\.\d+)",
    re.IGNORECASE,
)

# AI hype clichés (EN word-boundary patterns + ZH literal phrases)
AI_CLICHE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("delve", re.compile(r"\bdelv(?:e|es|ed|ing)\b", re.IGNORECASE)),
    ("tapestry", re.compile(r"\btapestr(?:y|ies)\b", re.IGNORECASE)),
    ("realm", re.compile(r"\brealm(?:s)?\b", re.IGNORECASE)),
    ("groundbreaking", re.compile(r"\bgroundbreaking\b", re.IGNORECASE)),
    ("game-changer", re.compile(r"\bgame-?changer(?:s)?\b", re.IGNORECASE)),
    ("paramount", re.compile(r"\bparamount\b", re.IGNORECASE)),
    ("testament", re.compile(r"\btestament(?:s)?\b", re.IGNORECASE)),
    ("unlock", re.compile(r"\bunlock(?:s|ed|ing)?\b", re.IGNORECASE)),
    ("ever-evolving", re.compile(r"\bever-?evolving\b", re.IGNORECASE)),
    ("pivotal role", re.compile(r"\bpivotal\s+role\b", re.IGNORECASE)),
    ("unprecedented", re.compile(r"\bunprecedented\b", re.IGNORECASE)),
    ("revolutionize", re.compile(r"\brevolutioniz(?:e|es|ed|ing)\b", re.IGNORECASE)),
    ("it is worth noting that", re.compile(r"\bit\s+is\s+worth\s+noting\s+that\b", re.IGNORECASE)),
    ("comprehensive and robust", re.compile(r"\bcomprehensive\s+and\s+robust\b", re.IGNORECASE)),
    ("sheds light on", re.compile(r"\bshed(?:s|ding)?\s+light\s+on\b", re.IGNORECASE)),
    ("paves the way for", re.compile(r"\bpav(?:e|es|ed|ing)\s+the\s+way\s+for\b", re.IGNORECASE)),
    ("毋庸置疑", re.compile(r"毋庸置疑")),
    ("前所未有", re.compile(r"前所未有")),
    ("里程碑式", re.compile(r"里程碑式")),
    ("具有深远意义", re.compile(r"具有深远意义")),
    ("具有划时代意义", re.compile(r"具有划时代意义")),
]

STRONG_CLAIMS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("proves that", re.compile(r"\bprov(?:e|es|ed|en)\s+that\b", re.IGNORECASE)),
    ("proven", re.compile(r"\bproven\b", re.IGNORECASE)),
    ("demonstrates conclusively", re.compile(r"\bdemonstrat(?:e|es|ed)\s+conclusively\b", re.IGNORECASE)),
    ("universally", re.compile(r"\buniversally\b", re.IGNORECASE)),
    ("in all cases", re.compile(r"\bin\s+all\s+cases\b", re.IGNORECASE)),
    ("guarantees", re.compile(r"\bguarantees?\b", re.IGNORECASE)),
    ("undoubtedly", re.compile(r"\bundoubtedly\b", re.IGNORECASE)),
    ("确凿证明", re.compile(r"确凿证明")),
    ("充分证实", re.compile(r"充分证实")),
    ("必然导致", re.compile(r"必然导致")),
    ("普遍适用", re.compile(r"普遍适用")),
    ("毫无疑问", re.compile(r"毫无疑问")),
    ("绝对成立", re.compile(r"绝对成立")),
]

HEDGE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("may", re.compile(r"\bmay\b", re.IGNORECASE)),
    ("might", re.compile(r"\bmight\b", re.IGNORECASE)),
    ("could", re.compile(r"\bcould\b", re.IGNORECASE)),
    ("suggest", re.compile(r"\bsuggest(?:s|ed|ing)?\b", re.IGNORECASE)),
    ("indicate", re.compile(r"\bindicat(?:e|es|ed|ing)\b", re.IGNORECASE)),
    ("appear to", re.compile(r"\bappear(?:s|ed)?\s+to\b", re.IGNORECASE)),
    ("seem to", re.compile(r"\bseem(?:s|ed)?\s+to\b", re.IGNORECASE)),
    ("potentially", re.compile(r"\bpotentially\b", re.IGNORECASE)),
    ("possibly", re.compile(r"\bpossibly\b", re.IGNORECASE)),
    ("likely", re.compile(r"\blikely\b", re.IGNORECASE)),
    ("tend to", re.compile(r"\btend(?:s|ed)?\s+to\b", re.IGNORECASE)),
    ("可能", re.compile(r"可能")),
    ("或许", re.compile(r"或许")),
    ("也许", re.compile(r"也许")),
    ("初步表明", re.compile(r"初步表明")),
    ("提示", re.compile(r"提示")),
    ("倾向于", re.compile(r"倾向于")),
    ("在一定程度上", re.compile(r"在一定程度上")),
]

HIGH_RISK_SCOPE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("quantifier", re.compile(r"\b(?:all|most|some|only|each|every|any|at\s+least|at\s+most|less\s+than|more\s+than|few|a\s+few)\b|所有|全部|大多数|部分|某些|任何|至少|至多|少于|超过|仅|只", re.IGNORECASE)),
    ("condition_concession", re.compile(r"\b(?:although|though|whereas|if|unless|provided\s+that|only\s+if|while)\b|虽然|尽管|如果|若|除非|仅当", re.IGNORECASE)),
    ("causal_correlational", re.compile(r"\b(?:caus(?:e|es|ed)|induc(?:e|es|ed)|driv(?:e|es|en)|associat(?:e|es|ed)\s+with|correlat(?:e|es|ed)\s+with)\b|导致|引起|相关|关联", re.IGNORECASE)),
    ("comparison", re.compile(r"\b(?:higher|lower|greater|smaller|better|worse|superior|inferior)\s+than\b|高于|低于|优于|劣于", re.IGNORECASE)),
]

NEG_EN_RE = re.compile(
    r"\b(not|no|never|neither|nor|without|fails?\s+to|cannot|can't|didn't|doesn't|don't|won't|isn't|aren't|lack(?:s|ing)?|non-?significant)\b",
    re.IGNORECASE,
)
NEG_ZH_RE = re.compile(r"(不显著|并非|没有|缺乏|未能|无明显|未|不(?![仅只过])|无(?=[法效明显变化]))")

CONTRACTION_RE = re.compile(
    r"\b(?:don't|doesn't|didn't|can't|won't|isn't|aren't|wasn't|weren't|haven't|hasn't|hadn't|wouldn't|couldn't|shouldn't|it's|that's|we're|we've|they're|they've)\b",
    re.IGNORECASE,
)
INFORMAL_RE = re.compile(r"\b(?:a lot of|lots of|really great|kind of|sort of|very huge|pretty much|super)\b", re.IGNORECASE)
FIRST_PERSON_SING_RE = re.compile(r"\b(?:I|my|mine|myself)\b")
FIRST_PERSON_PLUR_RE = re.compile(r"\b(?:we|our|ours|ourselves)\b", re.IGNORECASE)
DEFENSIVE_TONE_RE = re.compile(r"\b(?:obviously|clearly wrong|misunderstood|simply false|ridiculous|completely incorrect)\b", re.IGNORECASE)
GRANT_FUTURE_RE = re.compile(r"(?:\b(?:will|aim(?:s)?\s+to|propos(?:e|es)\s+to|plan(?:s)?\s+to)\b|拟|计划|预期)", re.IGNORECASE)

CONTENT_STOPWORDS: set[str] = {
    "the", "an", "is", "are", "was", "were", "be", "been", "being",
    "to", "of", "in", "on", "for", "with", "and", "or", "as", "by", "at", "from",
    "that", "this", "these", "those", "it", "its", "their", "our", "we", "they",
    "although", "though", "while", "whereas", "but", "however", "yet", "because", "since", "if", "unless",
    "did", "do", "does", "will", "would", "shall", "should", "can", "could", "may", "might",
    "has", "have", "had", "not", "no", "never", "neither", "nor", "without", "also", "very", "more", "most",
    "的", "了", "在", "是", "和", "与", "对", "为", "其", "将", "并", "且", "但", "而", "仍", "也", "都",
    "虽然", "尽管", "然而", "因为", "由于", "可能", "或许", "也许", "没有", "并未", "并非", "不", "未", "无",
}

REVISED_JSON_KEYS = (
    "polished_manuscript",
    "polished_text",
    "revised_manuscript",
    "revised_text",
    "polished",
    "revised",
    "output_text",
    "manuscript",
    "text",
    "content",
)
ORIGINAL_JSON_KEYS = (
    "original_manuscript",
    "original_text",
    "source_text",
    "manuscript",
    "input_text",
    "original",
    "text",
    "content",
)
LEDGER_JSON_KEYS = ("revision_table", "edit_ledger", "revisions", "edits", "change_records")


def mask_protected(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    out = text
    idx = 0
    for pat in (CODE_RE, MATH_RE, LATEX_CITE_RE, URL_RE, FLOAT_REF_RE):
        def repl(m: re.Match[str]) -> str:
            nonlocal idx
            idx += 1
            tok = f"__PROT_{idx}__"
            mapping[tok] = m.group(0)
            return tok
        out = pat.sub(repl, out)
    return out, mapping


def unmask_text(text: str, mapping: dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace(k, v)
    return text


def _strip_whitelist(text: str) -> str:
    return SCIENTIFIC_WHITELIST_RE.sub(" ", text)


def extract_text_and_ledger_from_payload(
    raw: str,
    role: str = "revised",
    is_json_hint: bool = False,
) -> tuple[str, Any, dict[str, Any] | None]:
    """Accept plain text, Markdown, LaTeX, or JSON (e.g., result.json) directly.

    Returns (extracted_text, extracted_ledger_or_None, parsed_json_dict_or_None).
    """
    stripped = raw.strip()
    if not is_json_hint and not stripped.startswith("{"):
        return raw, None, None
    try:
        doc = json.loads(stripped)
    except Exception:
        return raw, None, None
    if not isinstance(doc, dict):
        return raw, None, None

    keys = ORIGINAL_JSON_KEYS if role == "original" else REVISED_JSON_KEYS
    extracted_text: str | None = None
    for k in keys:
        val = doc.get(k)
        if isinstance(val, str) and val.strip():
            extracted_text = val
            break
    if extracted_text is None and isinstance(doc.get("sentences"), list):
        parts: list[str] = []
        for s in doc["sentences"]:
            if isinstance(s, str) and s.strip():
                parts.append(s.strip())
            elif isinstance(s, dict):
                txt = s.get("revised") if role == "revised" else s.get("original")
                txt = txt or s.get("text")
                if isinstance(txt, str) and txt.strip():
                    parts.append(txt.strip())
        if parts:
            extracted_text = " ".join(parts)

    extracted_ledger: Any = None
    if role == "revised":
        for lk in LEDGER_JSON_KEYS:
            val = doc.get(lk)
            if isinstance(val, list) and val and all(isinstance(item, dict) for item in val):
                # Only treat as edit ledger if entries look like sentence revisions
                if any(("original" in item or "revised" in item) for item in val):
                    extracted_ledger = val
                    break

    return (extracted_text if extracted_text is not None else raw), extracted_ledger, doc


def load_text_input(path: Path, role: str = "revised") -> tuple[str, Any, dict[str, Any] | None]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    return extract_text_and_ledger_from_payload(raw, role=role, is_json_hint=(path.suffix.lower() == ".json"))


def tokenize_document(raw: str, source_name: str = "manuscript") -> dict[str, Any]:
    masked, mapping = mask_protected(raw.replace("\r\n", "\n"))
    sentences: list[dict[str, Any]] = []
    acronyms: dict[str, dict[str, Any]] = {}
    sid = 0
    for p_idx, para in enumerate([p.strip() for p in re.split(r"\n\s*\n", masked) if p.strip()], start=1):
        safe_para = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), para)
        safe_para = DECIMAL_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), safe_para)
        parts = re.split(r"(?<=[.!?。！？])\s+", safe_para)
        for part in parts:
            s = unmask_text(part.replace("__DOT__", ".").strip(), mapping)
            if not s:
                continue
            sid += 1
            sent_id = f"S{sid:03d}"
            prot_tokens = (
                [m.group(0) for m in MATH_RE.finditer(s)]
                + [m.group(0) for m in LATEX_CITE_RE.finditer(s)]
                + [m.group(0) for m in BRACKET_CITE_RE.finditer(s)]
                + [m.group(0) for m in FLOAT_REF_RE.finditer(s)]
                + [f"{m.group(1)} {m.group(2)}" for m in NUM_UNIT_RE.finditer(s)]
            )
            sentences.append({
                "sent_id": sent_id,
                "para_idx": p_idx,
                "text": s,
                "protected_tokens": list(dict.fromkeys(prot_tokens)),
            })
            for m in ACRONYM_EN_RE.finditer(s):
                acr = m.group(2).strip()
                acronyms.setdefault(acr, {"acronym": acr, "expansion": m.group(1).strip(), "first_sent": sent_id})
            for m in ACRONYM_ZH_RE.finditer(s):
                acr = m.group(2).strip()
                acronyms.setdefault(acr, {"acronym": acr, "expansion": m.group(1).strip(), "first_sent": sent_id})
    return {
        "source_file": source_name,
        "sentence_count": len(sentences),
        "sentences": sentences,
        "acronyms": list(acronyms.values()),
    }


def _scope_window(text: str, start: int, end: int) -> str:
    """Return a transparent clause-like window; semantic scope remains NEEDS-LLM."""
    # One-character dot masking preserves offsets and avoids cutting at "Fig. 2" or decimals.
    safe = ABBREV_RE.sub(lambda m: m.group(0)[:-1] + "\x01", text)
    safe = DECIMAL_RE.sub(lambda m: m.group(0).replace(".", "\x01"), safe)
    boundaries = [(m.start(), m.end()) for m in re.finditer(
        r";|；|。|！|？|(?<=[.!?])\s+|,\s+(?:whereas|while|but|however|although|though|yet|because|since)\s+",
        safe,
        flags=re.IGNORECASE,
    )]
    # A fronted subordinate has a clause boundary at its licensed comma even when the
    # main clause does not begin with a connective.
    if FRONTED_EN_SUBORD_RE.match(text.strip()):
        leading = len(text) - len(text.lstrip())
        match = FRONTED_EN_COMMA_RE.search(text, leading)
        if match:
            boundaries.append((match.start(), match.end()))
    elif FRONTED_ZH_SUBORD_RE.match(text.strip()) and "，" in text:
        comma = text.find("，")
        boundaries.append((comma, comma + 1))
    left = max((right for _, right in boundaries if right <= start), default=0)
    right = min((left for left, _ in boundaries if left >= end), default=len(text))
    return text[left:right].strip()


def _literal_spans(text: str, term: str) -> list[re.Match[str]]:
    pattern = re.escape(term)
    if term.isascii():
        pattern = rf"(?<![A-Za-z0-9_]){pattern}(?![A-Za-z0-9_])"
    return list(re.finditer(pattern, text, flags=re.IGNORECASE))


def _glossary_lock_rules(glossary: dict[str, Any] | None) -> list[dict[str, str]]:
    if not glossary:
        return []
    rules: list[dict[str, str]] = []
    for entry in glossary.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        canonical = str(
            entry.get("canonical") or entry.get("canonical_term") or entry.get("source") or entry.get("term") or ""
        ).strip()
        if canonical and (entry.get("locked") or entry.get("lock")):
            rules.append({"rule": "locked", "term": canonical, "replacement": canonical})
        banned = entry.get("banned_variants") or entry.get("banned") or []
        if isinstance(banned, list):
            for variant in banned:
                if str(variant).strip():
                    rules.append({"rule": "banned_variant", "term": str(variant), "replacement": canonical})
    for term in glossary.get("locked") or []:
        if isinstance(term, str) and term.strip():
            rules.append({"rule": "locked", "term": term.strip(), "replacement": term.strip()})
    if isinstance(glossary.get("banned"), dict):
        for bad, good in glossary["banned"].items():
            if str(bad).strip():
                rules.append({"rule": "banned_variant", "term": str(bad), "replacement": str(good)})
    unique: dict[tuple[str, str, str], dict[str, str]] = {}
    for rule in rules:
        unique[(rule["rule"], rule["term"], rule["replacement"])] = rule
    return list(unique.values())


def pre_audit_document(
    raw: str, source_name: str = "manuscript", glossary: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Extract source anchors to lock before polishing; this command has no quality verdict."""
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    tokenized = tokenize_document(normalized, source_name)
    anchors: dict[str, list[dict[str, Any]]] = {
        key: [] for key in (
            "hedges", "strong_claims", "scope_markers", "negations", "numeric_units",
            "formulas", "citations", "cross_references", "code_urls",
        )
    }
    cursor = 0
    for sentence in tokenized["sentences"]:
        text = str(sentence["text"])
        source_start = normalized.find(text, cursor)
        if source_start < 0:
            source_start = normalized.find(text)
        source_start = source_start if source_start >= 0 else None
        if source_start is not None:
            cursor = source_start + len(text)

        def add(category: str, match: re.Match[str], label: str = "", scope: str = "") -> None:
            item: dict[str, Any] = {
                "sent_id": sentence["sent_id"], "para_idx": sentence["para_idx"],
                "text": match.group(0), "sentence_span": [match.start(), match.end()],
                "char_span": [source_start + match.start(), source_start + match.end()] if source_start is not None else None,
            }
            if label:
                item["label"] = label
            if scope:
                item["scope_window"] = scope
                item["scope_status"] = "HEURISTIC_NEEDS-LLM"
            anchors[category].append(item)

        for label, pattern in HEDGE_PATTERNS:
            for match in pattern.finditer(text):
                add("hedges", match, label)
        for label, pattern in STRONG_CLAIMS_PATTERNS:
            for match in pattern.finditer(text):
                add("strong_claims", match, label)
        for label, pattern in HIGH_RISK_SCOPE_PATTERNS:
            for match in pattern.finditer(text):
                add("scope_markers", match, label)
        for language, pattern in (("en", NEG_EN_RE), ("zh", NEG_ZH_RE)):
            for match in pattern.finditer(text):
                add("negations", match, language, _scope_window(text, match.start(), match.end()))

        protected_spans = [
            (m.start(), m.end()) for pattern in (MATH_RE, CODE_RE, LATEX_CITE_RE, BRACKET_CITE_RE, AUTHOR_YEAR_RE, FLOAT_REF_RE)
            for m in pattern.finditer(text)
        ]
        unit_matches = list(NUM_UNIT_RE.finditer(text))
        for match in NUM_RE.finditer(text):
            if any(match.start() < right and match.end() > left for left, right in protected_spans):
                continue
            unit_match = next((u for u in unit_matches if u.start() == match.start()), None)
            add("numeric_units", unit_match or match, "value+unit" if unit_match else "number")

        for category, patterns in (
            ("formulas", (MATH_RE,)),
            ("citations", (LATEX_CITE_RE, BRACKET_CITE_RE, AUTHOR_YEAR_RE)),
            ("cross_references", (FLOAT_REF_RE,)),
            ("code_urls", (CODE_RE, URL_RE)),
        ):
            for pattern in patterns:
                for match in pattern.finditer(text):
                    add(category, match)

    locked_terms: list[dict[str, Any]] = []
    for rule in _glossary_lock_rules(glossary):
        occurrences: list[dict[str, Any]] = []
        for sentence in tokenized["sentences"]:
            for match in _literal_spans(str(sentence["text"]), rule["term"]):
                occurrences.append({
                    "sent_id": sentence["sent_id"], "text": match.group(0),
                    "sentence_span": [match.start(), match.end()],
                })
        locked_terms.append({**rule, "occurrences": occurrences})

    return {
        "schema_version": "writing-academic-polisher/pre-audit-v5",
        "source_file": source_name,
        "status": "anchors_ready_for_minimal_edit",
        "severity": "ADVISORY_ONLY",
        "meaning_check": "NEEDS-LLM",
        "instruction": "Lock every listed anchor before editing; scope windows are heuristic, not semantic verdicts.",
        "sentence_count": tokenized["sentence_count"],
        "sentences": tokenized["sentences"],
        "risk_summary": {key: len(value) for key, value in anchors.items()},
        "anchors": anchors,
        "locked_terms": locked_terms,
        "acronym_candidates": tokenized["acronyms"],
    }


def _split_fronted_subordinate(chunk: str) -> list[str]:
    """Split a single fronted subordinate clause like 'Although X may reduce Y, Z stayed stable' into 2 clauses."""
    stripped = chunk.strip()
    if FRONTED_EN_SUBORD_RE.match(stripped):
        m = FRONTED_EN_COMMA_RE.search(stripped)
        if m:
            left = stripped[: m.start()].strip(" \t,")
            right = stripped[m.end() :].strip(" \t,")
            if left and right:
                return [left, right]
    if FRONTED_ZH_SUBORD_RE.match(stripped) and "，" in stripped:
        left, right = stripped.split("，", 1)
        left, right = left.strip(), right.strip()
        if left and right:
            return [left, right]
    return [stripped]


def split_clauses(text: str) -> list[str]:
    """Split text into clauses across sentence/semicolon/subordinator boundaries while protecting decimals/abbrevs/math."""
    masked, mapping = mask_protected(text.replace("\r\n", "\n"))
    safe = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), masked)
    safe = DECIMAL_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), safe)
    clauses: list[str] = []
    for line in [ln.strip() for ln in re.split(r"\n+", safe) if ln.strip()]:
        if line.startswith("#"):
            continue
        for chunk in CLAUSE_SPLIT_RE.split(line):
            for sub_chunk in _split_fronted_subordinate(chunk):
                c = unmask_text(sub_chunk.replace("__DOT__", ".").strip(" \t.;。；,!?！？"), mapping)
                if c:
                    clauses.append(c)
    return clauses


def _clause_tokens(clause: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", clause.lower())


def _stem_en(tok: str) -> str:
    if len(tok) >= 6 and tok.endswith("ing"):
        return tok[:-3]
    if len(tok) >= 5 and tok.endswith("ied"):
        return tok[:-3] + "y"
    if len(tok) >= 5 and tok.endswith("ed"):
        return tok[:-2] if tok[-3] != "e" else tok[:-1]
    if len(tok) >= 5 and tok.endswith("es"):
        return tok[:-2]
    if len(tok) >= 4 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _content_words(clause: str) -> set[str]:
    """Extract content-word set for Jaccard alignment (excluding hedges, negations, and stopwords)."""
    clean = clause.lower()
    for _, pat in HEDGE_PATTERNS:
        clean = pat.sub(" ", clean)
    clean = NEG_EN_RE.sub(" ", clean)
    clean = NEG_ZH_RE.sub(" ", clean)
    raw_toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?%?|[\u4e00-\u9fff]", clean)
    out: set[str] = set()
    for tok in raw_toks:
        if tok in CONTENT_STOPWORDS:
            continue
        if tok.isascii() and tok.isalpha():
            stemmed = _stem_en(tok)
            if stemmed not in CONTENT_STOPWORDS:
                out.add(stemmed)
        else:
            out.add(tok)
    return out


def jaccard_overlap(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _extract_clause_hedges(clause: str) -> Counter[str]:
    clean = _strip_whitelist(clause)
    cnt: Counter[str] = Counter()
    for label, pat in HEDGE_PATTERNS:
        hits = pat.findall(clean)
        if hits:
            cnt[label] += len(hits)
    return cnt


def _extract_clause_negations(clause: str) -> Counter[str]:
    clean = _strip_whitelist(clause)
    cnt: Counter[str] = Counter()
    en_hits = NEG_EN_RE.findall(clean)
    zh_hits = NEG_ZH_RE.findall(clean)
    if en_hits:
        cnt["en_neg"] = len(en_hits)
    if zh_hits:
        cnt["zh_neg"] = len(zh_hits)
    return cnt


def align_clauses(orig_clauses: list[str], rev_clauses: list[str]) -> list[dict[str, Any]]:
    """Align original and revised clauses via content-word Jaccard overlap (handling legitimate reordering)."""
    if not orig_clauses or not rev_clauses:
        return []
    orig_cw = [_content_words(c) for c in orig_clauses]
    rev_cw = [_content_words(c) for c in rev_clauses]
    orig_tok = [_clause_tokens(c) for c in orig_clauses]
    rev_tok = [_clause_tokens(c) for c in rev_clauses]
    same_len = len(orig_clauses) == len(rev_clauses)

    candidates: list[tuple[float, float, int, int]] = []
    for i in range(len(orig_clauses)):
        for j in range(len(rev_clauses)):
            jacc = jaccard_overlap(orig_cw[i], rev_cw[j])
            seq = SequenceMatcher(None, orig_tok[i], rev_tok[j]).ratio()
            score = 0.75 * jacc + 0.25 * seq
            # Tiny positional tie-breaker only when lexical scores are virtually tied
            if same_len and i == j:
                score += 0.015
            candidates.append((score, jacc, i, j))

    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    used_o: set[int] = set()
    used_r: set[int] = set()
    aligned: list[dict[str, Any]] = []
    min_thresh = 0.0 if same_len else 0.25

    for score, jacc, i, j in candidates:
        if i in used_o or j in used_r:
            continue
        if not same_len and jacc < 0.20 and score < min_thresh:
            continue
        used_o.add(i)
        used_r.add(j)
        aligned.append({
            "orig_idx": i,
            "orig_text": orig_clauses[i],
            "rev_idx": j,
            "rev_text": rev_clauses[j],
            "jaccard": round(jacc, 4),
            "reordered": i != j,
        })

    aligned.sort(key=lambda item: item["orig_idx"])
    return aligned


def extract_invariants(text: str) -> dict[str, Counter[str]]:
    clean_no_math = MATH_RE.sub(" ", CODE_RE.sub(" ", text))
    clean_wl = _strip_whitelist(clean_no_math)
    return {
        "math": Counter(re.sub(r"\s+", "", m.group(0)) for m in MATH_RE.finditer(text)),
        "latex_cites": Counter(m.group(0) for m in LATEX_CITE_RE.finditer(text)),
        "bracket_cites": Counter(re.sub(r"\s+", "", m.group(0)) for m in BRACKET_CITE_RE.finditer(text)),
        "author_year": Counter(m.group(0) for m in AUTHOR_YEAR_RE.finditer(text)),
        "float_refs": Counter(re.sub(r"\s+", " ", m.group(0).lower()) for m in FLOAT_REF_RE.finditer(text)),
        "numbers": Counter(re.sub(r"\s+", "", m.group(0)) for m in NUM_RE.finditer(clean_no_math)),
        "units": Counter(f"{m.group(1)} {re.sub(r'\s+', ' ', m.group(2))}" for m in NUM_UNIT_RE.finditer(clean_no_math)),
        "negations": Counter(
            ["en"] * len(NEG_EN_RE.findall(clean_wl))
            + ["zh"] * len(NEG_ZH_RE.findall(clean_wl))
        ),
    }


def _count_patterns(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> Counter[str]:
    clean = _strip_whitelist(text)
    out: Counter[str] = Counter()
    for label, pat in patterns:
        n = len(pat.findall(clean))
        if n:
            out[label] = n
    return out


def _visible_token_len(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", text))


def _check_glossary(original: str, revised: str, glossary: dict[str, Any] | None, errors: list[str]) -> None:
    if not glossary:
        return
    low_o, low_r = original.lower(), revised.lower()
    entries = glossary.get("entries") or []
    for entry in entries:
        canon = str(entry.get("canonical") or entry.get("canonical_term") or "").strip()
        for banned in (entry.get("banned_variants") or entry.get("banned") or []):
            if banned and str(banned).lower() in low_r:
                errors.append(f"glossary_banned_variant: {banned!r} still present in revised text (expected {canon!r}).")
        if entry.get("locked") and canon:
            co, cr = low_o.count(canon.lower()), low_r.count(canon.lower())
            if co > 0 and cr < co:
                errors.append(f"glossary_locked_term_lost: locked term {canon!r} dropped ({co} -> {cr}).")

    for canon in (glossary.get("locked") or []):
        if isinstance(canon, str) and canon.strip():
            co, cr = low_o.count(canon.lower()), low_r.count(canon.lower())
            if co > 0 and cr < co:
                errors.append(f"glossary_locked_term_lost: locked term {canon!r} dropped ({co} -> {cr}).")
    if isinstance(glossary.get("banned"), dict):
        for bad, good in glossary["banned"].items():
            if bad and str(bad).lower() in low_r:
                errors.append(f"glossary_banned_variant: {bad!r} still present in revised text (expected {good!r}).")


def _check_edit_ledger(revisions: Any, warnings: list[str]) -> int:
    if revisions is None:
        return 0
    rows = revisions if isinstance(revisions, list) else (
        revisions.get("revision_table") or revisions.get("edit_ledger") or revisions.get("edits") or []
    )
    if not isinstance(rows, list):
        warnings.append("incomplete_edit_ledger: revisions must be a JSON array of sentence-level edit objects.")
        return 0
    for idx, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            warnings.append(f"incomplete_edit_ledger: entry #{idx} is not an object.")
            continue
        missing: list[str] = []
        if not str(row.get("original") or "").strip():
            missing.append("original")
        if not str(row.get("revised") or "").strip():
            missing.append("revised")
        if not str(row.get("category") or row.get("edit_category") or row.get("edit_type") or "").strip():
            missing.append("category/edit_type")
        if not str(row.get("rationale") or row.get("reason") or "").strip():
            missing.append("rationale/reason")
        if "meaning_preserved" not in row and "risk_flag" not in row:
            missing.append("meaning_preserved/risk_flag")
        if not isinstance(row.get("human_confirm"), bool):
            missing.append("human_confirm(bool)")
        if missing:
            warnings.append(f"incomplete_edit_ledger: entry #{idx} missing {missing}")
    return len(rows)


def audit_polish(
    original: str,
    revised: str,
    glossary: dict[str, Any] | None = None,
    case_doc: dict[str, Any] | None = None,
    result_doc: dict[str, Any] | None = None,
    register: str | None = None,
    revisions: Any = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Exact invariant conservation (math, citations, refs, numbers, units)
    inv_o = extract_invariants(original)
    inv_r = extract_invariants(revised)
    for key in ("math", "latex_cites", "bracket_cites", "author_year", "float_refs", "numbers", "units"):
        if inv_o[key] != inv_r[key]:
            missing = list((inv_o[key] - inv_r[key]).elements())
            added = list((inv_r[key] - inv_o[key]).elements())
            err_tag = "unit_drift" if key == "units" else f"invariant_drift_{key}"
            errors.append(f"{err_tag}: missing={missing[:8]}, added={added[:8]}")

    # 2. Whole-paragraph negation conservation (hard ERROR — dropping/adding negation flips truth)
    if inv_o["negations"] != inv_r["negations"]:
        errors.append(
            f"negation_drift: negation marker count changed "
            f"(original={dict(inv_o['negations'])}, revised={dict(inv_r['negations'])})"
        )

    # 3. Smart lexical-Jaccard clause-level hedge & negation migration disambiguation
    orig_clauses = split_clauses(original)
    rev_clauses = split_clauses(revised)
    aligned = align_clauses(orig_clauses, rev_clauses)
    clause_count_changed = len(orig_clauses) != len(rev_clauses)

    hedge_dropped_clauses: list[int] = []
    hedge_gained_clauses: list[int] = []
    neg_dropped_clauses: list[int] = []
    neg_gained_clauses: list[int] = []
    reordered_preserved = 0

    aligned_o = {a["orig_idx"] for a in aligned}
    aligned_r = {a["rev_idx"] for a in aligned}

    # A postposed condition can legitimately merge two source clauses into one revised
    # clause.  Add high-overlap secondary links and compare the aggregate stance instead
    # of misreading the surviving hedge as a migration.  Low-overlap edits stay review-only.
    absorbed_o_to_r: dict[int, int] = {}
    absorbed_r_to_o: dict[int, int] = {}
    if len(orig_clauses) > len(rev_clauses):
        for oi in range(len(orig_clauses)):
            if oi in aligned_o:
                continue
            scored = sorted(
                ((jaccard_overlap(_content_words(orig_clauses[oi]), _content_words(rc)), ri) for ri, rc in enumerate(rev_clauses)),
                reverse=True,
            )
            if scored and scored[0][0] >= 0.20:
                absorbed_o_to_r[oi] = scored[0][1]
                aligned_o.add(oi)
    elif len(rev_clauses) > len(orig_clauses):
        for ri in range(len(rev_clauses)):
            if ri in aligned_r:
                continue
            scored = sorted(
                ((jaccard_overlap(_content_words(oc), _content_words(rev_clauses[ri])), oi) for oi, oc in enumerate(orig_clauses)),
                reverse=True,
            )
            if scored and scored[0][0] >= 0.20:
                absorbed_r_to_o[ri] = scored[0][1]
                aligned_r.add(ri)

    merged_clauses_preserved = 0
    for item in aligned:
        oi, oc = item["orig_idx"], item["orig_text"]
        ri, rc = item["rev_idx"], item["rev_text"]
        related_o = [oc] + [orig_clauses[x] for x, target in absorbed_o_to_r.items() if target == ri]
        related_r = [rc] + [rev_clauses[x] for x, target in absorbed_r_to_o.items() if target == oi]
        ho = sum(sum(_extract_clause_hedges(x).values()) for x in related_o)
        hr = sum(sum(_extract_clause_hedges(x).values()) for x in related_r)
        no = sum(sum(_extract_clause_negations(x).values()) for x in related_o)
        nr = sum(sum(_extract_clause_negations(x).values()) for x in related_r)

        if item["reordered"] and ho == hr and no == nr:
            reordered_preserved += 1
        if (len(related_o) > 1 or len(related_r) > 1) and ho == hr and no == nr:
            merged_clauses_preserved += 1

        if ho > 0 and hr < ho:
            hedge_dropped_clauses.append(oi)
        if hr > ho:
            hedge_gained_clauses.append(ri)

        if nr < no:
            neg_dropped_clauses.append(oi)
        elif nr > no:
            neg_gained_clauses.append(ri)

    # Check unaligned clauses when clause counts differ (splits/merges)
    unaligned_orig_hedges = sum(
        sum(_extract_clause_hedges(orig_clauses[i]).values())
        for i in range(len(orig_clauses))
        if i not in aligned_o
    )
    unaligned_rev_hedges = sum(
        sum(_extract_clause_hedges(rev_clauses[j]).values())
        for j in range(len(rev_clauses))
        if j not in aligned_r
    )
    unaligned_orig_negs = sum(
        sum(_extract_clause_negations(orig_clauses[i]).values())
        for i in range(len(orig_clauses))
        if i not in aligned_o
    )
    unaligned_rev_negs = sum(
        sum(_extract_clause_negations(rev_clauses[j]).values())
        for j in range(len(rev_clauses))
        if j not in aligned_r
    )

    if hedge_dropped_clauses and hedge_gained_clauses:
        if clause_count_changed:
            warnings.append(
                f"REVIEW_REQUIRED: clause_hedge_structure_changed (clause count {len(orig_clauses)} -> {len(rev_clauses)}; "
                f"dropped={hedge_dropped_clauses}, gained={hedge_gained_clauses}; verify hedge scope; NEEDS-LLM)"
            )
        else:
            errors.append(
                f"clause_hedge_migration: hedge dropped in aligned clause(s) {hedge_dropped_clauses} "
                f"and migrated to aligned clause(s) {hedge_gained_clauses} (silent scientific claim shift)"
            )
    elif clause_count_changed and (
        (hedge_dropped_clauses and unaligned_rev_hedges > 0)
        or (hedge_gained_clauses and unaligned_orig_hedges > 0)
    ):
        warnings.append(
            f"REVIEW_REQUIRED: clause_hedge_structure_changed (clause count {len(orig_clauses)} -> {len(rev_clauses)}; "
            f"merged/split clauses carry hedges; verify hedge attachment; NEEDS-LLM)"
        )
    elif hedge_dropped_clauses:
        for oi in hedge_dropped_clauses:
            matched_rc = next((a["rev_text"] for a in aligned if a["orig_idx"] == oi), "")
            if sum(_extract_clause_hedges(matched_rc).values()) == 0:
                warnings.append(
                    f"clause_hedge_dropped: clause {oi} lost all hedging markers (potential overstatement; NEEDS-LLM)"
                )

    if neg_dropped_clauses and neg_gained_clauses:
        if clause_count_changed:
            warnings.append(
                f"REVIEW_REQUIRED: clause_negation_structure_changed (clause count {len(orig_clauses)} -> {len(rev_clauses)}; "
                f"dropped={neg_dropped_clauses}, gained={neg_gained_clauses}; verify negation scope; NEEDS-LLM)"
            )
        else:
            errors.append(
                f"clause_negation_migration: negation dropped in aligned clause(s) {neg_dropped_clauses} "
                f"and migrated to aligned clause(s) {neg_gained_clauses}"
            )
    elif clause_count_changed and (
        (neg_dropped_clauses and unaligned_rev_negs > 0)
        or (neg_gained_clauses and unaligned_orig_negs > 0)
    ):
        warnings.append(
            f"REVIEW_REQUIRED: clause_negation_structure_changed (clause count {len(orig_clauses)} -> {len(rev_clauses)}; "
            f"merged/split clauses carry negation; verify polarity scope; NEEDS-LLM)"
        )

    # 4. Symmetric stance fidelity (overstatement & silent weakening, respecting scientific whitelist)
    strong_o = sum(_count_patterns(original, STRONG_CLAIMS_PATTERNS).values())
    strong_r = sum(_count_patterns(revised, STRONG_CLAIMS_PATTERNS).values())
    hedge_o = sum(_count_patterns(original, HEDGE_PATTERNS).values())
    hedge_r = sum(_count_patterns(revised, HEDGE_PATTERNS).values())
    if strong_r > strong_o:
        warnings.append(f"overstatement_risk: strong-claim markers increased ({strong_o} -> {strong_r}) (NEEDS-LLM)")
    if hedge_r > hedge_o + 1 and strong_r < strong_o:
        warnings.append(
            f"understatement_risk: hedges increased ({hedge_o} -> {hedge_r}) while strong verbs dropped ({strong_o} -> {strong_r}) (NEEDS-LLM)"
        )

    # 5. AI hype clichés newly introduced (EN + ZH)
    cliche_o = _count_patterns(original, AI_CLICHE_PATTERNS)
    cliche_r = _count_patterns(revised, AI_CLICHE_PATTERNS)
    new_cliches = [k for k, v in cliche_r.items() if v > cliche_o.get(k, 0)]
    if new_cliches:
        warnings.append(f"ai_cliche_introduced: newly added promotional/AI clichés {new_cliches}")

    # 6. Minimal-edit similarity guard
    tok_o = _clause_tokens(original)
    tok_r = _clause_tokens(revised)
    sim = SequenceMatcher(None, tok_o, tok_r).ratio()
    if len(tok_o) >= 15 and sim < 0.35:
        warnings.append(f"excessive_rewrite: low token similarity ({sim:.2f} < 0.35); violates minimal-edit principle.")

    # 7. Register-aware checks (journal | grant | abstract | rebuttal/response)
    raw_reg = (register or "").strip().lower()
    reg = "rebuttal" if raw_reg == "response" else raw_reg
    if reg in {"journal", "grant", "abstract", "rebuttal"}:
        new_contractions = [m.group(0) for m in CONTRACTION_RE.finditer(revised)]
        if new_contractions:
            warnings.append(f"register_contraction ({reg}): avoid contractions in academic prose {sorted(set(new_contractions))}")
        if reg in {"journal", "grant", "abstract"}:
            inf_r = {m.group(0).lower() for m in INFORMAL_RE.finditer(revised)}
            if inf_r:
                warnings.append(f"register_informal ({reg}): informal quantifiers/phrasing detected {sorted(inf_r)}")
            fp_sing = FIRST_PERSON_SING_RE.findall(revised)
            if fp_sing and not FIRST_PERSON_SING_RE.findall(original):
                warnings.append(f"register_first_person ({reg}): first-person singular introduced ({len(fp_sing)}x)")
        if reg == "abstract":
            fp_plur = FIRST_PERSON_PLUR_RE.findall(revised)
            if len(fp_plur) > 2 and len(fp_plur) > len(FIRST_PERSON_PLUR_RE.findall(original)):
                warnings.append(f"register_first_person (abstract): excessive first-person plural ({len(fp_plur)}x)")
        if reg == "grant":
            if GRANT_FUTURE_RE.search(original) and strong_r > strong_o:
                warnings.append("register_grant_tense_inflation: prospective grant aims must not be inflated into completed proven outcomes.")
        if reg == "rebuttal":
            def_hits = [m.group(0) for m in DEFENSIVE_TONE_RE.finditer(revised)]
            if def_hits:
                warnings.append(f"register_defensive_tone (rebuttal): non-diplomatic phrasing {sorted(set(def_hits))}")

        len_o, len_r = _visible_token_len(original), _visible_token_len(revised)
        if len_o >= 20:
            delta_ratio = abs(len_r - len_o) / len_o
            max_delta = {"abstract": 0.25, "journal": 0.35, "grant": 0.35, "rebuttal": 0.40}[reg]
            if delta_ratio > max_delta:
                warnings.append(f"register_length_delta ({reg}): token length changed by {delta_ratio:.1%} (limit {max_delta:.0%})")

    # 8. Glossary enforcement
    _check_glossary(original, revised, glossary, errors)

    # 9. Sentence-level edit-ledger completeness
    ledger_src = revisions
    if ledger_src is None and isinstance(result_doc, dict):
        for lk in LEDGER_JSON_KEYS:
            if lk in result_doc and isinstance(result_doc[lk], list):
                if any(isinstance(x, dict) and ("original" in x or "revised" in x) for x in result_doc[lk]):
                    ledger_src = result_doc[lk]
                    break
    ledger_count = _check_edit_ledger(ledger_src, warnings)

    # 10. Output contract quick check
    if case_doc and result_doc is not None:
        oc = case_doc.get("output_contract")
        reqs = oc.get("required_fields", []) if isinstance(oc, dict) else []
        for rf in reqs:
            if rf not in result_doc:
                errors.append(f"missing_output_contract_field: {rf}")

    return {
        "passed": len(errors) == 0,
        "strict_passed": len(errors) == 0 and len(warnings) == 0,
        "meaning_check": "NEEDS-LLM",
        "register": reg or "neutral",
        "clause_count_original": len(orig_clauses),
        "clause_count_revised": len(rev_clauses),
        "reordered_clauses_preserved": reordered_preserved,
        "merged_clauses_preserved": merged_clauses_preserved,
        "ledger_entries_checked": ledger_count,
        "similarity_ratio": round(sim, 4),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _exit_code_for(rep: dict[str, Any], strict: bool) -> int:
    if rep["error_count"] > 0:
        return 1
    if strict and rep["warning_count"] > 0:
        return 2
    return 0


def run_self_test() -> int:
    """Adversarial V5 self-test covering pre-audit, legitimate clause fronting/reordering, genuine hedge/negation swaps,
    ambiguous clause-count splits/merges, direct JSON extraction, invariants, whitelist, clichés, and --strict 0/1/2."""
    # 1. Clean minimal edit -> strict exit 0
    orig = "The results may suggest that catalyst A improves yield by 12.5% at 350 °C (Fig. 2) [1]. It did not reduce selectivity."
    good = "The results may suggest that catalyst A improves the yield by 12.5% at 350 °C (Fig. 2) [1]. However, it did not reduce selectivity."
    tok = tokenize_document(orig)
    assert tok["sentence_count"] == 2
    r_ok = audit_polish(orig, good, register="journal", revisions=[
        {
            "sent_id": "S001", "original": orig, "revised": good,
            "category": "grammar, register", "rationale": "Added article and smooth transition.",
            "meaning_preserved": True, "human_confirm": False,
        }
    ])
    assert r_ok["passed"] and r_ok["strict_passed"] and r_ok["meaning_check"] == "NEEDS-LLM", f"Expected clean pass: {r_ok}"
    assert _exit_code_for(r_ok, strict=True) == 0

    # 2. Legitimate syntactic clause fronting/reordering -> MUST PASS CLEANLY (0 errors, 0 warnings, exit 0)!
    front_o = "Although Catalyst X may reduce side-products, conversion stayed stable at 85%."
    front_r = "Conversion remained stable at 85%, although Catalyst X may reduce side-products."
    r_front = audit_polish(front_o, front_r, register="journal")
    assert r_front["passed"] and r_front["strict_passed"], f"False positive on legitimate clause fronting: {r_front}"
    assert r_front["reordered_clauses_preserved"] == 2, f"Expected 2 reordered preserved clauses: {r_front}"
    assert _exit_code_for(r_front, strict=True) == 0

    # Reorder across a condition plus an independent clause; neither hedge nor negation may move.
    reorder_o = "If Method A is used, it may improve yield; Method B did not change selectivity."
    reorder_r = "Method B did not change selectivity; Method A may improve yield if it is used."
    r_reorder = audit_polish(reorder_o, reorder_r, register="journal")
    assert r_reorder["passed"] and r_reorder["strict_passed"], f"False positive on legal multi-clause reorder: {r_reorder}"
    assert _exit_code_for(r_reorder, strict=True) == 0

    # 3. Genuine Method A/B clause-level hedge swap -> MUST FAIL with ERROR: clause_hedge_migration (exit 1)!
    mig_o = "Method A may improve yield; Method B did not change selectivity."
    mig_r = "Method A improves yield; Method B may not change selectivity."
    r_mig = audit_polish(mig_o, mig_r)
    assert not r_mig["passed"] and any("clause_hedge_migration" in e for e in r_mig["errors"]), f"Clause hedge migration missed: {r_mig}"
    assert _exit_code_for(r_mig, strict=True) == 1

    # 4. Genuine clause-level negation swap -> MUST FAIL with ERROR: clause_negation_migration (exit 1)!
    nswap_o = "Catalyst A did not reduce yield; Catalyst B improved selectivity."
    nswap_r = "Catalyst A reduced yield; Catalyst B did not improve selectivity."
    r_nswap = audit_polish(nswap_o, nswap_r)
    assert not r_nswap["passed"] and any("clause_negation_migration" in e for e in r_nswap["errors"]), f"Clause negation swap missed: {r_nswap}"
    assert _exit_code_for(r_nswap, strict=True) == 1

    # 5. Ambiguous clause-count merge/split -> REVIEW_REQUIRED warning (exit 2), NOT false ERROR (exit 1)!
    amb_o = "Catalyst A may reduce fouling. Reactor pressure remained steady; temperature stayed at 350 °C."
    amb_r = "Catalyst A reduced fouling; reactor pressure may remain steady at 350 °C."
    r_amb = audit_polish(amb_o, amb_r)
    assert r_amb["passed"] and any("REVIEW_REQUIRED" in w for w in r_amb["warnings"]), f"Ambiguous count change should warn REVIEW_REQUIRED, not ERROR: {r_amb}"
    assert _exit_code_for(r_amb, strict=True) == 2

    # 6. Negation drop -> strict exit 1
    neg_o = "Catalyst A did not reduce selectivity."
    neg_r = "Catalyst A reduced selectivity."
    r_neg = audit_polish(neg_o, neg_r)
    assert not r_neg["passed"] and any("negation_drift" in e for e in r_neg["errors"]), f"Negation drop missed: {r_neg}"
    assert _exit_code_for(r_neg, strict=True) == 1

    # 7. Numeric, unit & citation conservation catch -> strict exit 1
    unit_o = "We tested catalyst A at 350 °C with 12.5% conversion [1, 2]."
    unit_r = "We tested catalyst A at 350 K with 15.0% conversion [1]."
    r_unit = audit_polish(unit_o, unit_r)
    assert not r_unit["passed"]
    assert any("unit_drift" in e for e in r_unit["errors"])
    assert any("invariant_drift_numbers" in e for e in r_unit["errors"])
    assert any("invariant_drift_bracket_cites" in e for e in r_unit["errors"])
    assert _exit_code_for(r_unit, strict=True) == 1

    # 8. EN + ZH scientific whitelist exemption -> 0 errors, 0 warnings, strict exit 0
    zh_o = "模型预测的绝对误差为 0.02 K，绝对温度保持在 300 K，差异具有统计显著性（p < 0.05）。"
    zh_r = "该模型预测的绝对误差为 0.02 K，绝对温度保持在 300 K，组间差异具有统计显著性（p < 0.05）。"
    r_zh = audit_polish(zh_o, zh_r)
    assert r_zh["passed"] and r_zh["strict_passed"] and r_zh["warning_count"] == 0, f"ZH whitelist false positive: {r_zh}"

    en_wl_o = "The absolute error was 0.02 K with statistical significance (p < 0.05)."
    en_wl_r = "The absolute error remained 0.02 K, showing statistical significance (p < 0.05)."
    r_en_wl = audit_polish(en_wl_o, en_wl_r)
    assert r_en_wl["passed"] and r_en_wl["strict_passed"], f"EN whitelist false positive: {r_en_wl}"

    # 9. EN + ZH AI cliché injection -> warning -> --strict exit code 2
    cli_o = "This study examines catalyst stability over 50 h."
    cli_r = "This groundbreaking study delves into the ever-evolving tapestry of catalyst stability over 50 h."
    r_cli = audit_polish(cli_o, cli_r)
    assert r_cli["passed"] and any("ai_cliche_introduced" in w for w in r_cli["warnings"]), f"AI cliché missed: {r_cli}"
    assert _exit_code_for(r_cli, strict=True) == 2

    zh_cli_o = "本研究分析了钙钛矿薄膜的界面钝化机制。"
    zh_cli_r = "本研究毋庸置疑地分析了具有深远意义的钙钛矿薄膜界面钝化机制。"
    r_zh_cli = audit_polish(zh_cli_o, zh_cli_r)
    assert any("ai_cliche_introduced" in w for w in r_zh_cli["warnings"]) and _exit_code_for(r_zh_cli, strict=True) == 2

    # 10. Register check (journal contraction + rebuttal defensive tone) & incomplete edit-ledger -> exit code 2
    reg_o = "These values do not differ."
    reg_r = "These values don't differ."
    r_reg = audit_polish(reg_o, reg_r, register="journal", revisions=[{"original": reg_o, "revised": reg_r}])
    assert r_reg["passed"] and any("register_contraction" in w for w in r_reg["warnings"]) and any("incomplete_edit_ledger" in w for w in r_reg["warnings"])
    assert _exit_code_for(r_reg, strict=True) == 2

    reb_o = "We clarify the experimental protocol in Section 2."
    reb_r = "The reviewer clearly misunderstood; we clarify the experimental protocol in Section 2."
    r_reb = audit_polish(reb_o, reb_r, register="rebuttal")
    assert r_reb["passed"] and any("register_defensive_tone" in w for w in r_reb["warnings"]) and _exit_code_for(r_reb, strict=True) == 2

    # 11. Direct JSON result.json payload auto-extraction (revised text + edit ledger)
    json_payload = json.dumps({
        "case_id": "demo-v4",
        "polished_text": front_r,
        "revision_table": [
            {
                "sent_id": "S001", "original": front_o, "revised": front_r,
                "category": "syntax", "rationale": "Fronted main clause for emphasis while keeping subordinate hedge intact.",
                "meaning_preserved": True, "human_confirm": False,
            }
        ],
    })
    ext_txt, ext_ledger, ext_doc = extract_text_and_ledger_from_payload(json_payload, role="revised", is_json_hint=True)
    assert ext_txt == front_r and isinstance(ext_ledger, list) and len(ext_ledger) == 1 and ext_doc is not None
    r_json = audit_polish(front_o, ext_txt, register="journal", revisions=ext_ledger, result_doc=ext_doc)
    assert r_json["passed"] and r_json["strict_passed"] and r_json["ledger_entries_checked"] == 1

    # 12. One-command source pre-audit: lockable anchors and heuristic negation scope, never a verdict.
    pre_o = "Although catalytic conversion may improve yield, not all samples were stable at 350 °C; see Fig. 2 [1] and $E=mc^2$."
    pre = pre_audit_document(pre_o, "adversarial.md", {
        "locked": ["catalytic conversion"], "banned": {"catalytic transformation": "catalytic conversion"}
    })
    assert pre["status"] == "anchors_ready_for_minimal_edit" and pre["severity"] == "ADVISORY_ONLY"
    assert pre["risk_summary"]["hedges"] == 1 and pre["risk_summary"]["negations"] == 1
    assert "not all samples were stable at 350 °C" in pre["anchors"]["negations"][0]["scope_window"]
    scope = pre["anchors"]["negations"][0]["scope_window"]
    assert scope.startswith("not all samples") and "Although" not in scope
    assert pre["anchors"]["numeric_units"][0]["text"] == "350 °C"
    assert pre["risk_summary"]["formulas"] == 1 and pre["risk_summary"]["citations"] == 1
    assert pre["risk_summary"]["cross_references"] == 1 and pre["anchors"]["hedges"][0]["char_span"] is not None
    locked = next(x for x in pre["locked_terms"] if x["rule"] == "locked")
    assert locked["term"] == "catalytic conversion" and locked["occurrences"][0]["sent_id"] == "S001"
    banned = next(x for x in pre["locked_terms"] if x["rule"] == "banned_variant")
    assert banned["replacement"] == "catalytic conversion" and banned["occurrences"] == []
    json.dumps(pre, ensure_ascii=False)
    decimal_ref = pre_audit_document("See Section 3.1 for details.")
    assert decimal_ref["anchors"]["cross_references"][0]["text"] == "Section 3.1"
    assert decimal_ref["anchors"]["numeric_units"] == []

    print("polish_auditor.py V5 self-test PASSED (pre-audit locks/scope, legal fronting/reordering, hedge/negation swaps, direct JSON, invariants, whitelist, registers, exit 0/1/2)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Academic polishing pre-audit, tokenizer & clause-aware auditor V5 (Writing-02).")
    sub = ap.add_subparsers(dest="cmd")

    p_pre = sub.add_parser("pre-audit", help="One-command source-only lock manifest: hedges, negation scope, numbers/units, math/citations and glossary anchors")
    p_pre.add_argument("--input", required=True, help="Original manuscript (text/Markdown/LaTeX/JSON)")
    p_pre.add_argument("--glossary", help="Optional case/user glossary JSON with locked/entries/banned rules")
    p_pre.add_argument("--out", required=True, help="Output pre-audit JSON path")

    p_tok = sub.add_parser("tokenize", help="Tokenize manuscript (plain text/Markdown/LaTeX/JSON) into protected sentence units and extract acronyms")
    p_tok.add_argument("--input", required=True)
    p_tok.add_argument("--out", required=True)

    p_au = sub.add_parser("audit", help="Audit polished text (plain text/MD/LaTeX or result.json) against original")
    p_au.add_argument("--original", required=True, help="Original manuscript (text/MD/LaTeX/JSON)")
    p_au.add_argument("--revised", required=True, help="Revised manuscript (text/MD/LaTeX or result.json with polished_text + revision_table)")
    p_au.add_argument("--glossary")
    p_au.add_argument("--revisions", help="Optional JSON file containing sentence-level edit ledger")
    p_au.add_argument("--register", choices=["journal", "grant", "abstract", "rebuttal", "response"], help="Target academic register")
    p_au.add_argument("--strict", action="store_true", help="Exit 1 on errors, 2 on warnings, 0 only when clean")
    p_au.add_argument("--case")
    p_au.add_argument("--result")
    p_au.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial V5 self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if args.cmd == "pre-audit":
        inp = Path(args.input)
        raw_txt, _, _ = load_text_input(inp, role="original")
        glossary = json.loads(Path(args.glossary).read_text(encoding="utf-8-sig")) if args.glossary else None
        report = pre_audit_document(raw_txt, inp.name, glossary)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"Pre-audited {report['sentence_count']} sentences; "
            f"{sum(report['risk_summary'].values())} source anchors and {len(report['locked_terms'])} glossary locks -> {args.out}"
        )
        return 0
    if args.cmd == "tokenize":
        inp = Path(args.input)
        raw_txt, _, _ = load_text_input(inp, role="original")
        res = tokenize_document(raw_txt, inp.name)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Tokenized {res['sentence_count']} sentences and {len(res['acronyms'])} acronyms.")
        return 0
    if args.cmd == "audit":
        o_txt, _, _ = load_text_input(Path(args.original), role="original")
        r_txt, auto_ledger, auto_result_doc = load_text_input(Path(args.revised), role="revised")
        gl = json.loads(Path(args.glossary).read_text(encoding="utf-8-sig")) if args.glossary and Path(args.glossary).exists() else None
        rev_doc = json.loads(Path(args.revisions).read_text(encoding="utf-8-sig")) if args.revisions and Path(args.revisions).exists() else auto_ledger
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        res_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).exists() else auto_result_doc
        rep = audit_polish(o_txt, r_txt, gl, c_doc, res_doc, register=args.register, revisions=rev_doc)
        out = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(out, encoding="utf-8")
        print(out)
        return _exit_code_for(rep, strict=args.strict)

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
