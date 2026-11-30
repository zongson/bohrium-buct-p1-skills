#!/usr/bin/env python3
"""Zero-dependency LaTeX auto-master discovery, environment probe, journal-tolerant static auditor, file-stack .log root-cause parser with CJK font replacement hints, isolated SHA-256 convergent builder, and non-blocking PDF geometry/font audit (Writing-13 V5)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import secrets
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from typing import Any, Iterator

# --- Patterns ---
MAGIC_PROG_RE = re.compile(r"^\s*%\s*!TEX\s+program\s*=\s*([A-Za-z0-9_\-]+)", re.IGNORECASE)
MAGIC_BIB_RE = re.compile(r"^\s*%\s*!BIB\s+program\s*=\s*([A-Za-z0-9_\-]+)", re.IGNORECASE)
MAGIC_ROOT_RE = re.compile(r"^\s*%\s*!TEX\s+root\s*=\s*(.+?)\s*$", re.IGNORECASE)

USEPKG_RE = re.compile(r"\\usepackage(?:\[([^\]]*)\])?\{([^}]+)\}")
DOC_CLASS_RE = re.compile(r"\\documentclass(?:\[([^\]]*)\])?\{([^}]+)\}")
INPUT_RE = re.compile(r"\\(input|include|subfile)\{([^}]+)\}")
BEGIN_END_RE = re.compile(r"\\(begin|end)\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|pageref|vref)\{([^}]+)\}")
CITE_RE = re.compile(r"\\(?:[a-zA-Z]*cite[a-zA-Z]*\*?)(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_CMD_RE = re.compile(r"\\(?:bibliography|addbibresource)(?:\[[^\]]*\])?\{([^}]+)\}")
BIBITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")
BIB_KEY_RE = re.compile(
    r"@(?:article|inproceedings|proceedings|book|incollection|phdthesis|mastersthesis|misc|techreport|unpublished|online|dataset|software|manual)\s*\{\s*([^,\s]+)\s*,",
    re.IGNORECASE,
)
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\{((?:\{[^}]+\}\s*)+)\}")
NEWCOLTYPE_RE = re.compile(r"\\newcolumntype\{([A-Za-z])\}")

VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "minted", "comment", "Verbatim", "BVerbatim", "LVerbatim"}
GRAPHIC_EXTS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".mps")
SKIP_DISCOVERY_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules"}

MASTER_NAME_PRIORITY = {
    "main.tex": 6,
    "paper.tex": 5,
    "manuscript.tex": 4,
    "root.tex": 3,
    "thesis.tex": 3,
    "article.tex": 2,
    "document.tex": 2,
    "report.tex": 1,
    "draft.tex": 1,
}

PREFERRED_CJK_FONTS = (
    "Noto Serif CJK SC",
    "Noto Sans CJK SC",
    "Source Han Serif SC",
    "Source Han Sans SC",
    "FandolSong",
    "FandolHei",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "AR PL UMing CN",
    "AR PL UKai CN",
    "Droid Sans Fallback",
    "SimSun",
    "Songti SC",
)

# Log parsing patterns
FILE_LINE_ERR_RE = re.compile(r"^([^\s:][^:\n]*\.(?:tex|sty|cls|bbl|aux)):(\d+):\s*(.+)$")
BANG_ERR_RE = re.compile(r"^!\s+(.+)$")
OVERFULL_RE = re.compile(
    r"^(Overfull)\s+(\\[vh]box)\s+\(([0-9.]+)pt\s+too\s+(?:wide|high)\)(?:.*?\bat\s+lines?\s+(\d+(?:--\d+)?))?",
    re.IGNORECASE,
)
UNDERFULL_RE = re.compile(r"^(Underfull)\s+(\\[vh]box)\s+.*")
UNDEF_CITE_RE = re.compile(r"(?:LaTeX|Package natbib|Package biblatex)\s+Warning:\s+Citation\s+[`']([^`']+)'\s+.*undefined", re.IGNORECASE)
UNDEF_REF_RE = re.compile(r"LaTeX\s+Warning:\s+Reference\s+[`']([^`']+)'\s+.*undefined", re.IGNORECASE)
MISSING_CHAR_RE = re.compile(r"^Missing character:\s*(.+)$", re.IGNORECASE)
MISSING_FONT_PATTERNS = [
    re.compile(r"Package\s+fontspec\s+Error:\s*The\s+font\s+[\"']([^\"']+)[\"']\s+cannot\s+be\s+found", re.IGNORECASE),
    re.compile(r"The\s+font\s+[\"']([^\"']+)[\"']\s+cannot\s+be\s+found", re.IGNORECASE),
    re.compile(r"Font\s+[^=\n]*=[\"']?([^\"':/\n]+?)(?::[^\n]*)?[\"']?\s+at\s+[^\n]*not\s+loadable", re.IGNORECASE),
    re.compile(r"Font\s+[\"']([^\"']+)[\"']\s+cannot\s+be\s+found", re.IGNORECASE),
]
MISSING_FILE_ERR_RE = re.compile(r"LaTeX\s+Error:\s*File\s+[`']([^`']+\.(?:sty|cls|def|fd))'\s+not\s+found", re.IGNORECASE)
RERUN_PATTERNS = [
    re.compile(r"Rerun to get cross-references right", re.IGNORECASE),
    re.compile(r"Label\(s\) may have changed", re.IGNORECASE),
    re.compile(r"Rerun to get outlines right", re.IGNORECASE),
    re.compile(r"Rerun to get citations correct", re.IGNORECASE),
    re.compile(r"Please \(re\)run Biber", re.IGNORECASE),
    re.compile(r"Please rerun LaTeX", re.IGNORECASE),
    re.compile(r"Table widths have changed\.\s*Rerun", re.IGNORECASE),
    re.compile(r"Citation\s+[`'][^`']+'\s+.*undefined", re.IGNORECASE),
    re.compile(r"There were undefined references", re.IGNORECASE),
]
CASCADE_PATTERNS = re.compile(
    r"(Emergency stop|Fatal error occurred|No pages of output|Too many \}'s|"
    r"Missing \} inserted|Ended by \\end\{document\}|Runaway argument|"
    r"Extra \}, or forgotten|Missing \\endgroup inserted|File ended while scanning)",
    re.IGNORECASE,
)
HARMLESS_NOISE_PATTERNS = [
    re.compile(r"Package biblatex Info:.*", re.IGNORECASE),
    re.compile(r"No file .+\.bbl\.", re.IGNORECASE),
    re.compile(r"No file .+\.aux\.", re.IGNORECASE),
    re.compile(r"File [`']biblatex\.cfg' not found", re.IGNORECASE),
    re.compile(r"Package biblatex Warning:.*(?:optional|config|biblatex\.cfg)", re.IGNORECASE),
    re.compile(r"Info - .*biblatex\.cfg", re.IGNORECASE),
]

AUX_EXTS = (".aux", ".bbl", ".toc", ".lof", ".lot", ".out", ".bcf", ".idx", ".nav", ".snm")


@contextmanager
def temporary_workspace(prefix: str) -> Iterator[Path]:
    """Random isolated directory honoring TMP/TEMP/TMPDIR, including Windows inherited ACLs.

    Python 3.14's TemporaryDirectory/mkdtemp mode 0700 can produce non-inheriting ACLs in
    restricted Windows sandboxes. Atomic random mkdir avoids that failure; POSIX keeps 0700.
    """
    base = Path(tempfile.gettempdir())
    base.mkdir(parents=True, exist_ok=True)
    for _ in range(20):
        candidate = base / f"{prefix}{secrets.token_hex(8)}"
        try:
            candidate.mkdir()
        except FileExistsError:
            continue
        if os.name != "nt":
            candidate.chmod(0o700)
        try:
            yield candidate
        finally:
            shutil.rmtree(candidate, ignore_errors=True)
        return
    raise FileExistsError(f"Could not allocate unique temporary workspace under {base}")


def read_text_robust(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_comment_line(line: str) -> str:
    """Strip TeX comment from a single line while preserving escaped \\%."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            out.append(ch)
            out.append(line[i + 1])
            i += 2
            continue
        if ch == "%":
            break
        out.append(ch)
        i += 1
    return "".join(out)


