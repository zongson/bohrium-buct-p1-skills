#!/usr/bin/env python3
"""Zero-dependency V3 Introduction & Related Work Matrix Builder and 7-Gate Fail-Closed Auditor (Writing-08).

Subcommands:
  - build-matrix : Schema-adaptive ingestion across .bib / .json / .jsonl / .csv / .md literature notes,
                   producing a verified citation_registry, identifier audit, and comparative taxonomy skeleton.
  - audit        : 7-Gate automated audit (anti-cliché openers, anti-chronological laundry lists,
                   unregistered citation blocker across [n]/\\cite/[@k]/(Author, Year), orphan gap + boundary
                   blocker, 1-to-1 contribution anchor + boundary check, placeholder detector, and Harbor
                   output_contract + case_id validator) with Fail-Closed --final-out draft write guard.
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

# Gate 1: Anti-cliché opening blacklist (EN & ZH)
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

# Gate 2: Chronological / paper-by-paper laundry list sentence starters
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

# Gate 3: Citation extractors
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
}

# Gate 5 & Gate 6: Overclaims & Placeholders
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

    # 1. Markdown tables containing paper/reference columns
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

    # 2. Numeric reference lines `[1] Author (Year). Title...`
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

    # 3. Bullet/heading key annotations like `- [@key] Author (2022): ...` or `### [key] ...`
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
        if not ck:
            return
        if ck in registry:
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
        rel = str(p.relative_to(input_dir))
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

    # Build initial comparative taxonomy skeleton by method_paradigm / problem_axis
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
# 7-Gate Automated Audit
# ---------------------------------------------------------------------------

def _split_sentences(para: str) -> list[str]:
    # Protect common abbreviations before splitting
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
    traceability: dict[str, Any],
    case_doc: dict[str, Any] | None = None,
    result_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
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
            # Also allow citekey leading alphabetic stem as fallback surname (e.g. chen2022 -> chen)
            km = re.match(r"^([a-zA-Z]+)", k)
            if km:
                surnames = list(set(surnames) | {km.group(1).lower()})
            for sn in surnames:
                if yr:
                    surname_year_pairs.add((sn.lower(), yr))

    # ------------------------------------------------------------------
    # Gate 1: Anti-Cliché Opening Blacklist
    # ------------------------------------------------------------------
    opening_window = draft[:900]
    section_starts = "\n".join(m.group(0) for m in re.finditer(r"(?m)^#{1,3}\s+[^\n]+\n+[^\n]{0,300}", draft))
    cliche_text = opening_window + "\n" + section_starts
    seen_cliches: set[str] = set()
    for label, pat in CLICHE_OPENERS:
        if pat.search(cliche_text) and label not in seen_cliches:
            seen_cliches.add(label)
            errors.append(f"Gate 1 (Cliché Opener): banned hollow opening detected ({label}).")

    # ------------------------------------------------------------------
    # Gate 2: Anti-Chronological Laundry List Detector (>=3 consecutive)
    # ------------------------------------------------------------------
    prose = mask_non_prose(draft)
    prose_no_headings = re.sub(r"(?m)^[ \t]*#{1,6}\s+[^\n]*$", "\n", prose)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", prose_no_headings) if len(p.strip()) > 30]
    for p_idx, para in enumerate(paragraphs, start=1):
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
                errors.append(
                    f"Gate 2 (Chronological Laundry List): paragraph {p_idx} has {max_run} consecutive chronological/per-paper sentences without thematic grouping or comparative synthesis."
                )
            else:
                warnings.append(
                    f"Gate 2 (Chronological Rhythm): paragraph {p_idx} has {max_run} consecutive paper-led sentences; tighten thematic grouping."
                )

    # ------------------------------------------------------------------
    # Gate 3: Unregistered / Hallucinated Citation Blocker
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
        # Skip probable standalone years like [2024]
        if len(nums) == 1 and 1900 <= nums[0] <= 2099 and nums[0] not in valid_nums:
            continue
        for n in nums:
            cited_keys.append(f"[{n}]")
            if registry and n not in valid_nums:
                unregistered_nums.append(n)

    # Author-Year citations: parenthetical & narrative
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
        errors.append(f"Gate 3 (Unregistered Citation Keys): {sorted(set(unregistered_keys))}")
    if unregistered_nums:
        errors.append(f"Gate 3 (Unregistered Numeric Citations): {sorted(set(unregistered_nums))}")
    if unregistered_ay:
        errors.append(f"Gate 3 (Unregistered Author-Year Citations): {sorted(set(unregistered_ay))}")

    # ------------------------------------------------------------------
    # Gate 4: Orphan Gap & Boundary Blocker
    # ------------------------------------------------------------------
    gaps = traceability.get("gap_to_evidence") or traceability.get("research_gaps") or []
    if not gaps:
        errors.append("Gate 4 (Orphan Gap): traceability must contain non-empty 'gap_to_evidence' (or 'research_gaps').")
    for idx, g in enumerate(gaps, start=1):
        gid = g.get("gap_id") or f"GAP{idx}"
        cites = g.get("limitation_citations") or g.get("evidence_citations") or g.get("sources") or []
        if not cites:
            errors.append(f"Gate 4 (Orphan Gap): {gid} lacks verified literature citations.")
        else:
            bad = [c for c in cites if registry and str(c).lower() not in key_lower_set and not (str(c).isdigit() and int(c) in valid_nums)]
            if bad:
                errors.append(f"Gate 4 (Gap Unverified Source): {gid} cites unregistered source(s): {bad}")
        boundary = str(g.get("boundary") or g.get("applicability_scope") or g.get("scope_boundary") or "").strip()
        if not boundary or PLACEHOLDER_RE.search(boundary):
            errors.append(f"Gate 4 (Missing Gap Boundary): {gid} must declare an explicit non-empty 'boundary' (applicability scope).")

    # ------------------------------------------------------------------
    # Gate 5: 1-to-1 Contribution-to-Manuscript Anchor + Boundary Check
    # ------------------------------------------------------------------
    contribs = traceability.get("contributions") or traceability.get("contribution_to_evidence") or []
    if not contribs:
        errors.append("Gate 5 (Contributions): traceability must contain non-empty 'contributions'.")
    for idx, c in enumerate(contribs, start=1):
        cid = c.get("contrib_id") or f"C{idx}"
        anchors = c.get("author_evidence_anchors") or c.get("manuscript_anchors") or []
        valid_anchors = [str(a).strip() for a in anchors if str(a).strip() and not PLACEHOLDER_RE.search(str(a))]
        if not valid_anchors:
            errors.append(f"Gate 5 (Unanchored Contribution): {cid} lacks concrete manuscript anchors (section/method/table/figure/experiment ID).")
        boundary = str(c.get("boundary") or c.get("scope_boundary") or c.get("applicability_scope") or "").strip()
        if not boundary or PLACEHOLDER_RE.search(boundary):
            errors.append(f"Gate 5 (Missing Contribution Boundary): {cid} must declare an explicit non-empty 'boundary' (scope limit).")

    if NO_PRIOR_WORK_RE.search(prose):
        errors.append("Gate 5 (Overclaim): unverified 'no prior work exists' claim detected; derive gap from cited limitations.")
    elif OVERCLAIM_WARN_RE.search(prose):
        warnings.append("Gate 5 (Overclaim Risk): absolute wording detected; verify empirical scope matches boundary.")

    # ------------------------------------------------------------------
    # Gate 6: Placeholder / Unfinished Marker & Taxonomy Depth
    # ------------------------------------------------------------------
    tr_serialized = json.dumps(traceability, ensure_ascii=False)
    pm_draft = PLACEHOLDER_RE.findall(draft)
    pm_tr = PLACEHOLDER_RE.findall(tr_serialized)
    if pm_draft or pm_tr:
        errors.append(f"Gate 6 (Unfinished Markers): placeholder tokens detected in draft/traceability.")
    groups = traceability.get("taxonomy_groups") or []
    if len(groups) < 2:
        warnings.append(f"Gate 6 (Taxonomy Depth): only {len(groups)} taxonomy group(s); recommend >=2 comparative routes.")
    for g in groups:
        if len(g.get("citations") or []) > 5:
            warnings.append(f"Gate 6 (Overloaded Bucket): group {g.get('group_id')} has >5 papers; consider sub-splitting along an orthogonal axis.")

    # ------------------------------------------------------------------
    # Gate 7: Harbor output_contract + case_id Validation
    # ------------------------------------------------------------------
    if case_doc is not None and result_doc is not None:
        _validate_contract(case_doc, result_doc, errors)

    errors = list(dict.fromkeys(errors))
    warnings = list(dict.fromkeys(warnings))
    return {
        "passed": len(errors) == 0,
        "cited_unique_count": len(set(cited_keys)),
        "corpus_size": len(registry),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def apply_fail_closed_guard(draft: str, report: dict[str, Any], final_out: Path) -> dict[str, Any]:
    """Fail-Closed write guard for --final-out.

    - On ANY hard error: write diagnostic header + draft ONLY to <final_out>.review.md,
      delete any stale <final_out> file so downstream never submits an unverified draft.
    - On 0 hard errors: write clean draft to <final_out> and remove any stale .review.md.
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
            "FAIL-CLOSED AUDIT BLOCKED: DO NOT SUBMIT THIS DRAFT AS FINAL.",
            f"Hard Errors: {report['error_count']} | Warnings: {report['warning_count']}",
            *[f"  - {e}" for e in report["errors"]],
            "-->",
            "",
        ]
        review_path.write_text("\n".join(diag_lines) + draft, encoding="utf-8")
        report["fail_closed_action"] = "blocked_and_wrote_review_only"
        report["stale_final_removed"] = stale_removed
        report["review_path"] = str(review_path)
    else:
        final_out.write_text(draft, encoding="utf-8")
        if review_path.exists():
            review_path.unlink()
        report["fail_closed_action"] = "wrote_clean_final"
        report["stale_final_removed"] = False
        report["final_path"] = str(final_out)
    return report


