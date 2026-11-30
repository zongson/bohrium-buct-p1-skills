#!/usr/bin/env python3
"""RED candidate: direct-on-result Writing-08 evidence drafter and safe auditor.

Core workflow (three commands):
  prepare        Index the actual corpus, write/merge /app/output/result.json, and emit
                 a literature-evidence-only Markdown comparison draft.
  audit          Rebuild the registry from --input-dir (or read legacy --matrix), read prose
                 and tables directly from result.json, and optionally publish --final-out.
  verify_contract.py
                 Independently verify the original Harbor contract.

HARD_ERROR is deliberately limited to objective defects: unregistered citations, explicit
unfinished markers, malformed/unreadable required inputs, and case/output-contract errors.
Missing/weak gaps, contribution anchors, boundaries, taxonomy and prose style are advisories.
The final guard NEVER deletes or truncates an existing final manuscript.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import tempfile
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Non-citation masks so code/math brackets aren't misread as numeric citations
FENCED_CODE_RE = re.compile(r"(?m)^[ \t]{0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^[ \t]{0,3}\1[ \t]*(?:\n|$)|\Z)")
INLINE_CODE_RE = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)
DISPLAY_MATH_RE = re.compile(r"\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]")
INLINE_MATH_RE = re.compile(r"(?<!\\)\$(?!\$)(?!\s)(?:\\.|[^$\n])+?(?<!\s)(?<!\\)\$|\\\([\s\S]*?\\\)")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\([^)\n]*\)")

# Gate 1 (ADVISORY_WARN): Anti-cliché opening hints (EN & ZH)
CLICHE_OPENERS: list[tuple[str, re.Pattern[str]]] = [
    ("EN: With the rapid development", re.compile(r"\bwith\s+the\s+rapid\s+development\b", re.I)),
    ("EN: In recent years ... attracted", re.compile(r"\bin\s+recent\s+years,?.{0,70}(?:has|have)?\s*(?:attracted|gained|received|drawn)\b", re.I)),
    ("EN: plays a crucial/pivotal role", re.compile(r"\bplays?\s+a\s+(?:crucial|pivotal|vital|key|important|central)\s+role\b", re.I)),
    ("EN: has witnessed rapid", re.compile(r"\bhas\s+witnessed\s+rapid\b", re.I)),
    ("EN: has become a hot topic", re.compile(r"\bhas\s+become\s+a\s+hot\s+(?:topic|research\s+area)\b", re.I)),
    ("ZH: 随着...快速发展", re.compile(r"随着.{0,35}(?:快速发展|迅猛发展|蓬勃发展|飞速发展)")),
    ("ZH: 近年来...受到广泛关注", re.compile(r"近年来[，,]?.{0,35}(?:受到了广泛关注|引起了广泛关注|备受关注|成为研究热点)")),
    ("ZH: 在当今社会", re.compile(r"在当今(?:社会|时代|世界)")),
    ("ZH: 扮演着至关重要的角色", re.compile(r"扮演着(?:至关重要|举足轻重|不可或缺)的角色")),
]

# Gate 2 (ADVISORY_WARN): Chronological / paper-by-paper laundry list sentence starters
LAUNDRY_SENTENCE_RE = re.compile(
    r"^\s*(?:"
    r"(?:In|By|During)\s+(?:19|20)\d{2}\s*,|"
    r"(?:19|20)\d{2}\s*年[，,]?|"
    r"[A-Z][A-Za-z\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.?)?\s*\((?:19|20)\d{2}[a-z]?\)\s+"
    r"(?:proposed|introduced|presented|developed|designed|built|used|utilized|applied|explored|investigated|studied|showed|demonstrated|formulated|extended)|"
    r"[\u4e00-\u9fff]{2,4}(?:等)?\s*[（(](?:19|20)\d{2}[a-z]?[)）]\s*(?:提出|设计|构建|引入|采用|使用|研究|分析|开发|改进)"
    r")",
    re.UNICODE,
)
SYNTHESIS_CUE_RE = re.compile(
    r"\b(?:however|whereas|in\s+contrast|unlike|conversely|trade-?off|compared\s+(?:to|with)|similarly|collectively|both\s+paradigms|across\s+these)\b|"
    r"相比之下|然而|与此相反|不同之处在于|共同局限|权衡|相较于",
    re.I,
)

# Gate 3 (HARD_ERROR): Citation extractors
LATEX_CITE_RE = re.compile(r"\\cite[a-z]*\{([^}]+)\}")
PANDOC_CITE_RE = re.compile(r"\[(@[A-Za-z0-9_:\-\.]+(?:\s*[;,]\s*@[A-Za-z0-9_:\-\.]+)*)\]")
NUMERIC_CITE_RE = re.compile(r"(?<!\\)\[(\s*\d+(?:\s*(?:[-–—~]|,\s*)\s*\d+)*\s*)\](?!\s*[\(:])")
PAREN_AY_RE = re.compile(r"\(([^()\n]{2,160}?(?:19|20)\d{2}[a-z]?[^()\n]{0,30})\)|（([^（）\n]{2,160}?(?:19|20)\d{2}[a-z]?[^（）\n]{0,30})）")
AY_NAME = r"(?:[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’\-]+|[\u4e00-\u9fff]{2,4})"
AY_TAIL = r"(?:\s+(?:and|&|与|和)\s+" + AY_NAME + r"|\s+et\s+al\.?|等)?"
AY_PAIR_RE = re.compile(
    r"^\s*(?P<surname>" + AY_NAME + r")" + AY_TAIL +
    r"\s*[,，]?\s*(?P<year>(?:19|20)\d{2})[a-z]?\s*$"
)
NARRATIVE_AY_RE = re.compile(
    r"(?<![A-Za-z0-9_\u4e00-\u9fff])(?P<surname>" + AY_NAME + r")" + AY_TAIL +
    r"\s*[（(](?P<year>(?:19|20)\d{2})[a-z]?[）)]"
)
NON_AUTHOR_WORDS = {
    "table", "figure", "fig", "section", "sec", "eq", "equation", "appendix", "chapter",
    "case", "step", "phase", "model", "dataset", "benchmark", "version", "release",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december", "spring", "summer", "autumn", "fall", "winter",
    "since", "from", "until", "before", "after", "between", "during", "around", "circa",
    "in", "by", "as", "of", "the", "for", "with", "about", "approx", "roughly", "see", "e.g", "i.e",
    "study", "studies", "work", "works", "method", "methods", "baseline", "baselines",
    "approach", "framework", "system", "algorithm", "protocol", "survey", "review",
    "report", "data", "results", "experiment", "analysis", "gap", "theme", "group", "axis",
}

# Gate 5 (ADVISORY_WARN): Overclaims & Gate 6 (HARD_ERROR): Placeholders
OVERCLAIM_WARN_RE = re.compile(
    r"\b(proves\s+definitively|first\s+ever|universally\s+outperforms|completely\s+solves|guarantees\s+optimal)\b|首次彻底解决|完全消除了所有",
    re.I,
)
NO_PRIOR_WORK_RE = re.compile(r"\bno\s+prior\s+(?:work|study|studies|research)\s+(?:exists|has\s+explored)\b", re.I)
PLACEHOLDER_RE = re.compile(
    r"\b(TODO|TBD|XXX|FIXME)\b|\[insert\b|待补充|待完善|\[引用待补\]",
    re.I,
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

# Flexible key-alias sets for direct-on-output reading from result.json or evidence_traceability.json
GAP_LIST_KEYS = ("gap_to_evidence", "research_gaps", "gaps", "identified_gaps", "gap_matrix", "gap_table")
GAP_CITE_KEYS = ("limitation_citations", "evidence_citations", "supporting_citations", "cited_limitations", "derived_from", "citations", "sources", "refs")
CONTRIB_LIST_KEYS = ("contributions", "contribution_matrix", "contribution_to_evidence", "contribution_anchors", "core_contributions", "contribution_table")
CONTRIB_ANCHOR_KEYS = ("author_evidence_anchors", "manuscript_anchors", "anchors", "evidence_anchors", "manuscript_evidence", "sections", "manuscript_anchor")
TAXONOMY_LIST_KEYS = ("taxonomy_groups", "related_work_matrix", "comparison_matrix", "themes", "taxonomy", "related_work_themes")
TAXONOMY_CITE_KEYS = ("citations", "representative_works", "works", "papers", "sources", "refs")
BOUNDARY_KEYS = ("boundary", "scope_boundary", "applicability_scope", "applicability_boundary", "scope_limit", "limitations_boundary")


# ---------------------------------------------------------------------------
# Helpers: Masking, Brace-Depth BibTeX, Schema-Adaptive Corpus Ingestion
# ---------------------------------------------------------------------------

def mask_non_prose(text: str) -> str:
    s = FENCED_CODE_RE.sub(" ", text)
    s = DISPLAY_MATH_RE.sub(" ", s)
    s = INLINE_CODE_RE.sub(" ", s)
    s = INLINE_MATH_RE.sub(" ", s)
    s = MD_LINK_RE.sub(" ", s)
    return s


def strip_latex(s: str) -> str:
    s = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", s)
    return re.sub(r"[{}]", "", s).strip()


def extract_surnames(authors_raw: Any) -> list[str]:
    if isinstance(authors_raw, list):
        items = [str(a) for a in authors_raw]
    else:
        raw = str(authors_raw or "").strip()
        if not raw:
            return []
        if re.search(r"\band\b", raw, re.I):
            items = re.split(r"\s+\band\b\s+", raw, flags=re.I)
        elif ";" in raw:
            items = raw.split(";")
        elif CJK_RE.search(raw):
            items = re.split(r"[,，、]", raw)
        else:
            items = [raw]
    out: list[str] = []
    for a in items:
        a = strip_latex(a).strip()
        if not a or a.lower() in {"others", "et al", "et al.", "等"}:
            continue
        if CJK_RE.search(a):
            out.append(a)
        elif "," in a:
            out.append(a.split(",", 1)[0].strip().lower())
        else:
            parts = a.split()
            if parts:
                out.append(parts[-1].strip(".,").lower())
    return list(dict.fromkeys(out))


def parse_bibtex_brace_depth(text: str, source_file: str) -> list[dict[str, Any]]:
    """Brace-depth-aware BibTeX parser (handles nested braces like {CO$_2$})."""
    entries: list[dict[str, Any]] = []
    i, n = 0, len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@([a-zA-Z]+)\s*([{(])", text[at:])
        if not m:
            i = at + 1
            continue
        etype, open_ch = m.group(1).lower(), m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        pos = at + m.end()
        depth, start = 1, pos
        while pos < n and depth > 0:
            if text[pos] == open_ch:
                depth += 1
            elif text[pos] == close_ch:
                depth -= 1
            pos += 1
        body = text[start : pos - 1].strip()
        i = pos
        if etype in {"comment", "preamble", "string"}:
            continue
        comma = body.find(",")
        if comma == -1:
            continue
        key = body[:comma].strip()
        rest = body[comma + 1 :].strip()
        fields: dict[str, str] = {}
        p, mlen = 0, len(rest)
        while p < mlen:
            while p < mlen and rest[p] in " \t\r\n,":
                p += 1
            fm = re.match(r"([a-zA-Z0-9_\-]+)\s*=\s*", rest[p:])
            if not fm:
                break
            fname = fm.group(1).lower()
            p += fm.end()
            if p >= mlen:
                break
            if rest[p] == "{":
                d, s0 = 1, p + 1
                p += 1
                while p < mlen and d > 0:
                    if rest[p] == "{":
                        d += 1
                    elif rest[p] == "}":
                        d -= 1
                    p += 1
                val = rest[s0 : p - 1].strip()
            elif rest[p] == '"':
                s0 = p + 1
                p += 1
                while p < mlen and not (rest[p] == '"' and rest[p - 1] != "\\"):
                    p += 1
                val = rest[s0:p].strip()
                p += 1
            else:
                s0 = p
                while p < mlen and rest[p] not in ",\r\n":
                    p += 1
                val = rest[s0:p].strip()
            fields[fname] = re.sub(r"\s+", " ", val)
        entries.append({
            "citekey": key,
            "entry_type": etype,
            "source_file": source_file,
            "title": strip_latex(fields.get("title", "")),
            "year": fields.get("year", "").strip(),
            "authors": fields.get("author", "").strip(),
            "surnames": extract_surnames(fields.get("author", "")),
            "venue": strip_latex(fields.get("journal") or fields.get("booktitle") or ""),
            "doi": re.sub(r"^https?://(?:dx\.)?doi\.org/", "", fields.get("doi", "").strip(), flags=re.I),
            "problem_axis": fields.get("keywords", "").strip(),
            "method_paradigm": fields.get("method", fields.get("method_paradigm", "")).strip(),
            "dataset": fields.get("dataset", fields.get("evaluation", "")).strip(),
            "core_assumption": fields.get("core_assumption", fields.get("assumption", "")).strip(),
            "strength": fields.get("strength", fields.get("advantage", "")).strip(),
            "limitation": fields.get("limitation", fields.get("limitations", fields.get("note", ""))).strip(),
        })
    return entries


def parse_markdown_notes(text: str, source_file: str) -> list[dict[str, Any]]:
    """Schema-adaptive extraction from Markdown literature notes (tables, `[n]` lists, or `@key` bullets)."""
    entries: list[dict[str, Any]] = []

    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        if "|" in lines[idx] and idx + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", lines[idx + 1]):
            headers = [h.strip().lower() for h in lines[idx].strip().strip("|").split("|")]
            if any(h in headers for h in ("citekey", "key", "id", "title", "paper", "author", "authors", "author(s)", "作者", "标题")):
                idx += 2
                row_num = 0
                while idx < len(lines) and "|" in lines[idx] and lines[idx].strip():
                    cells = [c.strip() for c in lines[idx].strip().strip("|").split("|")]
                    if len(cells) >= 2:
                        row_num += 1
                        row = {headers[j]: cells[j] for j in range(min(len(headers), len(cells)))}
                        key = row.get("citekey") or row.get("key") or row.get("id") or f"{Path(source_file).stem}_t{row_num}"
                        key = key.strip("`[]@ ")
                        title = row.get("title") or row.get("paper") or row.get("标题") or ""
                        authors = row.get("authors") or row.get("author") or row.get("author(s)") or row.get("作者") or row.get("作者们") or ""
                        yr_m = re.search(r"(19|20)\d{2}", row.get("year") or row.get("年份") or title or authors)
                        entries.append({
                            "citekey": key,
                            "source_file": source_file,
                            "title": title,
                            "year": yr_m.group(0) if yr_m else "",
                            "authors": authors,
                            "surnames": extract_surnames(authors),
                            "venue": row.get("venue") or row.get("journal") or "",
                            "doi": row.get("doi") or "",
                            "problem_axis": row.get("problem_axis") or row.get("axis") or row.get("problem") or "",
                            "method_paradigm": row.get("method_paradigm") or row.get("method") or row.get("paradigm") or row.get("路线") or "",
                            "dataset": row.get("dataset") or row.get("benchmark") or row.get("evaluation") or "",
                            "core_assumption": row.get("core_assumption") or row.get("assumption") or row.get("假设") or "",
                            "strength": row.get("strength") or row.get("advantage") or row.get("benefit") or row.get("优势") or "",
                            "limitation": row.get("limitation") or row.get("limitations") or row.get("局限") or "",
                        })
                    idx += 1
                continue
        idx += 1

    for m in re.finditer(r"(?m)^\s*\[(\d+)\]\s+(.+)$", text):
        num, body = m.group(1), m.group(2).strip()
        yr_m = re.search(r"\b((?:19|20)\d{2})\b", body)
        doi_m = re.search(r"(10\.\d{4,9}/\S+)", body)
        first_seg = body.split(".", 1)[0]
        entries.append({
            "citekey": num,
            "numeric_index": int(num),
            "source_file": source_file,
            "title": body,
            "year": yr_m.group(1) if yr_m else "",
            "authors": first_seg,
            "surnames": extract_surnames(first_seg),
            "venue": "",
            "doi": doi_m.group(1).rstrip(".,;)") if doi_m else "",
            "problem_axis": "",
            "method_paradigm": "",
            "dataset": "",
            "limitation": "",
        })

    for m in re.finditer(r"(?m)^(?:[-*]\s+|#{2,4}\s+)\[@?([A-Za-z][A-Za-z0-9_:\-\.]+)\]\s*:?\s*(.+)$", text):
        key, body = m.group(1).strip(), m.group(2).strip()
        yr_m = re.search(r"\b((?:19|20)\d{2})\b", body)
        entries.append({
            "citekey": key,
            "source_file": source_file,
            "title": body,
            "year": yr_m.group(1) if yr_m else "",
            "authors": body.split("(", 1)[0].strip() if "(" in body else "",
            "surnames": extract_surnames(body.split("(", 1)[0] if "(" in body else ""),
            "venue": "",
            "doi": "",
            "problem_axis": "",
            "method_paradigm": "",
            "dataset": "",
            "limitation": "",
        })

    return entries


def build_matrix(input_dir: Path) -> dict[str, Any]:
    """Schema-adaptively ingest .bib / .json / .jsonl / .csv / .md literature files."""
    registry: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    seen_dois: dict[str, str] = {}
    seen_titles: dict[str, str] = {}
    next_num = 1

    def _register(rec: dict[str, Any]) -> None:
        nonlocal next_num
        ck = str(rec.get("citekey", "")).strip()
        if not ck or ck in registry:
            return
        rec["citekey"] = ck
        rec["source_locator"] = f"{rec.get('source_file', '')}#citekey={ck}"
        for field in ("core_assumption", "strength", "limitation", "dataset", "method_paradigm", "problem_axis"):
            rec[field] = str(rec.get(field) or "").strip()
        if "numeric_index" not in rec:
            rec["numeric_index"] = int(ck) if ck.isdigit() else next_num
        next_num = max(next_num, int(rec["numeric_index"]) + 1)
        doi = str(rec.get("doi") or "").strip().lower()
        if doi:
            if not DOI_RE.match(doi):
                warnings.append(f"BAD_DOI_FORMAT ({ck}): {doi}")
            elif doi in seen_dois:
                warnings.append(f"POSSIBLE_DUPLICATE_DOI: {ck} duplicates {seen_dois[doi]} ({doi})")
            else:
                seen_dois[doi] = ck
        nt = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(rec.get("title", "")).lower()).strip()
        if len(nt) >= 12:
            if nt in seen_titles:
                warnings.append(f"POSSIBLE_DUPLICATE_TITLE: {ck} duplicates {seen_titles[nt]}")
            else:
                seen_titles[nt] = ck
        registry[ck] = rec

    all_files = sorted(p for p in input_dir.rglob("*") if p.is_file())
    for p in all_files:
        if p.name in {"case.json", "task.md"}:
            continue
        suf = p.suffix.lower()
        rel = p.relative_to(input_dir).as_posix()
        if suf == ".bib":
            for r in parse_bibtex_brace_depth(p.read_text(encoding="utf-8-sig", errors="replace"), rel):
                _register(r)
        elif suf == ".json":
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            items = data if isinstance(data, list) else (data.get("papers") or data.get("references") or data.get("entries") or data.get("literature") or [])
            if isinstance(items, list):
                for idx, it in enumerate(items, start=1):
                    if not isinstance(it, dict):
                        continue
                    k = str(it.get("citekey") or it.get("key") or it.get("id") or f"{p.stem}_{idx}")
                    if it.get("title") or it.get("doi") or it.get("authors"):
                        auth = it.get("authors") or it.get("author") or ""
                        _register({
                            "citekey": k,
                            "source_file": rel,
                            "title": str(it.get("title", "")),
                            "year": str(it.get("year", "")),
                            "authors": ", ".join(auth) if isinstance(auth, list) else str(auth),
                            "surnames": extract_surnames(auth),
                            "venue": str(it.get("venue") or it.get("journal") or it.get("booktitle") or ""),
                            "doi": re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(it.get("doi", "")).strip(), flags=re.I),
                            "problem_axis": str(it.get("problem_axis") or it.get("axis") or ""),
                            "method_paradigm": str(it.get("method_paradigm") or it.get("paradigm") or it.get("method") or ""),
                            "dataset": str(it.get("dataset") or it.get("benchmark") or it.get("evaluation") or ""),
                            "core_assumption": str(it.get("core_assumption") or it.get("assumption") or ""),
                            "strength": str(it.get("strength") or it.get("advantage") or ""),
                            "limitation": str(it.get("limitation") or it.get("limitations") or ""),
                        })
        elif suf == ".jsonl":
            for idx, line in enumerate(p.read_text(encoding="utf-8-sig", errors="replace").splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    it = json.loads(line)
                except Exception:
                    continue
                if isinstance(it, dict) and (it.get("title") or it.get("doi")):
                    k = str(it.get("citekey") or it.get("id") or f"{p.stem}_{idx}")
                    auth = it.get("authors") or it.get("author") or ""
                    _register({
                        "citekey": k,
                        "source_file": rel,
                        "title": str(it.get("title", "")),
                        "year": str(it.get("year", "")),
                        "authors": ", ".join(auth) if isinstance(auth, list) else str(auth),
                        "surnames": extract_surnames(auth),
                        "venue": str(it.get("venue") or it.get("journal") or ""),
                        "doi": str(it.get("doi", "")),
                        "problem_axis": str(it.get("problem_axis", "")),
                        "method_paradigm": str(it.get("method_paradigm", "")),
                        "dataset": str(it.get("dataset") or it.get("evaluation") or ""),
                        "core_assumption": str(it.get("core_assumption") or it.get("assumption") or ""),
                        "strength": str(it.get("strength") or it.get("advantage") or ""),
                        "limitation": str(it.get("limitation") or it.get("limitations") or ""),
                    })
        elif suf == ".csv":
            try:
                with p.open("r", encoding="utf-8-sig", newline="") as fh:
                    for idx, row in enumerate(csv.DictReader(fh), start=1):
                        low = {str(k).strip().lower(): str(v or "").strip() for k, v in row.items() if k}
                        if low.get("title") or low.get("doi"):
                            k = low.get("citekey") or low.get("key") or low.get("id") or f"{p.stem}_{idx}"
                            auth = low.get("authors") or low.get("author") or ""
                            _register({
                                "citekey": k,
                                "source_file": rel,
                                "title": low.get("title", ""),
                                "year": low.get("year", ""),
                                "authors": auth,
                                "surnames": extract_surnames(auth),
                                "venue": low.get("venue") or low.get("journal") or "",
                                "doi": low.get("doi", ""),
                                "problem_axis": low.get("problem_axis", ""),
                                "method_paradigm": low.get("method_paradigm") or low.get("method") or "",
                                "dataset": low.get("dataset") or low.get("benchmark") or low.get("evaluation") or "",
                                "core_assumption": low.get("core_assumption") or low.get("assumption") or "",
                                "strength": low.get("strength") or low.get("advantage") or "",
                                "limitation": low.get("limitation") or low.get("limitations") or "",
                            })
            except Exception:
                continue
        elif suf == ".md":
            for r in parse_markdown_notes(p.read_text(encoding="utf-8-sig", errors="replace"), rel):
                _register(r)

    clusters: dict[str, list[str]] = {}
    for ck, rec in registry.items():
        bucket = rec.get("method_paradigm") or rec.get("problem_axis") or "unclassified_needs_thematic_grouping"
        clusters.setdefault(bucket, []).append(ck)

    taxonomy_skeleton = []
    for idx, (label, keys) in enumerate(clusters.items(), start=1):
        taxonomy_skeleton.append({
            "group_id": f"G{idx}",
            "axis": "method_paradigm_or_problem_axis",
            "label": label,
            "citations": keys,
            "needs_subsplit": len(keys) > 5,
        })

    return {
        "reference_count": len(registry),
        "citation_registry": registry,
        "taxonomy_skeleton": taxonomy_skeleton,
        "metadata_warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Direct-on-result preparation and literature-only comparison drafting
# ---------------------------------------------------------------------------

FINAL_TEXT_KEYS = (
    "introduction_and_related_work", "intro_and_related_work", "main_result",
    "primary_result", "deliverable", "manuscript_markdown", "content",
)


def _atomic_write_text(path: Path, text: str) -> None:
    """Write a new file atomically without ever deleting an existing final first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as fh:
        tmp = Path(fh.name)
        fh.write(text)
    try:
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _markdown_cell(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text.replace("|", "\\|") if text else "—"


def literature_comparison_rows(matrix: dict[str, Any]) -> list[dict[str, Any]]:
    """Return editable comparison records using only fields present in indexed evidence."""
    rows: list[dict[str, Any]] = []
    registry = matrix.get("citation_registry") or {}
    for key, rec in registry.items():
        if not isinstance(rec, dict):
            continue
        rows.append({
            "group_id": f"RW{len(rows) + 1}",
            "theme": str(rec.get("method_paradigm") or rec.get("problem_axis") or "Unclassified in supplied record"),
            "citations": [str(key)],
            "title": str(rec.get("title") or ""),
            "core_assumption": str(rec.get("core_assumption") or ""),
            "strength": str(rec.get("strength") or ""),
            "limitation": str(rec.get("limitation") or ""),
            "dataset": str(rec.get("dataset") or ""),
            "source_locator": str(rec.get("source_locator") or rec.get("source_file") or ""),
            "evidence_policy": "Indexed fields only; em dash in Markdown means the field was absent, not a scientific null result.",
        })
    return rows


def render_literature_comparison(matrix: dict[str, Any]) -> str:
    rows = literature_comparison_rows(matrix)
    lines = [
        "# Literature-Evidence Comparison Draft",
        "",
        "> Working draft generated from indexed records. Cells are source-field transcriptions; "
        "compare and synthesize them in result.json. An em dash means the record did not supply that field.",
        "> No research conclusion, causal relation, numerical result, or missing field is inferred here.",
        "",
        "| Theme / route | Registered work | Core assumption (indexed) | Strength (indexed) | Concrete limitation (indexed) | Dataset / evaluation (indexed) | Source locator |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        work = f"[@{row['citations'][0]}] {row['title']}"
        lines.append(
            "| " + " | ".join(_markdown_cell(row[k]) for k in
                ("theme",)) + " | " + _markdown_cell(work) + " | " +
            " | ".join(_markdown_cell(row[k]) for k in
                ("core_assumption", "strength", "limitation", "dataset", "source_locator")) + " |"
        )
    if not rows:
        lines.append("| — | — | — | — | — | — | — |")
    lines.extend([
        "",
        "## Agent synthesis reminders (advisory)",
        "- Group the rows by actual problem/method/evaluation assumptions; do not turn this table into a chronological list.",
        "- Derive a gap only where the indexed limitation text supports it; distinguish that evidence from the author synthesis.",
        "- Bind contributions only to anchors actually present in author materials; missing material remains an uncertainty.",
        "",
    ])
    return "\n".join(lines)


def _seed_schema_value(spec: Any, field_name: str = "") -> Any:
    if not isinstance(spec, dict):
        return ""
    if field_name == "status" and isinstance(spec.get("enum"), list) and "partial" in spec["enum"]:
        return "partial"
    if isinstance(spec.get("enum"), list) and spec["enum"]:
        return spec["enum"][0]
    typ = spec.get("type")
    if typ == "object" or isinstance(spec.get("properties"), dict):
        out: dict[str, Any] = {}
        props = spec.get("properties") if isinstance(spec.get("properties"), dict) else {}
        for req in spec.get("required") or []:
            if isinstance(req, str):
                out[req] = _seed_schema_value(props.get(req, {}), req)
        return out
    if typ == "array":
        return []
    if typ == "boolean":
        return False
    if typ in ("integer", "number"):
        return 0
    if typ == "null":
        return None
    return ""


def _seed_contract_defaults(case_doc: dict[str, Any], result: dict[str, Any]) -> None:
    contract = case_doc.get("output_contract")
    if not isinstance(contract, dict):
        return
    root = contract.get("result_json") if isinstance(contract.get("result_json"), dict) else (
        contract.get("schema") if isinstance(contract.get("schema"), dict) else contract
    )
    props = root.get("properties") if isinstance(root, dict) and isinstance(root.get("properties"), dict) else {}
    required = list(root.get("required") or []) if isinstance(root, dict) else []
    for box in (contract, root):
        if not isinstance(box, dict):
            continue
        for key in ("required_fields", "result_json_fields", "fields"):
            raw = box.get(key)
            if isinstance(raw, dict):
                required.extend(raw.keys())
            elif isinstance(raw, list):
                required.extend(x if isinstance(x, str) else x.get("name") for x in raw if isinstance(x, (str, dict)))
    for name in required:
        if isinstance(name, str) and name not in result and name != "case_id":
            result[name] = _seed_schema_value(props.get(name, {}), name)


def prepare_result(input_dir: Path, case_path: Path, result_path: Path, comparison_path: Path) -> dict[str, Any]:
    matrix = build_matrix(input_dir)
    case_doc = json.loads(case_path.read_text(encoding="utf-8-sig"))
    if result_path.exists():
        result = json.loads(result_path.read_text(encoding="utf-8-sig"))
        if not isinstance(result, dict):
            raise ValueError("Existing result.json root is not an object; refusing to overwrite it.")
    else:
        result = {}
    result["case_id"] = case_doc.get("case_id")
    result.setdefault("status", "partial")
    result.setdefault("sources", sorted((matrix.get("citation_registry") or {}).keys()))
    result.setdefault("uncertainty", ["Comparison cells omit fields absent from the indexed records; verify semantic synthesis against original sources."])
    result.setdefault("change_records", [{"action": "prepare", "description": "Indexed supplied literature; preserved any existing prose and writing tables."}])
    result.setdefault("introduction_and_related_work", "")
    if not result.get("related_work_matrix"):
        result["related_work_matrix"] = literature_comparison_rows(matrix)
    result.setdefault("gap_to_evidence", [])
    result.setdefault("contributions", [])
    _seed_contract_defaults(case_doc, result)
    comparison = render_literature_comparison(matrix)
    _atomic_write_text(comparison_path, comparison)
    _atomic_write_text(result_path, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return {
        "reference_count": matrix["reference_count"],
        "comparison_rows": len(literature_comparison_rows(matrix)),
        "result_path": str(result_path),
        "comparison_path": str(comparison_path),
        "existing_result_preserved_and_merged": True,
    }


def resolve_result_prose(result_doc: dict[str, Any] | None) -> tuple[str, str]:
    if not isinstance(result_doc, dict):
        return "", ""
    for key in FINAL_TEXT_KEYS:
        val = result_doc.get(key)
        if isinstance(val, str) and val.strip():
            return val, key
        if isinstance(val, dict):
            for nested in ("markdown", "text", "content"):
                if isinstance(val.get(nested), str) and val[nested].strip():
                    return val[nested], f"{key}.{nested}"
    return "", ""


# ---------------------------------------------------------------------------
# Gate 7 Helper: Recursive output_contract + case_id Validator
# ---------------------------------------------------------------------------

def _check_contract_node(spec: Any, val: Any, path: str, errors: list[str]) -> None:
    if not isinstance(spec, dict):
        return
    et = spec.get("type")
    if isinstance(et, str) and et in JSON_TYPES:
        ok = isinstance(val, JSON_TYPES[et])
        if et in ("integer", "number") and isinstance(val, bool):
            ok = False
        if not ok:
            errors.append(f"Gate 7 (Contract): {path} expected '{et}', got {type(val).__name__}")
            return
    if isinstance(spec.get("enum"), list) and val not in spec["enum"]:
        errors.append(f"Gate 7 (Contract): {path} value {val!r} not in enum {spec['enum']}")
    if isinstance(val, list) and isinstance(spec.get("items"), dict):
        for idx, item in enumerate(val):
            _check_contract_node(spec["items"], item, f"{path}[{idx}]", errors)
    if isinstance(val, dict):
        req = spec.get("required")
        if isinstance(req, list):
            for k in req:
                if isinstance(k, str) and k not in val:
                    errors.append(f"Gate 7 (Contract): {path} missing required key '{k}'")
        props = spec.get("properties")
        if isinstance(props, dict):
            for k, sub in props.items():
                if k in val and isinstance(sub, dict):
                    _check_contract_node(sub, val[k], f"{path}.{k}", errors)


def _validate_contract(case_doc: dict[str, Any], result_doc: Any, errors: list[str]) -> None:
    if not isinstance(result_doc, dict):
        errors.append("Gate 7 (Contract): result.json root must be a JSON object.")
        return
    if "case_id" not in case_doc or "case_id" not in result_doc:
        errors.append("Gate 7 (Contract): both case.json and result.json must contain 'case_id'.")
    elif result_doc["case_id"] != case_doc["case_id"] or type(result_doc["case_id"]) is not type(case_doc["case_id"]):
        errors.append(
            f"Gate 7 (Contract): case_id mismatch: expected {case_doc['case_id']!r} ({type(case_doc['case_id']).__name__}), "
            f"got {result_doc['case_id']!r} ({type(result_doc['case_id']).__name__})."
        )
    oc = case_doc.get("output_contract")
    if isinstance(oc, dict):
        root = oc.get("result_json") if isinstance(oc.get("result_json"), dict) else (oc.get("schema") if isinstance(oc.get("schema"), dict) else oc)
        _check_contract_node(root, result_doc, "result", errors)
        for box in (oc, root):
            if not isinstance(box, dict):
                continue
            for fk in ("required_fields", "result_json_fields", "fields"):
                raw = box.get(fk)
                names: list[str] = []
                if isinstance(raw, dict):
                    names = list(raw.keys())
                elif isinstance(raw, list):
                    for e in raw:
                        if isinstance(e, str):
                            names.append(e)
                        elif isinstance(e, dict) and e.get("name") and e.get("required", True):
                            names.append(str(e["name"]))
                for nm in names:
                    if nm not in result_doc:
                        errors.append(f"Gate 7 (Contract): missing required field '{nm}'.")
    elif isinstance(oc, list):
        for e in oc:
            if isinstance(e, str) and e.isidentifier() and e not in result_doc:
                errors.append(f"Gate 7 (Contract): missing required field '{e}'.")


# ---------------------------------------------------------------------------
# Flexible Traceability Extractor (Direct-on-Output Support for result.json)
# ---------------------------------------------------------------------------

def _as_str_list(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return []
        if "," in s or ";" in s:
            return [p.strip() for p in re.split(r"[,;]+", s) if p.strip()]
        return [s]
    return [str(val).strip()]


def _first_list_from_boxes(boxes: list[dict[str, Any]], keys: tuple[str, ...]) -> tuple[list[Any], str]:
    for box in boxes:
        for k in keys:
            val = box.get(k)
            if isinstance(val, list) and len(val) > 0:
                return val, k
    for box in boxes:
        for k in keys:
            val = box.get(k)
            if isinstance(val, list):
                return val, k
    return [], ""


def _extract_traceability_sections(
    traceability: dict[str, Any] | None,
    result_doc: dict[str, Any] | None,
) -> tuple[list[Any], list[Any], list[Any], dict[str, str]]:
    """Extract (gaps, contributions, taxonomy_groups, source_keys) from traceability and/or result.json."""
    boxes: list[dict[str, Any]] = []
    if isinstance(traceability, dict) and traceability:
        boxes.append(traceability)
    if isinstance(result_doc, dict) and result_doc:
        boxes.append(result_doc)
        for nested_k in ("traceability", "evidence_traceability", "audit_tables", "writing_tables"):
            if isinstance(result_doc.get(nested_k), dict):
                boxes.append(result_doc[nested_k])

    gaps, gap_key = _first_list_from_boxes(boxes, GAP_LIST_KEYS)
    contribs, contrib_key = _first_list_from_boxes(boxes, CONTRIB_LIST_KEYS)
    groups, tax_key = _first_list_from_boxes(boxes, TAXONOMY_LIST_KEYS)
    return gaps, contribs, groups, {"gaps_key": gap_key, "contributions_key": contrib_key, "taxonomy_key": tax_key}


def _first_nonempty_str(obj: dict[str, Any], keys: tuple[str, ...]) -> str:
    for k in keys:
        val = obj.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _first_list_field(obj: dict[str, Any], keys: tuple[str, ...]) -> list[str]:
    for k in keys:
        if k in obj and obj[k] is not None:
            items = _as_str_list(obj[k])
            if items:
                return items
    return []


# ---------------------------------------------------------------------------
# 2-Tier Automated Audit (HARD_ERROR vs ADVISORY_WARN)
# ---------------------------------------------------------------------------

def _split_sentences(para: str) -> list[str]:
    protected = re.sub(r"\b(et al|Fig|Eq|Ref|Sec|vs|Dr|Prof|e\.g|i\.e)\.", r"\1<DOT>", para)
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)
    raw = re.split(r"(?<=[.!?。！？])\s+|(?<=[。！？])", protected)
    return [s.replace("<DOT>", ".").strip() for s in raw if s.strip()]


def _expand_numeric_span(inner: str) -> list[int]:
    nums: list[int] = []
    for chunk in inner.split(","):
        chunk = chunk.strip()
        rm = re.match(r"^(\d+)\s*[-–—~]\s*(\d+)$", chunk)
        if rm:
            a, b = int(rm.group(1)), int(rm.group(2))
            if a <= b <= a + 100:
                nums.extend(range(a, b + 1))
        elif chunk.isdigit():
            nums.append(int(chunk))
    return nums


def audit_intro_rw(
    draft: str,
    matrix: dict[str, Any],
    traceability: dict[str, Any] | None = None,
    case_doc: dict[str, Any] | None = None,
    result_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run strict 2-tier audit separating HARD_ERROR (blocks pass) from ADVISORY_WARN (never blocks clean final)."""
    hard_errors: list[str] = []
    advisory_warnings: list[str] = []
    registry: dict[str, dict[str, Any]] = matrix.get("citation_registry") or {}

    # Build lookup indexes for Gate 3
    key_lower_set = {k.lower() for k in registry}
    valid_nums: set[int] = set()
    surname_year_pairs: set[tuple[str, str]] = set()
    for idx, (k, rec) in enumerate(registry.items(), start=1):
        if k.isdigit():
            valid_nums.add(int(k))
        if isinstance(rec, dict):
            if str(rec.get("numeric_index", "")).isdigit():
                valid_nums.add(int(rec["numeric_index"]))
            else:
                valid_nums.add(idx)
            yr = str(rec.get("year", "")).strip()
            surnames = rec.get("surnames") or extract_surnames(rec.get("authors", ""))
            km = re.match(r"^([a-zA-Z]+)", k)
            if km:
                surnames = list(set(surnames) | {km.group(1).lower()})
            for sn in surnames:
                if yr:
                    surname_year_pairs.add((sn.lower(), yr))

    # ------------------------------------------------------------------
    # Gate 1 [ADVISORY_WARN]: Opening Cliché Hint
    # ------------------------------------------------------------------
    opening_window = draft[:900]
    section_starts = "\n".join(m.group(0) for m in re.finditer(r"(?m)^#{1,3}\s+[^\n]+\n+[^\n]{0,300}", draft))
    cliche_text = opening_window + "\n" + section_starts
    seen_cliches: set[str] = set()
    for label, pat in CLICHE_OPENERS:
        if pat.search(cliche_text) and label not in seen_cliches:
            seen_cliches.add(label)
            advisory_warnings.append(f"Gate 1 [ADVISORY] (Cliché Opener Hint): consider replacing generic opener ({label}) with a concrete technical bottleneck.")

    # ------------------------------------------------------------------
    # Gate 2 [ADVISORY_WARN]: Chronological / Paper-by-Paper Listing Hint
    # ------------------------------------------------------------------
    prose = mask_non_prose(draft)
    prose_no_headings = re.sub(r"(?m)^[ \t]*#{1,6}\s+[^\n]*$", "\n", prose)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", prose_no_headings) if len(p.strip()) > 30]
    for p_idx, para in enumerate(paragraphs, start=1):
        # Skip markdown tables when checking prose paragraph rhythm
        if para.lstrip().startswith("|"):
            continue
        sents = _split_sentences(para)
        max_run = 0
        cur_run = 0
        for s in sents:
            if LAUNDRY_SENTENCE_RE.search(s):
                cur_run += 1
                max_run = max(max_run, cur_run)
            else:
                cur_run = 0
        if max_run >= 3:
            has_synth = bool(SYNTHESIS_CUE_RE.search(para))
            if not has_synth:
                advisory_warnings.append(
                    f"Gate 2 [ADVISORY] (Chronological Listing Hint): paragraph {p_idx} has {max_run} consecutive chronological/per-paper sentences without explicit comparative synthesis cues; consider regrouping by technical axis."
                )
            else:
                advisory_warnings.append(
                    f"Gate 2 [ADVISORY] (Chronological Rhythm Hint): paragraph {p_idx} has {max_run} consecutive paper-led sentences; tighten thematic framing."
                )

    # ------------------------------------------------------------------
    # Gate 3 [HARD_ERROR]: Unregistered / Hallucinated Citation Blocker
    # ------------------------------------------------------------------
    cited_keys: list[str] = []
    unregistered_keys: list[str] = []
    unregistered_nums: list[int] = []
    unregistered_ay: list[str] = []

    for m in LATEX_CITE_RE.finditer(prose):
        for k in [x.strip() for x in m.group(1).split(",") if x.strip()]:
            cited_keys.append(k)
            if registry and k.lower() not in key_lower_set:
                unregistered_keys.append(k)

    for m in PANDOC_CITE_RE.finditer(prose):
        for k in [x.strip().lstrip("@").strip() for x in re.split(r"[;,]", m.group(1)) if x.strip()]:
            cited_keys.append(k)
            if registry and k.lower() not in key_lower_set:
                unregistered_keys.append(k)

    for m in NUMERIC_CITE_RE.finditer(prose):
        nums = _expand_numeric_span(m.group(1))
        if len(nums) == 1 and 1900 <= nums[0] <= 2099 and nums[0] not in valid_nums:
            continue
        for n in nums:
            cited_keys.append(f"[{n}]")
            if registry and n not in valid_nums:
                unregistered_nums.append(n)

    if registry and surname_year_pairs:
        for m in PAREN_AY_RE.finditer(prose):
            parenthetical = m.group(1) if m.group(1) is not None else m.group(2)
            for seg in re.split(r"[;；]", parenthetical):
                ay_m = AY_PAIR_RE.match(seg)
                if not ay_m:
                    continue
                sn_raw, yr = ay_m.group("surname"), ay_m.group("year")
                sn_lookup = sn_raw[:-1] if CJK_RE.search(sn_raw) and sn_raw.endswith("等") else sn_raw
                sn = sn_lookup.lower()
                if sn in NON_AUTHOR_WORDS:
                    continue
                cited_keys.append(f"{sn_raw} ({yr})")
                if (sn, yr) not in surname_year_pairs:
                    unregistered_ay.append(f"({sn_raw}, {yr})")
        for m in NARRATIVE_AY_RE.finditer(prose):
            sn_raw, yr = m.group("surname"), m.group("year")
            sn_lookup = sn_raw[:-1] if CJK_RE.search(sn_raw) and sn_raw.endswith("等") else sn_raw
            sn = sn_lookup.lower()
            if sn in NON_AUTHOR_WORDS:
                continue
            cited_keys.append(f"{sn_raw} ({yr})")
            if (sn, yr) not in surname_year_pairs:
                unregistered_ay.append(f"{sn_raw} ({yr})")

    if unregistered_keys:
        hard_errors.append(f"Gate 3 [HARD_ERROR] (Unregistered Citation Keys): {sorted(set(unregistered_keys))}")
    if unregistered_nums:
        hard_errors.append(f"Gate 3 [HARD_ERROR] (Unregistered Numeric Citations): {sorted(set(unregistered_nums))}")
    if unregistered_ay:
        hard_errors.append(f"Gate 3 [HARD_ERROR] (Unregistered Author-Year Citations): {sorted(set(unregistered_ay))}")

    # ------------------------------------------------------------------
    # Extract Traceability (supports --traceability AND direct-on-output result.json aliases)
    # ------------------------------------------------------------------
    gaps, contribs, groups, resolved_keys = _extract_traceability_sections(traceability, result_doc)

    # ------------------------------------------------------------------
    # Gate 4 [HARD_ERROR for orphan gap; ADVISORY_WARN for missing boundary]
    # ------------------------------------------------------------------
    if not gaps:
        advisory_warnings.append(
            "Gate 4 [ADVISORY] (Gap Structure): no research-gap table found; add gaps only when supported by indexed limitations."
        )
    for idx, g in enumerate(gaps, start=1):
        if not isinstance(g, dict):
            advisory_warnings.append(f"Gate 4 [ADVISORY] (Gap Structure): GAP{idx} should be an object with supporting citations.")
            continue
        gid = _first_nonempty_str(g, ("gap_id", "id")) or f"GAP{idx}"
        cites = _first_list_field(g, GAP_CITE_KEYS)
        if not cites:
            advisory_warnings.append(f"Gate 4 [ADVISORY] (Gap Evidence): {gid} has no explicit supporting citations; this is a completeness suggestion, not a blocker.")
        else:
            bad: list[str] = []
            for c in cites:
                clean_c = c.strip().lstrip("@").strip("[]").strip()
                if registry and clean_c.lower() not in key_lower_set and not (clean_c.isdigit() and int(clean_c) in valid_nums):
                    bad.append(c)
            if bad:
                hard_errors.append(f"Gate 3 [HARD_ERROR] (Unregistered Citation in Gap): {gid} cites {bad}")
        boundary = _first_nonempty_str(g, BOUNDARY_KEYS)
        if not boundary:
            advisory_warnings.append(f"Gate 4 [ADVISORY] (Gap Boundary Hint): {gid} lacks explicit 'boundary' / applicability scope wording.")

    # ------------------------------------------------------------------
    # Gate 5 [HARD_ERROR for missing manuscript anchor; ADVISORY_WARN for boundary/overclaim]
    # ------------------------------------------------------------------
    if not contribs:
        advisory_warnings.append(
            "Gate 5 [ADVISORY] (Contribution Structure): no contribution list found; map claims to manuscript anchors when such material exists."
        )
    for idx, c in enumerate(contribs, start=1):
        if not isinstance(c, dict):
            advisory_warnings.append(f"Gate 5 [ADVISORY] (Contribution Structure): C{idx} should be an object with manuscript anchors.")
            continue
        cid = _first_nonempty_str(c, ("contrib_id", "contribution_id", "id")) or f"C{idx}"
        anchors = _first_list_field(c, CONTRIB_ANCHOR_KEYS)
        valid_anchors = [a for a in anchors if a and not PLACEHOLDER_RE.search(a)]
        if not valid_anchors:
            advisory_warnings.append(f"Gate 5 [ADVISORY] (Contribution Anchors): {cid} lacks concrete manuscript anchors; do not invent unavailable sections or experiments.")
        boundary = _first_nonempty_str(c, BOUNDARY_KEYS)
        if not boundary:
            advisory_warnings.append(f"Gate 5 [ADVISORY] (Contribution Boundary Hint): {cid} lacks explicit 'boundary' / scope limit wording.")

    if NO_PRIOR_WORK_RE.search(prose):
        advisory_warnings.append("Gate 5 [ADVISORY] (Overclaim Hint): 'no prior work exists' phrasing detected; soften to 'within the surveyed corpus' or derive directly from cited limitations.")
    elif OVERCLAIM_WARN_RE.search(prose):
        advisory_warnings.append("Gate 5 [ADVISORY] (Overclaim Risk): absolute wording detected; verify empirical scope matches stated boundary.")

    # ------------------------------------------------------------------
    # Gate 6 [HARD_ERROR for placeholders; ADVISORY_WARN for taxonomy depth/size]
    # ------------------------------------------------------------------
    tr_blob = json.dumps({"gaps": gaps, "contributions": contribs, "taxonomy_groups": groups}, ensure_ascii=False)
    pm_draft = PLACEHOLDER_RE.findall(draft)
    pm_tr = PLACEHOLDER_RE.findall(tr_blob)
    if pm_draft or pm_tr:
        hard_errors.append("Gate 6 [HARD_ERROR] (Unfinished Markers): placeholder tokens (TODO/TBD/XXX/FIXME/[insert/待补充) detected in draft or tables.")

    if len(groups) < 2:
        advisory_warnings.append(f"Gate 6 [ADVISORY] (Taxonomy Depth Hint): only {len(groups)} taxonomy group(s); recommend >=2 comparative axes/routes.")
    for idx, g in enumerate(groups, start=1):
        if isinstance(g, dict):
            g_cites = _first_list_field(g, TAXONOMY_CITE_KEYS)
            if len(g_cites) > 5:
                gid = _first_nonempty_str(g, ("group_id", "id", "theme", "label")) or f"G{idx}"
                advisory_warnings.append(f"Gate 6 [ADVISORY] (Overloaded Bucket Hint): group '{gid}' has {len(g_cites)} (>5) papers; consider sub-splitting along an orthogonal axis.")

    # ------------------------------------------------------------------
    # Gate 7 [HARD_ERROR]: Harbor output_contract + case_id Validation
    # ------------------------------------------------------------------
    if case_doc is not None and result_doc is not None:
        _validate_contract(case_doc, result_doc, hard_errors)

    hard_errors = list(dict.fromkeys(hard_errors))
    advisory_warnings = list(dict.fromkeys(advisory_warnings))
    return {
        "passed": len(hard_errors) == 0,
        "cited_unique_count": len(set(cited_keys)),
        "corpus_size": len(registry),
        "hard_error_count": len(hard_errors),
        "advisory_warning_count": len(advisory_warnings),
        "error_count": len(hard_errors),
        "warning_count": len(advisory_warnings),
        "hard_errors": hard_errors,
        "advisory_warnings": advisory_warnings,
        "errors": hard_errors,
        "warnings": advisory_warnings,
        "resolved_traceability_keys": resolved_keys,
    }


def apply_safe_final_guard(draft: str, report: dict[str, Any], final_out: Path) -> dict[str, Any]:
    """Non-destructive final guard; style advisories never affect pass or final retention.

    On hard error, write a sidecar review and preserve an existing final byte-for-byte. On pass,
    publish non-empty prose atomically. An empty result prose is an advisory/no-write condition,
    never a reason to remove an existing deliverable.
    """
    final_out.parent.mkdir(parents=True, exist_ok=True)
    review_path = Path(str(final_out) + ".review.md")
    existed = final_out.exists()
    original = final_out.read_bytes() if existed else None
    report["stale_final_removed"] = False

    if not report["passed"]:
        diag_lines = [
            "<!--",
            "OBJECTIVE AUDIT BLOCKED PUBLICATION; EXISTING FINAL WAS PRESERVED.",
            f"Hard Errors: {report['hard_error_count']} | Advisory Warnings: {report['advisory_warning_count']}",
            *[f"  - [HARD_ERROR] {e}" for e in report["hard_errors"]],
            *[f"  - [ADVISORY] {w}" for w in report["advisory_warnings"]],
            "-->",
            "",
        ]
        _atomic_write_text(review_path, "\n".join(diag_lines) + draft)
        report["final_write_action"] = "blocked_objective_errors_preserved_existing_final"
        report["existing_final_preserved"] = existed and final_out.read_bytes() == original
        report["review_path"] = str(review_path)
    elif not draft.strip():
        report["final_write_action"] = "no_nonempty_prose_no_final_write"
        report["existing_final_preserved"] = existed and final_out.read_bytes() == original
    else:
        _atomic_write_text(final_out, draft)
        if review_path.exists():
            review_path.unlink()
        report["final_write_action"] = (
            "wrote_clean_final_with_advisories"
            if report["advisory_warning_count"] > 0
            else "wrote_clean_final"
        )
        report["existing_final_preserved"] = final_out.read_text(encoding="utf-8") == draft
        report["final_path"] = str(final_out)
    return report


# ---------------------------------------------------------------------------
# RED candidate regression self-test and CLI
# ---------------------------------------------------------------------------

def run_red_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        inp = root / "input"
        out = root / "output"
        work = root / "work"
        inp.mkdir()
        (inp / "refs.bib").write_text(
            "@article{obrien2023,author={O'Brien, Alice and 张伟},title={Nested {CO$_2$} Study},year={2023},"
            "method={Route A},assumption={Fixed geometry},strength={Linear scaling},limitation={No charged interface test}}\n"
            "@article{zhang2024,author={张伟 and 李娜},title={恒电位方法},year={2024},method={Route B},"
            "strength={Explicit potential},limitation={Single surface}}\n",
            encoding="utf-8",
        )
        (inp / "notes.md").write_text(
            "| citekey | author(s) | year | title | method | strength | limitation |\n"
            "|---|---|---|---|---|---|---|\n"
            "| csv2025 | CSV, Author | 2025 | Evidence table | Route C | Reusable fields | One dataset |\n",
            encoding="utf-8",
        )
        case = {"case_id": "red-self", "output_contract": {"type": "object", "required": ["case_id", "status"], "properties": {"status": {"type": "string", "enum": ["completed", "partial"]}}}}
        (inp / "case.json").write_text(json.dumps(case), encoding="utf-8")
        result_path = out / "result.json"
        comparison_path = work / "comparison.md"
        prep = prepare_result(inp, inp / "case.json", result_path, comparison_path)
        assert prep["reference_count"] == 3 and prep["comparison_rows"] == 3
        comparison = comparison_path.read_text(encoding="utf-8")
        assert "Fixed geometry" in comparison and "Single surface" in comparison and "#citekey=zhang2024" in comparison
        result = json.loads(result_path.read_text(encoding="utf-8"))
        result["introduction_and_related_work"] = (
            "With the rapid development of testing, valid registered citations remain valid (O'Brien, 2023) "
            "and 张伟等（2024） supports this scoped statement [@obrien2023; @zhang2024]."
        )
        matrix = build_matrix(inp)
        rep = audit_intro_rw(result["introduction_and_related_work"], matrix, result_doc=result, case_doc=case)
        assert rep["passed"], rep
        assert rep["advisory_warning_count"] >= 3  # style + missing gap/contribution structures
        final = out / "intro.md"
        final.write_text("KNOWN GOOD FINAL", encoding="utf-8")
        original = final.read_bytes()
        unsafe = result["introduction_and_related_work"] + " Ghost（2099） is not registered. TODO"
        bad = audit_intro_rw(unsafe, matrix, result_doc=result, case_doc=case)
        assert not bad["passed"] and any("Ghost" in e for e in bad["hard_errors"]), bad
        guarded = apply_safe_final_guard(unsafe, bad, final)
        assert final.read_bytes() == original and guarded["existing_final_preserved"] is True
        assert Path(str(final) + ".review.md").exists()
        empty = audit_intro_rw("", matrix, result_doc=result, case_doc=case)
        apply_safe_final_guard("", empty, final)
        assert final.read_bytes() == original
        apply_safe_final_guard(result["introduction_and_related_work"], rep, final)
        assert final.read_text(encoding="utf-8") == result["introduction_and_related_work"]
        wrong_contract = dict(result)
        wrong_contract["case_id"] = "wrong"
        contract_rep = audit_intro_rw(result["introduction_and_related_work"], matrix, result_doc=wrong_contract, case_doc=case)
        assert not contract_rep["passed"] and any("Contract" in e or "case_id" in e for e in contract_rep["hard_errors"])
    print("intro_rw_auditor.py RED self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="RED direct-on-result evidence drafter and non-destructive Writing-08 auditor.")
    sub = ap.add_subparsers(dest="cmd")

    p_p = sub.add_parser("prepare", help="Command 1: index real literature, merge result.json, and generate an evidence-only comparison draft")
    p_p.add_argument("--input-dir", required=True)
    p_p.add_argument("--case", required=True)
    p_p.add_argument("--result", required=True)
    p_p.add_argument("--comparison-out", required=True)

    p_b = sub.add_parser("build-matrix", help="Legacy-compatible: emit only the citation registry and taxonomy skeleton")
    p_b.add_argument("--input-dir", required=True)
    p_b.add_argument("--out", required=True)

    p_a = sub.add_parser("audit", help="Command 2: audit prose/tables directly in result.json; never delete an existing final")
    p_a.add_argument("--input-dir", help="Original corpus; preferred over intermediate JSON (required unless --matrix is supplied)")
    p_a.add_argument("--draft", help="Legacy prose override; normally omit and read result.json directly")
    p_a.add_argument("--matrix", help="Legacy matrix JSON; omit to rebuild directly from --input-dir")
    p_a.add_argument("--traceability", help="Optional legacy tables; normally omit and read result.json directly")
    p_a.add_argument("--case", required=True)
    p_a.add_argument("--result", required=True)
    p_a.add_argument("--final-out", help="Optional manuscript export; hard errors preserve any existing file byte-for-byte")
    p_a.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run RED citation, evidence-table and final-preservation regression tests")
    args = ap.parse_args()
    if args.self_test:
        return run_red_self_test()
    try:
        if args.cmd == "prepare":
            rep = prepare_result(Path(args.input_dir), Path(args.case), Path(args.result), Path(args.comparison_out))
            print(json.dumps(rep, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "build-matrix":
            res = build_matrix(Path(args.input_dir))
            _atomic_write_text(Path(args.out), json.dumps(res, ensure_ascii=False, indent=2) + "\n")
            print(f"Indexed {res['reference_count']} reference(s) into {len(res['taxonomy_skeleton'])} cluster(s).")
            return 0
        if args.cmd == "audit":
            if not args.input_dir and not args.matrix:
                raise ValueError("audit requires --input-dir (preferred) or legacy --matrix; no empty-registry bypass is allowed.")
            r_path = Path(args.result)
            r_doc = json.loads(r_path.read_text(encoding="utf-8-sig"))
            c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
            mat = build_matrix(Path(args.input_dir)) if args.input_dir else json.loads(Path(args.matrix).read_text(encoding="utf-8-sig"))
            tr = json.loads(Path(args.traceability).read_text(encoding="utf-8-sig")) if args.traceability else None
            if args.draft:
                draft = Path(args.draft).read_text(encoding="utf-8-sig", errors="replace")
                prose_key = str(Path(args.draft))
            else:
                draft, prose_key = resolve_result_prose(r_doc)
            rep = audit_intro_rw(draft, mat, traceability=tr, case_doc=c_doc, result_doc=r_doc)
            rep["result_prose_key"] = prose_key
            if not draft.strip():
                msg = "Gate 0 [ADVISORY] (Main Prose): no non-empty manuscript string found in result.json; keep working without deleting existing outputs."
                rep["advisory_warnings"].append(msg)
                rep["warnings"].append(msg)
                rep["advisory_warning_count"] += 1
                rep["warning_count"] += 1
            if args.final_out:
                rep = apply_safe_final_guard(draft, rep, Path(args.final_out))
            txt = json.dumps(rep, ensure_ascii=False, indent=2) + "\n"
            if args.report:
                _atomic_write_text(Path(args.report), txt)
            print(txt, end="")
            return 0 if rep["passed"] else 1
        ap.print_help()
        return 0
    except Exception as exc:
        rep = {
            "passed": False,
            "hard_error_count": 1,
            "advisory_warning_count": 0,
            "hard_errors": [f"Input/contract read-write failure [HARD_ERROR]: {type(exc).__name__}: {exc}"],
            "final_write_action": "no_write_existing_final_untouched",
        }
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
