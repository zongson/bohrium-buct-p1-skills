#!/usr/bin/env python3
"""Zero-dependency academic polishing tokenizer & deterministic clause-aware auditor (V3, Writing-02).

Synthesizes engineering guards from binary-husky/gpt_academic and bahayonghang/academic-writing-skills:
- Syntax-safe tokenization protecting LaTeX math, citations, float refs, code spans, and URLs
- Clause-level hedge & negation migration detection (catches cross-clause shifts with unchanged whole-paragraph counts)
- Exact conservation of numbers, signs, units, citations, cross-refs, LaTeX math, and locked glossary terms
- Scientific whitelist exemptions (绝对误差, 绝对温度, 显著性, p < 0.05, statistical significance, absolute error)
- AI hype cliché detection, register-aware checks (journal|grant|abstract|response), edit-ledger validation, and --strict exit codes (0/1/2)
- Explicit epistemic separation: always emits meaning_check="NEEDS-LLM"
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
    r"(?:\b(?:Fig(?:ure)?s?\.?|Table|Eq(?:uation)?s?\.?|Section)\s*S?\d+[a-z]?|(?:图|表|式)\s*\d+[a-z]?)",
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

# Protect abbreviations before clause/sentence splitting
ABBREV_RE = re.compile(r"\b(?:Fig|Figs|Eq|Eqs|Sec|No|Dr|Prof|Mr|Ms|vs|al|approx|ca|e\.g|i\.e)\.", re.IGNORECASE)
DECIMAL_RE = re.compile(r"\d+\.\d+")
CLAUSE_SPLIT_RE = re.compile(
    r"(?:;\s*|；\s*|\.\s+|。\s*|,\s+(?:whereas|while|but|however)\s+|，(?:但|而))",
    re.IGNORECASE,
)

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


def tokenize_document(raw: str, source_name: str = "manuscript") -> dict[str, Any]:
    masked, mapping = mask_protected(raw.replace("\r\n", "\n"))
    sentences: list[dict[str, Any]] = []
    acronyms: dict[str, dict[str, Any]] = {}
    sid = 0
    for p_idx, para in enumerate([p.strip() for p in re.split(r"\n\s*\n", masked) if p.strip()], start=1):
        # Protect abbreviations before sentence split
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


def split_clauses(text: str) -> list[str]:
    """Split text into clauses on ; . 。 ； , whereas/while/but/however ，但 ，而 while protecting decimals/abbreviations/math."""
    masked, mapping = mask_protected(text.replace("\r\n", "\n"))
    safe = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), masked)
    safe = DECIMAL_RE.sub(lambda m: m.group(0).replace(".", "__DOT__"), safe)
    clauses: list[str] = []
    for line in [ln.strip() for ln in re.split(r"\n+", safe) if ln.strip()]:
        if line.startswith("#"):
            continue
        for chunk in CLAUSE_SPLIT_RE.split(line):
            c = unmask_text(chunk.replace("__DOT__", ".").strip(" \t.;。；,"), mapping)
            if c:
                clauses.append(c)
    return clauses


def _clause_tokens(clause: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", clause.lower())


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


def align_clauses(orig_clauses: list[str], rev_clauses: list[str]) -> list[tuple[int, str, int, str]]:
    """Align original and revised clauses (1-to-1 when counts match, else monotonic token-similarity alignment)."""
    if not orig_clauses or not rev_clauses:
        return []
    if len(orig_clauses) == len(rev_clauses):
        return [(i, orig_clauses[i], i, rev_clauses[i]) for i in range(len(orig_clauses))]
    aligned: list[tuple[int, str, int, str]] = []
    used_rev: set[int] = set()
    for i, oc in enumerate(orig_clauses):
        ot = _clause_tokens(oc)
        best_j = -1
        best_score = 0.0
        for j, rc in enumerate(rev_clauses):
            if j in used_rev:
                continue
            rt = _clause_tokens(rc)
            sc = SequenceMatcher(None, ot, rt).ratio()
            if sc > best_score:
                best_score = sc
                best_j = j
        if best_j >= 0 and best_score >= 0.30:
            used_rev.add(best_j)
            aligned.append((i, oc, best_j, rev_clauses[best_j]))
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

    # Also support flat {"locked": [...], "banned": {"bad": "good"}}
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
    rows = revisions if isinstance(revisions, list) else (revisions.get("revision_table") or revisions.get("edits") or [])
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
        if not str(row.get("category") or row.get("edit_type") or "").strip():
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

    # 3. Clause-level hedge & negation migration detector
    orig_clauses = split_clauses(original)
    rev_clauses = split_clauses(revised)
    aligned = align_clauses(orig_clauses, rev_clauses)
    hedge_dropped_clauses: list[int] = []
    hedge_gained_clauses: list[int] = []
    neg_dropped_clauses: list[int] = []
    neg_gained_clauses: list[int] = []

    for oi, oc, ri, rc in aligned:
        ho = sum(_extract_clause_hedges(oc).values())
        hr = sum(_extract_clause_hedges(rc).values())
        if ho > 0 and hr < ho:
            hedge_dropped_clauses.append(oi)
        if hr > ho:
            hedge_gained_clauses.append(ri)

        no = sum(_extract_clause_negations(oc).values())
        nr = sum(_extract_clause_negations(rc).values())
        if nr < no:
            neg_dropped_clauses.append(oi)
        elif nr > no:
            neg_gained_clauses.append(ri)

    if hedge_dropped_clauses and hedge_gained_clauses:
        errors.append(
            f"clause_hedge_migration: hedge dropped in clause(s) {hedge_dropped_clauses} "
            f"and migrated to clause(s) {hedge_gained_clauses} (silent scientific claim shift)"
        )
    elif hedge_dropped_clauses:
        for oi in hedge_dropped_clauses:
            oc = orig_clauses[oi]
            # Find matched revised clause
            matched_rc = next((rc for o_idx, _, _, rc in aligned if o_idx == oi), "")
            if sum(_extract_clause_hedges(matched_rc).values()) == 0:
                warnings.append(
                    f"clause_hedge_dropped: clause {oi} lost all hedging markers (potential overstatement; NEEDS-LLM)"
                )

    if neg_dropped_clauses and neg_gained_clauses:
        errors.append(
            f"clause_negation_migration: negation dropped in clause(s) {neg_dropped_clauses} "
            f"and migrated to clause(s) {neg_gained_clauses}"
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

    # 5. AI hype clichés newly introduced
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

    # 7. Register-aware checks (journal | grant | abstract | response)
    reg = (register or "").strip().lower()
    if reg in {"journal", "grant", "abstract", "response"}:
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
        if reg == "response":
            def_hits = [m.group(0) for m in DEFENSIVE_TONE_RE.finditer(revised)]
            if def_hits:
                warnings.append(f"register_defensive_tone (response): non-diplomatic phrasing {sorted(set(def_hits))}")

        # Word/token count delta bound
        len_o, len_r = _visible_token_len(original), _visible_token_len(revised)
        if len_o >= 20:
            delta_ratio = abs(len_r - len_o) / len_o
            max_delta = {"abstract": 0.25, "journal": 0.35, "grant": 0.35, "response": 0.40}[reg]
            if delta_ratio > max_delta:
                warnings.append(f"register_length_delta ({reg}): token length changed by {delta_ratio:.1%} (limit {max_delta:.0%})")

    # 8. Glossary enforcement
    _check_glossary(original, revised, glossary, errors)

    # 9. Sentence-level edit-ledger completeness
    ledger_src = revisions if revisions is not None else (
        result_doc.get("revision_table") if isinstance(result_doc, dict) and "revision_table" in result_doc else None
    )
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
    """Adversarial self-test covering clause hedge migration, negation drop, units, 绝对误差 whitelist, AI clichés & --strict codes (0/1/2)."""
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

    # 2. Clause-level hedge migration (whole-paragraph count of 'may' stays 1 == 1!) -> strict exit 1
    mig_o = "Method A may improve yield; Method B did not change selectivity."
    mig_r = "Method A improves yield; Method B may not change selectivity."
    r_mig = audit_polish(mig_o, mig_r)
    assert not r_mig["passed"] and any("clause_hedge_migration" in e for e in r_mig["errors"]), f"Clause hedge migration missed: {r_mig}"
    assert _exit_code_for(r_mig, strict=True) == 1

    # 3. Negation drop -> strict exit 1
    neg_o = "Catalyst A did not reduce selectivity."
    neg_r = "Catalyst A reduced selectivity."
    r_neg = audit_polish(neg_o, neg_r)
    assert not r_neg["passed"] and any("negation_drift" in e for e in r_neg["errors"]), f"Negation drop missed: {r_neg}"
    assert _exit_code_for(r_neg, strict=True) == 1

    # 4. Numeric & unit conservation catch (350 °C -> 350 K, 12.5% -> 15.0%) -> strict exit 1
    unit_o = "We tested catalyst A at 350 °C with 12.5% conversion [1]."
    unit_r = "We tested catalyst A at 350 K with 15.0% conversion [1]."
    r_unit = audit_polish(unit_o, unit_r)
    assert not r_unit["passed"] and any("unit_drift" in e for e in r_unit["errors"]) and any("invariant_drift_numbers" in e for e in r_unit["errors"]), f"Unit/num drift missed: {r_unit}"
    assert _exit_code_for(r_unit, strict=True) == 1

    # 5. Chinese scientific whitelist exemption (绝对误差, 统计显著性, p < 0.05) -> 0 errors, 0 warnings, strict exit 0
    zh_o = "模型预测的绝对误差为 0.02 K，绝对温度保持在 300 K，差异具有统计显著性（p < 0.05）。"
    zh_r = "该模型预测的绝对误差为 0.02 K，绝对温度保持在 300 K，组间差异具有统计显著性（p < 0.05）。"
    r_zh = audit_polish(zh_o, zh_r)
    assert r_zh["passed"] and r_zh["strict_passed"] and r_zh["warning_count"] == 0, f"Whitelist false positive: {r_zh}"
    assert _exit_code_for(r_zh, strict=True) == 0

    # 6. AI cliché injection (no hard errors -> warning -> --strict exit code 2!)
    cli_o = "This study examines catalyst stability over 50 h."
    cli_r = "This groundbreaking study delves into the ever-evolving tapestry of catalyst stability over 50 h."
    r_cli = audit_polish(cli_o, cli_r)
    assert r_cli["passed"] and r_cli["warning_count"] >= 1 and any("ai_cliche_introduced" in w for w in r_cli["warnings"]), f"AI cliché missed: {r_cli}"
    assert _exit_code_for(r_cli, strict=True) == 2

    # ZH AI cliché check
    zh_cli_o = "本研究分析了钙钛矿薄膜的界面钝化机制。"
    zh_cli_r = "本研究毋庸置疑地分析了具有深远意义的钙钛矿薄膜界面钝化机制。"
    r_zh_cli = audit_polish(zh_cli_o, zh_cli_r)
    assert any("ai_cliche_introduced" in w for w in r_zh_cli["warnings"]) and _exit_code_for(r_zh_cli, strict=True) == 2

    # 7. Register check (contraction in journal) & incomplete edit-ledger -> exit code 2 under --strict
    reg_o = "These values do not differ."
    reg_r = "These values don't differ."
    r_reg = audit_polish(reg_o, reg_r, register="journal", revisions=[{"original": reg_o, "revised": reg_r}])
    assert r_reg["passed"] and any("register_contraction" in w for w in r_reg["warnings"]) and any("incomplete_edit_ledger" in w for w in r_reg["warnings"])
    assert _exit_code_for(r_reg, strict=True) == 2

    print("polish_auditor.py V3 self-test PASSED (clause migration, negation, units, whitelist, clichés, register & --strict 0/1/2 verified)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Academic language polishing tokenizer & deterministic clause-aware auditor V3 (Writing-02).")
    sub = ap.add_subparsers(dest="cmd")

    p_tok = sub.add_parser("tokenize", help="Tokenize manuscript into protected sentence units and extract acronyms")
    p_tok.add_argument("--input", required=True)
    p_tok.add_argument("--out", required=True)

    p_au = sub.add_parser("audit", help="Audit polished text against original for clause migration, invariants, clichés & register")
    p_au.add_argument("--original", required=True)
    p_au.add_argument("--revised", required=True)
    p_au.add_argument("--glossary")
    p_au.add_argument("--revisions", help="Optional JSON file containing sentence-level edit ledger")
    p_au.add_argument("--register", choices=["journal", "grant", "abstract", "response"], help="Target academic register")
    p_au.add_argument("--strict", action="store_true", help="Exit 1 on errors, 2 on warnings, 0 only when clean")
    p_au.add_argument("--case")
    p_au.add_argument("--result")
    p_au.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if args.cmd == "tokenize":
        inp = Path(args.input)
        res = tokenize_document(inp.read_text(encoding="utf-8-sig", errors="replace"), inp.name)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Tokenized {res['sentence_count']} sentences and {len(res['acronyms'])} acronyms.")
        return 0
    if args.cmd == "audit":
        o_txt = Path(args.original).read_text(encoding="utf-8-sig", errors="replace")
        r_txt = Path(args.revised).read_text(encoding="utf-8-sig", errors="replace")
        gl = json.loads(Path(args.glossary).read_text(encoding="utf-8-sig")) if args.glossary and Path(args.glossary).exists() else None
        rev_doc = json.loads(Path(args.revisions).read_text(encoding="utf-8-sig")) if args.revisions and Path(args.revisions).exists() else None
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        res_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).exists() else None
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