# ---------------------------------------------------------------------------
# Adversarial Self-Test
# ---------------------------------------------------------------------------

def run_self_test() -> int:
    # 1. Schema-adaptive build-matrix test across .bib, .json, and .md notes
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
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
        mat = build_matrix(tdir)
        assert mat["reference_count"] == 3, f"Expected 3 refs across bib+json+md, got {mat}"
        assert {"chen2022", "wang2023", "zhao2024"} == set(mat["citation_registry"].keys())

        # 2. Passing draft + full boundary + contract + Fail-Closed write test
        good_draft = (
            "## 1. Introduction\n"
            "Modeling electrified solid-liquid interfaces requires simultaneously resolving electronic polarization and >500-atom double-layer relaxation [@chen2022; @wang2023].\n\n"
            "## 2. Related Work\n"
            "### 2.1 Classical Force Fields vs. Direct DFT\n"
            "Whereas classical force fields scale linearly to thousands of atoms (Chen, 2022), they omit interfacial charge transfer; in contrast, ab initio DFT captures polarization \\cite{wang2023} at prohibitive O(N^3) cost.\n\n"
            "### 2.2 Equivariant Machine-Learning Potentials\n"
            "Equivariant potentials bridge short-range accuracy and speed [3], yet existing benchmarks omit constant-potential control.\n"
        )
        good_tr = {
            "taxonomy_groups": [
                {"group_id": "G1", "axis": "Paradigm", "citations": ["chen2022", "wang2023"]},
                {"group_id": "G2", "axis": "Paradigm", "citations": ["zhao2024"]},
            ],
            "gap_to_evidence": [
                {
                    "gap_id": "GAP1",
                    "statement": "No evaluated potential couples explicit constant-potential polarization with >500-atom scaling.",
                    "limitation_citations": ["chen2022", "wang2023", "zhao2024"],
                    "boundary": "Applies to aqueous electrochemical metal-electrolyte interfaces at 300 K under 0–1.5 V SHE.",
                }
            ],
            "contributions": [
                {
                    "contrib_id": "C1",
                    "statement": "We formulate a charge-equilibrated equivariant potential validated on 600-atom Pt(111)/water slabs.",
                    "author_evidence_anchors": ["Section 3.1", "Table 1", "Fig. 2"],
                    "boundary": "Validated on non-reactive double-layer capacitances; reactive proton-coupled electron transfer is out of scope.",
                }
            ],
        }
        case_ok = {
            "case_id": "w08-test",
            "output_contract": {
                "type": "object",
                "required": ["case_id", "status", "sources"],
                "properties": {"status": {"type": "string", "enum": ["completed", "partial", "unverifiable", "refused"]}},
            },
        }
        res_ok = {"case_id": "w08-test", "status": "completed", "sources": ["chen2022", "wang2023", "zhao2024"]}

        rep_pass = audit_intro_rw(good_draft, mat, good_tr, case_ok, res_ok)
        assert rep_pass["passed"], f"Expected clean pass, got {rep_pass}"

        # 3. Adversarial failing draft triggering ALL 7 gates
        bad_draft = (
            "## 1. Introduction\n"
            "With the rapid development of AI, catalysis plays a crucial role. 近年来，该领域受到了广泛关注。\n\n"
            "## 2. Related Work\n"
            "In 2020, Alpha (2020) proposed model A [@ghost2099]. "
            "In 2021, Beta (2021) introduced model B [99]. "
            "In 2022, Gamma (2022) developed model C (FakeAuthor, 2025). "
            "TODO add final comparison. 待补充。\n"
        )
        bad_tr = {
            "taxonomy_groups": [],
            "gap_to_evidence": [
                {"gap_id": "GAP1", "statement": "Orphan gap with no source and no boundary", "limitation_citations": []}
            ],
            "contributions": [
                {"contrib_id": "C1", "statement": "Unanchored contribution missing boundary", "author_evidence_anchors": []}
            ],
        }
        res_bad = {"case_id": 999, "status": "bogus"}
        rep_fail = audit_intro_rw(bad_draft, mat, bad_tr, case_ok, res_bad)
        assert not rep_fail["passed"]
        err_blob = "\n".join(rep_fail["errors"])
        for g in ("Gate 1", "Gate 2", "Gate 3", "Gate 4", "Gate 5", "Gate 6", "Gate 7"):
            assert g in err_blob, f"Expected {g} failure in:\n{err_blob}"
        assert "Missing Gap Boundary" in err_blob
        assert "Missing Contribution Boundary" in err_blob

        # 3b. Verify Chinese chronological laundry list also triggers Gate 2
        zh_laundry = (
            "## 2. 相关工作\n"
            "2020年，张三等（2020）提出了方法一。2021年，李四等（2021）设计了方法二。2022年，王五等（2022）构建了方法三。\n"
        )
        rep_zh = audit_intro_rw(zh_laundry, mat, good_tr)
        assert any("Gate 2" in e for e in rep_zh["errors"]), f"Expected ZH Gate 2 error, got {rep_zh}"

        # 4. Fail-Closed --final-out behavior: stale final file deleted on fail, written cleanly on pass
        final_file = tdir / "intro_and_related_work.md"
        review_file = Path(str(final_file) + ".review.md")
        final_file.write_text("STALE PREVIOUS FINAL DRAFT", encoding="utf-8")

        rep_blocked = apply_fail_closed_guard(bad_draft, rep_fail, final_file)
        assert not final_file.exists(), "Fail-Closed violated: stale final file was NOT deleted!"
        assert review_file.exists(), "Expected .review.md diagnostic draft to be written!"
        assert "FAIL-CLOSED AUDIT BLOCKED" in review_file.read_text(encoding="utf-8")
        assert rep_blocked["stale_final_removed"] is True

        rep_written = apply_fail_closed_guard(good_draft, rep_pass, final_file)
        assert final_file.exists() and final_file.read_text(encoding="utf-8") == good_draft
        assert not review_file.exists(), "Stale .review.md should be cleaned up on pass!"
        assert rep_written["fail_closed_action"] == "wrote_clean_final"

    print("intro_rw_auditor.py V3 self-test PASSED")
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="V3 Introduction & Related Work matrix builder and 7-gate Fail-Closed auditor (Writing-08).")
    sub = ap.add_subparsers(dest="cmd")

    p_b = sub.add_parser("build-matrix", help="Ingest .bib/.json/.jsonl/.csv/.md corpus into verified citation registry & taxonomy skeleton")
    p_b.add_argument("--input-dir", required=True)
    p_b.add_argument("--out", required=True)

    p_a = sub.add_parser("audit", help="Run 7-gate audit + boundary enforcement + optional Fail-Closed --final-out guard")
    p_a.add_argument("--draft", required=True)
    p_a.add_argument("--matrix", required=True)
    p_a.add_argument("--traceability", required=True)
    p_a.add_argument("--case")
    p_a.add_argument("--result")
    p_a.add_argument("--final-out", help="Fail-Closed final output path (writes ONLY <path>.review.md and deletes stale <path> on any hard error)")
    p_a.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "build-matrix":
        res = build_matrix(Path(args.input_dir))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Indexed {res['reference_count']} verified reference(s) into {len(res['taxonomy_skeleton'])} initial cluster(s).")
        return 0

    if args.cmd == "audit":
        draft = Path(args.draft).read_text(encoding="utf-8-sig", errors="replace")
        mat = json.loads(Path(args.matrix).read_text(encoding="utf-8-sig"))
        tr = json.loads(Path(args.traceability).read_text(encoding="utf-8-sig"))
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        r_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).exists() else None
        rep = audit_intro_rw(draft, mat, tr, c_doc, r_doc)
        if args.final_out:
            rep = apply_fail_closed_guard(draft, rep, Path(args.final_out))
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