def query_system_cjk_fonts(fc_list_path: str | None = None) -> dict[str, Any]:
    """Query installed Chinese/CJK font families via `fc-list :lang=zh family`."""
    exe = fc_list_path or shutil.which("fc-list")
    if not exe:
        return {"available": False, "count": 0, "samples": [], "all_families": []}
    try:
        proc = subprocess.run(
            [exe, ":lang=zh", "family"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=8,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            fams = sorted({f.strip() for ln in proc.stdout.splitlines() for f in ln.split(",") if f.strip()})
            return {"available": len(fams) > 0, "count": len(fams), "samples": fams[:12], "all_families": fams}
    except Exception:
        pass
    return {"available": False, "count": 0, "samples": [], "all_families": []}


def discover_master_tex(project_root: Path) -> Path:
    """Automatically discover the master .tex file in project_root.

    Prefers files containing both \\documentclass (excluding subfiles fragments) and \\begin{document},
    ranks main.tex/paper.tex/manuscript.tex first, and excludes \\input-only chapter fragments.
    """
    root = project_root.resolve()
    if root.is_file() and root.suffix.lower() == ".tex":
        return root
    if not root.is_dir():
        raise FileNotFoundError(f"Project root directory does not exist: {root}")

    tex_files = sorted(
        fp for fp in root.rglob("*.tex")
        if fp.is_file() and not any(part in SKIP_DISCOVERY_DIRS for part in fp.relative_to(root).parts)
    )
    if not tex_files:
        raise FileNotFoundError(f"No .tex files found under project root: {root}")
    if len(tex_files) == 1:
        return tex_files[0]

    # Collect which files are included by other .tex files as child fragments
    included_children: set[Path] = set()
    meta: dict[Path, dict[str, Any]] = {}
    for fp in tex_files:
        raw = read_text_robust(fp)
        clean = "\n".join(strip_comment_line(ln) for ln in raw.splitlines())
        dc_m = DOC_CLASS_RE.search(clean)
        dc_name = dc_m.group(2).strip() if dc_m else ""
        is_subfile_cls = dc_name.lower() in {"subfiles", "standalone"}
        has_docclass = dc_m is not None
        has_begin_doc = "\\begin{document}" in clean
        has_inputs = bool(INPUT_RE.search(clean))
        meta[fp] = {
            "has_docclass": has_docclass,
            "has_begin_doc": has_begin_doc,
            "is_subfile_cls": is_subfile_cls,
            "has_inputs": has_inputs,
        }
        for mi in INPUT_RE.finditer(clean):
            resolved = _resolve_include_target(mi.group(2).strip(), fp, fp.parent, root)
            if resolved is not None and resolved != fp.resolve():
                included_children.add(resolved)

    def rank_key(fp: Path) -> tuple[int, int, int, int, int, int, str]:
        m = meta[fp]
        rel = fp.relative_to(root)
        is_true_master = int(m["has_docclass"] and m["has_begin_doc"] and not m["is_subfile_cls"])
        has_any_docclass = int(m["has_docclass"] and m["has_begin_doc"])
        not_child = int(fp.resolve() not in included_children)
        name_score = MASTER_NAME_PRIORITY.get(fp.name.lower(), 0)
        shallow_score = -len(rel.parts)
        inputs_score = int(m["has_inputs"])
        # Sort descending on scores, ascending on rel path via negative/inverted tuple
        return (is_true_master, has_any_docclass, not_child, name_score, shallow_score, inputs_score, "")

    ranked = sorted(tex_files, key=lambda fp: (rank_key(fp), fp.relative_to(root).as_posix()))
    # Pick highest rank_key; break exact score ties by lexicographically earliest relative path
    best_score = max(rank_key(fp) for fp in tex_files)
    best_candidates = [fp for fp in tex_files if rank_key(fp) == best_score]
    best_candidates.sort(key=lambda fp: fp.relative_to(root).as_posix())
    return best_candidates[0]


def resolve_tex_and_root(
    tex_path: Path | None = None,
    project_root: Path | None = None,
    require_tex: bool = True,
) -> tuple[Path | None, Path | None]:
    """Resolve (main_tex, project_root) cleanly when --tex is omitted or points to a directory."""
    if tex_path is not None and tex_path.is_dir():
        root = tex_path.resolve()
        return discover_master_tex(root), root

    if tex_path is not None:
        resolved_tex = tex_path.resolve()
        root = infer_project_root(resolved_tex, project_root)
        return resolved_tex, root

    if project_root is not None:
        root = project_root.resolve()
        try:
            discovered = discover_master_tex(root)
            return discovered, root
        except FileNotFoundError:
            if require_tex:
                raise
            return None, root

    if require_tex:
        raise ValueError("Provide either --tex <file.tex> or --project-root <dir> (for auto-master .tex discovery).")
    return None, None


def infer_project_root(tex_path: Path, explicit_root: Path | None = None) -> Path:
    """Determine project root safely, preserving subdirectory layouts like chapters/main.tex."""
    tex_resolved = tex_path.resolve()
    if explicit_root is not None:
        return explicit_root.resolve()
    parent = tex_resolved.parent
    if tex_resolved.exists():
        raw = read_text_robust(tex_resolved)
        if re.search(r"\\(?:input|include|subfile|includegraphics|bibliography|addbibresource|graphicspath)(?:\[[^\]]*\])?\{[^}]*\.\./", raw):
            if parent.parent != parent:
                return parent.parent
    return parent


def _resolve_include_target(raw_target: str, current_file: Path, main_dir: Path, project_root: Path) -> Path | None:
    target = raw_target.strip().strip("\"'")
    if not target:
        return None
    candidates_base = [current_file.parent, main_dir, project_root]
    suffixes = ("", ".tex") if not target.lower().endswith(".tex") else ("",)
    root_resolved = project_root.resolve()
    for base in candidates_base:
        for suf in suffixes:
            cand = (base / f"{target}{suf}").resolve()
            try:
                cand.relative_to(root_resolved)
            except ValueError:
                continue
            if cand.is_file():
                return cand
    return None


def assemble_project(tex_path: Path, project_root: Path | None = None) -> dict[str, Any]:
    """Recursively expand \\input/\\include/\\subfile preserving (rel_file, line_no) for every line."""
    tex_resolved = tex_path.resolve()
    root = infer_project_root(tex_resolved, project_root)
    main_dir = tex_resolved.parent

    lines: list[dict[str, Any]] = []
    included_files: list[str] = []
    missing_includes: list[dict[str, Any]] = []
    visited_stack: set[Path] = set()

    def rel_label(p: Path) -> str:
        try:
            return p.resolve().relative_to(root).as_posix()
        except ValueError:
            return p.name

    def walk(fp: Path) -> None:
        if fp in visited_stack:
            return
        visited_stack.add(fp)
        rname = rel_label(fp)
        if rname not in included_files:
            included_files.append(rname)

        raw_lines = read_text_robust(fp).splitlines()
        in_verbatim: str | None = None
        for idx, raw_line in enumerate(raw_lines, start=1):
            clean = strip_comment_line(raw_line)
            if in_verbatim is not None:
                if re.search(rf"\\end\{{{re.escape(in_verbatim)}\}}", clean):
                    in_verbatim = None
                lines.append({"file": rname, "line": idx, "raw": raw_line, "clean": "", "verbatim": True})
                continue

            m_vb = re.search(r"\\begin\{([^}]+)\}", clean)
            if m_vb and m_vb.group(1) in VERBATIM_ENVS:
                env_name = m_vb.group(1)
                if not re.search(rf"\\end\{{{re.escape(env_name)}\}}", clean):
                    in_verbatim = env_name
                lines.append({"file": rname, "line": idx, "raw": raw_line, "clean": "", "verbatim": True})
                continue

            lines.append({"file": rname, "line": idx, "raw": raw_line, "clean": clean, "verbatim": False})

            for m_in in INPUT_RE.finditer(clean):
                inc_target = m_in.group(2).strip()
                resolved = _resolve_include_target(inc_target, fp, main_dir, root)
                if resolved is None:
                    missing_includes.append({"file": rname, "line": idx, "command": m_in.group(1), "target": inc_target})
                else:
                    walk(resolved)

        visited_stack.remove(fp)

    walk(tex_resolved)
    return {
        "project_root": str(root),
        "main_tex": rel_label(tex_resolved),
        "included_files": included_files,
        "missing_includes": missing_includes,
        "lines": lines,
    }


def _get_tool_version(tool_path: str, flag: str = "--version") -> str | None:
    try:
        proc = subprocess.run([tool_path, flag], capture_output=True, text=True, errors="replace", timeout=5)
        out = (proc.stdout or proc.stderr or "").strip()
        return out.splitlines()[0].strip()[:140] if out else None
    except Exception:
        return None


def probe_env(tex_path: Path | None = None, project_root: Path | None = None) -> dict[str, Any]:
    tool_names = ("latexmk", "xelatex", "pdflatex", "lualatex", "bibtex", "biber", "chktex", "pdftoppm", "pdftotext", "pdffonts", "gs", "fc-list", "pdfinfo")
    tool_paths: dict[str, str | None] = {t: shutil.which(t) for t in tool_names}
    tool_versions: dict[str, str | None] = {}
    for t in ("xelatex", "pdflatex", "lualatex", "latexmk", "bibtex", "biber", "chktex", "pdftoppm", "pdftotext", "pdffonts", "gs"):
        if tool_paths.get(t):
            tool_versions[t] = _get_tool_version(tool_paths[t])  # type: ignore[arg-type]

    cjk_info = query_system_cjk_fonts(tool_paths.get("fc-list"))
    cjk_fonts = {
        "available": cjk_info["available"],
        "count": cjk_info["count"],
        "samples": cjk_info["samples"],
    }

    resolved_tex, resolved_root = resolve_tex_and_root(tex_path, project_root, require_tex=False)

    recommended_engine = "pdflatex"
    engine_reason = "default"
    bib_backend = "bibtex"
    bib_reason = "default"
    cjk_detected = False
    assembled_files: list[str] = []
    discovered_main_tex: str | None = None

    if resolved_tex and resolved_tex.exists():
        raw = read_text_robust(resolved_tex)
        for line in raw.splitlines()[:25]:
            stripped = line.strip()
            if not stripped:
                continue
            if not stripped.startswith("%"):
                break
            mm = MAGIC_PROG_RE.match(line)
            if mm and engine_reason == "default":
                recommended_engine = mm.group(1).lower()
                engine_reason = "magic_comment_%_!TEX_program"
            mb = MAGIC_BIB_RE.match(line)
            if mb and bib_reason == "default":
                bib_backend = mb.group(1).lower()
                bib_reason = "magic_comment_%_!BIB_program"

        proj = assemble_project(resolved_tex, resolved_root)
        discovered_main_tex = proj["main_tex"]
        assembled_files = proj["included_files"]
        full_clean = "\n".join(ln["clean"] for ln in proj["lines"])

        if re.search(r"\\usepackage(?:\[[^\]]*\])?\{[^}]*(?:luatexja|luacode)[^}]*\}", full_clean):
            cjk_detected = True
            if engine_reason == "default":
                recommended_engine = "lualatex"
                engine_reason = "detected_luatexja_luacode"
        elif re.search(
            r"\\usepackage(?:\[[^\]]*\])?\{[^}]*(?:ctex|xeCJK|fontspec|unicode-math)[^}]*\}|"
            r"\\documentclass(?:\[[^\]]*\])?\{ctex",
            full_clean,
        ):
            cjk_detected = True
            if engine_reason == "default":
                recommended_engine = "xelatex"
                engine_reason = "detected_ctex_xeCJK_fontspec"
        elif re.search(r"[\u4e00-\u9fff]", full_clean):
            cjk_detected = True
            if engine_reason == "default":
                recommended_engine = "xelatex"
                engine_reason = "detected_cjk_body_text"

        if bib_reason == "default":
            m_bl = re.search(r"\\usepackage(?:\[([^\]]*)\])?\{[^}]*biblatex[^}]*\}", full_clean)
            if m_bl:
                opts = (m_bl.group(1) or "").lower()
                if "backend=bibtex" in opts:
                    bib_backend = "bibtex"
                    bib_reason = "biblatex_backend_bibtex"
                else:
                    bib_backend = "biber"
                    bib_reason = "detected_biblatex"
            elif re.search(r"\\addbibresource\{", full_clean):
                bib_backend = "biber"
                bib_reason = "detected_addbibresource"
            elif re.search(r"\\bibliography\{", full_clean):
                bib_backend = "bibtex"
                bib_reason = "detected_bibliography_cmd"

    try:
        import fitz  # type: ignore  # noqa: F401
        fitz_available = True
    except Exception:
        fitz_available = False

    return {
        "tools": {k: bool(v) for k, v in tool_paths.items()},
        "python_pdf_backends": {"fitz": fitz_available},
        "tool_paths": tool_paths,
        "tool_versions": tool_versions,
        "cjk_fonts": cjk_fonts,
        "cjk_detected": cjk_detected,
        "project_root": str(resolved_root) if resolved_root else None,
        "discovered_main_tex": discovered_main_tex,
        "recommended_engine": recommended_engine,
        "engine_reason": engine_reason,
        "recommended_bib": bib_backend,
        "bib_reason": bib_reason,
        "included_files": assembled_files,
    }


def _strip_braced_group(s: str, start: int) -> int:
    """Given s[start] == '{', return index right after matching '}'."""
    depth = 0
    i = start
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(s)


def _expand_star_spec(spec: str) -> str:
    """Expand *{N}{body} cleanly even when body contains braced arguments like p{2cm}."""
    out: list[str] = []
    i = 0
    n = len(spec)
    while i < n:
        if spec[i] == "*" and i + 1 < n and spec[i + 1] == "{":
            end_num = _strip_braced_group(spec, i + 1)
            num_str = spec[i + 2 : end_num - 1].strip()
            if num_str.isdigit() and end_num < n and spec[end_num] == "{":
                end_body = _strip_braced_group(spec, end_num)
                body = spec[end_num + 1 : end_body - 1]
                out.append(_expand_star_spec(body) * int(num_str))
                i = end_body
                continue
        out.append(spec[i])
        i += 1
    return "".join(out)


def count_col_spec(spec: str, custom_coltypes: set[str] | None = None) -> int:
    """Accurately count declared columns in LaTeX tabular/tabularx/longtable column spec (including custom \\newcolumntype & dcolumn)."""
    s = _expand_star_spec(spec)
    custom = custom_coltypes or set()
    count = 0
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in ("@", ">", "<", "!"):
            i += 1
            if i < n and s[i] == "{":
                i = _strip_braced_group(s, i)
            continue
        if ch in ("p", "m", "b", "d"):
            count += 1
            i += 1
            if i < n and s[i] == "{":
                i = _strip_braced_group(s, i)
            continue
        if ch == "D":
            # dcolumn D{in}{out}{places}
            count += 1
            i += 1
            for _ in range(3):
                if i < n and s[i] == "{":
                    i = _strip_braced_group(s, i)
            continue
        if ch in ("w", "W"):
            # array package w{align}{width}
            count += 1
            i += 1
            for _ in range(2):
                if i < n and s[i] == "{":
                    i = _strip_braced_group(s, i)
            continue
        if ch == "S":
            count += 1
            i += 1
            if i < n and s[i] == "[":
                end_b = s.find("]", i)
                i = end_b + 1 if end_b != -1 else n
            continue
        if ch in ("l", "c", "r", "X", "L", "C", "R", "Y", "Z") or ch in custom:
            count += 1
            i += 1
            # Custom column types may take braced argument(s) like P{2.5cm}
            if ch in custom and i < n and s[i] == "{":
                i = _strip_braced_group(s, i)
            continue
        i += 1
    return count


def _extract_tabular_spec(after_begin: str, env_name: str) -> tuple[str | None, int]:
    """Extract column spec from text immediately following \\begin{tabular|tabularx|tabular*|longtable}."""
    s = after_begin
    i = 0
    n = len(s)
    while i < n and s[i].isspace():
        i += 1
    if env_name in ("tabularx", "tabular*"):
        if i < n and s[i] == "{":
            i = _strip_braced_group(s, i)
            while i < n and s[i].isspace():
                i += 1
    if i < n and s[i] == "[":
        end_opt = s.find("]", i)
        if end_opt != -1:
            i = end_opt + 1
            while i < n and s[i].isspace():
                i += 1
    if i < n and s[i] == "{":
        end_spec = _strip_braced_group(s, i)
        return s[i + 1 : end_spec - 1], end_spec
    return None, 0


def _strip_nested_amp_envs(row_text: str) -> str:
    """Remove nested math/table environments (cases/matrix/aligned/array/tabular) so their internal '&' do not trigger false tabular overflow."""
    nested_re = re.compile(
        r"\\begin\{(cases|dcases|matrix|pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|smallmatrix|aligned|split|array|tabular)\}.*?\\end\{\1\}",
        re.DOTALL,
    )
    prev = None
    cur = row_text
    while cur != prev:
        prev = cur
        cur = nested_re.sub(" ", cur)
    return cur


def _strip_inline_code_macros(line: str) -> str:
    """Strip \\verb|...|, \\url{...}, \\path{...} for safer math-delimiter auditing."""
    s = re.sub(r"\\verb\*?(.)(?:.*?)\1", "", line)
    s = re.sub(r"\\(?:url|path)\{[^}]*\}", "", s)
    return s


def static_audit(tex_path: Path | None = None, project_root: Path | None = None) -> dict[str, Any]:
    """Recursive multi-file pre-flight static audit with exact file:line provenance & journal-template tolerance."""
    resolved_tex, resolved_root = resolve_tex_and_root(tex_path, project_root, require_tex=True)
    assert resolved_tex is not None
    proj = assemble_project(resolved_tex, resolved_root)
    root = Path(proj["project_root"])
    main_dir = resolved_tex.parent
    lines = proj["lines"]

    issues: list[dict[str, Any]] = []

    def add_issue(severity: str, category: str, file: str, line: int, message: str) -> None:
        issues.append({"severity": severity, "category": category, "file": file, "line": line, "message": message})

    # 0. Missing \input / \include files
    for mi in proj["missing_includes"]:
        add_issue(
            "error",
            "missing_include",
            mi["file"],
            mi["line"],
            f"Missing included file for \\{mi['command']}{{{mi['target']}}}",
        )

    # 1. Preamble package load-order, mutual-exclusion & custom column type discovery
    pkg_entries: list[dict[str, Any]] = []
    doc_classes: list[str] = []
    custom_coltypes: set[str] = set()
    for ln in lines:
        c = ln["clean"]
        if not c:
            continue
        for mdc in DOC_CLASS_RE.finditer(c):
            doc_classes.append(mdc.group(2).strip())
        for m in USEPKG_RE.finditer(c):
            opts = (m.group(1) or "").strip()
            for pk in [x.strip() for x in m.group(2).split(",") if x.strip()]:
                pkg_entries.append({"pkg": pk, "opts": opts, "file": ln["file"], "line": ln["line"]})
        for mct in NEWCOLTYPE_RE.finditer(c):
            custom_coltypes.add(mct.group(1))

    pkg_first: dict[str, tuple[int, dict[str, Any]]] = {}
    for idx, entry in enumerate(pkg_entries):
        if entry["pkg"] not in pkg_first:
            pkg_first[entry["pkg"]] = (idx, entry)

    if "hyperref" in pkg_first and "cleveref" in pkg_first:
        hi, he = pkg_first["hyperref"]
        ci, ce = pkg_first["cleveref"]
        if ci < hi:
            add_issue(
                "error",
                "package_order",
                ce["file"],
                ce["line"],
                f"Package load-order error: 'cleveref' ({ce['file']}:{ce['line']}) MUST be loaded AFTER 'hyperref' ({he['file']}:{he['line']}).",
            )

    for before_pkg in ("float", "algorithm", "algorithm2e", "subcaption", "natbib", "biblatex"):
        if "hyperref" in pkg_first and before_pkg in pkg_first:
            hi, he = pkg_first["hyperref"]
            bi, be = pkg_first[before_pkg]
            if hi < bi:
                add_issue(
                    "warning",
                    "package_order",
                    he["file"],
                    he["line"],
                    f"Package load-order warning: '{before_pkg}' ({be['file']}:{be['line']}) should be loaded BEFORE 'hyperref' ({he['file']}:{he['line']}).",
                )

    uses_xetex_cjk = (
        any(p in pkg_first for p in ("xeCJK", "ctex", "fontspec"))
        or any(dc.startswith("ctex") for dc in doc_classes)
    )
    if uses_xetex_cjk and "inputenc" in pkg_first:
        ie = pkg_first["inputenc"][1]
        add_issue(
            "error",
            "package_conflict",
            ie["file"],
            ie["line"],
            "Package mutual-exclusion error: 'inputenc' must NOT be combined with 'xeCJK'/'ctex'/'fontspec' under XeLaTeX.",
        )
    if uses_xetex_cjk and "fontenc" in pkg_first:
        fe = pkg_first["fontenc"][1]
        add_issue(
            "warning",
            "package_conflict",
            fe["file"],
            fe["line"],
            "Package conflict warning: avoid 'fontenc' alongside 'xeCJK'/'ctex'/'fontspec' under XeLaTeX.",
        )

    seen_pkg_opts: dict[str, dict[str, Any]] = {}
    for entry in pkg_entries:
        pk, opts = entry["pkg"], entry["opts"]
        if pk in seen_pkg_opts:
            prev = seen_pkg_opts[pk]
            if opts and prev["opts"] and opts != prev["opts"]:
                add_issue(
                    "warning",
                    "duplicate_package",
                    entry["file"],
                    entry["line"],
                    f"Duplicate conflicting \\usepackage options for '{pk}': [{prev['opts']}] at {prev['file']}:{prev['line']} vs [{opts}] at {entry['file']}:{entry['line']}.",
                )
        if opts or pk not in seen_pkg_opts:
            seen_pkg_opts[pk] = entry

    # 2. Environment \begin/\end balance with exact file:line
    env_stack: list[dict[str, Any]] = []
    for ln in lines:
        c = ln["clean"]
        if not c:
            continue
        for m in BEGIN_END_RE.finditer(c):
            kind, env = m.group(1), m.group(2).strip()
            if kind == "begin":
                env_stack.append({"env": env, "file": ln["file"], "line": ln["line"]})
            else:
                if not env_stack:
                    add_issue("error", "environment_mismatch", ln["file"], ln["line"], f"Unmatched \\end{{{env}}} with no open environment.")
                elif env_stack[-1]["env"] != env:
                    top = env_stack[-1]
                    add_issue(
                        "error",
                        "environment_mismatch",
                        ln["file"],
                        ln["line"],
                        f"Environment mismatch: \\end{{{env}}} closes open \\begin{{{top['env']}}} from {top['file']}:{top['line']}.",
                    )
                    for idx_s in range(len(env_stack) - 2, -1, -1):
                        if env_stack[idx_s]["env"] == env:
                            env_stack = env_stack[:idx_s]
                            break
                else:
                    env_stack.pop()
    for unclosed in env_stack:
        add_issue(
            "error",
            "environment_mismatch",
            unclosed["file"],
            unclosed["line"],
            f"Unclosed environment \\begin{{{unclosed['env']}}} opened at {unclosed['file']}:{unclosed['line']}.",
        )

    # 3. Labels, Refs, Cites (including inline \bibitem) & Graphics
    label_defs: dict[str, list[str]] = {}
    ref_uses: list[dict[str, Any]] = []
    cite_uses: list[dict[str, Any]] = []
    inline_bibkeys: set[str] = set()
    bib_targets: set[str] = set()
    graphics_dirs: list[Path] = [main_dir, root]
    graphic_uses: list[dict[str, Any]] = []
    uses_xr = "xr" in pkg_first or "xr-hyper" in pkg_first

    for ln in lines:
        c = ln["clean"]
        if not c:
            continue
        loc = f"{ln['file']}:{ln['line']}"
        for m in LABEL_RE.finditer(c):
            lbl = m.group(1).strip()
            if lbl:
                label_defs.setdefault(lbl, []).append(loc)
        for m in REF_RE.finditer(c):
            for r in m.group(1).split(","):
                rk = r.strip()
                if rk:
                    ref_uses.append({"key": rk, "file": ln["file"], "line": ln["line"]})
        for m in CITE_RE.finditer(c):
            for ck in m.group(1).split(","):
                ck_s = ck.strip()
                if ck_s:
                    cite_uses.append({"key": ck_s, "file": ln["file"], "line": ln["line"]})
        for m in BIBITEM_RE.finditer(c):
            bk = m.group(1).strip()
            if bk:
                inline_bibkeys.add(bk)
        for m in BIB_CMD_RE.finditer(c):
            for bt in m.group(1).split(","):
                if bt.strip():
                    bib_targets.add(bt.strip())
        for m in GRAPHICSPATH_RE.finditer(c):
            for gdir in re.findall(r"\{([^}]+)\}", m.group(1)):
                graphics_dirs.append((main_dir / gdir).resolve())
                graphics_dirs.append((root / gdir).resolve())
        for m in INCLUDEGRAPHICS_RE.finditer(c):
            graphic_uses.append({"target": m.group(1).strip(), "file": ln["file"], "line": ln["line"]})

    for lbl, locs in sorted(label_defs.items()):
        if len(locs) > 1:
            first_f, first_l = locs[1].rsplit(":", 1)
            add_issue("error", "duplicate_label", first_f, int(first_l), f"Duplicate \\label{{{lbl}}} defined at {', '.join(locs)}.")

    for ru in ref_uses:
        if ru["key"] not in label_defs:
            sev = "warning" if (proj["missing_includes"] or uses_xr) else "warning"
            add_issue(sev, "unresolved_ref", ru["file"], ru["line"], f"Unresolved cross-reference key '{ru['key']}' (no matching \\label across project).")

    # 4. Bibliography .bib + inline \bibitem cross-check across project root
    bib_files: list[Path] = sorted(root.rglob("*.bib"))
    bib_keys: set[str] = set(inline_bibkeys)
    bib_key_lower: dict[str, str] = {}
    for bf in bib_files:
        btxt = read_text_robust(bf)
        for bk in BIB_KEY_RE.findall(btxt):
            k_low = bk.lower()
            if k_low in bib_key_lower and bib_key_lower[k_low] != bk:
                add_issue("warning", "duplicate_bib_key", bf.name, 1, f"Case-conflicting .bib key '{bk}' vs '{bib_key_lower[k_low]}'.")
            bib_key_lower[k_low] = bk
            bib_keys.add(bk)
    if bib_files or inline_bibkeys:
        seen_missing_cites: set[str] = set()
        for cu in cite_uses:
            if cu["key"] not in bib_keys and cu["key"] not in seen_missing_cites:
                seen_missing_cites.add(cu["key"])
                add_issue("warning", "unresolved_cite", cu["file"], cu["line"], f"Undefined \\cite key '{cu['key']}' not found in project .bib files or \\bibitem entries.")

    # 5. Missing \includegraphics assets
    for gu in graphic_uses:
        g = gu["target"]
        if not g or "\\" in g:
            continue
        file_parent = (root / gu["file"]).parent
        search_dirs = [file_parent] + graphics_dirs
        found = False
        for d in search_dirs:
            for ext in GRAPHIC_EXTS:
                if (d / f"{g}{ext}").is_file():
                    found = True
                    break
            if found:
                break
        if not found:
            add_issue("error", "missing_graphic", gu["file"], gu["line"], f"Missing \\includegraphics target '{g}' (checked .pdf/.png/.jpg/.jpeg/.eps/.svg).")

    # 6. Tabular / tabularx / tabular* / longtable row column-count overflow
    tab_open_re = re.compile(r"\\begin\{(tabularx|tabular\*|tabular|longtable)\}")
    in_tab: dict[str, Any] | None = None
    row_buf: list[tuple[str, str, int]] = []

    def flush_tabular_rows(tab_state: dict[str, Any], buf: list[tuple[str, str, int]]) -> None:
        exp = tab_state["expected_cols"]
        spec = tab_state["spec"]
        if exp <= 0 or not buf:
            return
        full_chunks: list[tuple[str, str, int]] = []
        cur_txt = ""
        cur_f, cur_l = buf[0][1], buf[0][2]
        for txt, rf, rl in buf:
            if not cur_txt:
                cur_f, cur_l = rf, rl
            parts = re.split(r"\\\\(?:\[[^\]]*\])?", txt)
            for pi, part in enumerate(parts):
                if pi > 0:
                    full_chunks.append((cur_txt, cur_f, cur_l))
                    cur_txt = part
                    cur_f, cur_l = rf, rl
                else:
                    cur_txt += " " + part
        if cur_txt.strip():
            full_chunks.append((cur_txt, cur_f, cur_l))

        for row_txt, rf, rl in full_chunks:
            cleaned = _strip_nested_amp_envs(row_txt)
            cleaned = re.sub(
                r"\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|endfoot|endlastfoot|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})",
                "",
                cleaned,
            ).strip()
            if not cleaned:
                continue
            unescaped_amps = len(re.findall(r"(?<!\\)&", cleaned))
            mc_extra = sum(max(0, int(k) - 1) for k in re.findall(r"\\multicolumn\{(\d+)\}", cleaned))
            if unescaped_amps == 0 and mc_extra == 0:
                continue
            actual_cols = unescaped_amps + 1 + mc_extra
            if actual_cols > exp:
                add_issue(
                    "error",
                    "tabular_column_overflow",
                    rf,
                    rl,
                    f"Tabular column overflow in {tab_state['env']}: row has {actual_cols} columns > declared {exp} (spec '{spec}').",
                )

    for ln in lines:
        c = ln["clean"]
        if not c:
            continue
        if in_tab is None:
            mt = tab_open_re.search(c)
            if mt:
                env_n = mt.group(1)
                after = c[mt.end() :]
                spec, consumed = _extract_tabular_spec(after, env_n)
                if spec is not None:
                    if "|" in spec:
                        add_issue("warning", "booktabs_style", ln["file"], ln["line"], f"Booktabs style suggestion: consider removing vertical rule '|' in {env_n} spec '{spec}'.")
                    in_tab = {
                        "env": env_n,
                        "spec": spec,
                        "expected_cols": count_col_spec(spec, custom_coltypes),
                        "file": ln["file"],
                        "line": ln["line"],
                    }
                    rest = after[consumed:]
                    end_m = re.search(rf"\\end\{{{re.escape(env_n)}\}}", rest)
                    if end_m:
                        row_buf = [(rest[: end_m.start()], ln["file"], ln["line"])]
                        flush_tabular_rows(in_tab, row_buf)
                        in_tab = None
                        row_buf = []
                    else:
                        row_buf = [(rest, ln["file"], ln["line"])]
        else:
            env_n = in_tab["env"]
            end_m = re.search(rf"\\end\{{{re.escape(env_n)}\}}", c)
            if end_m:
                row_buf.append((c[: end_m.start()], ln["file"], ln["line"]))
                flush_tabular_rows(in_tab, row_buf)
                in_tab = None
                row_buf = []
            else:
                row_buf.append((c, ln["file"], ln["line"]))

    # 7. Math delimiter imbalance ($, \[...\], \left/\right) — skip tikzpicture internals
    in_display_bracket: tuple[str, int] | None = None
    in_ddollar: tuple[str, int] | None = None
    left_stack: list[tuple[str, int]] = []
    para_dollar_open: tuple[str, int] | None = None
    in_document = False
    in_tikz = False

    for ln in lines:
        c = ln["clean"]
        if "\\begin{document}" in c:
            in_document = True
        if "\\begin{tikzpicture}" in c:
            in_tikz = True
        if in_tikz:
            if "\\end{tikzpicture}" in c:
                in_tikz = False
            continue
        if not in_document or not c.strip():
            if para_dollar_open is not None and not c.strip():
                add_issue(
                    "error",
                    "math_delimiter_imbalance",
                    para_dollar_open[0],
                    para_dollar_open[1],
                    f"Unclosed inline math '$' opened at {para_dollar_open[0]}:{para_dollar_open[1]} before paragraph break.",
                )
                para_dollar_open = None
            continue

        sc = _strip_inline_code_macros(c)
        idx = 0
        while idx < len(sc):
            if sc[idx] == "\\" and idx + 1 < len(sc):
                if sc[idx + 1] == "[":
                    if in_display_bracket is not None:
                        add_issue("error", "math_delimiter_imbalance", ln["file"], ln["line"], f"Nested '\\[' while previous '\\[' at {in_display_bracket[0]}:{in_display_bracket[1]} is still open.")
                    in_display_bracket = (ln["file"], ln["line"])
                    idx += 2
                    continue
                if sc[idx + 1] == "]":
                    if in_display_bracket is None:
                        add_issue("error", "math_delimiter_imbalance", ln["file"], ln["line"], "Unmatched '\\]' with no preceding '\\['.")
                    else:
                        in_display_bracket = None
                    idx += 2
                    continue
                idx += 2
                continue
            if sc[idx] == "$":
                if idx + 1 < len(sc) and sc[idx + 1] == "$":
                    if in_ddollar is None:
                        in_ddollar = (ln["file"], ln["line"])
                    else:
                        in_ddollar = None
                    idx += 2
                    continue
                else:
                    if para_dollar_open is None:
                        para_dollar_open = (ln["file"], ln["line"])
                    else:
                        para_dollar_open = None
                    idx += 1
                    continue
            idx += 1

        for mlr in re.finditer(r"\\(left|right)(?![A-Za-z])", sc):
            tok = mlr.group(1)
            if tok == "left":
                left_stack.append((ln["file"], ln["line"]))
            else:
                if not left_stack:
                    add_issue("error", "math_delimiter_imbalance", ln["file"], ln["line"], "Unmatched '\\right' with no preceding '\\left'.")
                else:
                    left_stack.pop()

    if para_dollar_open is not None:
        add_issue("error", "math_delimiter_imbalance", para_dollar_open[0], para_dollar_open[1], f"Unclosed inline math '$' opened at {para_dollar_open[0]}:{para_dollar_open[1]}.")
    if in_ddollar is not None:
        add_issue("error", "math_delimiter_imbalance", in_ddollar[0], in_ddollar[1], f"Unclosed display math '$$' opened at {in_ddollar[0]}:{in_ddollar[1]}.")
    if in_display_bracket is not None:
        add_issue("error", "math_delimiter_imbalance", in_display_bracket[0], in_display_bracket[1], f"Unclosed display math '\\[' opened at {in_display_bracket[0]}:{in_display_bracket[1]}.")
    for lf, ll in left_stack:
        add_issue("error", "math_delimiter_imbalance", lf, ll, f"Unclosed '\\left' without matching '\\right' opened at {lf}:{ll}.")

    errors = [f"{it['file']}:{it['line']}: {it['message']}" for it in issues if it["severity"] == "error"]
    warnings = [f"{it['file']}:{it['line']}: {it['message']}" for it in issues if it["severity"] == "warning"]

    return {
        "passed": len(errors) == 0,
        "project_root": proj["project_root"],
        "main_tex": proj["main_tex"],
        "included_files": proj["included_files"],
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "issues": issues,
    }


def parse_blg_log(blg_text: str) -> dict[str, Any]:
    """Parse BibTeX or Biber .blg log file cleanly."""
    errors: list[str] = []
    warnings: list[str] = []
    for line in blg_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if any(p.search(s) for p in HARMLESS_NOISE_PATTERNS):
            continue
        if s.startswith("ERROR -") or "I'm skipping whatever remains of this entry" in s or "I found no \\bib" in s:
            errors.append(s)
        elif s.startswith("WARN -") or s.startswith("Warning--"):
            warnings.append(s)
    return {"errors": errors, "warnings": warnings}


def build_font_and_fix_hints(
    log_text: str,
    diag: dict[str, Any],
    available_cjk_fonts: list[str] | None = None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Inspect .log diagnostics for missing CJK fonts, missing packages, and wide overfulls to generate actionable container-resilient auto-fix hints."""
    missing_fonts: list[str] = []
    for pat in MISSING_FONT_PATTERNS:
        for m in pat.finditer(log_text):
            fname = m.group(1).strip()
            if fname and fname not in missing_fonts:
                missing_fonts.append(fname)

    has_cjk_font_issue = bool(missing_fonts) or (
        diag.get("warnings", {}).get("missing_characters_count", 0) > 0
    )

    suggested_cjk: dict[str, Any] | None = None
    auto_fix_hints: list[dict[str, Any]] = []

    if has_cjk_font_issue:
        fams = available_cjk_fonts
        if fams is None:
            fams = query_system_cjk_fonts().get("all_families", [])
        chosen: str | None = None
        for pref in PREFERRED_CJK_FONTS:
            for avail in fams:
                if avail.lower() == pref.lower():
                    chosen = avail
                    break
            if chosen:
                break
        if chosen is None and fams:
            chosen = fams[0]

        suggested_cjk = {
            "missing_fonts": missing_fonts,
            "recommended_font": chosen,
            "available_cjk_fonts": fams[:12],
            "latex_snippet": (
                f"\\setCJKmainfont{{{chosen}}}"
                if chosen
                else "\\documentclass[fontset=fandol]{ctexart}"
            ),
            "note": (
                f"Replace missing font(s) {missing_fonts} with container-installed CJK font '{chosen}'."
                if chosen
                else "No zh fonts reported by fc-list; try TeX Live bundled Fandol fonts (fontset=fandol) or switch to xelatex + ctexart."
            ),
        }
        auto_fix_hints.append({
            "category": "missing_cjk_font",
            "missing_fonts": missing_fonts,
            "recommended_font": chosen,
            "action": suggested_cjk["latex_snippet"],
            "detail": suggested_cjk["note"],
        })

    # Missing .sty / .cls files
    missing_pkgs = sorted({m.group(1) for m in MISSING_FILE_ERR_RE.finditer(log_text)})
    for mp in missing_pkgs:
        auto_fix_hints.append({
            "category": "missing_package_or_class",
            "missing_file": mp,
            "action": f"Replace or guard '{mp}' with a TeX Live standard alternative (e.g., booktabs/tabularx/amsmath/article) if not installed in container.",
        })

    # Wide Overfull \hbox (> 5pt)
    w = diag.get("warnings") or {}
    if float(w.get("max_overfull_pt", 0.0)) > 5.0:
        offending = [
            f"{ov.get('file', 'main.tex')}:{ov.get('source_lines') or '?'} ({ov['pt_overflow']}pt)"
            for ov in (w.get("overfull_samples") or [])
            if ov.get("pt_overflow", 0.0) > 5.0
        ]
        auto_fix_hints.append({
            "category": "overfull_hbox",
            "max_overfull_pt": w["max_overfull_pt"],
            "offending_locations": offending[:8],
            "action": "Wrap wide tables in tabularx{\\linewidth}{...} or \\resizebox{\\linewidth}{!}{...} with \\small\\setlength{\\tabcolsep}{4pt}; break long math with amsmath align/split.",
        })

    return suggested_cjk, auto_fix_hints


def parse_latex_log(
    log_text: str,
    blg_text: str | None = None,
    available_cjk_fonts: list[str] | None = None,
) -> dict[str, Any]:
    """Stateful file-stack .log parser separating root_cause vs cascade errors + overfull line tracking + CJK font hints."""
    root_errors: list[dict[str, Any]] = []
    cascade_errors: list[dict[str, Any]] = []
    overfull: list[dict[str, Any]] = []
    underfull: list[str] = []
    undef_cites: set[str] = set()
    undef_refs: set[str] = set()
    missing_chars: list[str] = []
    rerun_reasons: list[str] = []
    suppressed_noise = 0

    file_stack: list[str] = ["main.tex"]
    lines = log_text.splitlines()

    def update_file_stack(line: str) -> None:
        for m in re.finditer(r"\(([^\s()\"']+\.(?:tex|sty|cls|bbl|aux))|\)", line):
            if m.group(1):
                file_stack.append(m.group(1))
            elif m.group(0) == ")" and len(file_stack) > 1:
                file_stack.pop()

    for i, line in enumerate(lines):
        if any(p.search(line) for p in HARMLESS_NOISE_PATTERNS):
            suppressed_noise += 1
            continue

        update_file_stack(line)
        cur_file = file_stack[-1]

        m_fl = FILE_LINE_ERR_RE.match(line)
        m_b = BANG_ERR_RE.match(line) if not m_fl else None
        if m_fl or m_b:
            f_name = m_fl.group(1) if m_fl else cur_file
            lno = int(m_fl.group(2)) if m_fl else None
            msg = (m_fl.group(3) if m_fl else m_b.group(1)).strip()  # type: ignore[union-attr]
            ctx = ""
            for j in range(i + 1, min(i + 4, len(lines))):
                lm = re.match(r"^l\.(\d+)\s*(.*)$", lines[j])
                if lm:
                    if lno is None:
                        lno = int(lm.group(1))
                    ctx = lm.group(2).strip()
                    break

            is_cascade = False
            if root_errors:
                if CASCADE_PATTERNS.search(msg):
                    is_cascade = True
                elif lno is not None and any(r["file"] == f_name and r["line"] == lno for r in root_errors):
                    is_cascade = True

            entry = {
                "file": f_name,
                "line": lno,
                "message": msg,
                "context": ctx,
                "kind": "cascade" if is_cascade else "root_cause",
            }
            if is_cascade:
                cascade_errors.append(entry)
            else:
                root_errors.append(entry)
            continue

        m_ov = OVERFULL_RE.match(line)
        if m_ov:
            src_lines = m_ov.group(4)
            overfull.append({
                "kind": f"{m_ov.group(1)} {m_ov.group(2)}",
                "pt_overflow": float(m_ov.group(3)),
                "file": cur_file,
                "source_lines": src_lines,
                "line": line.strip(),
            })
        elif UNDERFULL_RE.match(line):
            underfull.append(line.strip())
        elif MISSING_CHAR_RE.match(line):
            missing_chars.append(line.strip())

        for cm in UNDEF_CITE_RE.finditer(line):
            undef_cites.add(cm.group(1))
        for rm in UNDEF_REF_RE.finditer(line):
            undef_refs.add(rm.group(1))

        for rp in RERUN_PATTERNS:
            if rp.search(line):
                reason = line.strip()[:140]
                if reason not in rerun_reasons:
                    rerun_reasons.append(reason)

    overfull.sort(key=lambda x: x["pt_overflow"], reverse=True)
    blg_diag = parse_blg_log(blg_text) if blg_text is not None else None

    diag: dict[str, Any] = {
        "passed": len(root_errors) == 0,
        "root_cause_errors": root_errors,
        "cascade_errors": cascade_errors,
        "suppressed_noise_count": suppressed_noise,
        "warnings": {
            "overfull_hbox_count": len(overfull),
            "max_overfull_pt": overfull[0]["pt_overflow"] if overfull else 0.0,
            "overfull_samples": overfull[:10],
            "overfull_locations": [
                {"file": o["file"], "source_lines": o["source_lines"], "pt_overflow": o["pt_overflow"]}
                for o in overfull[:10]
            ],
            "underfull_count": len(underfull),
            "underfull_samples": underfull[:5],
            "undefined_citations": sorted(undef_cites),
            "undefined_references": sorted(undef_refs),
            "missing_characters_count": len(missing_chars),
            "missing_characters_samples": missing_chars[:5],
            "rerun_needed": len(rerun_reasons) > 0,
            "rerun_reasons": rerun_reasons,
        },
        "bib_log": blg_diag,
    }

    suggested_cjk, auto_fix_hints = build_font_and_fix_hints(log_text, diag, available_cjk_fonts)
    diag["suggested_cjk_font_replacement"] = suggested_cjk
    diag["auto_fix_hints"] = auto_fix_hints
    return diag


def snapshot_aux_hashes(work_dir: Path, stem: str) -> dict[str, str]:
    """Compute deterministic SHA-256 hashes of .aux/.bbl/.toc/.lof/.lot/.out/.bcf files."""
    hashes: dict[str, str] = {}
    for ext in AUX_EXTS:
        fp = work_dir / f"{stem}{ext}"
        if fp.is_file():
            hashes[fp.name] = sha256_file(fp)
    for aux_fp in sorted(work_dir.rglob("*.aux")):
        rel = aux_fp.relative_to(work_dir).as_posix()
        if rel not in hashes:
            hashes[rel] = sha256_file(aux_fp)
    return dict(sorted(hashes.items()))


def check_convergence(prev_hashes: dict[str, str] | None, curr_hashes: dict[str, str], log_diag: dict[str, Any]) -> dict[str, Any]:
    """True convergence requires stabilized aux/bbl/toc SHA-256 hashes AND zero rerun signals."""
    rerun_needed = bool(log_diag.get("warnings", {}).get("rerun_needed", False))
    if prev_hashes is None:
        return {"converged": False, "changed_files": sorted(curr_hashes.keys()), "rerun_needed": rerun_needed}
    all_keys = sorted(set(prev_hashes.keys()) | set(curr_hashes.keys()))
    changed = [k for k in all_keys if prev_hashes.get(k) != curr_hashes.get(k)]
    return {"converged": (len(changed) == 0 and not rerun_needed), "changed_files": changed, "rerun_needed": rerun_needed}


def prepare_isolated_workspace(tex_path: Path, project_root: Path | None, temp_root: Path) -> dict[str, Path]:
    """Copy full project_root into isolated temp workspace preserving subdirectory main .tex layout."""
    tex_resolved = tex_path.resolve()
    root = infer_project_root(tex_resolved, project_root)
    rel_tex = tex_resolved.relative_to(root)
    iso_root = temp_root / "project"
    shutil.copytree(root, iso_root, symlinks=False, ignore=shutil.ignore_patterns("__pycache__", ".git", "*.pyc"))
    iso_tex = iso_root / rel_tex
    return {"source_root": root, "isolated_root": iso_root, "isolated_tex": iso_tex}


def compute_project_source_sha256(tex_path: Path, project_root: Path | None = None) -> str:
    proj = assemble_project(tex_path, project_root)
    root = Path(proj["project_root"])
    h = hashlib.sha256()
    for rel in sorted(proj["included_files"]):
        fp = root / rel
        if fp.is_file():
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            h.update(fp.read_bytes())
            h.update(b"\0")
    for bf in sorted(root.rglob("*.bib")):
        rel = bf.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(bf.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def count_pdf_pages(pdf_path: Path) -> int | None:
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        try:
            proc = subprocess.run([pdfinfo, str(pdf_path)], capture_output=True, text=True, errors="replace", timeout=10)
            m = re.search(r"^Pages:\s+(\d+)", proc.stdout, re.MULTILINE)
            if m:
                return int(m.group(1))
        except Exception:
            pass
    try:
        raw = pdf_path.read_bytes()
        pages = re.findall(rb"/Type\s*/Page(?![a-zA-Z])", raw)
        return len(pages) if pages else None
    except Exception:
        return None


def _pdf_glyph_signals(text: str) -> dict[str, Any]:
    """Strong text-extraction signals only; never infer missing glyphs from CJK/Greek alone."""
    pua = sum(
        1 for ch in text
        if (0xE000 <= ord(ch) <= 0xF8FF) or (0xF0000 <= ord(ch) <= 0xFFFFD) or (0x100000 <= ord(ch) <= 0x10FFFD)
    )
    cid = len(re.findall(r"\(cid:\d+\)", text))
    replacement = text.count("\ufffd")
    return {
        "pua_count": pua,
        "cid_count": cid,
        "replacement_char_count": replacement,
        "risk": bool(pua >= 2 or cid >= 2 or replacement),
    }


def analyze_pdf_geometry(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze observed PDF text bboxes/fonts with conservative, non-blocking warnings."""
    warnings: list[dict[str, Any]] = []
    page_reports: list[dict[str, Any]] = []
    truncated = False

    def warn(entry: dict[str, Any]) -> None:
        nonlocal truncated
        if len(warnings) < 200:
            warnings.append({"severity": "ADVISORY_WARN", **entry})
        else:
            truncated = True

    for page in pages:
        pno = int(page.get("page", 0))
        width = float(page.get("width", 0.0))
        height = float(page.get("height", 0.0))
        items = [it for it in (page.get("items") or []) if str(it.get("text", "")).strip()]
        sizes = [
            float(it.get("size", 0.0) or 0.0) for it in items
            if float(it.get("size", 0.0) or 0.0) > 0.0 and math.isfinite(float(it.get("size", 0.0) or 0.0))
        ]
        med_size = float(median(sizes)) if sizes else None
        overflow_count = 0
        malformed_count = 0
        extreme_size_count = 0
        for item in items:
            text = str(item.get("text", "")).strip()
            raw_bbox = item.get("bbox") or []
            try:
                bbox = [float(x) for x in raw_bbox[:4]]
                valid = len(bbox) == 4 and all(math.isfinite(x) for x in bbox) and bbox[2] >= bbox[0] and bbox[3] >= bbox[1]
            except (TypeError, ValueError):
                bbox, valid = [], False
            if not valid:
                malformed_count += 1
                warn({"category": "malformed_text_bbox", "page": pno, "bbox": raw_bbox, "detail": "Invalid backend text bbox; manual PDF review required."})
                continue
            overflow = max(0.0, -bbox[0], -bbox[1], bbox[2] - width, bbox[3] - height)
            if overflow > 2.0:
                overflow_count += 1
                warn({
                    "category": "text_bbox_page_overflow", "page": pno,
                    "bbox": [round(x, 3) for x in bbox], "overflow_pt": round(overflow, 3),
                    "text_sample": text[:120],
                    "detail": "Text bbox exceeds the page rectangle beyond the 2 pt tolerance; inspect clipping/bleed before editing source.",
                })
            size = float(item.get("size", 0.0) or 0.0)
            tiny = 0.0 < size < 4.0
            huge = bool(med_size and len(sizes) >= 8 and size > max(36.0, 4.0 * med_size) and bbox[1] > 0.20 * height)
            if tiny or huge:
                extreme_size_count += 1
                warn({
                    "category": "extreme_font_size_risk", "page": pno,
                    "bbox": [round(x, 3) for x in bbox], "font": str(item.get("font", "")),
                    "font_size_pt": round(size, 3),
                    "page_median_font_size_pt": round(med_size, 3) if med_size else None,
                    "text_sample": text[:120],
                    "detail": "Extreme-size candidate only; titles and ordinary footnotes are intentionally not flagged.",
                })

        page_text = "\n".join(str(it.get("text", "")) for it in items)
        glyph = _pdf_glyph_signals(page_text)
        if glyph["risk"]:
            sample = next(
                (it for it in items if _pdf_glyph_signals(str(it.get("text", "")))["risk"]),
                None,
            )
            warn({
                "category": "missing_glyph_or_broken_tounicode_risk", "page": pno,
                "bbox": (sample or {}).get("bbox"),
                "text_sample": str((sample or {}).get("text", page_text))[:120],
                "signal_counts": glyph,
                "detail": "PUA/CID/U+FFFD signal requires rendered-page and log review; it is not an automatic build failure.",
            })
        page_reports.append({
            "page": pno, "page_width_pt": round(width, 3), "page_height_pt": round(height, 3),
            "geometry_source": page.get("source", "unknown"), "text_item_count": len(items),
            "font_size_min_pt": round(min(sizes), 3) if sizes else None,
            "font_size_median_pt": round(med_size, 3) if med_size else None,
            "font_size_max_pt": round(max(sizes), 3) if sizes else None,
            "text_bbox_overflow_count": overflow_count,
            "malformed_text_bbox_count": malformed_count,
            "extreme_font_size_count": extreme_size_count,
            "missing_glyph_risk": bool(glyph["risk"]), "glyph_signal_counts": glyph,
        })
    return {
        "pages": page_reports, "warnings": warnings, "warning_count_reported": len(warnings),
        "warnings_truncated": truncated,
        "summary": {
            "page_count": len(page_reports),
            "pages_with_text_bbox_overflow": sum(1 for p in page_reports if p["text_bbox_overflow_count"]),
            "pages_with_missing_glyph_risk": sum(1 for p in page_reports if p["missing_glyph_risk"]),
            "pages_with_extreme_font_size": sum(1 for p in page_reports if p["extreme_font_size_count"]),
        },
    }


def parse_pdffonts_output(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse Poppler pdffonts without assuming fixed-width columns or font type spacing."""
    fonts: list[dict[str, Any]] = []
    unparsed: list[str] = []
    row_re = re.compile(
        r"^(\S+)\s+(.+?)\s+(\S+)\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+(\d+)\s+(\d+)(?:\s+.*)?$",
        re.IGNORECASE,
    )
    for raw in text.splitlines():
        line = raw.strip()
        if not line or set(line) <= {"-", " "} or line.lower().startswith("name "):
            continue
        match = row_re.match(line)
        if not match:
            unparsed.append(line[:200])
            continue
        fonts.append({
            "name": match.group(1), "type": match.group(2).strip(), "encoding": match.group(3),
            "embedded": match.group(4).lower() == "yes", "subset": match.group(5).lower() == "yes",
            "to_unicode": match.group(6).lower() == "yes",
            "object_id": f"{match.group(7)} {match.group(8)}",
        })
    return fonts, unparsed


def _fitz_pdf_pages(pdf_path: Path) -> list[dict[str, Any]]:
    import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    try:
        if doc.is_encrypted and not doc.authenticate(""):
            raise ValueError("PDF is encrypted and requires a password")
        pages: list[dict[str, Any]] = []
        for pno, page in enumerate(doc, start=1):
            items: list[dict[str, Any]] = []
            data = page.get_text("dict") or {}
            for block in data.get("blocks") or []:
                if block.get("type", 0) != 0:
                    continue
                for line in block.get("lines") or []:
                    for span in line.get("spans") or []:
                        text = str(span.get("text", ""))
                        bbox = span.get("bbox") or []
                        if text.strip() and len(bbox) >= 4:
                            items.append({
                                "text": text, "bbox": [float(x) for x in bbox[:4]],
                                "size": float(span.get("size", 0.0) or 0.0),
                                "font": str(span.get("font", "")),
                            })
            pages.append({
                "page": pno, "width": float(page.rect.width), "height": float(page.rect.height),
                "items": items, "source": "pymupdf_spans",
            })
        return pages
    finally:
        doc.close()


def _pdftotext_bbox_pages(pdf_path: Path, executable: str) -> list[dict[str, Any]]:
    proc = subprocess.run(
        [executable, "-bbox-layout", str(pdf_path), "-"],
        capture_output=True, text=True, errors="replace", timeout=30,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError((proc.stderr or "pdftotext -bbox-layout produced no output").strip()[:300])
    root = ET.fromstring(proc.stdout)

    def local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    pages: list[dict[str, Any]] = []
    for node in root.iter():
        if local_name(node.tag) != "page":
            continue
        items: list[dict[str, Any]] = []
        for word in node.iter():
            if local_name(word.tag) != "word":
                continue
            text = "".join(word.itertext())
            try:
                bbox = [float(word.attrib[k]) for k in ("xMin", "yMin", "xMax", "yMax")]
            except (KeyError, ValueError):
                continue
            if text.strip():
                items.append({"text": text, "bbox": bbox, "size": 0.0, "font": ""})
        pages.append({
            "page": len(pages) + 1,
            "width": float(node.attrib.get("width", 0.0)), "height": float(node.attrib.get("height", 0.0)),
            "items": items, "source": "pdftotext_bbox_words_no_font_metrics",
        })
    if not pages:
        raise RuntimeError("No page elements found in pdftotext bbox output")
    return pages


def audit_pdf_layout(
    pdf_path: Path,
    pdffonts_path: str | None = None,
    pdftotext_path: str | None = None,
) -> dict[str, Any]:
    """Audit real PDF geometry and font embedding, honestly degrading when tools are absent.

    Missing/unreadable input is an objective error (CLI rc=1). Geometry, glyph-risk and
    non-embedded-font findings are advisory warnings (default rc=0). Tool absence is partial,
    not a fabricated pass and not a hard error.
    """
    errors: list[str] = []
    limitations: list[str] = []
    if not pdf_path.is_file():
        return {
            "passed": False, "status": "input_missing", "pdf": str(pdf_path),
            "error_count": 1, "warning_count": 0, "errors": [f"PDF does not exist: {pdf_path}"],
            "warnings": [], "limitations": [],
        }

    pages: list[dict[str, Any]] = []
    backend_errors: list[str] = []
    attempted = 0
    try:
        import fitz  # type: ignore  # noqa: F401
        fitz_available = True
    except Exception:
        fitz_available = False
    if fitz_available:
        attempted += 1
        try:
            pages = _fitz_pdf_pages(pdf_path)
        except Exception as exc:
            backend_errors.append(f"pymupdf: {exc}")
    if not pages:
        pdftotext = pdftotext_path or shutil.which("pdftotext")
        if pdftotext:
            attempted += 1
            try:
                pages = _pdftotext_bbox_pages(pdf_path, pdftotext)
            except Exception as exc:
                backend_errors.append(f"pdftotext: {exc}")
        elif not fitz_available:
            limitations.append("Geometry/font-size audit unavailable: install optional PyMuPDF or Poppler pdftotext.")
    if not pages and attempted and backend_errors:
        errors.append("PDF could not be read by any available geometry backend: " + " | ".join(backend_errors))
    elif not pages and not attempted:
        limitations.append("No PDF geometry backend was available; no layout claim is made.")

    geometry = analyze_pdf_geometry(pages) if pages else {
        "pages": [], "warnings": [], "warning_count_reported": 0, "warnings_truncated": False,
        "summary": {"page_count": 0, "pages_with_text_bbox_overflow": 0, "pages_with_missing_glyph_risk": 0, "pages_with_extreme_font_size": 0},
    }
    warnings: list[dict[str, Any]] = list(geometry["warnings"])

    pdffonts = pdffonts_path or shutil.which("pdffonts")
    font_audit: dict[str, Any]
    if pdffonts:
        try:
            proc = subprocess.run([pdffonts, str(pdf_path)], capture_output=True, text=True, errors="replace", timeout=20)
            if proc.returncode != 0:
                raise RuntimeError((proc.stderr or "pdffonts failed").strip()[:300])
            fonts, unparsed = parse_pdffonts_output(proc.stdout)
            not_embedded = [f["name"] for f in fonts if not f["embedded"]]
            for name in not_embedded:
                warnings.append({
                    "severity": "ADVISORY_WARN", "category": "font_not_embedded", "font": name,
                    "detail": "Font is reported as not embedded by pdffonts; portability risk, not an objective compile error.",
                })
            for line in unparsed:
                limitations.append(f"Unparsed pdffonts row requires review: {line}")
            font_audit = {
                "status": "checked", "tool": "pdffonts", "fonts": fonts,
                "font_count": len(fonts), "not_embedded_fonts": not_embedded,
                "unparsed_row_count": len(unparsed),
            }
        except Exception as exc:
            font_audit = {"status": "unavailable", "tool": "pdffonts", "fonts": [], "not_embedded_fonts": [], "error": str(exc)}
            limitations.append(f"Font embedding audit failed gracefully: {exc}")
    else:
        font_audit = {"status": "unavailable", "tool": None, "fonts": [], "not_embedded_fonts": []}
        limitations.append("Font embedding audit unavailable: optional Poppler pdffonts was not found.")

    status = "failed" if errors else ("partial" if limitations or not pages else "completed")
    return {
        "passed": not errors, "status": status, "pdf": str(pdf_path),
        "severity_policy": "Only missing/unreadable input is rc=1; all layout/font findings are ADVISORY_WARN and default rc=0.",
        "error_count": len(errors), "warning_count": len(warnings), "errors": errors,
        "warnings": warnings, "limitations": limitations,
        "geometry": geometry, "font_audit": font_audit,
    }


def _needs_bib_run(work_dir: Path, stem: str, bib_tool: str, log_diag: dict[str, Any]) -> bool:
    if bib_tool == "biber":
        bcf = work_dir / f"{stem}.bcf"
        if bcf.is_file():
            txt = read_text_robust(bcf)
            return "<bcf:citekey" in txt or "biber" in " ".join(log_diag.get("warnings", {}).get("rerun_reasons", [])).lower()
        return False
    aux = work_dir / f"{stem}.aux"
    if aux.is_file():
        txt = read_text_robust(aux)
        return ("\\citation{" in txt or "\\bibdata{" in txt) and ("\\bibdata{" in txt or "\\bibstyle{" in txt)
    return False


def build_project(
    tex_path: Path | None,
    out_dir: Path,
    project_root: Path | None = None,
    engine_opt: str = "auto",
    bib_opt: str = "auto",
    preview_dir: Path | None = None,
    max_passes: int = 6,
    total_timeout: int = 180,
    pass_timeout: int = 90,
) -> dict[str, Any]:
    """Isolated, subdirectory-safe multi-pass build with auto-master discovery, SHA-256 convergence, CJK font hints, and PNG rendering."""
    t0 = time.monotonic()
    deadline = t0 + max(10, total_timeout)
    resolved_tex, resolved_root = resolve_tex_and_root(tex_path, project_root, require_tex=True)
    assert resolved_tex is not None
    env_probe = probe_env(resolved_tex, resolved_root)
    cjk_all = query_system_cjk_fonts(env_probe["tool_paths"].get("fc-list")).get("all_families", [])

    engine = env_probe["recommended_engine"] if engine_opt == "auto" else engine_opt
    if not env_probe["tools"].get(engine):
        for fb in ("xelatex", "pdflatex", "lualatex"):
            if env_probe["tools"].get(fb):
                engine = fb
                break
        else:
            return {
                "passed": False,
                "status": "compiler_unavailable",
                "main_tex": env_probe.get("discovered_main_tex"),
                "error": "No TeX compiler (xelatex/pdflatex/lualatex) installed in environment.",
                "probe": env_probe,
            }

    bib_tool: str | None = None
    if bib_opt != "none":
        cand_bib = env_probe["recommended_bib"] if bib_opt == "auto" else bib_opt
        if env_probe["tools"].get(cand_bib):
            bib_tool = cand_bib

    source_sha256 = compute_project_source_sha256(resolved_tex, resolved_root)
    pass_history: list[dict[str, Any]] = []
    commands_run: list[list[str]] = []
    timed_out = False
    converged = False
    blg_text: str | None = None

    with temporary_workspace("latex_iso_") as td:
        ws = prepare_isolated_workspace(resolved_tex, resolved_root, Path(td))
        iso_root = ws["isolated_root"]
        iso_tex = ws["isolated_tex"]
        cwd = iso_tex.parent
        stem = iso_tex.stem

        sub_env = os.environ.copy()
        sep = os.pathsep
        extra_paths = f"{cwd}{sep}{iso_root}{sep}{iso_root}//{sep}"
        for var in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS"):
            sub_env[var] = extra_paths + sub_env.get(var, "")

        def run_step(cmd: list[str], label: str) -> tuple[int, float, bool]:
            nonlocal timed_out
            rem = deadline - time.monotonic()
            if rem <= 1.0:
                timed_out = True
                return -1, 0.0, True
            step_t0 = time.monotonic()
            commands_run.append(cmd)
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(cwd),
                    env=sub_env,
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=min(pass_timeout, max(1.0, rem)),
                )
                return proc.returncode, round(time.monotonic() - step_t0, 3), False
            except subprocess.TimeoutExpired:
                timed_out = True
                return -1, round(time.monotonic() - step_t0, 3), True

        tex_cmd = [engine, "-no-shell-escape", "-interaction=nonstopmode", "-file-line-error", iso_tex.name]
        prev_hashes: dict[str, str] | None = None
        diag: dict[str, Any] = {
            "passed": False,
            "root_cause_errors": [{"message": "Build did not execute"}],
            "cascade_errors": [],
            "warnings": {"max_overfull_pt": 0.0, "overfull_locations": []},
            "suggested_cjk_font_replacement": None,
            "auto_fix_hints": [],
        }
        bib_executed = False

        for p_idx in range(1, max(2, max_passes) + 1):
            rc, dt, did_timeout = run_step(tex_cmd, f"tex_pass_{p_idx}")
            log_path = cwd / f"{stem}.log"
            blg_path = cwd / f"{stem}.blg"
            blg_text = read_text_robust(blg_path) if blg_path.is_file() else blg_text
            diag = parse_latex_log(read_text_robust(log_path), blg_text, available_cjk_fonts=cjk_all) if log_path.is_file() else {
                "passed": False,
                "root_cause_errors": [{"file": iso_tex.name, "line": None, "message": "No .log file produced", "kind": "root_cause"}],
                "cascade_errors": [],
                "warnings": {"rerun_needed": False, "max_overfull_pt": 0.0, "overfull_locations": []},
                "suggested_cjk_font_replacement": None,
                "auto_fix_hints": [],
            }
            curr_hashes = snapshot_aux_hashes(cwd, stem)
            conv = check_convergence(prev_hashes, curr_hashes, diag)

            pass_history.append({
                "pass": p_idx,
                "stage": engine,
                "returncode": rc,
                "elapsed_sec": dt,
                "timed_out": did_timeout,
                "aux_hashes": curr_hashes,
                "changed_aux_files": conv["changed_files"],
                "rerun_needed": conv["rerun_needed"],
                "root_cause_error_count": len(diag.get("root_cause_errors", [])),
            })

            if did_timeout:
                break

            if p_idx == 1 and bib_tool and not bib_executed and _needs_bib_run(cwd, stem, bib_tool, diag):
                b_rc, b_dt, b_to = run_step([bib_tool, stem], f"bib_{bib_tool}")
                bib_executed = True
                if blg_path.is_file():
                    blg_text = read_text_robust(blg_path)
                pass_history.append({
                    "pass": p_idx,
                    "stage": bib_tool,
                    "returncode": b_rc,
                    "elapsed_sec": b_dt,
                    "timed_out": b_to,
                })
                if b_to:
                    break
                prev_hashes = snapshot_aux_hashes(cwd, stem)
                continue

            if not diag["passed"] and not (cwd / f"{stem}.pdf").is_file() and p_idx >= 1:
                break

            if p_idx >= 2 and conv["converged"]:
                converged = True
                break

            if p_idx == 1 and not curr_hashes and not conv["rerun_needed"] and diag["passed"]:
                converged = True
                break

            prev_hashes = curr_hashes

        pdf_path = cwd / f"{stem}.pdf"
        log_path = cwd / f"{stem}.log"
        pdf_created = pdf_path.is_file()
        pdf_sha256: str | None = None
        page_count: int | None = None
        out_pdf_path: str | None = None
        out_log_path: str | None = None
        previews: list[str] = []
        preview_status = "not_requested"
        pdf_layout_audit: dict[str, Any] = {"status": "not_run_no_pdf", "passed": True, "error_count": 0, "warning_count": 0}
        pdf_layout_audit_path: str | None = None

        out_dir.mkdir(parents=True, exist_ok=True)
        if log_path.is_file():
            dst_log = out_dir / f"{stem}.log"
            shutil.copy2(log_path, dst_log)
            out_log_path = str(dst_log)

        if pdf_created:
            dst_pdf = out_dir / pdf_path.name
            shutil.copy2(pdf_path, dst_pdf)
            out_pdf_path = str(dst_pdf)
            pdf_sha256 = sha256_file(dst_pdf)
            page_count = count_pdf_pages(dst_pdf)
            pdf_layout_audit = audit_pdf_layout(
                dst_pdf,
                pdffonts_path=env_probe["tool_paths"].get("pdffonts"),
                pdftotext_path=env_probe["tool_paths"].get("pdftotext"),
            )
            layout_out = out_dir / "pdf_layout_audit.json"
            layout_out.write_text(json.dumps(pdf_layout_audit, ensure_ascii=False, indent=2), encoding="utf-8")
            pdf_layout_audit_path = str(layout_out)

            if preview_dir is not None:
                preview_dir.mkdir(parents=True, exist_ok=True)
                pdftoppm = env_probe["tool_paths"].get("pdftoppm")
                if pdftoppm:
                    try:
                        rem = max(5.0, deadline - time.monotonic())
                        subprocess.run(
                            [pdftoppm, "-r", "150", "-png", str(dst_pdf), str(preview_dir / "page")],
                            capture_output=True,
                            timeout=min(60.0, rem),
                        )
                        previews = [str(p.name) for p in sorted(preview_dir.glob("page*.png"))]
                        preview_status = "rendered_pdftoppm" if previews else "render_empty"
                    except Exception as exc:
                        preview_status = f"render_error: {exc}"
                else:
                    preview_status = "pdftoppm_unavailable"

    passed = bool(pdf_created and diag.get("passed") and not timed_out)
    status = "timeout" if timed_out else ("converged" if (passed and converged) else ("compiled_not_converged" if passed else ("compiled_with_errors" if pdf_created else "failed")))
    w = diag.get("warnings") or {}
    actual_root = infer_project_root(resolved_tex, resolved_root)

    return {
        "passed": passed,
        "status": status,
        "converged": converged,
        "timed_out": timed_out,
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "project_root": str(actual_root),
        "main_tex": str(resolved_tex.relative_to(actual_root).as_posix()),
        "engine": engine,
        "engine_version": env_probe["tool_versions"].get(engine),
        "bib_tool": bib_tool,
        "commands_run": commands_run,
        "pass_count": sum(1 for p in pass_history if p["stage"] == engine),
        "pass_history": pass_history,
        "source_sha256": source_sha256,
        "pdf_created": pdf_created,
        "pdf_path": out_pdf_path,
        "log_path": out_log_path,
        "pdf_sha256": pdf_sha256,
        "pdf_page_count": page_count,
        "pdf_layout_audit": pdf_layout_audit,
        "pdf_layout_audit_path": pdf_layout_audit_path,
        "layout_warning_count": int(pdf_layout_audit.get("warning_count", 0)),
        "max_overfull_pt": w.get("max_overfull_pt", 0.0),
        "overfull_locations": w.get("overfull_locations", []),
        "suggested_cjk_font_replacement": diag.get("suggested_cjk_font_replacement"),
        "auto_fix_hints": diag.get("auto_fix_hints", []),
        "preview_status": preview_status,
        "previews": previews,
        "diagnostics": diag,
    }


def run_self_test() -> int:
    """Adversarial V5 self-test for V4 discovery/static/log/convergence plus conservative PDF geometry and font embedding audits."""
    with temporary_workspace("latex_selftest_") as root:
        (root / "chapters").mkdir()
        (root / "sections").mkdir()
        (root / "figs").mkdir()
        (root / "figs" / "ok_plot.pdf").write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\n")
        (root / "refs.bib").write_text("@article{k1, author={Alice}, title={Demo}, year={2025}}\n", encoding="utf-8")

        # Subfile with duplicate label, missing graphic, tabularx overflow, and math imbalance
        (root / "sections" / "sec1.tex").write_text(
            "\\section{Results}\n"
            "\\label{eq:dup}\n"
            "See \\ref{sec:ok} and \\ref{sec:ghost} and \\cite{k1} and \\cite{missing_key}.\n"
            "\\includegraphics{figs/ok_plot}\n"
            "\\includegraphics{figs/missing_fig}\n"
            "\\begin{tabularx}{\\textwidth}{lcr}\n"
            "A \\& B & C & D & EXTRA \\\\\n"
            "\\end{tabularx}\n"
            "Broken inline math $x + y\n\n"
            "\\left( a + b\n",
            encoding="utf-8",
        )

        # Main tex in subdirectory chapters/main.tex referencing ../sections/sec1
        main_tex = root / "chapters" / "main.tex"
        main_tex.write_text(
            "% !TEX program = xelatex\n"
            "\\documentclass{article}\n"
            "\\usepackage{inputenc}\n"
            "\\usepackage{xeCJK}\n"
            "\\usepackage{cleveref}\n"
            "\\usepackage{hyperref}\n"
            "\\usepackage{float}\n"
            "\\usepackage[dvipsnames]{xcolor}\n"
            "\\usepackage[svgnames]{xcolor}\n"
            "\\begin{document}\n"
            "\\label{sec:ok}\n"
            "\\label{eq:dup}\n"
            "\\input{../sections/sec1}\n"
            "\\begin{equation}\n"
            "E = mc^2\n"
            "\\end{align}\n"
            "\\end{document}\n",
            encoding="utf-8",
        )

        # 1. Auto-master .tex discovery (even when --tex is omitted and only --project-root is given!)
        discovered = discover_master_tex(root)
        assert discovered.resolve() == main_tex.resolve(), f"Expected chapters/main.tex, discovered {discovered}"

        # 2. Probe test using ONLY project_root (auto-master discovery + magic comment precedence)
        pr = probe_env(tex_path=None, project_root=root)
        assert pr["discovered_main_tex"] == "chapters/main.tex", pr
        assert pr["recommended_engine"] == "xelatex" and pr["engine_reason"] == "magic_comment_%_!TEX_program", pr
        assert "sections/sec1.tex" in pr["included_files"], f"Recursive include missed: {pr['included_files']}"

        # 3. Static audit test (auto-master via project_root only)
        sa = static_audit(tex_path=None, project_root=root)
        assert not sa["passed"], "Expected static_audit failure"
        err_cats = {it["category"] for it in sa["issues"] if it["severity"] == "error"}
        warn_cats = {it["category"] for it in sa["issues"] if it["severity"] == "warning"}
        for expected_err in (
            "package_order",
            "package_conflict",
            "environment_mismatch",
            "duplicate_label",
            "missing_graphic",
            "tabular_column_overflow",
            "math_delimiter_imbalance",
        ):
            assert expected_err in err_cats, f"Missing expected error {expected_err}; got {err_cats}\nIssues: {sa['issues']}"
        for expected_warn in ("duplicate_package", "unresolved_ref", "unresolved_cite"):
            assert expected_warn in warn_cats, f"Missing expected warning {expected_warn}; got {warn_cats}"
        assert not any("sec:ok" in e for e in sa["errors"] + sa["warnings"]), sa
        assert not any("ok_plot" in e for e in sa["errors"]), sa["errors"]
        assert any(it["file"] == "sections/sec1.tex" and it["category"] == "tabular_column_overflow" for it in sa["issues"]), sa["issues"]

        # 4. Subdirectory isolation test
        with temporary_workspace("latex_iso_selftest_") as iso_td:
            ws = prepare_isolated_workspace(main_tex, root, iso_td)
            assert ws["isolated_tex"].is_file()
            assert ws["isolated_tex"].relative_to(ws["isolated_root"]).as_posix() == "chapters/main.tex"
            assert (ws["isolated_root"] / "refs.bib").is_file()

        # 5. Log parser: root_cause vs cascade + BibLaTeX noise suppression + Overfull line tracking + CJK font replacement hint
        fake_log = (
            "(./chapters/main.tex\n"
            "Package biblatex Info: Trying to load configuration file...\n"
            "No file main.bbl.\n"
            "File `biblatex.cfg' not found.\n"
            "(./sections/sec1.tex\n"
            "./sections/sec1.tex:12: Package fontspec Error: The font \"SimSun\" cannot be found.\n"
            "l.12 \\setCJKmainfont{SimSun}\n"
            "! Emergency stop.\n"
            "! Fatal error occurred, no output PDF file produced!\n"
            "LaTeX Warning: Citation `k2' on page 1 undefined.\n"
            "LaTeX Warning: Reference `fig:missing' on page 2 undefined.\n"
            "Overfull \\hbox (15.2pt too wide) in paragraph at lines 20--22\n"
            "Overfull \\hbox (4.5pt too wide) in paragraph at lines 30--31\n"
            "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n"
            "))\n"
        )
        diag = parse_latex_log(fake_log, available_cjk_fonts=["FandolSong", "Noto Serif CJK SC"])
        assert not diag["passed"]
        assert len(diag["root_cause_errors"]) == 1 and diag["root_cause_errors"][0]["line"] == 12, diag
        assert len(diag["cascade_errors"]) == 2, diag
        assert diag["suppressed_noise_count"] >= 3, diag
        assert diag["warnings"]["max_overfull_pt"] == 15.2, diag
        assert diag["warnings"]["overfull_locations"][0]["source_lines"] == "20--22", diag["warnings"]
        assert "k2" in diag["warnings"]["undefined_citations"]
        assert "fig:missing" in diag["warnings"]["undefined_references"]
        assert diag["warnings"]["rerun_needed"] is True
        cjk_hint = diag["suggested_cjk_font_replacement"]
        assert cjk_hint is not None and cjk_hint["recommended_font"] == "Noto Serif CJK SC", cjk_hint
        assert "SimSun" in cjk_hint["missing_fonts"], cjk_hint
        assert any(h["category"] == "missing_cjk_font" for h in diag["auto_fix_hints"]), diag["auto_fix_hints"]
        assert any(h["category"] == "overfull_hbox" for h in diag["auto_fix_hints"]), diag["auto_fix_hints"]

        # 6. Aux/BBL/TOC SHA-256 convergence helper test
        conv_dir = root / "conv_test"
        conv_dir.mkdir()
        (conv_dir / "paper.aux").write_text("\\relax\n\\newlabel{sec:1}{{1}{1}}\n", encoding="utf-8")
        (conv_dir / "paper.toc").write_text("\\contentsline {section}{Intro}{1}\n", encoding="utf-8")
        h1 = snapshot_aux_hashes(conv_dir, "paper")
        assert not check_convergence(None, h1, {"warnings": {"rerun_needed": True}})["converged"]
        (conv_dir / "paper.aux").write_text("\\relax\n\\newlabel{sec:1}{{1}{2}}\n", encoding="utf-8")
        h2 = snapshot_aux_hashes(conv_dir, "paper")
        c2 = check_convergence(h1, h2, {"warnings": {"rerun_needed": False}})
        assert not c2["converged"] and "paper.aux" in c2["changed_files"]
        h3 = snapshot_aux_hashes(conv_dir, "paper")
        assert not check_convergence(h2, h3, {"warnings": {"rerun_needed": True}})["converged"]
        c4 = check_convergence(h2, h3, {"warnings": {"rerun_needed": False}})
        assert c4["converged"] and c4["changed_files"] == []

        # 7. Journal template tolerance & auto-discovery ranking (IEEEtran + custom \newcolumntype + nested cases + inline \bibitem + subfiles fragment)
        jroot = root / "ieee_proj"
        (jroot / "sections").mkdir(parents=True)
        (jroot / "sections" / "intro.tex").write_text(
            "\\documentclass[../paper.tex]{subfiles}\n\\begin{document}\n\\section{Intro}\\label{sec:intro}\n\\end{document}\n",
            encoding="utf-8",
        )
        (jroot / "sections" / "frag.tex").write_text("\\section{Method}\nSee \\cref{sec:intro} and \\cite{ref1}.\n", encoding="utf-8")
        (jroot / "paper.tex").write_text(
            "\\documentclass[conference]{IEEEtran}\n"
            "\\usepackage{amsmath,amssymb,booktabs,tabularx,siunitx}\n"
            "\\usepackage{hyperref}\n"
            "\\usepackage{cleveref}\n"
            "\\newcolumntype{P}[1]{>{\\raggedright\\arraybackslash}p{#1}}\n"
            "\\begin{document}\n"
            "\\input{sections/frag}\n"
            "\\begin{table}[t]\n"
            "\\caption{Benchmark}\\label{tab:bench}\n"
            "\\begin{tabularx}{\\linewidth}{P{2cm} X S}\n"
            "\\toprule\n"
            "Model & Formula & {Score} \\\\\n"
            "\\midrule\n"
            "Ours & $\\begin{cases} 1 & x>0 \\\\ 0 & x\\le 0 \\end{cases}$ & 91.2 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabularx}\n"
            "\\end{table}\n"
            "\\begin{thebibliography}{1}\n"
            "\\bibitem{ref1} Author, Title, 2025.\n"
            "\\end{thebibliography}\n"
            "\\end{document}\n",
            encoding="utf-8",
        )
        assert discover_master_tex(jroot).name == "paper.tex", discover_master_tex(jroot)
        sa_ieee = static_audit(tex_path=None, project_root=jroot)
        assert sa_ieee["passed"] and sa_ieee["error_count"] == 0, f"Journal template falsely blocked: {sa_ieee}"

        # 8. Clean ctexart bilingual template tolerance
        croot = root / "ctex_proj"
        croot.mkdir()
        (croot / "manuscript.tex").write_text(
            "\\documentclass[UTF8]{ctexart}\n"
            "\\usepackage{amsmath,booktabs,tabularx,hyperref}\n"
            "\\usepackage{cleveref}\n"
            "\\begin{document}\n"
            "\\section{实验方法}\\label{sec:exp}\n"
            "如表\\ref{tab:res}所示，\\SI{6}{s} 等于 \\SI{6000}{ms}。\n"
            "\\begin{table}[htbp]\n\\centering\\caption{结果}\\label{tab:res}\n"
            "\\begin{tabular}{lc}\\toprule 方法 & 得分 \\\\ \\midrule A & 90.1 \\\\ \\bottomrule\\end{tabular}\n"
            "\\end{table}\n"
            "\\end{document}\n",
            encoding="utf-8",
        )
        sa_ctex = static_audit(project_root=croot)
        assert sa_ctex["passed"] and sa_ctex["error_count"] == 0, sa_ctex
        pr_ctex = probe_env(project_root=croot)
        assert pr_ctex["recommended_engine"] == "xelatex", pr_ctex

        # 9. V5 PDF geometry/font audit: normal typography is quiet; objective input errors stay separate
        good_pdf_pages = [{
            "page": 1, "width": 600.0, "height": 800.0, "source": "synthetic_spans",
            "items": (
                [{"text": "Normal 18 pt Title", "bbox": [50, 45, 350, 66], "size": 18.0, "font": "TitleFont"}]
                + [
                    {"text": f"Body {i}: α, β and 中文 are valid Unicode.", "bbox": [50, 100 + i * 20, 400, 112 + i * 20], "size": 10.0, "font": "BodyFont"}
                    for i in range(8)
                ]
                + [{"text": "Ordinary footnote", "bbox": [50, 730, 220, 739], "size": 7.0, "font": "FootnoteFont"}]
            ),
        }]
        good_geometry = analyze_pdf_geometry(good_pdf_pages)
        assert good_geometry["warnings"] == [], f"Normal title/footnote/CJK/Greek false positives: {good_geometry['warnings']}"
        bad_pdf_pages = [{
            "page": 1, "width": 600.0, "height": 800.0, "source": "synthetic_spans",
            "items": [
                {"text": "right-edge overflow", "bbox": [560, 100, 612, 112], "size": 10.0, "font": "BodyFont"},
                {"text": "tiny text", "bbox": [50, 150, 120, 153], "size": 2.5, "font": "BodyFont"},
                {"text": "\ue001\ue002 (cid:12)(cid:13)", "bbox": [50, 200, 250, 214], "size": 10.0, "font": "BrokenFont"},
            ],
        }]
        bad_geometry = analyze_pdf_geometry(bad_pdf_pages)
        bad_categories = {w["category"] for w in bad_geometry["warnings"]}
        assert {"text_bbox_page_overflow", "extreme_font_size_risk", "missing_glyph_or_broken_tounicode_risk"} <= bad_categories, bad_geometry
        assert all(w["severity"] == "ADVISORY_WARN" for w in bad_geometry["warnings"])
        sample_pdffonts = (
            "name                                 type              encoding         emb sub uni object ID\n"
            "------------------------------------ ----------------- ---------------- --- --- --- ---------\n"
            "ABCDEF+CMR10                         Type 1C           Builtin          yes yes yes      4  0\n"
            "BCDEFG+NotoSans                      CID TrueType       Identity-H       no  yes yes      8  0\n"
        )
        parsed_fonts, unparsed_font_rows = parse_pdffonts_output(sample_pdffonts)
        assert not unparsed_font_rows and len(parsed_fonts) == 2, (parsed_fonts, unparsed_font_rows)
        assert parsed_fonts[0]["embedded"] is True and parsed_fonts[1]["embedded"] is False
        assert parsed_fonts[1]["type"] == "CID TrueType"
        missing_pdf = audit_pdf_layout(root / "definitely_missing.pdf")
        assert missing_pdf["error_count"] == 1 and missing_pdf["status"] == "input_missing"

    print("latex_build_and_audit.py V5 self-test PASSED (V4 checks plus PDF bbox/font-size/glyph and pdffonts embedding audits)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="LaTeX auto-master discovery, static/log diagnostics, convergent builds, and non-blocking PDF bbox/font audit (Writing-13 V5).")
    sub = ap.add_subparsers(dest="cmd")

    p_pr = sub.add_parser("probe", help="Detect installed TeX/CJK tools, auto-discover master .tex, & recommend engine/bib backend")
    p_pr.add_argument("--tex", help="Optional main .tex file (or directory; auto-discovered from --project-root if omitted)")
    p_pr.add_argument("--project-root", help="Optional project root directory for auto-master .tex discovery")
    p_pr.add_argument("--out", help="Write JSON output to file")

    p_sa = sub.add_parser("static-audit", help="Recursive pre-flight static audit across .tex/.bib project tree")
    p_sa.add_argument("--tex", help="Optional main .tex path (auto-discovered from --project-root if omitted)")
    p_sa.add_argument("--project-root", help="Project root directory (enables auto-master .tex discovery)")
    p_sa.add_argument("--out", help="Write JSON output to file")

    p_pl = sub.add_parser("parse-log", help="Parse .log (and optional .blg) separating root_cause vs cascade errors + CJK font replacement hints")
    p_pl.add_argument("--log", required=True, help="Path to .log file")
    p_pl.add_argument("--blg", help="Optional path to .blg BibTeX/Biber log")
    p_pl.add_argument("--out", help="Write JSON output to file")

    p_bd = sub.add_parser("build", help="Isolated multi-pass build with SHA-256 convergence, automatic PDF geometry/font audit & PNG previews")
    p_bd.add_argument("--tex", help="Optional main .tex path (auto-discovered from --project-root if omitted)")
    p_bd.add_argument("--out-dir", required=True, help="Output directory for compiled PDF and .log")
    p_bd.add_argument("--project-root", help="Project root directory (enables auto-master .tex discovery & subdir path preservation)")
    p_bd.add_argument("--engine", default="auto", choices=["auto", "pdflatex", "xelatex", "lualatex"], help="TeX compiler engine")
    p_bd.add_argument("--bib", default="auto", choices=["auto", "bibtex", "biber", "none"], help="Bibliography backend")
    p_bd.add_argument("--preview-dir", help="Optional directory to render PNG previews via pdftoppm -r 150")
    p_bd.add_argument("--max-passes", type=int, default=6, help="Maximum TeX passes for convergence (default: 6)")
    p_bd.add_argument("--timeout", type=int, default=180, help="Total build wall-clock timeout in seconds (default: 180)")
    p_bd.add_argument("--pass-timeout", type=int, default=90, help="Per-pass timeout in seconds (default: 90)")
    p_bd.add_argument("--report", help="Write JSON build report to file")

    p_pdf = sub.add_parser("pdf-audit", help="Non-multimodal PDF bbox/font-size/glyph-risk and pdffonts embedding audit (warnings default rc=0)")
    p_pdf.add_argument("--pdf", required=True, help="Compiled PDF to audit")
    p_pdf.add_argument("--out", help="Write JSON audit report to file")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "probe":
        res = probe_env(
            Path(args.tex) if args.tex else None,
            Path(args.project_root) if args.project_root else None,
        )
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0

    if args.cmd == "static-audit":
        res = static_audit(
            Path(args.tex) if args.tex else None,
            Path(args.project_root) if args.project_root else None,
        )
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if res["passed"] else 1

    if args.cmd == "parse-log":
        blg_txt = read_text_robust(Path(args.blg)) if args.blg and Path(args.blg).is_file() else None
        res = parse_latex_log(read_text_robust(Path(args.log)), blg_txt)
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if res["passed"] else 1

    if args.cmd == "pdf-audit":
        res = audit_pdf_layout(Path(args.pdf))
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if res["error_count"] == 0 else 1

    if args.cmd == "build":
        res = build_project(
            tex_path=Path(args.tex) if args.tex else None,
            out_dir=Path(args.out_dir),
            project_root=Path(args.project_root) if args.project_root else None,
            engine_opt=args.engine,
            bib_opt=args.bib,
            preview_dir=Path(args.preview_dir) if args.preview_dir else None,
            max_passes=args.max_passes,
            total_timeout=args.timeout,
            pass_timeout=args.pass_timeout,
        )
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if res["passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
