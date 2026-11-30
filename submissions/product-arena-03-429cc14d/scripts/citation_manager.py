#!/usr/bin/env python3
"""Zero-dependency V5 Dual-Entry Citation Manager & Auto-Router (Writing-04).

V5 retains the V4 inspect -> direct-Markdown/external-library workflow. It adds reference-link and LaTeX
comment/verbatim masking, DOI/part anti-merge conflicts, non-blocking uncited/similarity warnings, and
claim-location/attachment review. No mandatory intermediate JSON format is introduced beyond existing artifacts.

Auto-Router & Claim Ledger:
  - inspect      : 1-command auto-router scanning /input (recursively 2 levels), classifying files,
                   detecting inline citation styles & trailing References, and emitting ready-to-run commands.
  - audit-claims : Verify a structured claim-to-reference alignment ledger (claim_id, claim_text,
                   cited_keys, verdict, evidence_basis) against parsed/renumbered references or manuscript.

Path A (Single-file Markdown numeric bibliography):
  - audit-md   : Audit numeric citations & trailing References section with strict non-citation masking.
  - reorder-md : Deterministically renumber in-text citations (compressing >=3 spans e.g. [1,2,3] -> [1-3])
                 and trailing References list in exact order of first appearance, preserving masked
                 code/math/comments/links verbatim.

Path B (External BibTeX / RIS / EndNote / CSL-JSON libraries):
  - parse              : Brace-depth BibTeX state machine + RIS + EndNote/CNKI + CSL-JSON parser.
  - dedup              : Explainable multi-signal deduplication (merge_decisions + non_merge_near_matches)
                         & offline static authenticity audit (CJK-aware).
  - format             : GB/T 7714-2015 (bilingual 等 / et al, [J]/[C]/[M]/[D]/[EB/OL] + [引用日期]),
                         APA 7th (up to 20 authors / ... >20, sentence-case, *Journal*, https://doi.org/...),
                         and Clean BibTeX.
  - renumber-and-audit : Masked Markdown/LaTeX citation synchronization (\\cite{...} & [@key]) + bibliography
                         formatting + optional Harbor output_contract verification.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
ARXIV_RE = re.compile(r"(?:arxiv[:/]|10\.48550/arxiv\.)?(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
OLD_ARXIV_RE = re.compile(r"(?:arxiv[:/])([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", re.IGNORECASE)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Non-citation masking patterns (applied in strict priority order)
FENCED_CODE_RE = re.compile(
    r"(?m)^[ \t]{0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^[ \t]{0,3}\1[ \t]*(?:\n|$)|\Z)"
)
HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
LATEX_VERBATIM_ENV_RE = re.compile(
    r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}(?:\[[^\n]*\])?(?:\{[^\n]*\})?[\s\S]*?\\end\{\1\}"
)
LATEX_VERB_RE = re.compile(r"\\verb\*?([^A-Za-z0-9\s])[\s\S]*?\1")
LATEX_COMMENT_RE = re.compile(r"(?m)(?<!\\)%[^\r\n]*")
DISPLAY_MATH_DOLLAR_RE = re.compile(r"\$\$[\s\S]*?\$\$")
DISPLAY_MATH_BRACKET_RE = re.compile(r"\\\[[\s\S]*?\\\]")
INLINE_CODE_RE = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)
INLINE_MATH_DOLLAR_RE = re.compile(r"(?<!\\)\$(?!\$)(?!\s)(?:\\.|[^$\n])+?(?<!\s)(?<!\\)\$")
INLINE_MATH_PAREN_RE = re.compile(r"\\\([\s\S]*?\\\)")
MD_LINK_DEF_RE = re.compile(r"(?m)^[ \t]{0,3}\[[^\]]+\]:[ \t]*\S+.*$")
MD_REFERENCE_LINK_RE = re.compile(r"!?\[[^\]\n]+\]\[[^\]\n]*\]")
MD_INLINE_LINK_RE = re.compile(r"!?\[[^\]]*\]\([^)\n]*\)")

# Markdown numeric citation pattern: [1], [1, 2], [1-3], [1, 3-5], [1–3]
# Negative lookbehind for backslash (escaped \[1\]) and negative lookahead for '(' or ':' (links)
MD_NUM_CITE_RE = re.compile(
    r"(?<!\\)\[(\s*\d+(?:\s*(?:[-–—~]|,\s*)\s*\d+)*\s*)\](?!\s*[\(:])"
)
LATEX_CITE_RE = re.compile(r"\\cite[a-z]*\{([^}]+)\}")
PANDOC_CITE_RE = re.compile(r"\[(@[A-Za-z0-9_:\-\.]+(?:\s*[;,]\s*@[A-Za-z0-9_:\-\.]+)*)\]")
AUTHOR_YEAR_RE = re.compile(
    r"\((?:[A-Z][A-Za-z\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.?)?,?\s+(?:19|20)\d{2}[a-z]?(?:\s*;\s*)?)+\)|"
    r"\b[A-Z][A-Za-z\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.?)?\s*\((?:19|20)\d{2}[a-z]?\)|"
    r"[（(][\u4e00-\u9fff]{2,4}(?:等)?[,，\s]+(?:19|20)\d{2}[a-z]?[)）]"
)

# References heading pattern
REF_HEADING_RE = re.compile(
    r"(?m)^[ \t]*(?:#{1,6}\s*(?:References|Bibliography|Works\s+Cited|参考文献|参考资料)\s*$|\*\*(?:References|参考文献)\*\*\s*$)",
    re.IGNORECASE,
)
REF_ENTRY_START_RE = re.compile(r"^[ \t]*\[(\d+)\][ \t]+(.*)$")

# Part/Volume/Report suffix extractor to prevent false merges (Part I vs Part II)
PART_INDICATOR_RE = re.compile(
    r"(?:\b(?:part|pt\.?|vol\.?|volume|report|section|paper)\s*([ivxlcdm]+|\d+)\b|"
    r"[（(]([一二三四五六七八九十]+|[ivxlcdm]+|\d+)[)）]\s*$|"
    r"[:：\-–—]\s*([ivxlcdm]+)\s*$)",
    re.IGNORECASE,
)

VALID_CLAIM_VERDICTS = ("supported", "partially_supported", "mismatched", "citation_needed")


# ---------------------------------------------------------------------------
# Strict Non-Citation Masking
# ---------------------------------------------------------------------------

def mask_non_citation_regions(text: str, latex_mode: bool = False) -> tuple[str, list[tuple[str, str]], dict[str, int]]:
    """Mask code, comments, math and links; LaTeX-only constructs are opt-in to protect Markdown prose."""
    tokens: list[tuple[str, str]] = []
    counts = {
        "fenced_code": 0,
        "html_comment": 0,
        "display_math": 0,
        "inline_code": 0,
        "inline_math": 0,
        "md_link_def": 0,
        "md_reference_link": 0,
        "md_inline_link": 0,
        "latex_verbatim": 0,
        "latex_comment": 0,
    }

    def _mask(pattern: re.Pattern[str], label: str, s: str) -> str:
        def repl(m: re.Match[str]) -> str:
            idx = len(tokens)
            tok = f"\x00CITMASK_{idx}\x00"
            tokens.append((tok, m.group(0)))
            counts[label] += 1
            return tok
        return pattern.sub(repl, s)

    masked = text
    masked = _mask(FENCED_CODE_RE, "fenced_code", masked)
    if latex_mode:
        masked = _mask(LATEX_VERBATIM_ENV_RE, "latex_verbatim", masked)
        masked = _mask(LATEX_VERB_RE, "latex_verbatim", masked)
        masked = _mask(LATEX_COMMENT_RE, "latex_comment", masked)
    masked = _mask(HTML_COMMENT_RE, "html_comment", masked)
    masked = _mask(DISPLAY_MATH_DOLLAR_RE, "display_math", masked)
    masked = _mask(DISPLAY_MATH_BRACKET_RE, "display_math", masked)
    masked = _mask(INLINE_CODE_RE, "inline_code", masked)
    masked = _mask(INLINE_MATH_DOLLAR_RE, "inline_math", masked)
    masked = _mask(INLINE_MATH_PAREN_RE, "inline_math", masked)
    masked = _mask(MD_LINK_DEF_RE, "md_link_def", masked)
    masked = _mask(MD_REFERENCE_LINK_RE, "md_reference_link", masked)
    masked = _mask(MD_INLINE_LINK_RE, "md_inline_link", masked)
    return masked, tokens, counts


def unmask_regions(text: str, tokens: list[tuple[str, str]]) -> str:
    """Restore masked tokens verbatim in reverse insertion order."""
    out = text
    for tok, original in reversed(tokens):
        out = out.replace(tok, original)
    return out


# ---------------------------------------------------------------------------
# Helpers & Normalization
# ---------------------------------------------------------------------------

def strip_latex(s: str) -> str:
    s = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\$([^$]*)\$", r"\1", s)
    return re.sub(r"[{}]", "", s).strip()


def norm_doi(doi: str) -> str:
    d = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    return d.strip().rstrip(".").lower()


def extract_arxiv(rec: dict[str, Any]) -> str:
    for fld in ("arxiv_id", "eprint", "doi", "url", "journal", "howpublished", "note"):
        val = str(rec.get(fld) or "")
        if not val:
            continue
        m = ARXIV_RE.search(val)
        if m and ("arxiv" in val.lower() or fld in {"eprint", "arxiv_id"}):
            return m.group(1)
        m2 = OLD_ARXIV_RE.search(val)
        if m2:
            return m2.group(1).lower()
    return ""


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", strip_latex(title).lower()).strip()


def extract_part_tag(rec: dict[str, Any]) -> str:
    if rec.get("part"):
        return str(rec["part"]).strip().lower()
    if rec.get("number") and str(rec.get("entry_type", "")).lower() in {"techreport", "report", "misc", "book"}:
        return f"num:{str(rec['number']).strip().lower()}"
    title = strip_latex(str(rec.get("title") or ""))
    m = PART_INDICATOR_RE.search(title)
    if m:
        for g in m.groups():
            if g:
                return f"part:{g.strip().lower()}"
    return ""


def split_authors(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    if re.search(r"\band\b", raw, re.IGNORECASE):
        return [a.strip() for a in re.split(r"\s+\band\b\s+", raw, flags=re.IGNORECASE) if a.strip()]
    if ";" in raw:
        return [a.strip() for a in raw.split(";") if a.strip()]
    if CJK_RE.search(raw):
        return [a.strip() for a in re.split(r"[,，、]", raw) if a.strip()]
    return [raw.strip()]


def author_surnames(authors: list[str]) -> set[str]:
    out: set[str] = set()
    for a in authors:
        a = strip_latex(a).strip()
        if not a or a.lower() in {"others", "et al", "et al.", "等"}:
            continue
        if CJK_RE.search(a):
            out.add(a)
        elif "," in a:
            out.add(a.split(",", 1)[0].strip().lower())
        else:
            parts = a.split()
            if parts:
                out.add(parts[-1].lower())
    return out


def compress_citation_numbers(nums: list[int]) -> str:
    """Sort, deduplicate, and compress runs of >=3 consecutive integers ([1,2,3] -> '1-3')."""
    uniq = sorted(set(nums))
    if not uniq:
        return ""
    parts: list[str] = []
    start = prev = uniq[0]
    for x in uniq[1:]:
        if x == prev + 1:
            prev = x
        else:
            if prev - start >= 2:
                parts.append(f"{start}-{prev}")
            elif prev - start == 1:
                parts.append(f"{start}, {prev}")
            else:
                parts.append(str(start))
            start = prev = x
    if prev - start >= 2:
        parts.append(f"{start}-{prev}")
    elif prev - start == 1:
        parts.append(f"{start}, {prev}")
    else:
        parts.append(str(start))
    return ", ".join(parts)


# ---------------------------------------------------------------------------
# 1-Command Auto-Router: inspect --input-dir
# ---------------------------------------------------------------------------

def _iter_files_max_depth(root: Path, max_subdir_depth: int = 2) -> list[Path]:
    """Scan root recursively up to max_subdir_depth nested subdirectories."""
    files: list[Path] = []
    if not root.exists():
        return files
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if len(rel.parts) <= max_subdir_depth + 1:
            files.append(p)
    return files


def _classify_json_file(path: Path) -> str:
    if path.name.lower() == "case.json":
        return "case_contract"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return "other_json"
    if isinstance(data, dict):
        if any(k in data for k in ("claims", "claim_support_table", "claim_ledger", "claim_to_reference")):
            return "claims_file"
        for k in ("entries", "references", "items", "papers", "literature"):
            if isinstance(data.get(k), list) and data[k] and isinstance(data[k][0], dict):
                return "json_library"
    elif isinstance(data, list) and data and isinstance(data[0], dict):
        sample = data[0]
        if "claim_id" in sample or "claim_text" in sample:
            return "claims_file"
        if any(k in sample for k in ("title", "author", "authors", "doi", "DOI", "citekey", "id", "container-title")):
            return "json_library"
    return "other_json"


def _analyze_manuscript_text(text: str, is_tex: bool = False) -> dict[str, Any]:
    if is_tex:
        body = re.sub(r"(?m)(?<!\\)%[^\n]*$", "", text)
        body = re.sub(r"\\begin\{verbatim\}[\s\S]*?\\end\{verbatim\}", " ", body)
        has_refs_sec = bool(re.search(r"\\(?:bibliography|begin\{thebibliography\}|printbibliography)", body))
        ref_count = len(re.findall(r"\\bibitem(?:\[[^\]]*\])?\{[^}]+\}", body))
        masked_body, _, mask_counts = mask_non_citation_regions(body, latex_mode=True)
        ref_nums_set: set[int] = set()
    else:
        body, heading, _, refs, _ = split_markdown_references(text)
        masked_body, _, mask_counts = mask_non_citation_regions(body)
        has_refs_sec = bool(heading or refs)
        ref_count = len(refs)
        ref_nums_set = {r["number"] for r in refs}

    num_count = 0
    for m in MD_NUM_CITE_RE.finditer(masked_body):
        nums, bad = parse_citation_group(m.group(1))
        if bad or _is_probable_year_bracket(nums, ref_nums_set):
            continue
        if nums:
            num_count += 1

    latex_count = len(LATEX_CITE_RE.findall(masked_body))
    pandoc_count = len(PANDOC_CITE_RE.findall(masked_body))
    ay_count = len(AUTHOR_YEAR_RE.findall(masked_body))

    style_counts = {
        "numeric_[n]": num_count,
        "latex_cite": latex_count,
        "pandoc_@key": pandoc_count,
        "author_year": ay_count,
    }
    detected_styles = [k for k, v in sorted(style_counts.items(), key=lambda kv: -kv[1]) if v > 0]
    return {
        "citation_style_counts": style_counts,
        "detected_styles": detected_styles,
        "primary_citation_style": detected_styles[0] if detected_styles else "none_detected",
        "has_references_section": has_refs_sec,
        "trailing_reference_count": ref_count,
        "masked_regions_summary": mask_counts,
    }


def inspect_input_dir(
    input_dir: Path,
    script_path: str = "/skills/weekly-skill/scripts/citation_manager.py",
    contract_script: str = "/skills/weekly-skill/scripts/verify_contract.py",
) -> dict[str, Any]:
    """Scan input_dir (recursively 2 levels), classify files, detect styles, and route workflow."""
    files = _iter_files_max_depth(input_dir, max_subdir_depth=2)
    classified: list[dict[str, Any]] = []
    md_manuscripts: list[dict[str, Any]] = []
    tex_manuscripts: list[dict[str, Any]] = []
    txt_manuscripts: list[dict[str, Any]] = []
    ext_libraries: list[dict[str, Any]] = []
    claim_ledgers: list[str] = []
    case_file: str | None = None
    task_file: str | None = None

    for p in files:
        rel = p.relative_to(input_dir).as_posix()
        full = p.as_posix()
        suf = p.suffix.lower()
        name_low = p.name.lower()

        info: dict[str, Any] = {"path": full, "rel_path": rel, "extension": suf}
        if name_low == "case.json":
            info["file_type"] = "case_contract"
            case_file = full
        elif name_low == "task.md":
            info["file_type"] = "task_spec"
            task_file = full
        elif suf == ".bib":
            info["file_type"] = "bibtex_library"
            ext_libraries.append(info)
        elif suf == ".ris":
            info["file_type"] = "ris_library"
            ext_libraries.append(info)
        elif suf == ".enw":
            info["file_type"] = "endnote_library"
            ext_libraries.append(info)
        elif suf == ".json":
            ftype = _classify_json_file(p)
            info["file_type"] = ftype
            if ftype == "json_library":
                ext_libraries.append(info)
            elif ftype == "claims_file":
                claim_ledgers.append(full)
        elif suf == ".tex":
            info["file_type"] = "latex_manuscript"
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            info.update(_analyze_manuscript_text(txt, is_tex=True))
            tex_manuscripts.append(info)
        elif suf == ".md":
            info["file_type"] = "markdown_manuscript"
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            info.update(_analyze_manuscript_text(txt, is_tex=False))
            md_manuscripts.append(info)
        elif suf == ".txt":
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            if re.search(r"(?m)^%[0ATJDVNP]\s+", txt):
                info["file_type"] = "endnote_library"
                ext_libraries.append(info)
            elif re.search(r"(?m)^TY\s+-\s+", txt):
                info["file_type"] = "ris_library"
                ext_libraries.append(info)
            elif re.search(r"@(?:article|inproceedings|book|misc|phdthesis|techreport)\s*\{", txt, re.I):
                info["file_type"] = "bibtex_library"
                ext_libraries.append(info)
            else:
                info["file_type"] = "text_manuscript"
                info.update(_analyze_manuscript_text(txt, is_tex=False))
                txt_manuscripts.append(info)
        else:
            info["file_type"] = "other_file"

        classified.append(info)

    all_manuscripts = md_manuscripts + tex_manuscripts + txt_manuscripts
    has_libs = len(ext_libraries) > 0
    has_tex = len(tex_manuscripts) > 0
    has_md_or_txt = len(md_manuscripts) + len(txt_manuscripts) > 0

    # Aggregate inline citation styles across all manuscripts
    agg_styles: dict[str, int] = {"numeric_[n]": 0, "latex_cite": 0, "pandoc_@key": 0, "author_year": 0}
    any_refs_section = False
    for ms in all_manuscripts:
        for k, v in (ms.get("citation_style_counts") or {}).items():
            agg_styles[k] = agg_styles.get(k, 0) + v
        if ms.get("has_references_section"):
            any_refs_section = True
    detected_styles = [k for k, v in sorted(agg_styles.items(), key=lambda kv: -kv[1]) if v > 0]

    # Route workflow
    if has_tex and has_libs:
        workflow = "latex_with_bib"
        rationale = "Detected LaTeX manuscript (.tex) paired with external reference library file(s)."
    elif has_md_or_txt and has_libs:
        workflow = "hybrid_md_and_lib"
        rationale = "Detected Markdown/text manuscript alongside external reference library file(s)."
    elif has_libs and not all_manuscripts:
        workflow = "path_b_external_lib"
        rationale = "Detected external reference library file(s) without a separate manuscript; run Path B parse/dedup/format."
    elif has_tex and not has_libs:
        workflow = "latex_with_bib"
        rationale = "Detected LaTeX manuscript (.tex) without external .bib; inspect embedded thebibliography or external citations."
    else:
        workflow = "path_a_md"
        rationale = "Detected single-file Markdown/text manuscript without external library; run Path A audit-md & reorder-md."

    primary_ms = (tex_manuscripts or md_manuscripts or txt_manuscripts)[0]["path"] if all_manuscripts else f"{input_dir.as_posix()}/manuscript.md"
    lib_args = " ".join(lib["path"] for lib in ext_libraries)
    case_arg = case_file or f"{input_dir.as_posix()}/case.json"

    commands: list[str] = []
    if workflow == "path_a_md":
        commands.append(f"python3 {script_path} audit-md --manuscript {primary_ms} --report /app/work/md_audit_before.json")
        commands.append(f"python3 {script_path} reorder-md --manuscript /app/work/manuscript_edited.md --out-manuscript /app/output/updated_manuscript.md --report /app/work/md_reorder_report.json")
        commands.append(f"python3 {script_path} audit-claims --claims /app/work/claim_support.json --manuscript /app/output/updated_manuscript.md --report /app/work/claims_audit.json")
    elif workflow == "path_b_external_lib":
        commands.append(f"python3 {script_path} parse --inputs {lib_args} --out /app/work/canonical_refs.json")
        commands.append(f"python3 {script_path} dedup --input /app/work/canonical_refs.json --out /app/work/deduped_refs.json")
        commands.append(f"python3 {script_path} format --input /app/work/deduped_refs.json --style gbt7714 --out /app/output/references_formatted.md")
    else:
        # hybrid_md_and_lib or latex_with_bib
        if has_libs:
            commands.append(f"python3 {script_path} parse --inputs {lib_args} --out /app/work/canonical_refs.json")
            commands.append(f"python3 {script_path} dedup --input /app/work/canonical_refs.json --out /app/work/deduped_refs.json")
            commands.append(f"python3 {script_path} format --input /app/work/deduped_refs.json --style gbt7714 --out /app/output/references_formatted.md")
        if agg_styles["numeric_[n]"] > 0 and any_refs_section and not has_tex:
            commands.append(f"python3 {script_path} audit-md --manuscript {primary_ms} --report /app/work/md_audit_before.json")
        if has_libs:
            commands.append(
                f"python3 {script_path} renumber-and-audit --manuscript {primary_ms} --refs /app/work/deduped_refs.json "
                f"--style gbt7714 --case {case_arg} --result /app/output/result.json "
                f"--out-manuscript /app/output/updated_manuscript.md --report /app/work/audit_report.json"
            )
            commands.append(
                f"python3 {script_path} audit-claims --claims /app/work/claim_support.json "
                f"--refs /app/work/deduped_refs.json --report /app/work/claims_audit.json"
            )

    commands.append(f"python3 {contract_script} {case_arg} /app/output/result.json")

    protected_counts: dict[str, int] = {}
    for ms in all_manuscripts:
        for key, value in (ms.get("masked_regions_summary") or {}).items():
            protected_counts[key] = protected_counts.get(key, 0) + value
    objective_errors: list[str] = []
    advisory: list[str] = []
    if not input_dir.exists() or not input_dir.is_dir():
        objective_errors.append("INPUT_DIR_NOT_FOUND_OR_NOT_DIRECTORY")
    if not all_manuscripts and not ext_libraries:
        advisory.append("NO_SUPPORTED_MANUSCRIPT_OR_REFERENCE_LIBRARY_DETECTED")
    if not claim_ledgers:
        advisory.append("CLAIM_SUPPORT_LEDGER_REQUIRES_AGENT_REVIEW_OF_KEY_CLAIMS")

    return {
        "input_dir": input_dir.as_posix(),
        "scanned_file_count": len(classified),
        "recommended_workflow": workflow,
        "rationale": rationale,
        "case_contract_file": case_file,
        "task_spec_file": task_file,
        "manuscripts": [m["path"] for m in all_manuscripts],
        "external_libraries": [l["path"] for l in ext_libraries],
        "detected_inline_styles": detected_styles,
        "inline_style_counts": agg_styles,
        "has_references_section": any_refs_section,
        "files": classified,
        "claim_ledger_files": claim_ledgers,
        "preflight": {
            "objective_errors": objective_errors,
            "advisory_warnings": advisory,
            "protected_region_counts": protected_counts,
            "semantic_claim_review_required": True,
        },
        "ready_to_run_commands": commands,
    }


# ---------------------------------------------------------------------------
# Path A: Single-File Markdown Numeric Bibliography (audit-md / reorder-md)
# ---------------------------------------------------------------------------

def split_markdown_references(text: str) -> tuple[str, str, str, list[dict[str, Any]], str]:
    """Split a Markdown manuscript into (body, heading_line, pre_ref_ws, parsed_refs, trailing_text).

    Uses masked text to locate the real References heading (never matching headings inside code fences).
    """
    masked, tokens, _ = mask_non_citation_regions(text)
    matches = list(REF_HEADING_RE.finditer(masked))
    if matches:
        last_m = matches[-1]
        body_masked = masked[: last_m.start()]
        heading_line = unmask_regions(last_m.group(0), tokens)
        ref_section_raw = unmask_regions(masked[last_m.end():], tokens)
        body = unmask_regions(body_masked, tokens)
    else:
        lines = masked.splitlines(keepends=True)
        idx = len(lines) - 1
        while idx >= 0 and not lines[idx].strip():
            idx -= 1
        end_idx = idx
        found_any = False
        while idx >= 0:
            ln = lines[idx]
            if REF_ENTRY_START_RE.match(ln):
                found_any = True
                idx -= 1
            elif found_any and (not ln.strip() or ln.startswith(("  ", "\t"))):
                idx -= 1
            else:
                break
        if found_any:
            split_at = idx + 1
            while split_at <= end_idx and not lines[split_at].strip():
                split_at += 1
            body = unmask_regions("".join(lines[:split_at]), tokens)
            heading_line = ""
            ref_section_raw = unmask_regions("".join(lines[split_at:]), tokens)
        else:
            return text, "", "", [], ""

    ref_lines = ref_section_raw.splitlines(keepends=True)
    leading_ws: list[str] = []
    pos = 0
    while pos < len(ref_lines) and not ref_lines[pos].strip():
        leading_ws.append(ref_lines[pos])
        pos += 1

    entries: list[dict[str, Any]] = []
    trailing_lines: list[str] = []
    cur: dict[str, Any] | None = None
    in_trailing = False

    for ln in ref_lines[pos:]:
        if in_trailing:
            trailing_lines.append(ln)
            continue
        if re.match(r"^[ \t]*#{1,6}\s+\S", ln) and cur is not None:
            entries.append(cur)
            cur = None
            in_trailing = True
            trailing_lines.append(ln)
            continue
        m = REF_ENTRY_START_RE.match(ln)
        if m:
            if cur is not None:
                entries.append(cur)
            cur = {
                "number": int(m.group(1)),
                "text": m.group(2).rstrip("\r\n"),
                "raw_lines": [ln],
            }
        elif cur is not None:
            if ln.strip():
                cur["text"] += " " + ln.strip()
                cur["raw_lines"].append(ln)
            else:
                cur["raw_lines"].append(ln)
        else:
            trailing_lines.append(ln)
    if cur is not None:
        entries.append(cur)

    if entries:
        while len(entries[-1]["raw_lines"]) > 1 and not entries[-1]["raw_lines"][-1].strip():
            trailing_lines.insert(0, entries[-1]["raw_lines"].pop())

    return body, heading_line, "".join(leading_ws), entries, "".join(trailing_lines)


def parse_citation_group(inner: str) -> tuple[list[int], list[str]]:
    """Parse inner text of `[1, 2-4, 7]` into list of integers and any invalid span errors."""
    nums: list[int] = []
    invalid: list[str] = []
    for chunk in inner.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        rm = re.match(r"^(\d+)\s*[-–—~]\s*(\d+)$", chunk)
        if rm:
            a, b = int(rm.group(1)), int(rm.group(2))
            if b < a or (b - a) > 200:
                invalid.append(chunk)
            else:
                nums.extend(range(a, b + 1))
        elif chunk.isdigit():
            nums.append(int(chunk))
        else:
            invalid.append(chunk)
    return nums, invalid


def _is_probable_year_bracket(nums: list[int], ref_nums: set[int]) -> bool:
    """Avoid falsely treating a standalone year like [2024] as a citation when refs are < 1000."""
    if len(nums) == 1 and 1900 <= nums[0] <= 2099:
        max_ref = max(ref_nums) if ref_nums else 0
        if nums[0] not in ref_nums and max_ref < 1000:
            return True
    return False


def _detect_duplicate_ref_entries(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dups: list[dict[str, Any]] = []
    seen: list[tuple[int, str, str]] = []
    for r in refs:
        txt = r["text"].strip()
        doi_m = re.search(r"(10\.\d{4,9}/\S+)", txt)
        doi = norm_doi(doi_m.group(1).rstrip(".,;)")) if doi_m else ""
        nt = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", txt.lower()).strip()
        for prev_num, prev_doi, prev_nt in seen:
            if doi and prev_doi and doi == prev_doi:
                dups.append({"ref_a": prev_num, "ref_b": r["number"], "basis": "exact_doi", "score": 1.0})
                break
            sim = SequenceMatcher(None, prev_nt, nt).ratio()
            if sim >= 0.88:
                dups.append({"ref_a": prev_num, "ref_b": r["number"], "basis": "high_text_similarity", "score": round(sim, 4)})
                break
        seen.append((r["number"], doi, nt))
    return dups


def audit_markdown(text: str) -> dict[str, Any]:
    """Audit a single-file Markdown manuscript with numeric citations and trailing References."""
    body, heading, _, refs, _ = split_markdown_references(text)
    masked_body, _, mask_counts = mask_non_citation_regions(body)

    ref_nums_list = [r["number"] for r in refs]
    ref_nums_set = set(ref_nums_list)

    seen_ref_num: set[int] = set()
    dup_ref_nums: list[int] = []
    for num in ref_nums_list:
        if num in seen_ref_num and num not in dup_ref_nums:
            dup_ref_nums.append(num)
        seen_ref_num.add(num)

    gaps: list[int] = []
    if ref_nums_set:
        expected = set(range(1, max(ref_nums_set) + 1))
        gaps = sorted(expected - ref_nums_set)

    first_appearance: list[int] = []
    cited_set: set[int] = set()
    invalid_spans: list[str] = []
    occurrences = 0

    for m in MD_NUM_CITE_RE.finditer(masked_body):
        nums, bad = parse_citation_group(m.group(1))
        if _is_probable_year_bracket(nums, ref_nums_set):
            continue
        occurrences += 1
        invalid_spans.extend(bad)
        for n in nums:
            cited_set.add(n)
            if n not in first_appearance:
                first_appearance.append(n)

    dangling = sorted(cited_set - ref_nums_set)
    uncited = sorted(ref_nums_set - cited_set)
    expected_order = list(range(1, len(first_appearance) + 1))
    out_of_order = first_appearance != expected_order
    out_of_order_details: list[dict[str, int]] = []
    if out_of_order:
        for idx, orig_num in enumerate(first_appearance, start=1):
            if orig_num != idx:
                out_of_order_details.append({"first_appearance_rank": idx, "found_number": orig_num})

    dup_entries = _detect_duplicate_ref_entries(refs)

    hard_errors: list[str] = []
    warnings: list[str] = []
    if not refs:
        hard_errors.append("NO_REFERENCES_SECTION_FOUND")
    if dangling:
        hard_errors.append(f"DANGLING_CITATIONS: {dangling}")
    if uncited:
        warnings.append(f"UNCITED_REFERENCES: {uncited} (retained unless --drop-uncited is explicit)")
    if out_of_order:
        hard_errors.append(f"OUT_OF_ORDER_FIRST_APPEARANCE: {first_appearance}")
    if dup_ref_nums:
        hard_errors.append(f"DUPLICATE_REFERENCE_NUMBERS: {dup_ref_nums}")
    if gaps:
        hard_errors.append(f"NUMBERING_GAPS: {gaps}")
    if dup_entries:
        warnings.append(f"DUPLICATE_REFERENCE_ENTRIES_REVIEW: {len(dup_entries)} (similarity/DOI candidates require confirmation)")
    if invalid_spans:
        hard_errors.append(f"INVALID_CITATION_SPANS: {invalid_spans}")

    passed = len(hard_errors) == 0
    return {
        "passed": passed,
        "hard_errors": hard_errors,
        "warnings": warnings,
        "references_heading_found": bool(heading),
        "reference_count": len(refs),
        "in_text_citation_occurrences": occurrences,
        "cited_unique_count": len(cited_set),
        "first_appearance_order": first_appearance,
        "out_of_order": out_of_order,
        "out_of_order_details": out_of_order_details,
        "dangling_citations": dangling,
        "uncited_references": uncited,
        "duplicate_ref_numbers": dup_ref_nums,
        "numbering_gaps": gaps,
        "duplicate_reference_entries": dup_entries,
        "invalid_spans": invalid_spans,
        "masked_regions_summary": mask_counts,
        "issues": hard_errors + warnings,
    }


def reorder_markdown(text: str, drop_uncited: bool = False) -> tuple[str, dict[str, Any]]:
    """Renumber in-text citations & trailing References in order of first appearance.

    Preserves fenced code, inline code, HTML comments, Markdown links, and math verbatim.
    """
    body, heading, pre_ws, refs, trailing = split_markdown_references(text)
    masked_body, tokens, mask_counts = mask_non_citation_regions(body)

    ref_by_num: dict[int, dict[str, Any]] = {}
    dup_ref_nums: list[int] = []
    for r in refs:
        if r["number"] not in ref_by_num:
            ref_by_num[r["number"]] = r
        else:
            dup_ref_nums.append(r["number"])
    ref_nums_set = set(ref_by_num.keys())

    first_appearance: list[int] = []
    dangling: set[int] = set()
    invalid_spans: list[str] = []

    for m in MD_NUM_CITE_RE.finditer(masked_body):
        nums, bad = parse_citation_group(m.group(1))
        if _is_probable_year_bracket(nums, ref_nums_set):
            continue
        invalid_spans.extend(bad)
        for n in nums:
            if n not in ref_by_num:
                dangling.add(n)
            elif n not in first_appearance:
                first_appearance.append(n)

    uncited_orig = [r["number"] for r in refs if r["number"] not in first_appearance]
    uncited_orig = list(dict.fromkeys(uncited_orig))

    old_to_new: dict[int, int] = {}
    new_refs: list[tuple[int, dict[str, Any]]] = []
    next_idx = 1
    for old_num in first_appearance:
        old_to_new[old_num] = next_idx
        new_refs.append((next_idx, ref_by_num[old_num]))
        next_idx += 1

    dropped_entries: list[dict[str, Any]] = []
    if drop_uncited:
        for old_num in uncited_orig:
            dropped_entries.append({"old_number": old_num, "text": ref_by_num[old_num]["text"]})
    else:
        for old_num in uncited_orig:
            old_to_new[old_num] = next_idx
            new_refs.append((next_idx, ref_by_num[old_num]))
            next_idx += 1

    change_records: list[dict[str, Any]] = []

    def _repl(m: re.Match[str]) -> str:
        raw_match = m.group(0)
        nums, bad = parse_citation_group(m.group(1))
        if bad or _is_probable_year_bracket(nums, ref_nums_set):
            return raw_match
        if any(n not in old_to_new for n in nums):
            return raw_match
        mapped = [old_to_new[n] for n in nums]
        new_str = f"[{compress_citation_numbers(mapped)}]"
        if new_str != raw_match:
            change_records.append({
                "type": "in_text_citation",
                "old": raw_match,
                "new": new_str,
                "old_nums": nums,
                "new_nums": sorted(set(mapped)),
            })
        return new_str

    rewritten_masked_body = MD_NUM_CITE_RE.sub(_repl, masked_body)
    rewritten_body = unmask_regions(rewritten_masked_body, tokens)

    ref_out_lines: list[str] = []
    for new_num, entry in new_refs:
        old_num = entry["number"]
        ref_out_lines.append(f"[{new_num}] {entry['text']}\n")
        if new_num != old_num:
            change_records.append({
                "type": "reference_entry_renumber",
                "old_number": old_num,
                "new_number": new_num,
                "snippet": entry["text"][:80],
            })
    for de in dropped_entries:
        change_records.append({
            "type": "reference_entry_dropped_uncited",
            "old_number": de["old_number"],
            "snippet": de["text"][:80],
        })

    if heading or refs:
        sep_ws = pre_ws if pre_ws else ("\n\n" if heading else "")
        rebuilt = rewritten_body + heading + sep_ws + "".join(ref_out_lines) + trailing
    else:
        rebuilt = rewritten_body

    post_audit = audit_markdown(rebuilt)
    hard_errors = list(post_audit.get("hard_errors") or [])
    if dangling:
        hard_errors.append(f"DANGLING_CITATIONS: {sorted(dangling)}")
    if invalid_spans:
        hard_errors.append(f"INVALID_CITATION_SPANS: {invalid_spans}")
    if dup_ref_nums:
        hard_errors.append(f"DUPLICATE_REFERENCE_NUMBERS: {sorted(set(dup_ref_nums))}")
    warnings = list(post_audit.get("warnings") or [])
    report = {
        "passed": len(hard_errors) == 0,
        "hard_errors": list(dict.fromkeys(hard_errors)),
        "warnings": list(dict.fromkeys(warnings)),
        "old_to_new": {str(k): v for k, v in old_to_new.items()},
        "first_appearance_original": first_appearance,
        "dangling_citations": sorted(dangling),
        "uncited_references": uncited_orig,
        "uncited_dropped": drop_uncited,
        "duplicate_ref_numbers_detected": sorted(set(dup_ref_nums)),
        "invalid_spans": invalid_spans,
        "change_count": len(change_records),
        "change_records": change_records,
        "masked_regions_summary": mask_counts,
        "post_reorder_audit": post_audit,
    }
    return rebuilt, report


# ---------------------------------------------------------------------------
# Path B: External BibTeX / RIS / EndNote / CSL-JSON Parsing
# ---------------------------------------------------------------------------

def parse_bibtex(text: str) -> list[dict[str, Any]]:
    """Brace-depth-aware BibTeX state-machine parser (nested braces, quotes, @string, # concat)."""
    entries: list[dict[str, Any]] = []
    string_macros: dict[str, str] = {
        "jan": "January", "feb": "February", "mar": "March", "apr": "April",
        "may": "May", "jun": "June", "jul": "July", "aug": "August",
        "sep": "September", "oct": "October", "nov": "November", "dec": "December",
    }
    i, n = 0, len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@([a-zA-Z]+)\s*([{(])", text[at:])
        if not m:
            i = at + 1
            continue
        etype = m.group(1).lower()
        open_ch = m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        pos = at + m.end()
        depth = 1
        start = pos
        while pos < n and depth > 0:
            if text[pos] == open_ch:
                depth += 1
            elif text[pos] == close_ch:
                depth -= 1
            pos += 1
        body = text[start : pos - 1].strip()
        i = pos

        if etype == "string":
            sm = re.match(r"([a-zA-Z0-9_\-]+)\s*=\s*[\{\"](.*)[\}\"]\s*$", body, re.DOTALL)
            if sm:
                string_macros[sm.group(1).lower()] = sm.group(2).strip()
            continue
        if etype in {"comment", "preamble"}:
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

            parts: list[str] = []
            while p < mlen:
                while p < mlen and rest[p] in " \t\r\n":
                    p += 1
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
                    parts.append(rest[s0 : p - 1])
                elif rest[p] == '"':
                    s0 = p + 1
                    p += 1
                    d = 0
                    while p < mlen:
                        if rest[p] == "{":
                            d += 1
                        elif rest[p] == "}" and d > 0:
                            d -= 1
                        elif rest[p] == '"' and d == 0 and rest[p - 1] != "\\":
                            break
                        p += 1
                    parts.append(rest[s0:p])
                    if p < mlen and rest[p] == '"':
                        p += 1
                else:
                    s0 = p
                    while p < mlen and rest[p] not in ",#\r\n":
                        p += 1
                    lit = rest[s0:p].strip()
                    parts.append(string_macros.get(lit.lower(), lit))

                while p < mlen and rest[p] in " \t\r\n":
                    p += 1
                if p < mlen and rest[p] == "#":
                    p += 1
                    continue
                break

            fields[fname] = re.sub(r"\s+", " ", "".join(parts)).strip()

        rec: dict[str, Any] = {"citekey": key, "entry_type": etype, **fields}
        rec["authors"] = split_authors(fields.get("author", ""))
        rec["doi"] = norm_doi(fields.get("doi", ""))
        ax = extract_arxiv(rec)
        if ax:
            rec["arxiv_id"] = ax
        if rec.get("pages"):
            rec["pages"] = re.sub(r"(\d)\s*[-–—]+\s*(\d)", r"\1--\2", rec["pages"])
        entries.append(rec)
    return entries


def parse_ris(text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    cur: dict[str, Any] = {}
    authors: list[str] = []
    ty_map = {"JOUR": "article", "CONF": "inproceedings", "CPAPER": "inproceedings", "BOOK": "book", "THES": "phdthesis", "RPRT": "techreport", "ELEC": "online"}
    for line in text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s+-\s*(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"entry_type": ty_map.get(val.upper(), "misc")}
            authors = []
        elif tag == "ER":
            if cur:
                cur["authors"] = authors
                cur.setdefault("citekey", f"ris_{len(entries) + 1}")
                ax = extract_arxiv(cur)
                if ax:
                    cur["arxiv_id"] = ax
                entries.append(cur)
            cur, authors = {}, []
        elif tag in {"AU", "A1"}:
            authors.append(val)
        elif tag in {"TI", "T1"}:
            cur["title"] = val
        elif tag in {"JO", "T2", "JF"}:
            cur["journal"] = val
        elif tag in {"PY", "Y1"}:
            ym = re.search(r"(\d{4})", val)
            cur["year"] = ym.group(1) if ym else val[:4]
        elif tag == "Y2":
            cur["urldate"] = val
        elif tag == "VL":
            cur["volume"] = val
        elif tag == "IS":
            cur["issue"] = val
        elif tag == "SP":
            cur["pages"] = val
        elif tag == "EP" and cur.get("pages"):
            cur["pages"] = f"{cur['pages']}--{val}"
        elif tag == "DO":
            cur["doi"] = norm_doi(val)
        elif tag == "UR":
            cur["url"] = val
        elif tag == "PB":
            cur["publisher"] = val
        elif tag == "CY":
            cur["address"] = val
    return entries


def parse_endnote_tagged(text: str) -> list[dict[str, Any]]:
    """Parse EndNote / CNKI NoteExpress `%0`/`%A`/`%T` tagged records."""
    entries: list[dict[str, Any]] = []
    cur: dict[str, Any] = {}
    authors: list[str] = []
    ty_map = {"Journal Article": "article", "Conference Paper": "inproceedings", "Book": "book", "Thesis": "phdthesis", "Web Page": "online"}
    for raw_line in text.splitlines() + [""]:
        line = raw_line.strip()
        if not line:
            if cur:
                cur["authors"] = authors
                cur.setdefault("citekey", f"enw_{len(entries) + 1}")
                entries.append(cur)
                cur, authors = {}, []
            continue
        m = re.match(r"^%([A-Za-z0-9])\s+(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "0":
            cur["entry_type"] = ty_map.get(val, "article")
        elif tag == "A":
            authors.append(val)
        elif tag == "T":
            cur["title"] = val
        elif tag in {"J", "B"}:
            cur["journal"] = val
        elif tag == "D":
            ym = re.search(r"(\d{4})", val)
            cur["year"] = ym.group(1) if ym else val
        elif tag == "V":
            cur["volume"] = val
        elif tag == "N":
            cur["issue"] = val
        elif tag == "P":
            cur["pages"] = re.sub(r"(\d)\s*-\s*(\d)", r"\1--\2", val)
        elif tag == "R":
            cur["doi"] = norm_doi(val)
        elif tag == "U":
            cur["url"] = val
    return entries


def parse_json_refs(data: Any) -> list[dict[str, Any]]:
    """Parse CSL-JSON or canonical JSON reference lists."""
    raw_items = data if isinstance(data, list) else (data.get("entries") or data.get("references") or data.get("items") or [])
    entries: list[dict[str, Any]] = []
    csl_tmap = {
        "article-journal": "article",
        "paper-conference": "inproceedings",
        "book": "book",
        "thesis": "phdthesis",
        "report": "techreport",
        "webpage": "online",
    }
    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            continue
        rec = dict(item)
        rec["citekey"] = str(item.get("citekey") or item.get("id") or f"json_{idx}")
        etype = str(item.get("entry_type") or csl_tmap.get(str(item.get("type", "")), "article")).lower()
        rec["entry_type"] = etype
        if "authors" in item and isinstance(item["authors"], list):
            rec["authors"] = [str(a) for a in item["authors"] if str(a).strip()]
        elif "author" in item and isinstance(item["author"], list):
            parsed_a: list[str] = []
            for a in item["author"]:
                if isinstance(a, dict):
                    fam = a.get("family", "")
                    giv = a.get("given", "")
                    parsed_a.append(f"{fam}, {giv}".strip(", ") if fam else str(a.get("literal", "")))
                else:
                    parsed_a.append(str(a))
            rec["authors"] = [a for a in parsed_a if a]
        elif isinstance(item.get("author"), str):
            rec["authors"] = split_authors(item["author"])
        else:
            rec["authors"] = []

        if not rec.get("year") and isinstance(item.get("issued"), dict):
            dp = item["issued"].get("date-parts")
            if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
                rec["year"] = str(dp[0][0])
        if not rec.get("urldate") and isinstance(item.get("accessed"), dict):
            dp = item["accessed"].get("date-parts")
            if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
                rec["urldate"] = "-".join(f"{int(x):02d}" if idx_p > 0 else str(x) for idx_p, x in enumerate(dp[0]))
        if not rec.get("journal") and item.get("container-title"):
            rec["journal"] = str(item["container-title"])
        if not rec.get("pages") and item.get("page"):
            rec["pages"] = re.sub(r"(\d)\s*-\s*(\d)", r"\1--\2", str(item["page"]))
        raw_doi = item.get("doi") or item.get("DOI") or ""
        rec["doi"] = norm_doi(str(raw_doi)) if raw_doi else ""
        ax = extract_arxiv(rec)
        if ax:
            rec["arxiv_id"] = ax
        entries.append(rec)
    return entries


# ---------------------------------------------------------------------------
# Explainable Deduplication & Static Authenticity Audit
# ---------------------------------------------------------------------------

def match_score(a: dict[str, Any], b: dict[str, Any]) -> tuple[float, str, bool]:
    """Compute explainable match score. Returns (score, basis, blocked_by_part_conflict)."""
    part_a, part_b = extract_part_tag(a), extract_part_tag(b)
    if part_a and part_b and part_a != part_b:
        return 0.65, f"distinct_part_or_report_number({part_a}!={part_b})", True

    doi_a, doi_b = a.get("doi", ""), b.get("doi", "")
    if doi_a and doi_b and doi_a == doi_b:
        return 1.0, "exact_doi", False

    ax_a, ax_b = extract_arxiv(a), extract_arxiv(b)
    if ax_a and ax_b and ax_a == ax_b:
        return 0.98, "exact_arxiv_id", False

    ta, tb = norm_title(str(a.get("title", ""))), norm_title(str(b.get("title", "")))
    if not ta or not tb:
        return 0.0, "missing_title", False

    t_seq = SequenceMatcher(None, ta, tb).ratio()
    tok_a, tok_b = set(ta.split()), set(tb.split())
    t_jac = len(tok_a & tok_b) / max(1, len(tok_a | tok_b))
    t_sim = max(t_seq, 0.7 * t_seq + 0.3 * t_jac)

    aa = author_surnames(a.get("authors") or [])
    ab = author_surnames(b.get("authors") or [])
    a_sim = len(aa & ab) / max(1, min(len(aa), len(ab))) if (aa and ab) else 0.0

    ya, yb = str(a.get("year", "")), str(b.get("year", ""))
    if ya and ya == yb:
        y_sim = 1.0
    elif ya.isdigit() and yb.isdigit() and abs(int(ya) - int(yb)) == 1:
        y_sim = 0.8
    elif ya.isdigit() and yb.isdigit() and abs(int(ya) - int(yb)) == 2:
        y_sim = 0.5
    else:
        y_sim = 0.0

    va = norm_title(str(a.get("journal") or a.get("booktitle") or ""))
    vb = norm_title(str(b.get("journal") or b.get("booktitle") or ""))
    v_sim = 1.0 if (va and va == vb) else 0.0

    score = 0.55 * t_sim + 0.30 * a_sim + 0.10 * y_sim + 0.05 * v_sim
    if t_sim >= 0.95 and a_sim >= 0.70:
        score = max(score, 0.90)
    if doi_a and doi_b and doi_a != doi_b and score >= 0.85:
        return 0.0, f"conflicting_doi({doi_a}!={doi_b})", True
    return round(score, 4), f"weighted(title={t_sim:.2f},author={a_sim:.2f},year={y_sim:.1f},venue={v_sim:.1f})", False


def _record_rank(rec: dict[str, Any]) -> tuple[int, int, int, int]:
    """Rank higher for peer-reviewed journal/conference with non-arXiv publisher DOI."""
    etype = str(rec.get("entry_type", "")).lower()
    is_peer = 1 if etype in {"article", "inproceedings", "book"} else 0
    doi = str(rec.get("doi") or "")
    has_pub_doi = 1 if (doi and "10.48550/arxiv" not in doi.lower() and DOI_RE.match(doi)) else 0
    has_venue = 1 if (rec.get("journal") or rec.get("booktitle")) and "arxiv" not in str(rec.get("journal", "")).lower() else 0
    richness = sum(1 for f in ("volume", "issue", "pages", "publisher", "doi", "year") if rec.get(f))
    return (is_peer, has_pub_doi, has_venue, richness)


def dedup_and_audit(entries: list[dict[str, Any]]) -> dict[str, Any]:
    kept: list[dict[str, Any]] = []
    merges: list[dict[str, Any]] = []
    near_non_merges: list[dict[str, Any]] = []
    alias_to_key: dict[str, str] = {}
    static_issues: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for rec in entries:
        ck = str(rec.get("citekey", ""))
        title = str(rec.get("title", ""))
        is_cjk = bool(CJK_RE.search(title))

        if ck.lower() in seen_keys:
            static_issues.append({"citekey": ck, "code": "DUPLICATE_KEY", "severity": "ERROR", "detail": f"Case-insensitive duplicate key '{ck}'"})
        seen_keys.add(ck.lower())

        if rec.get("doi") and not DOI_RE.match(rec["doi"]):
            static_issues.append({"citekey": ck, "code": "BAD_DOI_FORMAT", "severity": "ERROR", "value": rec["doi"]})
        elif not rec.get("doi") and is_cjk:
            static_issues.append({
                "citekey": ck,
                "code": "CJK_NO_WESTERN_DOI",
                "severity": "INFO",
                "detail": "Chinese/CJK record without Western DOI (normal for CNKI/domestic journals; not treated as fabricated).",
            })

        yr = str(rec.get("year", ""))
        if not yr.isdigit() or not (1500 <= int(yr) <= 2030):
            static_issues.append({"citekey": ck, "code": "BAD_YEAR", "severity": "ERROR", "value": yr})

        missing: list[str] = []
        if not title.strip():
            missing.append("title")
        if not (rec.get("authors") or []):
            missing.append("authors")
        if missing:
            static_issues.append({"citekey": ck, "code": "MISSING_REQUIRED_FIELDS", "severity": "ERROR", "missing": missing})
        elif str(rec.get("entry_type", "")).lower() == "article" and not rec.get("journal"):
            static_issues.append({"citekey": ck, "code": "MISSING_REQUIRED_FIELDS", "severity": "WARN", "missing": ["journal"]})

        raw_author = str(rec.get("author", ""))
        if not is_cjk and raw_author.count(",") >= 3 and " and " not in raw_author.lower() and ";" not in raw_author:
            static_issues.append({"citekey": ck, "code": "SUSPICIOUS_METADATA", "severity": "WARN", "detail": "Comma-separated author list without 'and'/';'"})

        merged_idx = None
        for idx, prev in enumerate(kept):
            sc, basis, blocked = match_score(prev, rec)
            if blocked:
                near_non_merges.append({
                    "key_a": prev["citekey"],
                    "key_b": rec["citekey"],
                    "score": sc,
                    "decision": "do_not_merge",
                    "basis": basis,
                })
                continue
            if sc >= 0.85:
                merged_idx = idx
                winner, loser = (rec, prev) if _record_rank(rec) > _record_rank(prev) else (prev, rec)
                combined = dict(winner)
                for fk, fv in loser.items():
                    if fv and not combined.get(fk):
                        combined[fk] = fv
                ax_w, ax_l = extract_arxiv(winner), extract_arxiv(loser)
                if ax_w or ax_l:
                    combined["arxiv_id"] = ax_w or ax_l
                aliases = sorted((set(combined.get("merged_aliases") or []) | set(loser.get("merged_aliases") or []) | {loser["citekey"]}) - {combined["citekey"]})
                combined["merged_aliases"] = aliases
                kept[idx] = combined
                for al in aliases:
                    alias_to_key[al] = combined["citekey"]
                alias_to_key[combined["citekey"]] = combined["citekey"]
                merges.append({
                    "kept": combined["citekey"],
                    "merged": loser["citekey"],
                    "score": sc,
                    "basis": basis,
                    "retained_arxiv_id": combined.get("arxiv_id", ""),
                    "reason": "Preferred higher-authority peer-reviewed metadata while preserving arXiv ID and unioning missing fields.",
                })
                break
            elif 0.45 <= sc < 0.85:
                near_non_merges.append({
                    "key_a": prev["citekey"],
                    "key_b": rec["citekey"],
                    "score": sc,
                    "decision": "do_not_merge",
                    "basis": basis,
                })

        if merged_idx is None:
            kept.append(dict(rec))
            alias_to_key[ck] = ck

    error_count = sum(1 for x in static_issues if x.get("severity") == "ERROR")
    warn_count = sum(1 for x in static_issues if x.get("severity") == "WARN")
    return {
        "entries": kept,
        "merge_decisions": merges,
        "non_merge_near_matches": near_non_merges,
        "alias_map": alias_to_key,
        "static_issues": static_issues,
        "static_error_count": error_count,
        "static_warning_count": warn_count,
    }


# ---------------------------------------------------------------------------
# Formatters: GB/T 7714-2015, APA 7th, Clean BibTeX (V5)
# ---------------------------------------------------------------------------

def _split_name_parts(name: str) -> tuple[str, str]:
    name = strip_latex(name).strip()
    if "," in name:
        last, first = [x.strip() for x in name.split(",", 1)]
        return last, first
    parts = name.split()
    return (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else (name, "")


def fmt_gbt_author(name: str) -> str:
    """Format author per GB/T 7714-2015: Chinese full name vs English SURNAME INITIALS."""
    cleaned = strip_latex(name).strip()
    if CJK_RE.search(cleaned):
        return cleaned
    last, first = _split_name_parts(cleaned)
    inits = " ".join(w[0].upper() for w in re.split(r"[\s\-\.]+", first) if w and w[0].isalpha())
    return f"{last.upper()} {inits}".strip()


def format_gbt7714(entries: list[dict[str, Any]]) -> str:
    """Format references per GB/T 7714-2015 (bilingual 等 / et al, [EB/OL] + [引用日期], vol(iss): pages)."""
    lines: list[str] = []
    tmap = {
        "article": "[J]",
        "inproceedings": "[C]",
        "proceedings": "[C]",
        "book": "[M]",
        "incollection": "[M]",
        "phdthesis": "[D]",
        "mastersthesis": "[D]",
        "techreport": "[R]",
        "standard": "[S]",
        "patent": "[P]",
        "misc": "[EB/OL]",
        "online": "[EB/OL]",
        "electronic": "[EB/OL]",
        "webpage": "[EB/OL]",
    }
    for idx, e in enumerate(entries, start=1):
        title = strip_latex(str(e.get("title", "Untitled"))).rstrip(".")
        raw_authors = e.get("authors") or []
        is_cjk = bool(CJK_RE.search(title) or (not title.strip() and any(CJK_RE.search(str(a)) for a in raw_authors)))
        auths = [fmt_gbt_author(str(a)) for a in raw_authors if str(a).strip()]
        if len(auths) > 3:
            a_str = ", ".join(auths[:3]) + (", 等" if is_cjk else ", et al")
        else:
            a_str = ", ".join(auths) or ("佚名" if is_cjk else "Anonymous")

        etype = str(e.get("entry_type", "article")).lower()
        code = tmap.get(etype, "[J]")
        venue = strip_latex(str(e.get("journal") or e.get("booktitle") or e.get("publisher") or e.get("school") or "")).rstrip(",;")
        addr = strip_latex(str(e.get("address") or "")).rstrip(":,; ")
        yr = str(e.get("year", "n.d.")).strip() or "n.d."
        vol = str(e.get("volume", "")).strip()
        iss = str(e.get("issue") or e.get("number") or "").strip()
        pgs = str(e.get("pages", "")).strip().replace("--", "-")
        urldate = str(e.get("urldate") or e.get("accessed") or e.get("access_date") or e.get("cite_date") or "").strip()
        url = str(e.get("url") or (f"https://arxiv.org/abs/{e['arxiv_id']}" if e.get("arxiv_id") else "")).strip()

        if code == "[C]" and venue:
            pub_seg = f"{addr}: {venue}" if addr else venue
            body_part = f"{title}{code}//{pub_seg}, {yr}" + (f": {pgs}" if pgs else "") + "."
        elif code == "[EB/OL]":
            date_blk = f"({yr})[{urldate}]" if urldate else f"({yr})"
            url_seg = f" {url.rstrip('.')}." if url else ""
            body_part = f"{title}{code}. {date_blk}.{url_seg}"
        elif code in {"[M]", "[D]", "[R]"}:
            pub_seg = f"{addr}: {venue}" if (addr and venue) else (venue or addr)
            tail = f"{yr}: {pgs}" if pgs else yr
            body_part = f"{title}{code}. {pub_seg + ', ' if pub_seg else ''}{tail}."
        else:
            tail = yr
            if vol:
                tail += f", {vol}" + (f"({iss})" if iss else "")
            elif iss and code == "[J]":
                tail += f"({iss})"
            if pgs:
                tail += f": {pgs}"
            body_part = f"{title}{code}. {venue + ', ' if venue else ''}{tail}."

        doi_val = norm_doi(str(e.get("doi") or ""))
        doi_part = f" DOI: {doi_val}." if doi_val else ""
        lines.append(f"[{idx}] {a_str}. {body_part}{doi_part}")
    return "\n".join(lines) + ("\n" if lines else "")


def _fmt_apa_author(name: str) -> str:
    cleaned = strip_latex(name).strip()
    if CJK_RE.search(cleaned):
        return cleaned
    last, first = _split_name_parts(cleaned)
    if not first:
        return last
    tokens = [t for t in re.split(r"[\s\.]+", first) if t]
    init_parts: list[str] = []
    for tok in tokens:
        if "-" in tok:
            hy = "-".join(f"{sub[0].upper()}." for sub in tok.split("-") if sub and sub[0].isalpha())
            if hy:
                init_parts.append(hy)
        elif tok[0].isalpha():
            init_parts.append(f"{tok[0].upper()}.")
    inits = " ".join(init_parts)
    return f"{last}, {inits}" if inits else last


def _apa_sentence_case(raw_title: str) -> str:
    """Apply APA 7th sentence-case preservation (protects {braced} spans, acronyms, formulas, and already sentence-cased titles)."""
    raw = str(raw_title or "Untitled").strip()
    if CJK_RE.search(raw):
        return strip_latex(raw).rstrip(".")

    # Protect brace-enclosed segments (like {CO$_2$} or {BERT}) before inspecting case
    protected: list[str] = []

    def _stash(m: re.Match[str]) -> str:
        inner = strip_latex(m.group(1))
        idx = len(protected)
        protected.append(inner)
        return f"__PROT{idx}__"

    stashed = re.sub(r"\{([^{}]+)\}", _stash, raw)
    stashed = strip_latex(stashed).rstrip(".")

    # Check if the unprotected title looks like Title Case (>=60% of 4+ letter words start uppercase)
    long_words = [w for w in re.findall(r"[A-Za-z]{4,}", stashed) if not w.startswith("PROT")]
    if len(long_words) >= 2:
        cap_ratio = sum(1 for w in long_words if w[0].isupper() and w[1:].islower()) / len(long_words)
    else:
        cap_ratio = 0.0

    if cap_ratio >= 0.60:
        tokens = re.split(r"(\s+)", stashed)
        cap_next = True
        rebuilt: list[str] = []
        for tok in tokens:
            if not tok or tok.isspace():
                rebuilt.append(tok)
                continue
            if "__PROT" in tok:
                rebuilt.append(tok)
                cap_next = tok.endswith((":", "?", "!"))
                continue
            alpha_only = re.sub(r"[^A-Za-z]", "", tok)
            if cap_next:
                rebuilt.append(tok)
                cap_next = tok.endswith((":", "?", "!"))
            elif len(alpha_only) >= 2 and alpha_only.isupper():
                # Acronym (DFT, CNN, AI)
                rebuilt.append(tok)
                cap_next = tok.endswith((":", "?", "!"))
            elif any(c.isdigit() for c in tok) or (len(alpha_only) >= 2 and any(c.isupper() for c in alpha_only[1:])):
                # CamelCase or chemical/alphanumeric token (ResNet, PyTorch, CO2)
                rebuilt.append(tok)
                cap_next = tok.endswith((":", "?", "!"))
            else:
                rebuilt.append(tok.lower())
                cap_next = tok.endswith((":", "?", "!"))
        stashed = "".join(rebuilt)

    for idx, inner in enumerate(protected):
        stashed = stashed.replace(f"__PROT{idx}__", inner)
    return stashed.strip()


def format_apa7(entries: list[dict[str, Any]]) -> str:
    """Format references per APA 7th edition (up to 20 authors / ... >20, sentence-case, *Venue*, https://doi.org/...)."""
    lines: list[str] = []
    for e in entries:
        auths = [_fmt_apa_author(str(a)) for a in (e.get("authors") or []) if str(a).strip()]
        if not auths:
            a_str = "Anonymous."
        elif len(auths) == 1:
            a_str = f"{auths[0]}"
        elif len(auths) == 2:
            a_str = f"{auths[0]}, & {auths[1]}"
        elif len(auths) <= 20:
            a_str = ", ".join(auths[:-1]) + f", & {auths[-1]}"
        else:
            a_str = ", ".join(auths[:19]) + f", ... {auths[-1]}"
        if not a_str.endswith("."):
            a_str += "."

        yr = str(e.get("year", "n.d.")).strip() or "n.d."
        etype = str(e.get("entry_type", "article")).lower()
        title = _apa_sentence_case(str(e.get("title", "Untitled")))
        venue = strip_latex(str(e.get("journal") or e.get("booktitle") or e.get("publisher") or "")).rstrip(",;")
        vol = str(e.get("volume", "")).strip()
        iss = str(e.get("issue") or e.get("number") or "").strip()
        pgs = str(e.get("pages", "")).strip().replace("--", "–")

        if etype == "book":
            title_part = f"*{title}*."
            venue_part = f" {venue}." if venue else ""
        else:
            title_part = f"{title}."
            venue_part = ""
            if venue:
                venue_part = f" *{venue}*"
                if vol:
                    venue_part += f", *{vol}*" + (f"({iss})" if iss else "")
                if pgs:
                    venue_part += f", {pgs}"
                venue_part += "."

        link_part = ""
        doi_val = norm_doi(str(e.get("doi") or ""))
        if doi_val:
            link_part = f" https://doi.org/{doi_val}"
        elif e.get("url"):
            link_part = f" {str(e['url']).strip()}"
        elif e.get("arxiv_id"):
            link_part = f" https://arxiv.org/abs/{e['arxiv_id']}"

        lines.append(f"{a_str} ({yr}). {title_part}{venue_part}{link_part}")
    return "\n".join(lines) + ("\n" if lines else "")


def format_bibtex(entries: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    ordered_fields = ("author", "title", "journal", "booktitle", "publisher", "school", "address", "year", "volume", "issue", "number", "pages", "doi", "eprint", "arxiv_id", "url", "urldate")
    for e in entries:
        etype = str(e.get("entry_type", "article")).lower()
        key = str(e.get("citekey", "unknown"))
        lines = [f"@{etype}{{{key},"]
        for fld in ordered_fields:
            if fld == "author":
                val = " and ".join(e.get("authors") or []) or str(e.get("author", ""))
            else:
                val = str(e.get(fld) or "")
            if val:
                lines.append(f"  {fld} = {{{val}}},")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def format_entries(entries: list[dict[str, Any]], style: str) -> str:
    if style == "apa7":
        return format_apa7(entries)
    if style == "bibtex":
        return format_bibtex(entries)
    return format_gbt7714(entries)


# ---------------------------------------------------------------------------
# Path B: Renumber & Audit (Masked Markdown + LaTeX \cite / [@key])
# ---------------------------------------------------------------------------

def _verify_result_contract(case_doc: dict[str, Any], result_doc: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if case_doc.get("case_id") != result_doc.get("case_id") or type(case_doc.get("case_id")) is not type(result_doc.get("case_id")):
        errs.append(f"case_id mismatch: expected {case_doc.get('case_id')!r}, got {result_doc.get('case_id')!r}")
    oc = case_doc.get("output_contract")
    if isinstance(oc, dict):
        root = oc.get("result_json") if isinstance(oc.get("result_json"), dict) else (oc.get("schema") if isinstance(oc.get("schema"), dict) else oc)
        for box in (oc, root):
            if not isinstance(box, dict):
                continue
            for fk in ("required", "required_fields", "result_json_fields", "fields"):
                raw = box.get(fk)
                names = list(raw.keys()) if isinstance(raw, dict) else (
                    [x["name"] if isinstance(x, dict) else x for x in raw if (isinstance(x, str) or (isinstance(x, dict) and x.get("name") and x.get("required", True)))]
                    if isinstance(raw, list) else []
                )
                for nm in names:
                    if nm not in result_doc:
                        errs.append(f"Missing output_contract field '{nm}'")
    return list(dict.fromkeys(errs))


def renumber_and_audit(
    manuscript: str,
    dedup_doc: dict[str, Any],
    style: str = "gbt7714",
    case_doc: dict[str, Any] | None = None,
    result_doc: dict[str, Any] | None = None,
    latex_mode: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Synchronize \\cite{...} and [@key] citations with strict non-citation masking."""
    entries = dedup_doc.get("entries") or []
    alias_map = dedup_doc.get("alias_map") or {e["citekey"]: e["citekey"] for e in entries}
    ci_alias = {k.lower(): v for k, v in alias_map.items()}
    by_key = {e["citekey"]: e for e in entries}
    ci_by_key = {e["citekey"].lower(): e["citekey"] for e in entries}

    masked, tokens, mask_counts = mask_non_citation_regions(manuscript, latex_mode=latex_mode)
    order: list[str] = []
    dangling: list[str] = []
    change_records: list[dict[str, Any]] = []

    def _resolve_keys(raw_keys: list[str], original: str) -> str:
        nums: list[int] = []
        resolved_keys: list[str] = []
        for rk in raw_keys:
            rk_clean = rk.lstrip("@").strip()
            if not rk_clean:
                continue
            canon = alias_map.get(rk_clean) or ci_alias.get(rk_clean.lower()) or ci_by_key.get(rk_clean.lower(), rk_clean)
            if canon not in by_key:
                dangling.append(rk_clean)
                continue
            if canon not in order:
                order.append(canon)
            nums.append(order.index(canon) + 1)
            resolved_keys.append(canon)
        if not nums:
            return original
        new_str = f"[{compress_citation_numbers(nums)}]"
        change_records.append({"type": "key_citation_renumber", "old": original, "new": new_str, "resolved_keys": resolved_keys})
        return new_str

    def repl_latex(m: re.Match[str]) -> str:
        raw_keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
        return _resolve_keys(raw_keys, m.group(0))

    combined_pat = re.compile(r"\\cite[a-z]*\{([^}]+)\}|\[(@[A-Za-z0-9_:\-\.]+(?:\s*[;,]\s*@[A-Za-z0-9_:\-\.]+)*)\]")

    def repl_any(m: re.Match[str]) -> str:
        if m.group(1) is not None:
            return repl_latex(m)
        return _resolve_keys([k.strip() for k in re.split(r"[;,]", m.group(2)) if k.strip()], m.group(0))

    updated_masked = combined_pat.sub(repl_any, masked)
    updated = unmask_regions(updated_masked, tokens)

    uncited = [k for k in by_key if k not in order]
    ordered_entries = [by_key[k] for k in order]
    contract_errors: list[str] = []
    if case_doc is not None and result_doc is not None:
        contract_errors = _verify_result_contract(case_doc, result_doc)

    rep = {
        "passed": len(dangling) == 0 and len(contract_errors) == 0,
        "cited_count": len(order),
        "dangling_citations": sorted(set(dangling)),
        "uncited_references": uncited,
        "ordered_keys": order,
        "old_to_new": {k: idx for idx, k in enumerate(order, start=1)},
        "change_count": len(change_records),
        "change_records": change_records,
        "masked_regions_summary": mask_counts,
        "contract_errors": contract_errors,
        "style": style,
        "formatted_bibliography": format_entries(ordered_entries, style) if ordered_entries else "",
        "formatted_gbt7714": format_gbt7714(ordered_entries) if ordered_entries else "",
    }
    return updated, rep


# ---------------------------------------------------------------------------
# Claim-to-Reference Support Ledger Audit (audit-claims)
# ---------------------------------------------------------------------------

def _normalized_claim_text(value: str) -> str:
    """Typography-tolerant anchor comparison; citations are removed only for location matching."""
    value = LATEX_CITE_RE.sub("", value)
    value = PANDOC_CITE_RE.sub("", value)
    value = MD_NUM_CITE_RE.sub("", value)
    return " ".join(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", value.lower()))


def _claim_paragraph_and_sentence(manuscript: str, start: int, end: int) -> tuple[str, str]:
    p_start = max(manuscript.rfind("\n\n", 0, start), manuscript.rfind("\r\n\r\n", 0, start))
    p_start = 0 if p_start < 0 else p_start + 2
    p_end = manuscript.find("\n\n", end)
    if p_end < 0:
        p_end = len(manuscript)
    paragraph = manuscript[p_start:p_end]
    local_start, local_end = start - p_start, end - p_start
    s_start = max(paragraph.rfind(mark, 0, local_start) for mark in (".", "!", "?", "。", "！", "？"))
    s_start = 0 if s_start < 0 else s_start + 1
    ends = [paragraph.find(mark, local_end) for mark in (".", "!", "?", "。", "！", "？")]
    ends = [x for x in ends if x >= 0]
    s_end = min(ends) + 1 if ends else len(paragraph)
    return paragraph, paragraph[s_start:s_end]


def audit_claims(
    claims_doc: Any,
    refs_doc: Any | None = None,
    manuscript_text: str | None = None,
) -> dict[str, Any]:
    """Validate a structured claim-to-reference alignment table against parsed/renumbered references."""
    if isinstance(claims_doc, list):
        claim_items = claims_doc
    elif isinstance(claims_doc, dict):
        claim_items = (
            claims_doc.get("claims")
            or claims_doc.get("claim_support_table")
            or claims_doc.get("claim_ledger")
            or claims_doc.get("claim_to_reference")
            or claims_doc.get("claim_alignments")
            or claims_doc.get("items")
            or []
        )
    else:
        claim_items = []

    # Build lookup pools from refs_doc and/or manuscript_text
    valid_keys: set[str] = set()
    ci_key_map: dict[str, str] = {}
    alias_map: dict[str, str] = {}
    valid_nums: set[int] = set()

    if isinstance(refs_doc, list):
        for idx, rec in enumerate(refs_doc, start=1):
            if isinstance(rec, dict) and rec.get("citekey"):
                ck = str(rec["citekey"])
                valid_keys.add(ck)
                ci_key_map[ck.lower()] = ck
                valid_nums.add(idx)
    elif isinstance(refs_doc, dict):
        entries = refs_doc.get("entries") or refs_doc.get("references") or []
        for idx, rec in enumerate(entries, start=1):
            if isinstance(rec, dict) and rec.get("citekey"):
                ck = str(rec["citekey"])
                valid_keys.add(ck)
                ci_key_map[ck.lower()] = ck
                valid_nums.add(idx)
                for al in rec.get("merged_aliases") or []:
                    alias_map[str(al).lower()] = ck
        for k, v in (refs_doc.get("alias_map") or {}).items():
            alias_map[str(k).lower()] = str(v)
            valid_keys.add(str(v))
            ci_key_map[str(v).lower()] = str(v)
        for idx, k in enumerate(refs_doc.get("ordered_keys") or [], start=1):
            valid_keys.add(str(k))
            ci_key_map[str(k).lower()] = str(k)
            valid_nums.add(idx)
        for k, v in (refs_doc.get("old_to_new") or {}).items():
            if str(k).isdigit():
                valid_nums.add(int(k))
            else:
                valid_keys.add(str(k))
                ci_key_map[str(k).lower()] = str(k)
            if str(v).isdigit():
                valid_nums.add(int(v))

    if manuscript_text is not None:
        _, _, _, md_refs, _ = split_markdown_references(manuscript_text)
        for r in md_refs:
            valid_nums.add(int(r["number"]))

    has_ref_pool = bool(valid_keys or valid_nums)
    errors: list[str] = []
    warnings: list[str] = []
    nonexistent_citations: list[dict[str, str]] = []
    verdict_counts: dict[str, int] = {v: 0 for v in VALID_CLAIM_VERDICTS}
    mismatched_claims: list[dict[str, Any]] = []
    citation_needed_claims: list[dict[str, Any]] = []
    partially_supported_claims: list[dict[str, Any]] = []
    resolved_claims: list[dict[str, Any]] = []

    if not claim_items:
        errors.append("EMPTY_CLAIMS_LEDGER: no claim rows found in claims input.")

    seen_ids: set[str] = set()
    for idx, raw in enumerate(claim_items, start=1):
        if not isinstance(raw, dict):
            errors.append(f"INVALID_CLAIM_ROW[{idx}]: entry must be a JSON object.")
            continue
        cid = str(raw.get("claim_id") or "").strip() or f"CLM_{idx}"
        if not raw.get("claim_id"):
            errors.append(f"MISSING_CLAIM_ID[{idx}]: row missing 'claim_id'.")
        elif cid in seen_ids:
            errors.append(f"DUPLICATE_CLAIM_ID: '{cid}' appears more than once.")
        seen_ids.add(cid)

        ctext = str(raw.get("claim_text") or "").strip()
        if not ctext:
            errors.append(f"MISSING_CLAIM_TEXT ({cid}): 'claim_text' must be non-empty.")

        verdict = str(raw.get("verdict") or "").strip().lower()
        if verdict not in VALID_CLAIM_VERDICTS:
            errors.append(
                f"INVALID_VERDICT ({cid}): '{verdict}' not in {list(VALID_CLAIM_VERDICTS)}."
            )
        else:
            verdict_counts[verdict] += 1

        basis = str(raw.get("evidence_basis") or "").strip()
        if verdict in {"supported", "partially_supported", "mismatched"} and not basis:
            errors.append(f"MISSING_EVIDENCE_BASIS ({cid}): verdict '{verdict}' requires non-empty 'evidence_basis'.")

        raw_ck = raw.get("cited_keys")
        if raw_ck is None:
            ck_list: list[str] = []
        elif isinstance(raw_ck, list):
            ck_list = [str(x).strip() for x in raw_ck if str(x).strip()]
        elif isinstance(raw_ck, str):
            ck_list = [x.strip() for x in re.split(r"[,;]+", raw_ck) if x.strip()]
        else:
            ck_list = [str(raw_ck).strip()]

        resolved_list: list[str] = []
        missing_for_claim: list[str] = []
        if ck_list and not has_ref_pool:
            errors.append(f"NO_REFERENCE_POOL ({cid}): cited_keys cannot be verified without --refs or a numeric Markdown bibliography.")
        for token in ck_list:
            cleaned = token.strip().lstrip("@").strip("[]").strip()
            if not cleaned:
                continue
            if cleaned.isdigit():
                num_val = int(cleaned)
                if not has_ref_pool or (num_val not in valid_nums and cleaned.lower() not in ci_key_map):
                    missing_for_claim.append(token)
                    nonexistent_citations.append({"claim_id": cid, "cited_key": token})
                else:
                    resolved_list.append(f"[{num_val}]")
            else:
                canon = alias_map.get(cleaned.lower()) or ci_key_map.get(cleaned.lower())
                if not has_ref_pool or not canon:
                    missing_for_claim.append(token)
                    nonexistent_citations.append({"claim_id": cid, "cited_key": token})
                else:
                    resolved_list.append(canon or cleaned)

        if missing_for_claim:
            errors.append(f"NONEXISTENT_CITED_KEY ({cid}): {missing_for_claim} not found in verified reference set.")

        if verdict in {"supported", "partially_supported"} and not ck_list:
            errors.append(f"SUPPORTED_WITHOUT_CITATION ({cid}): verdict '{verdict}' requires at least one cited key.")
        if verdict == "citation_needed" and ck_list:
            warnings.append(f"CITATION_NEEDED_WITH_KEYS ({cid}): marked 'citation_needed' yet lists cited_keys={ck_list}.")

        anchor_status = "not_checked"
        citation_attachment = "not_checked"
        if manuscript_text is not None and ctext:
            exact_start = manuscript_text.find(ctext)
            if exact_start >= 0:
                anchor_status = "verified_exact"
            elif _normalized_claim_text(ctext) and _normalized_claim_text(ctext) in _normalized_claim_text(manuscript_text):
                anchor_status = "normalized_match"
            else:
                anchor_status = "not_found"
                warnings.append(f"CLAIM_TEXT_NOT_FOUND_REVIEW ({cid}): confirm the ledger row maps to an actual manuscript sentence/clause.")

            if ck_list and exact_start >= 0:
                _, sentence = _claim_paragraph_and_sentence(manuscript_text, exact_start, exact_start + len(ctext))
                listed_nums = {int(x.strip().lstrip("@").strip("[]")) for x in ck_list if x.strip().lstrip("@").strip("[]").isdigit()}
                if listed_nums:
                    found_nums: set[int] = set()
                    for cite_match in MD_NUM_CITE_RE.finditer(sentence):
                        found_nums.update(parse_citation_group(cite_match.group(1))[0])
                    citation_attachment = "verified" if listed_nums <= found_nums else "review"
                else:
                    key_needles = [x.strip().lstrip("@").strip("[]") for x in ck_list]
                    attached = all(
                        re.search(r"@[A-Za-z0-9_:\-.]*" + re.escape(key) + r"\b", sentence)
                        or re.search(r"\\cite[a-z]*\{[^}]*\b" + re.escape(key) + r"\b[^}]*\}", sentence)
                        for key in key_needles
                    )
                    citation_attachment = "verified" if attached else "review"
                if citation_attachment != "verified":
                    warnings.append(f"CITATION_ATTACHMENT_REVIEW ({cid}): listed references were not all detected in the exact claim sentence; inspect placement manually.")
            elif not ck_list:
                citation_attachment = "not_applicable"

        entry_summary = {
            "claim_id": cid,
            "verdict": verdict,
            "cited_keys": ck_list,
            "resolved_keys": resolved_list,
            "evidence_basis": basis,
            "anchor_status": anchor_status,
            "citation_attachment": citation_attachment,
        }
        resolved_claims.append(entry_summary)
        if verdict == "mismatched":
            mismatched_claims.append(entry_summary)
            warnings.append(f"MISMATCHED_CLAIM ({cid}): {basis or ctext[:80]}")
        elif verdict == "citation_needed":
            citation_needed_claims.append(entry_summary)
            warnings.append(f"CITATION_NEEDED ({cid}): {basis or ctext[:80]}")
        elif verdict == "partially_supported":
            partially_supported_claims.append(entry_summary)

    return {
        "passed": len(errors) == 0,
        "claim_count": len(claim_items),
        "reference_pool_size": len(valid_keys) if valid_keys else len(valid_nums),
        "verdict_counts": verdict_counts,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "nonexistent_citations": nonexistent_citations,
        "mismatched_claims": mismatched_claims,
        "citation_needed_claims": citation_needed_claims,
        "partially_supported_claims": partially_supported_claims,
        "resolved_claims": resolved_claims,
    }


# ---------------------------------------------------------------------------
# Adversarial Self-Test (V5)
# ---------------------------------------------------------------------------

@contextmanager
def _selftest_tempdir():
    """Use a normal writable child directory; Python 3.14 Windows 0o700 temp ACLs can be sandbox-hostile."""
    path = Path(tempfile.gettempdir()) / "citation_manager_v5_selftest"
    path.mkdir(parents=True, exist_ok=True)
    yield str(path)


def run_self_test() -> int:
    # 1. Path A: Single-file Markdown audit-md + reorder-md with adversarial non-citations
    adv_md = """# Catalysis Benchmark Study

Electrochemical reduction kinetics depend on surface binding [3, 1, 2].
Later work validated stability [4] and noted a missing citation check.

```python
# Code fence MUST remain verbatim
arr = [10, 20, 30]
val = arr[1] + arr[2]
```

~~~bash
echo "array[3] and [1, 2]"
~~~

Inline code `arr[1]` and `matrix[3]` must stay untouched.
<!-- HTML comment with fake cite [2] and [1, 3] -->
See [1](https://doi.org/10.1109/CVPR.2016.90) for protocol details, and equation $x[2] + y[1] = z$ with display math:
Reference-style links [protocol][1] and [1][protocol] are not citations.

$$
A[1] + B[2, 3] = C[4]
$$

[1]: https://arxiv.org/abs/1512.03385

Figure 1: Scaling curve from prior benchmark [4, 2].

## References

[1] Author A. First ref. Journal A, 2021.
[2] Author B. Second ref. Journal B, 2022.
[3] Author C. Third ref. Journal C, 2020.
[4] Author D. Fourth ref. Journal D, 2023.
[5] Author E. Uncited ref. Journal E, 2019.
"""
    a1 = audit_markdown(adv_md)
    assert not a1["passed"], f"Expected audit-md to detect out-of-order & uncited: {a1}"
    assert a1["out_of_order"] and a1["first_appearance_order"] == [3, 1, 2, 4], f"Bad order: {a1}"
    assert a1["uncited_references"] == [5], f"Expected [5] uncited: {a1}"
    assert a1["masked_regions_summary"]["fenced_code"] == 2
    assert a1["masked_regions_summary"]["inline_code"] == 2
    assert a1["masked_regions_summary"]["html_comment"] == 1
    assert a1["masked_regions_summary"]["md_inline_link"] == 1
    assert a1["masked_regions_summary"]["md_reference_link"] == 2
    assert a1["masked_regions_summary"]["md_link_def"] == 1
    assert a1["masked_regions_summary"]["inline_math"] == 1
    assert a1["masked_regions_summary"]["display_math"] == 1

    reordered, r_rep = reorder_markdown(adv_md, drop_uncited=True)
    assert r_rep["passed"], f"Expected reorder-md pass with drop_uncited=True: {r_rep}"
    assert r_rep["old_to_new"] == {"3": 1, "1": 2, "2": 3, "4": 4}, f"Bad old_to_new: {r_rep['old_to_new']}"
    assert "binding [1-3]." in reordered, f"Expected [1-3] span compression:\n{reordered}"
    assert "benchmark [3, 4]." in reordered, f"Expected caption renumber [3, 4]:\n{reordered}"
    assert "val = arr[1] + arr[2]" in reordered
    assert 'echo "array[3] and [1, 2]"' in reordered
    assert "`arr[1]` and `matrix[3]`" in reordered
    assert "<!-- HTML comment with fake cite [2] and [1, 3] -->" in reordered
    assert "[1](https://doi.org/10.1109/CVPR.2016.90)" in reordered
    assert "Reference-style links [protocol][1] and [1][protocol] are not citations." in reordered
    assert "$x[2] + y[1] = z$" in reordered
    assert "A[1] + B[2, 3] = C[4]" in reordered
    assert "[1]: https://arxiv.org/abs/1512.03385" in reordered
    assert "[1] Author C. Third ref." in reordered and "[2] Author A. First ref." in reordered
    assert r_rep["post_reorder_audit"]["passed"], f"Post-reorder audit must pass: {r_rep['post_reorder_audit']}"
    keep_output, keep_report = reorder_markdown(adv_md, drop_uncited=False)
    assert keep_report["passed"] and keep_report["uncited_references"] == [5]
    assert keep_report["warnings"] and "[5] Author E. Uncited ref." in keep_output

    # Dangling, duplicate number, gap, duplicate entry test
    broken_md = "Text [1] and [99].\n\n## 参考文献\n\n[1] Smith J. Same Paper. DOI: 10.1000/abc.\n[1] Duplicate num.\n[3] Smith J. Same Paper. DOI: 10.1000/abc.\n"
    a2 = audit_markdown(broken_md)
    assert not a2["passed"]
    assert a2["dangling_citations"] == [99]
    assert a2["duplicate_ref_numbers"] == [1]
    assert a2["numbering_gaps"] == [2]
    assert len(a2["duplicate_reference_entries"]) == 1

    # 2. Path B: Brace-depth BibTeX ({CO$_2$}), preprint+journal merge, Part I/II non-merge, CJK CNKI safety,
    #    GB/T 7714-2015 [EB/OL]+[引用日期] & mixed CJK/EN authors, APA 7th sentence-case & >20 authors
    bib = r"""
@article{he2016,
  author = {He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  title = {Deep Residual Learning for {CO$_2$} Recognition},
  journal = {CVPR},
  year = {2016},
  pages = {770-778},
  doi = {https://doi.org/10.1109/CVPR.2016.90}
}
@misc{he2015,
  author = {He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  title = {Deep Residual Learning for {CO$_2$} Recognition},
  year = {2015},
  eprint = {1512.03385}
}
@article{wang2022_p1,
  author = {Wang, Lei and Li, Hua},
  title = {Electrochemical Interfaces Review Part I},
  journal = {Chem. Rev.},
  year = {2022},
  volume = {122},
  pages = {100-140}
}
@article{wang2022_p2,
  author = {Wang, Lei and Li, Hua},
  title = {Electrochemical Interfaces Review Part II},
  journal = {Chem. Rev.},
  year = {2022},
  volume = {122},
  pages = {141-180}
}
@article{zhang2023cn,
  author = {张三, 李四, 王五, 赵六},
  title = {基于图神经网络的催化反应预测方法},
  journal = {化学学报},
  year = {2023},
  volume = {81},
  issue = {4},
  pages = {310-322}
}
@online{nist2024web,
  author = {Smith, J.A. and Picard, Jean-Luc},
  title = {Thermochemical Reference Database for {DFT} Benchmarks},
  year = {2024},
  urldate = {2026-03-15},
  url = {https://data.nist.gov/thermo}
}
"""
    parsed = parse_bibtex(bib)
    assert len(parsed) == 6, f"Expected 6 parsed entries, got {len(parsed)}"
    assert "{CO$_2$}" in parsed[0]["title"], f"Nested braces lost: {parsed[0]['title']}"
    dd = dedup_and_audit(parsed)
    assert len(dd["entries"]) == 5, f"Expected 5 after 1 preprint merge: {len(dd['entries'])}"
    assert len(dd["merge_decisions"]) == 1 and dd["merge_decisions"][0]["kept"] == "he2016"
    assert dd["merge_decisions"][0]["retained_arxiv_id"] == "1512.03385"
    assert any(nm["decision"] == "do_not_merge" and "distinct_part" in nm["basis"] for nm in dd["non_merge_near_matches"])
    doi_conflict_a = dict(parsed[2], doi="10.1000/part-one")
    doi_conflict_b = dict(parsed[2], citekey="wang2022_p1_alt", doi="10.1000/part-one-alt")
    conflict_rep = dedup_and_audit([doi_conflict_a, doi_conflict_b])
    assert len(conflict_rep["entries"]) == 2
    assert any("conflicting_doi" in nm["basis"] for nm in conflict_rep["non_merge_near_matches"])
    assert dd["static_error_count"] == 0, f"Valid CJK/online entries should not trigger ERROR: {dd['static_issues']}"

    # GB/T 7714-2015 edge-case assertions
    gbt = format_entries(dd["entries"], "gbt7714")
    assert "HE K, ZHANG X, REN S, et al." in gbt, f"GB/T EN authors failed:\n{gbt}"
    assert "张三, 李四, 王五, 等. 基于图神经网络的催化反应预测方法[J]. 化学学报, 2023, 81(4): 310-322." in gbt, f"GB/T CJK vol(iss):pgs failed:\n{gbt}"
    assert "SMITH J A, PICARD J L. Thermochemical Reference Database for DFT Benchmarks[EB/OL]. (2024)[2026-03-15]. https://data.nist.gov/thermo." in gbt, f"GB/T EB/OL failed:\n{gbt}"
    mixed_lang = [{"citekey": "mixed", "entry_type": "article", "title": "Catalytic Interface Benchmarks", "authors": ["Zhang, Wei", "Li, Ming", "Smith, John", "Wang, Lei"], "journal": "Chem", "year": "2024"}]
    assert ", et al." in format_gbt7714(mixed_lang) and ", 等" not in format_gbt7714(mixed_lang)

    # APA 7th edge-case assertions (sentence-case, {CO$_2$}, hyphenated J.-L., https://doi.org/, *Journal*, >20 authors)
    apa = format_entries(dd["entries"], "apa7")
    assert "He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for CO_2 recognition. *CVPR*, 770–778. https://doi.org/10.1109/cvpr.2016.90" in apa, f"APA7 failed:\n{apa}"
    assert "Smith, J. A., & Picard, J.-L. (2024). Thermochemical reference database for DFT benchmarks." in apa, f"APA7 initials/hyphen failed:\n{apa}"

    many_authors = [{"citekey": "mega2025", "entry_type": "article", "authors": [f"Author{i}, First{i}" for i in range(1, 23)], "title": "Large Consortium Study on ResNet Models: A Comprehensive Benchmark", "journal": "Nature", "year": "2025", "volume": "640", "issue": "2", "pages": "10--25", "doi": "10.1038/s41586-025-00001-x"}]
    apa_22 = format_apa7(many_authors)
    assert "Author19, F., ... Author22, F. (2025)." in apa_22 and "& Author22" not in apa_22, f"APA7 >20 authors failed:\n{apa_22}"
    assert "Large consortium study on ResNet models: A comprehensive benchmark. *Nature*, *640*(2), 10–25. https://doi.org/10.1038/s41586-025-00001-x" in apa_22, f"APA7 colon/CamelCase/vol(iss) failed:\n{apa_22}"

    bib_out = format_entries(dd["entries"], "bibtex")
    assert "@article{he2016," in bib_out

    # Path B renumber-and-audit with masked code + LaTeX \cite + Pandoc [@key] + span compression
    ms = "Intro \\cite{he2015,wang2022_p1,wang2022_p2} and [@zhang2023cn]. Code `\\cite{fake}` stays intact."
    upd, rep = renumber_and_audit(ms, dd, style="gbt7714")
    assert rep["passed"], f"Expected renumber-and-audit pass: {rep}"
    assert "Intro [1-3] and [4]." in upd, f"Bad renumber output: {upd}"
    assert "`\\cite{fake}`" in upd, "Masked inline code was corrupted!"
    assert rep["ordered_keys"] == ["he2016", "wang2022_p1", "wang2022_p2", "zhang2023cn"]

    tex_masked = r"Real \cite{he2016}. % fake \cite{ghost}" + "\n" + r"\begin{verbatim} \cite{ghost2} \end{verbatim}" + "\n" + r"\verb|\cite{ghost3}|"
    tex_upd, tex_rep = renumber_and_audit(tex_masked, dd, latex_mode=True)
    assert tex_rep["passed"] and tex_rep["ordered_keys"] == ["he2016"]
    assert tex_rep["masked_regions_summary"]["latex_comment"] == 1
    assert tex_rep["masked_regions_summary"]["latex_verbatim"] == 2
    assert r"% fake \cite{ghost}" in tex_upd and r"\verb|\cite{ghost3}|" in tex_upd

    # Bad DOI + bad year + duplicate key static audit
    bad_bib = "@article{dup1, author={A}, title={T}, year={9999}, doi={not-a-doi}}\n@article{DUP1, author={}, title={}, year={2020}}"
    dd_bad = dedup_and_audit(parse_bibtex(bad_bib))
    codes = {x["code"] for x in dd_bad["static_issues"]}
    assert {"BAD_DOI_FORMAT", "BAD_YEAR", "DUPLICATE_KEY", "MISSING_REQUIRED_FIELDS"}.issubset(codes)

    # 3. NEW V4: inspect --input-dir Auto-Router tests (all 4 workflows + 2-level nested scan)
    with _selftest_tempdir() as td:
        root = Path(td)
        # 3a. path_a_md
        d_a = root / "case_a"
        d_a.mkdir(exist_ok=True)
        (d_a / "case.json").write_text('{"case_id": "a1"}', encoding="utf-8")
        (d_a / "draft.md").write_text(adv_md, encoding="utf-8")
        ins_a = inspect_input_dir(d_a)
        assert ins_a["recommended_workflow"] == "path_a_md", f"Expected path_a_md: {ins_a}"
        assert ins_a["has_references_section"] is True
        assert "numeric_[n]" in ins_a["detected_inline_styles"]
        assert any("audit-md" in c for c in ins_a["ready_to_run_commands"])
        assert ins_a["preflight"]["protected_region_counts"]["md_reference_link"] == 2
        assert ins_a["preflight"]["semantic_claim_review_required"] is True

        # 3b. path_b_external_lib (with 2-level nested subdir)
        d_b = root / "case_b"
        (d_b / "sub1" / "sub2").mkdir(parents=True, exist_ok=True)
        (d_b / "sub1" / "sub2" / "refs.bib").write_text(bib, encoding="utf-8")
        ins_b = inspect_input_dir(d_b)
        assert ins_b["recommended_workflow"] == "path_b_external_lib", f"Expected path_b_external_lib: {ins_b}"
        assert len(ins_b["external_libraries"]) == 1
        assert any("parse --inputs" in c for c in ins_b["ready_to_run_commands"])

        # 3c. hybrid_md_and_lib
        d_h = root / "case_h"
        d_h.mkdir(exist_ok=True)
        (d_h / "manuscript.md").write_text("See [@he2015] and (Wang, 2022).", encoding="utf-8")
        (d_h / "library.bib").write_text(bib, encoding="utf-8")
        ins_h = inspect_input_dir(d_h)
        assert ins_h["recommended_workflow"] == "hybrid_md_and_lib", f"Expected hybrid_md_and_lib: {ins_h}"
        assert "pandoc_@key" in ins_h["detected_inline_styles"]
        assert "author_year" in ins_h["detected_inline_styles"]
        assert any("renumber-and-audit" in c for c in ins_h["ready_to_run_commands"])

        # 3d. latex_with_bib
        d_l = root / "case_l"
        d_l.mkdir(exist_ok=True)
        (d_l / "paper.tex").write_text(r"\section{Intro} Prior work \cite{he2016}. \bibliography{refs}", encoding="utf-8")
        (d_l / "refs.bib").write_text(bib, encoding="utf-8")
        ins_l = inspect_input_dir(d_l)
        assert ins_l["recommended_workflow"] == "latex_with_bib", f"Expected latex_with_bib: {ins_l}"
        assert "latex_cite" in ins_l["detected_inline_styles"]
        assert ins_l["has_references_section"] is True

    # 4. NEW V4: audit-claims tests (valid ledger w/ alias + numeric, plus catching nonexistent keys & empty support)
    valid_claims = {
        "claim_support_table": [
            {"claim_id": "C1", "claim_text": "Residual connections ease deep optimization.", "cited_keys": ["he2015"], "verdict": "supported", "evidence_basis": "Directly verified in he2016 (merged alias he2015)."},
            {"claim_id": "C2", "claim_text": "Part I covers double-layer capacitance.", "cited_keys": ["wang2022_p1"], "verdict": "partially_supported", "evidence_basis": "Review summarizes capacitance trends but omits 500 K data."},
            {"claim_id": "C3", "claim_text": "Graph model achieved 99% yield.", "cited_keys": ["zhang2023cn"], "verdict": "mismatched", "evidence_basis": "Source reports 82% selectivity, not 99% yield."},
            {"claim_id": "C4", "claim_text": "Industrial catalyst lifetime exceeds 10,000 h.", "cited_keys": [], "verdict": "citation_needed", "evidence_basis": "No reference in input library supports this operational lifetime figure."},
        ]
    }
    c_ok = audit_claims(valid_claims, refs_doc=dd)
    assert c_ok["passed"], f"Expected valid claims ledger to pass: {c_ok}"
    assert c_ok["verdict_counts"] == {"supported": 1, "partially_supported": 1, "mismatched": 1, "citation_needed": 1}
    assert c_ok["resolved_claims"][0]["resolved_keys"] == ["he2016"], "Alias resolution in audit-claims failed!"
    assert len(c_ok["mismatched_claims"]) == 1 and len(c_ok["citation_needed_claims"]) == 1

    # Numeric MD manuscript claim verification
    md_claims = [
        {"claim_id": "M1", "claim_text": "Electrochemical reduction kinetics depend on surface binding", "cited_keys": ["[1]", "2"], "verdict": "supported", "evidence_basis": "Matches reordered refs [1] and [2]."}
    ]
    c_md_ok = audit_claims(md_claims, manuscript_text=reordered)
    assert c_md_ok["passed"], f"Expected numeric MD claims pass: {c_md_ok}"
    assert c_md_ok["resolved_claims"][0]["anchor_status"] == "verified_exact"
    assert c_md_ok["resolved_claims"][0]["citation_attachment"] == "verified", c_md_ok

    no_pool = audit_claims([{"claim_id": "NP", "claim_text": "Unverifiable", "cited_keys": ["ghost"], "verdict": "supported", "evidence_basis": "No library supplied."}])
    assert not no_pool["passed"] and any("NO_REFERENCE_POOL" in e for e in no_pool["errors"])

    # Failing claims ledger: nonexistent key + supported without citation + bad verdict
    bad_claims = [
        {"claim_id": "B1", "claim_text": "Ghost claim", "cited_keys": ["ghost2099"], "verdict": "supported", "evidence_basis": "Fabricated."},
        {"claim_id": "B2", "claim_text": "Unsourced claim", "cited_keys": [], "verdict": "supported", "evidence_basis": "No key."},
        {"claim_id": "B3", "claim_text": "Bad verdict", "cited_keys": ["he2016"], "verdict": "maybe", "evidence_basis": "Invalid."},
    ]
    c_bad = audit_claims(bad_claims, refs_doc=dd)
    assert not c_bad["passed"] and c_bad["error_count"] >= 3, f"Expected >=3 claim errors: {c_bad}"
    assert len(c_bad["nonexistent_citations"]) == 1 and c_bad["nonexistent_citations"][0]["cited_key"] == "ghost2099"

    print("citation_manager.py V5 self-test PASSED (masking, conflict-safe dedup, styles, claim anchors, severity, routing)")
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="V5 Dual-Entry Citation Manager, Auto-Router & Claim Auditor (Writing-04).")
    sub = ap.add_subparsers(dest="cmd")

    # Auto-Router
    p_ins = sub.add_parser("inspect", help="Scan /input (recursively 2 levels), classify files, detect styles & output ready-to-run commands")
    p_ins.add_argument("--input-dir", required=True)
    p_ins.add_argument("--out", help="Optional JSON output path")

    # Claim-Support Ledger Audit
    p_cl = sub.add_parser("audit-claims", help="Verify structured claim-to-reference alignment table against parsed refs or manuscript")
    p_cl.add_argument("--claims", required=True, help="JSON file containing claims list or claim_support_table/claims object")
    p_cl.add_argument("--refs", help="Parsed/deduped/renumbered JSON references file")
    p_cl.add_argument("--manuscript", help="Markdown manuscript with trailing [n] References section")
    p_cl.add_argument("--report", help="Optional JSON report output path")

    # Path A
    p_am = sub.add_parser("audit-md", help="Audit single-file Markdown numeric citations & References (masked)")
    p_am.add_argument("--manuscript", required=True)
    p_am.add_argument("--report")

    p_rm = sub.add_parser("reorder-md", help="Renumber single-file Markdown citations & References in order of first appearance")
    p_rm.add_argument("--manuscript", required=True)
    p_rm.add_argument("--out-manuscript", required=True)
    p_rm.add_argument("--report")
    p_rm.add_argument("--drop-uncited", action="store_true", help="Remove uncited references instead of appending them")

    # Path B
    p_p = sub.add_parser("parse", help="Parse BibTeX/RIS/EndNote/CSL-JSON libraries into canonical JSON")
    p_p.add_argument("--inputs", nargs="+", required=True)
    p_p.add_argument("--out", required=True)

    p_d = sub.add_parser("dedup", help="Run explainable deduplication and static authenticity checks")
    p_d.add_argument("--input", required=True)
    p_d.add_argument("--out", required=True)

    p_f = sub.add_parser("format", help="Format references into GB/T 7714-2015, APA 7th, or Clean BibTeX")
    p_f.add_argument("--input", required=True)
    p_f.add_argument("--style", choices=["gbt7714", "apa7", "bibtex"], default="gbt7714")
    p_f.add_argument("--out", required=True)

    p_r = sub.add_parser("renumber-and-audit", help="Synchronize LaTeX/Pandoc citations & audit bibliography")
    p_r.add_argument("--manuscript", required=True)
    p_r.add_argument("--refs", required=True)
    p_r.add_argument("--out-manuscript", required=True)
    p_r.add_argument("--style", choices=["gbt7714", "apa7", "bibtex"], default="gbt7714")
    p_r.add_argument("--case")
    p_r.add_argument("--result")
    p_r.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "inspect":
        rep = inspect_input_dir(Path(args.input_dir))
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 1 if rep["preflight"]["objective_errors"] else 0

    if args.cmd == "audit-claims":
        claims_doc = json.loads(Path(args.claims).read_text(encoding="utf-8-sig"))
        refs_doc = json.loads(Path(args.refs).read_text(encoding="utf-8-sig")) if args.refs and Path(args.refs).exists() else None
        ms_txt = Path(args.manuscript).read_text(encoding="utf-8-sig", errors="replace") if args.manuscript and Path(args.manuscript).exists() else None
        rep = audit_claims(claims_doc, refs_doc=refs_doc, manuscript_text=ms_txt)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    if args.cmd == "audit-md":
        ms = Path(args.manuscript).read_text(encoding="utf-8-sig", errors="replace")
        rep = audit_markdown(ms)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    if args.cmd == "reorder-md":
        ms = Path(args.manuscript).read_text(encoding="utf-8-sig", errors="replace")
        rebuilt, rep = reorder_markdown(ms, drop_uncited=args.drop_uncited)
        Path(args.out_manuscript).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_manuscript).write_text(rebuilt, encoding="utf-8")
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    if args.cmd == "parse":
        all_entries: list[dict[str, Any]] = []
        for p_str in args.inputs:
            p = Path(p_str)
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            suf = p.suffix.lower()
            if suf == ".bib":
                all_entries.extend(parse_bibtex(txt))
            elif suf == ".ris":
                all_entries.extend(parse_ris(txt))
            elif suf in {".enw", ".txt"} and re.search(r"(?m)^%[0ATJDVNP]", txt):
                all_entries.extend(parse_endnote_tagged(txt))
            else:
                data = json.loads(txt)
                all_entries.extend(parse_json_refs(data))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({"entries": all_entries}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Parsed {len(all_entries)} reference entries.")
        return 0

    if args.cmd == "dedup":
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        res = dedup_and_audit(data.get("entries", []))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"Deduplicated to {len(res['entries'])} entries "
            f"({len(res['merge_decisions'])} merges, {len(res['non_merge_near_matches'])} near non-merges, "
            f"{res['static_error_count']} static errors)."
        )
        return 0 if res["static_error_count"] == 0 else 1

    if args.cmd == "format":
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        entries = data if isinstance(data, list) else data.get("entries", [])
        txt = format_entries(entries, args.style)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(txt, encoding="utf-8")
        print(f"Formatted {len(entries)} references ({args.style}) to {args.out}.")
        return 0

    if args.cmd == "renumber-and-audit":
        ms = Path(args.manuscript).read_text(encoding="utf-8-sig", errors="replace")
        dd = json.loads(Path(args.refs).read_text(encoding="utf-8-sig"))
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        r_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).exists() else None
        upd, rep = renumber_and_audit(
            ms, dd, style=args.style, case_doc=c_doc, result_doc=r_doc,
            latex_mode=Path(args.manuscript).suffix.lower() == ".tex",
        )
        Path(args.out_manuscript).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_manuscript).write_text(upd, encoding="utf-8")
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
