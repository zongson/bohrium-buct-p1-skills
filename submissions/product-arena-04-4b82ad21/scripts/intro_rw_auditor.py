#!/usr/bin/env python3
"""Zero-dependency V5 Introduction & Related Work Matrix Builder and 2-Tier Auditor (Writing-08).

Subcommands:
  - build-matrix : Schema-adaptive ingestion across .bib / .json / .jsonl / .csv / .md literature notes,
                   producing a verified citation_registry, identifier audit, and comparative taxonomy skeleton.
  - audit        : Strict 2-Tier Severity Audit (HARD_ERROR vs ADVISORY_WARN) with safe --final-out guard
                   and direct-on-output reading from /app/output/result.json (or optional --traceability):
                     * HARD_ERROR (blocks clean pass & --final-out):
                         - Gate 3: Unregistered / hallucinated citations ([n]/\\cite/[@key]/(Author, Year))
                         - Gate 4: Orphan gap (missing or 0 verified supporting citations / unregistered source)
                         - Gate 5: Contribution missing concrete manuscript anchor
                         - Gate 6: Unfinished placeholders (TODO / TBD / XXX / FIXME / [insert / 待补充)
                         - Gate 7: Harbor output_contract / case_id failure
                     * ADVISORY_WARN (reported prominently for refinement; NEVER deletes clean --final-out):
                         - Gate 1: Opening cliché hint (EN/ZH)
                         - Gate 2: Chronological / paper-by-paper listing hint (EN/ZH)
                         - Gate 4/5: Missing explicit applicability/scope boundary hint & overclaim phrasing hint
                         - Gate 6: Taxonomy depth (<2 groups) or overloaded bucket (>5 papers) suggestion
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
PAREN_AY_RE = re.compile(r"\(([^()\n]{4,140}?(?:19|20)\d{2}[a-z]?[^()\n]{0,30})\)")
NARRATIVE_AY_RE = re.compile(
    r"\b([A-Z][A-Za-z\-]+)(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.?)?\s*\(((?:19|20)\d{2})[a-z]?\)"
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
            "method_paradigm": fields.get("method", "").strip(),
            "dataset": fields.get("dataset", "").strip(),
            "limitation": fields.get("limitation", fields.get("note", "")).strip(),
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
            if any(h in headers for h in ("citekey", "key", "id", "title", "paper", "author", "authors", "作者", "标题")):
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
                        authors = row.get("authors") or row.get("author") or row.get("作者") or ""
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
                            "dataset": row.get("dataset") or row.get("benchmark") or "",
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


def discover_author_anchor_candidates(
    input_dir: Path,
    all_files: list[Path],
    literature_files: set[str],
) -> list[dict[str, str]]:
    """Collect verifiable author-manuscript anchor candidates, never contribution claims."""
    candidates: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    heading_re = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
    latex_re = re.compile(r"\\(?:section|subsection|subsubsection|paragraph|caption|label)\s*\{([^{}]+)\}")
    for fp in all_files:
        rel = fp.relative_to(input_dir).as_posix()
        if rel in literature_files or fp.name == "task.md" or fp.suffix.lower() not in {".md", ".tex", ".txt"}:
            continue
        text = fp.read_text(encoding="utf-8-sig", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            found: list[str] = []
            hm = heading_re.match(line)
            if hm:
                found.append(f"Heading: {hm.group(1).strip()}")
            found.extend(f"LaTeX anchor: {m.group(1).strip()}" for m in latex_re.finditer(line))
            for anchor in found:
                marker = (rel, anchor)
                if anchor and marker not in seen:
                    seen.add(marker)
                    candidates.append({"anchor": anchor, "source": f"{rel}:{lineno}"})
                    if len(candidates) >= 60:
                        return candidates
    return candidates


def build_matrix(input_dir: Path) -> dict[str, Any]:
    """Ingest literature and return registry, thematic clusters, and author-anchor candidates."""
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
                            "dataset": str(it.get("dataset") or it.get("benchmark") or ""),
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
                        "dataset": str(it.get("dataset", "")),
                        "limitation": str(it.get("limitation", "")),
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
                                "dataset": low.get("dataset", ""),
                                "limitation": low.get("limitation", ""),
                            })
            except Exception:
                continue
        elif suf == ".md":
            for r in parse_markdown_notes(p.read_text(encoding="utf-8-sig", errors="replace"), rel):
                _register(r)

    author_anchor_candidates = discover_author_anchor_candidates(
        input_dir,
        all_files,
        {str(rec.get("source_file", "")) for rec in registry.values()},
    )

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
        "author_anchor_candidates": author_anchor_candidates,
        "metadata_warnings": warnings,
    }


def _md_cell(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text.replace("|", "\\|") or "TODO: verify from supplied source"


def _pandoc_cites(keys: list[str]) -> str:
    return "[@" + "; @".join(keys) + "]" if keys else "TODO: register cited evidence"


def render_synthesis_markdown(matrix: dict[str, Any]) -> str:
    """Render a non-answer work skeleton: comparative table + evidence-to-gap + contribution anchors."""
    registry: dict[str, dict[str, Any]] = matrix.get("citation_registry") or {}
    groups: list[dict[str, Any]] = matrix.get("taxonomy_skeleton") or []
    lines = [
        "# Introduction & Related Work — Evidence Synthesis Work Skeleton",
        "",
        "<!-- Not a prepared answer. Replace every TODO with source-verified author text; audit blocks leftover TODOs. -->",
        "",
        "## 1. Multi-Dimensional Related Work Comparison (organize by route/problem, not year)",
        "",
        "| Theme / Method Route | Representative Works | Problem / Core Assumption | Data / Evaluation | Strength / Trade-off | Concrete Limitation | Evidence Source |",
        "|---|---|---|---|---|---|---|",
    ]
    if not groups:
        lines.append("| TODO: define technical route | TODO: register literature | TODO | TODO | TODO | TODO | TODO |")
    for group in groups:
        keys = [str(k) for k in (group.get("citations") or []) if str(k) in registry]
        recs = [registry[k] for k in keys]
        label = _md_cell(group.get("label"))
        datasets = sorted({str(r.get("dataset", "")).strip() for r in recs if str(r.get("dataset", "")).strip()})
        limitations = sorted({f"{k}: {registry[k].get('limitation')}" for k in keys if str(registry[k].get("limitation", "")).strip()})
        sources = sorted({str(r.get("source_file", "")).strip() for r in recs if str(r.get("source_file", "")).strip()})
        lines.append(
            "| " + " | ".join([
                label,
                _md_cell(_pandoc_cites(keys)),
                "TODO: verify the shared problem and core assumptions in each original source",
                _md_cell("; ".join(datasets)) if datasets else "TODO: extract data/evaluation conditions; do not infer them",
                "TODO: record source-supported strengths and trade-offs",
                _md_cell("; ".join(limitations)) if limitations else "TODO: extract exact source-reported limitation or unmet condition",
                _md_cell("; ".join(sources)),
            ]) + " |"
        )

    lines.extend([
        "",
        "## 2. Evidence-Derived Research Gap Skeleton (cited fact → author synthesis)",
        "",
        "| Gap ID | Cited Limitation Evidence | Evidence Citations | Derived Gap (Author Synthesis) | Applicability Boundary | Why Unresolved / Verification |",
        "|---|---|---|---|---|---|",
    ])
    if not groups:
        groups = [{"citations": []}]
    for idx, group in enumerate(groups, start=1):
        keys = [str(k) for k in (group.get("citations") or []) if str(k) in registry]
        evidence = sorted({f"{k}: {registry[k].get('limitation')}" for k in keys if str(registry[k].get("limitation", "")).strip()})
        lines.append(
            f"| GAP{idx} | {_md_cell('; '.join(evidence)) if evidence else 'TODO: quote/paraphrase an exact cited limitation first'} | "
            f"{_md_cell(_pandoc_cites(keys))} | TODO: derive only the unresolved intersection/contradiction supported at left | "
            "TODO: state task, dataset, operating regime, and excluded settings | TODO: verify why the cited works do not already close this gap |"
        )

    anchors = matrix.get("author_anchor_candidates") or []
    lines.extend([
        "",
        "## 3. One-to-One Contribution-to-Manuscript Anchor Skeleton",
        "",
        "| Contribution ID | Actual Method / Result Claim (Author Work Only) | Manuscript Section / Method Anchor | Figure / Table / Experiment Anchor | Scope Boundary | Verification |",
        "|---|---|---|---|---|---|",
    ])
    for idx in range(1, 4):
        candidate = anchors[idx - 1] if idx <= len(anchors) else None
        anchor_text = f"{candidate['anchor']} ({candidate['source']})" if candidate else "TODO: locate author manuscript section/method"
        lines.append(
            f"| C{idx} | TODO: state only a contribution demonstrated by author materials | {_md_cell(anchor_text)} | "
            "TODO: bind the exact figure/table/equation/experiment | TODO: bound the validated scope | TODO: confirm claim and anchor are one-to-one |"
        )
    lines.extend(["", "### Author-anchor candidates (verify against the original manuscript before use)", ""])
    if anchors:
        lines.extend(f"- {a['anchor']} — `{a['source']}`" for a in anchors[:20])
    else:
        lines.append("- TODO: no section/label/caption candidates detected; inspect author manuscript manually.")
    return "\n".join(lines) + "\n"


def write_matrix_outputs(matrix: dict[str, Any], out_json: Path, out_md: Path | None = None) -> Path:
    """Write JSON plus a directly usable Markdown skeleton in one build-matrix step."""
    out_json.parent.mkdir(parents=True, exist_ok=True)
    markdown_path = out_md if out_md is not None else out_json.with_suffix(".md")
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(matrix, ensure_ascii=False, indent=2), encoding="utf-8")
    markdown_path.write_text(render_synthesis_markdown(matrix), encoding="utf-8")
    return markdown_path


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
            for seg in m.group(1).split(";"):
                seg = seg.strip()
                ay_m = re.match(r"^([A-Z][A-Za-z\-]+)(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.?)?,?\s+((?:19|20)\d{2})[a-z]?$", seg)
                if not ay_m:
                    continue
                sn, yr = ay_m.group(1).lower(), ay_m.group(2)
                if sn in NON_AUTHOR_WORDS:
                    continue
                cited_keys.append(f"{ay_m.group(1)} ({yr})")
                if (sn, yr) not in surname_year_pairs:
                    unregistered_ay.append(f"({ay_m.group(1)}, {yr})")
        for m in NARRATIVE_AY_RE.finditer(prose):
            sn_raw, yr = m.group(1), m.group(2)
            sn = sn_raw.lower()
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
        hard_errors.append(
            "Gate 4 [HARD_ERROR] (Orphan Gap): no research gaps found in traceability/result.json "
            "(expected non-empty 'gap_to_evidence', 'research_gaps', or 'gaps')."
        )
    for idx, g in enumerate(gaps, start=1):
        if not isinstance(g, dict):
            hard_errors.append(f"Gate 4 [HARD_ERROR] (Invalid Gap Entry): GAP{idx} must be an object with supporting citations.")
            continue
        gid = _first_nonempty_str(g, ("gap_id", "id")) or f"GAP{idx}"
        cites = _first_list_field(g, GAP_CITE_KEYS)
        if not cites:
            hard_errors.append(f"Gate 4 [HARD_ERROR] (Orphan Gap): {gid} has 0 verified supporting literature citations.")
        else:
            bad: list[str] = []
            for c in cites:
                clean_c = c.strip().lstrip("@").strip("[]").strip()
                if registry and clean_c.lower() not in key_lower_set and not (clean_c.isdigit() and int(clean_c) in valid_nums):
                    bad.append(c)
            if bad:
                hard_errors.append(f"Gate 4 [HARD_ERROR] (Gap Unverified Source): {gid} cites unregistered source(s): {bad}")
        boundary = _first_nonempty_str(g, BOUNDARY_KEYS)
        if not boundary:
            advisory_warnings.append(f"Gate 4 [ADVISORY] (Gap Boundary Hint): {gid} lacks explicit 'boundary' / applicability scope wording.")

    # ------------------------------------------------------------------
    # Gate 5 [HARD_ERROR for missing manuscript anchor; ADVISORY_WARN for boundary/overclaim]
    # ------------------------------------------------------------------
    if not contribs:
        hard_errors.append(
            "Gate 5 [HARD_ERROR] (Contributions): no contributions found in traceability/result.json "
            "(expected non-empty 'contributions' or 'contribution_matrix')."
        )
    for idx, c in enumerate(contribs, start=1):
        if not isinstance(c, dict):
            hard_errors.append(f"Gate 5 [HARD_ERROR] (Invalid Contribution Entry): C{idx} must be an object with manuscript anchors.")
            continue
        cid = _first_nonempty_str(c, ("contrib_id", "contribution_id", "id")) or f"C{idx}"
        anchors = _first_list_field(c, CONTRIB_ANCHOR_KEYS)
        valid_anchors = [a for a in anchors if a and not PLACEHOLDER_RE.search(a)]
        if not valid_anchors:
            hard_errors.append(f"Gate 5 [HARD_ERROR] (Unanchored Contribution): {cid} lacks concrete manuscript anchors (Section/Method/Table/Fig/Exp).")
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
    """2-Tier Safe --final-out guard.

    - When HARD_ERROR == 0 (passed == True): ALWAYS write clean deliverable to <final_out>
      (even if ADVISORY_WARN > 0) and clean up any stale .review.md.
    - When HARD_ERROR > 0 (passed == False): write diagnostic <final_out>.review.md and remove
      stale <final_out> so hallucinated citations or TODOs never sneak into final submission.
    """
    final_out.parent.mkdir(parents=True, exist_ok=True)
    review_path = Path(str(final_out) + ".review.md")

    if not report["passed"]:
        stale_removed = False
        if final_out.exists():
            final_out.unlink()
            stale_removed = True
        diag_lines = [
            "<!--",
            "HARD_ERROR AUDIT BLOCKED: FIX HARD ERRORS BEFORE FINAL SUBMISSION.",
            f"Hard Errors: {report['hard_error_count']} | Advisory Warnings: {report['advisory_warning_count']}",
            *[f"  - [HARD_ERROR] {e}" for e in report["hard_errors"]],
            *[f"  - [ADVISORY] {w}" for w in report["advisory_warnings"]],
            "-->",
            "",
        ]
        review_path.write_text("\n".join(diag_lines) + draft, encoding="utf-8")
        report["final_write_action"] = "blocked_on_hard_errors_wrote_review_only"
        report["stale_final_removed"] = stale_removed
        report["review_path"] = str(review_path)
    else:
        final_out.write_text(draft, encoding="utf-8")
        if review_path.exists():
            review_path.unlink()
        report["final_write_action"] = (
            "wrote_clean_final_with_advisories"
            if report["advisory_warning_count"] > 0
            else "wrote_clean_final"
        )
        report["stale_final_removed"] = False
        report["final_path"] = str(final_out)
    return report


# ---------------------------------------------------------------------------
# Adversarial Self-Test (V5)
# ---------------------------------------------------------------------------

def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        # 1. Schema-adaptive build-matrix across .bib, .json, and .md notes
        (tdir / "refs.bib").write_text(
            "@article{chen2022,\n  author={Chen, Wei and Liu, Mei},\n  title={Classical Force Fields for {CO$_2$} Interfaces},\n  journal={J. Chem. Theory},\n  year={2022},\n  doi={10.1021/acs.jctc.2022001}\n}\n",
            encoding="utf-8",
        )
        (tdir / "extra.json").write_text(
            json.dumps({"papers": [{"citekey": "wang2023", "authors": ["Wang, Lei"], "year": "2023", "title": "Ab Initio Polarization Scaling", "method_paradigm": "DFT"}]}),
            encoding="utf-8",
        )
        (tdir / "notes.md").write_text(
            "| citekey | authors | year | title | method_paradigm | limitation |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| zhao2024 | Zhao, Jun | 2024 | Equivariant MLIP Benchmark | MLIP | Lacks explicit electrode potential |\n",
            encoding="utf-8",
        )
        (tdir / "manuscript.md").write_text(
            "## 3.1 Charge Equilibration\nMethod details.\n### Table 1: Constant-potential validation\n",
            encoding="utf-8",
        )
        mat = build_matrix(tdir)
        assert mat["reference_count"] == 3, f"Expected 3 refs, got {mat}"
        assert {"chen2022", "wang2023", "zhao2024"} == set(mat["citation_registry"].keys())
        assert any("3.1 Charge Equilibration" in a["anchor"] for a in mat["author_anchor_candidates"])

        # V5 one-step output: JSON + structured Markdown comparison/gap/contribution work skeleton.
        md_path = write_matrix_outputs(mat, tdir / "corpus_matrix.json")
        skeleton = md_path.read_text(encoding="utf-8")
        assert md_path.name == "corpus_matrix.md" and (tdir / "corpus_matrix.json").is_file()
        assert "| Theme / Method Route | Representative Works | Problem / Core Assumption |" in skeleton
        assert "| Gap ID | Cited Limitation Evidence | Evidence Citations | Derived Gap (Author Synthesis) |" in skeleton
        assert "| Contribution ID | Actual Method / Result Claim (Author Work Only) |" in skeleton
        assert "Lacks explicit electrode potential" in skeleton and "zhao2024" in skeleton
        assert "3.1 Charge Equilibration" in skeleton and "TODO" in skeleton
        assert "| Year |" not in skeleton and "| Year /" not in skeleton

        case_ok = {
            "case_id": "w08-v5-test",
            "output_contract": {
                "type": "object",
                "required": ["case_id", "status", "sources"],
                "properties": {"status": {"type": "string", "enum": ["completed", "partial", "unverifiable", "refused"]}},
            },
        }

        # 2. Clean passing draft + direct-on-output reading from result.json using key aliases (NO --traceability!)
        good_draft = (
            "## 1. Introduction\n"
            "Modeling electrified solid-liquid interfaces requires simultaneously resolving electronic polarization and >500-atom double-layer relaxation [@chen2022; @wang2023].\n\n"
            "## 2. Related Work\n"
            "Whereas classical force fields scale linearly to thousands of atoms (Chen, 2022), they omit interfacial charge transfer; in contrast, ab initio DFT captures polarization \\cite{wang2023} at prohibitive O(N^3) cost.\n\n"
            "Equivariant potentials bridge short-range accuracy and speed [3], yet existing benchmarks omit constant-potential control.\n"
        )
        result_with_aliases = {
            "case_id": "w08-v5-test",
            "status": "completed",
            "sources": ["chen2022", "wang2023", "zhao2024"],
            "related_work_matrix": [
                {"theme": "Classical vs DFT", "representative_works": ["chen2022", "wang2023"]},
                {"theme": "MLIP", "representative_works": ["zhao2024"]},
            ],
            "research_gaps": [
                {
                    "gap_id": "GAP1",
                    "statement": "No evaluated potential couples explicit constant-potential polarization with >500-atom scaling.",
                    "supporting_citations": ["@chen2022", "wang2023", "[3]"],
                    "applicability_boundary": "Aqueous electrochemical metal-electrolyte interfaces at 300 K under 0-1.5 V SHE.",
                }
            ],
            "contribution_matrix": [
                {
                    "id": "C1",
                    "statement": "Charge-equilibrated equivariant potential validated on 600-atom Pt(111)/water slabs.",
                    "manuscript_anchors": "Section 3.1, Table 1, Fig. 2",
                    "scope_boundary": "Non-reactive double-layer capacitances only.",
                }
            ],
        }
        rep_clean = audit_intro_rw(good_draft, mat, traceability=None, case_doc=case_ok, result_doc=result_with_aliases)
        assert rep_clean["passed"] and rep_clean["hard_error_count"] == 0 and rep_clean["advisory_warning_count"] == 0, f"Expected clean pass: {rep_clean}"
        assert rep_clean["resolved_traceability_keys"]["gaps_key"] == "research_gaps"
        assert rep_clean["resolved_traceability_keys"]["contributions_key"] == "contribution_matrix"

        # 3. Advisory-only draft: cliché opener + chronological listing + missing boundary + overloaded bucket (>5)
        #    MUST STILL PASS (HARD_ERROR == 0) AND PRESERVE CLEAN --final-out!
        advisory_draft = (
            "## 1. Introduction\n"
            "With the rapid development of catalysis modeling, interfaces play a crucial role [@chen2022].\n\n"
            "## 2. Related Work\n"
            "In 2022, Chen (2022) proposed classical potentials [@chen2022]. "
            "In 2023, Wang (2023) introduced ab initio scaling [@wang2023]. "
            "In 2024, Zhao (2024) developed equivariant benchmarks [@zhao2024].\n"
        )
        advisory_result = {
            "case_id": "w08-v5-test",
            "status": "completed",
            "sources": ["chen2022", "wang2023", "zhao2024"],
            "taxonomy_groups": [
                {"group_id": "G1", "citations": ["chen2022", "wang2023", "zhao2024", "chen2022", "wang2023", "zhao2024"]}
            ],
            "gaps": [
                {"gap_id": "GAP1", "citations": ["chen2022", "wang2023"]}  # missing boundary -> ADVISORY only!
            ],
            "contributions": [
                {"contrib_id": "C1", "anchors": ["Section 3.1"]}  # missing boundary -> ADVISORY only!
            ],
        }
        rep_adv = audit_intro_rw(advisory_draft, mat, traceability=None, case_doc=case_ok, result_doc=advisory_result)
        assert rep_adv["passed"] is True, f"Advisory-only issues must NOT fail hard audit: {rep_adv}"
        assert rep_adv["hard_error_count"] == 0
        assert rep_adv["advisory_warning_count"] >= 5, f"Expected >=5 advisory warnings (Gate 1,2,4,5,6): {rep_adv}"
        adv_blob = "\n".join(rep_adv["advisory_warnings"])
        for tag in ("Gate 1", "Gate 2", "Gate 4", "Gate 5", "Gate 6"):
            assert tag in adv_blob, f"Missing advisory {tag} in:\n{adv_blob}"

        final_file = tdir / "intro_and_related_work.md"
        review_file = Path(str(final_file) + ".review.md")
        review_file.write_text("STALE REVIEW", encoding="utf-8")

        rep_adv_written = apply_safe_final_guard(advisory_draft, rep_adv, final_file)
        assert final_file.exists() and final_file.read_text(encoding="utf-8") == advisory_draft, "Safe guard must write clean final when only advisories exist!"
        assert not review_file.exists(), "Stale .review.md should be removed when HARD_ERROR == 0!"
        assert rep_adv_written["final_write_action"] == "wrote_clean_final_with_advisories"

        # 4. Hard-error draft: unregistered citations + orphan gap + unanchored contrib + TODO + bad contract
        #    MUST FAIL (exit 1) AND BLOCK --final-out (delete stale final, write .review.md)!
        hard_fail_draft = (
            "## 1. Introduction\n"
            "Unverified claim [@ghost2099] and [99] and (FakeAuthor, 2025). TODO finish section. 待补充。\n"
        )
        hard_fail_tr = {
            "gap_to_evidence": [{"gap_id": "GAP1", "limitation_citations": []}],
            "contributions": [{"contrib_id": "C1", "author_evidence_anchors": []}],
        }
        res_bad = {"case_id": 999, "status": "bogus"}
        rep_fail = audit_intro_rw(hard_fail_draft, mat, traceability=hard_fail_tr, case_doc=case_ok, result_doc=res_bad)
        assert rep_fail["passed"] is False and rep_fail["hard_error_count"] >= 5, f"Expected >=5 hard errors: {rep_fail}"
        err_blob = "\n".join(rep_fail["hard_errors"])
        for g in ("Gate 3", "Gate 4", "Gate 5", "Gate 6", "Gate 7"):
            assert g in err_blob, f"Expected HARD_ERROR {g} in:\n{err_blob}"

        rep_blocked = apply_safe_final_guard(hard_fail_draft, rep_fail, final_file)
        assert not final_file.exists(), "Hard errors MUST remove stale final file!"
        assert review_file.exists() and "HARD_ERROR AUDIT BLOCKED" in review_file.read_text(encoding="utf-8")
        assert rep_blocked["final_write_action"] == "blocked_on_hard_errors_wrote_review_only"
        assert rep_blocked["stale_final_removed"] is True

        # 5. Restore clean pass write
        rep_restored = apply_safe_final_guard(good_draft, rep_clean, final_file)
        assert final_file.exists() and not review_file.exists()
        assert rep_restored["final_write_action"] == "wrote_clean_final"

    print("intro_rw_auditor.py V5 self-test PASSED")
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="V5 Introduction & Related Work matrix builder and 2-tier auditor (Writing-08).")
    sub = ap.add_subparsers(dest="cmd")

    p_b = sub.add_parser("build-matrix", help="Ingest corpus and write JSON registry plus a 3-table Markdown synthesis skeleton")
    p_b.add_argument("--input-dir", required=True)
    p_b.add_argument("--out", required=True, help="Output corpus_matrix.json")
    p_b.add_argument("--out-md", help="Markdown skeleton path; default: --out with .md suffix")

    p_a = sub.add_parser("audit", help="Run 2-tier audit (HARD_ERROR vs ADVISORY_WARN) with safe --final-out guard; reads --result directly if --traceability is omitted")
    p_a.add_argument("--draft", required=True)
    p_a.add_argument("--matrix", required=True)
    p_a.add_argument("--traceability", help="Optional traceability JSON; if omitted, reads gaps/contributions/taxonomy aliases directly from --result")
    p_a.add_argument("--case")
    p_a.add_argument("--result")
    p_a.add_argument("--final-out", help="Safe final output path (writes clean final when HARD_ERROR == 0 even with advisories; writes .review.md only when HARD_ERROR > 0)")
    p_a.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "build-matrix":
        res = build_matrix(Path(args.input_dir))
        md_path = write_matrix_outputs(res, Path(args.out), Path(args.out_md) if args.out_md else None)
        print(f"Indexed {res['reference_count']} verified reference(s) into {len(res['taxonomy_skeleton'])} initial cluster(s).")
        print(f"Wrote JSON registry to {args.out} and 3-table Markdown work skeleton to {md_path}.")
        return 0

    if args.cmd == "audit":
        draft = Path(args.draft).read_text(encoding="utf-8-sig", errors="replace")
        mat = json.loads(Path(args.matrix).read_text(encoding="utf-8-sig"))
        tr = json.loads(Path(args.traceability).read_text(encoding="utf-8-sig")) if args.traceability and Path(args.traceability).exists() else None
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        r_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).exists() else None
        rep = audit_intro_rw(draft, mat, traceability=tr, case_doc=c_doc, result_doc=r_doc)
        if args.final_out:
            rep = apply_safe_final_guard(draft, rep, Path(args.final_out))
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
