#!/usr/bin/env python3
"""Zero-dependency LaTeX environment probe, recursive static auditor, file-stack .log root-cause parser & isolated SHA-256 convergent builder (Writing-13 V3)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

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
BIB_KEY_RE = re.compile(
    r"@(?:article|inproceedings|proceedings|book|incollection|phdthesis|mastersthesis|misc|techreport|unpublished|online|dataset|software|manual)\s*\{\s*([^,\s]+)\s*,",
    re.IGNORECASE,
)
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\{((?:\{[^}]+\}\s*)+)\}")

VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "minted", "comment", "Verbatim", "BVerbatim", "LVerbatim"}
GRAPHIC_EXTS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps")

# Log parsing patterns
FILE_LINE_ERR_RE = re.compile(r"^([^\s:][^:\n]*\.(?:tex|sty|cls|bbl|aux)):(\d+):\s*(.+)$")
BANG_ERR_RE = re.compile(r"^!\s+(.+)$")
OVERFULL_RE = re.compile(r"^(Overfull)\s+(\\[vh]box)\s+\(([0-9.]+)pt\s+too\s+(?:wide|high)\).*")
UNDERFULL_RE = re.compile(r"^(Underfull)\s+(\\[vh]box)\s+.*")
UNDEF_CITE_RE = re.compile(r"(?:LaTeX|Package natbib|Package biblatex)\s+Warning:\s+Citation\s+[`']([^`']+)'\s+.*undefined", re.IGNORECASE)
UNDEF_REF_RE = re.compile(r"LaTeX\s+Warning:\s+Reference\s+[`']([^`']+)'\s+.*undefined", re.IGNORECASE)
MISSING_CHAR_RE = re.compile(r"^Missing character:\s*(.+)$", re.IGNORECASE)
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


def infer_project_root(tex_path: Path, explicit_root: Path | None = None) -> Path:
    """Determine project root safely, preserving subdirectory layouts like chapters/main.tex."""
    tex_resolved = tex_path.resolve()
    if explicit_root is not None:
        return explicit_root.resolve()
    parent = tex_resolved.parent
    if tex_resolved.exists():
        raw = read_text_robust(tex_resolved)
        # Check if main tex references parent directory (../)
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

            # Detect entering verbatim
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
    tool_names = ("latexmk", "xelatex", "pdflatex", "lualatex", "bibtex", "biber", "chktex", "pdftoppm", "gs", "fc-list", "pdfinfo")
    tool_paths: dict[str, str | None] = {t: shutil.which(t) for t in tool_names}
    tool_versions: dict[str, str | None] = {}
    for t in ("xelatex", "pdflatex", "lualatex", "latexmk", "bibtex", "biber", "chktex", "pdftoppm", "gs"):
        if tool_paths.get(t):
            tool_versions[t] = _get_tool_version(tool_paths[t])  # type: ignore[arg-type]

    # CJK font availability via fc-list
    cjk_fonts: dict[str, Any] = {"available": False, "count": 0, "samples": []}
    if tool_paths.get("fc-list"):
        try:
            proc = subprocess.run(
                [tool_paths["fc-list"], ":lang=zh", "family"],  # type: ignore[list-item]
                capture_output=True,
                text=True,
                errors="replace",
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                fams = sorted({f.strip() for ln in proc.stdout.splitlines() for f in ln.split(",") if f.strip()})
                cjk_fonts = {"available": len(fams) > 0, "count": len(fams), "samples": fams[:10]}
        except Exception:
            pass

    recommended_engine = "pdflatex"
    engine_reason = "default"
    bib_backend = "bibtex"
    bib_reason = "default"
    cjk_detected = False
    assembled_files: list[str] = []

    if tex_path and tex_path.exists():
        raw = read_text_robust(tex_path)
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

        proj = assemble_project(tex_path, project_root)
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

    return {
        "tools": {k: bool(v) for k, v in tool_paths.items()},
        "tool_paths": tool_paths,
        "tool_versions": tool_versions,
        "cjk_fonts": cjk_fonts,
        "cjk_detected": cjk_detected,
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


def count_col_spec(spec: str) -> int:
    """Accurately count declared columns in LaTeX tabular/tabularx/longtable column spec."""
    s = _expand_star_spec(spec)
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
        if ch in ("p", "m", "b"):
            count += 1
            i += 1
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
        if ch in ("l", "c", "r", "X", "L", "C", "R", "Y", "Z"):
            count += 1
            i += 1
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
    # tabularx and tabular* take {width} before optional [pos] and {colspec}
    if env_name in ("tabularx", "tabular*"):
        if i < n and s[i] == "{":
            i = _strip_braced_group(s, i)
            while i < n and s[i].isspace():
                i += 1
    # Optional [pos]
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


def _strip_inline_code_macros(line: str) -> str:
    """Strip \\verb|...|, \\url{...}, \\texttt{...} for safer math-delimiter auditing."""
    s = re.sub(r"\\verb\*?(.)(?:.*?)\1", "", line)
    s = re.sub(r"\\(?:url|path)\{[^}]*\}", "", s)
    return s


def static_audit(tex_path: Path, project_root: Path | None = None) -> dict[str, Any]:
    """Recursive multi-file pre-flight static audit with exact file:line provenance."""
    proj = assemble_project(tex_path, project_root)
    root = Path(proj["project_root"])
    main_dir = tex_path.resolve().parent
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

    # 1. Preamble package load-order & mutual-exclusion checks
    pkg_entries: list[dict[str, Any]] = []
    doc_classes: list[str] = []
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

    if "hyperref" in pkg_first and "float" in pkg_first:
        hi, he = pkg_first["hyperref"]
        fi, fe = pkg_first["float"]
        if hi < fi:
            add_issue(
                "error",
                "package_order",
                he["file"],
                he["line"],
                f"Package load-order error: 'hyperref' ({he['file']}:{he['line']}) loaded BEFORE 'float' ({fe['file']}:{fe['line']}); load 'float' before 'hyperref'.",
            )

    for before_pkg in ("algorithm", "algorithm2e", "subcaption", "natbib", "biblatex"):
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
                    "error",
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
                    # Try to resynchronize if matching env is deeper in stack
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

    # 3. Labels (duplicates) and Refs (unresolved across full project tree)
    label_defs: dict[str, list[str]] = {}
    ref_uses: list[dict[str, Any]] = []
    cite_uses: list[dict[str, Any]] = []
    bib_targets: set[str] = set()
    graphics_dirs: list[Path] = [main_dir, root]
    graphic_uses: list[dict[str, Any]] = []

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
            sev = "warning" if proj["missing_includes"] else "error"
            add_issue(sev, "unresolved_ref", ru["file"], ru["line"], f"Unresolved cross-reference key '{ru['key']}' (no matching \\label across project).")

    # 4. Bibliography .bib cross-check across project root
    bib_files: list[Path] = sorted(root.rglob("*.bib"))
    bib_keys: set[str] = set()
    bib_key_lower: dict[str, str] = {}
    for bf in bib_files:
        btxt = read_text_robust(bf)
        for bk in BIB_KEY_RE.findall(btxt):
            k_low = bk.lower()
            if k_low in bib_key_lower and bib_key_lower[k_low] != bk:
                add_issue("warning", "duplicate_bib_key", bf.name, 1, f"Case-conflicting .bib key '{bk}' vs '{bib_key_lower[k_low]}'.")
            bib_key_lower[k_low] = bk
            bib_keys.add(bk)
    if bib_files:
        seen_missing_cites: set[str] = set()
        for cu in cite_uses:
            if cu["key"] not in bib_keys and cu["key"] not in seen_missing_cites:
                seen_missing_cites.add(cu["key"])
                add_issue("error", "unresolved_cite", cu["file"], cu["line"], f"Undefined \\cite key '{cu['key']}' not found in project .bib files.")

    # 5. Missing \includegraphics assets
    for gu in graphic_uses:
        g = gu["target"]
        if not g or "\\" in g:  # skip dynamic macro paths like \figdir/a.pdf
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
            add_issue("error", "missing_graphic", gu["file"], gu["line"], f"Missing \\includegraphics target '{g}' (checked .pdf/.png/.jpg/.jpeg/.eps).")

    # 6. Tabular / tabularx / tabular* / longtable row column-count overflow
    tab_open_re = re.compile(r"\\begin\{(tabularx|tabular\*|tabular|longtable)\}")
    in_tab: dict[str, Any] | None = None
    row_buf: list[tuple[str, str, int]] = []  # (text, file, line)

    def flush_tabular_rows(tab_state: dict[str, Any], buf: list[tuple[str, str, int]]) -> None:
        exp = tab_state["expected_cols"]
        spec = tab_state["spec"]
        if exp <= 0 or not buf:
            return
        # Reconstruct rows separated by \\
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
            cleaned = re.sub(
                r"\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|endfoot|endlastfoot|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})",
                "",
                row_txt,
            ).strip()
            if not cleaned:
                continue
            # Count unescaped &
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
                        add_issue("warning", "booktabs_style", ln["file"], ln["line"], f"Booktabs warning: vertical rule '|' in {env_n} spec '{spec}'.")
                    in_tab = {"env": env_n, "spec": spec, "expected_cols": count_col_spec(spec), "file": ln["file"], "line": ln["line"]}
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

    # 7. Math delimiter imbalance ($, \[...\], \left/\right)
    in_display_bracket: tuple[str, int] | None = None
    in_ddollar: tuple[str, int] | None = None
    left_stack: list[tuple[str, int]] = []
    para_dollar_open: tuple[str, int] | None = None
    in_document = False

    for ln in lines:
        c = ln["clean"]
        if "\\begin{document}" in c:
            in_document = True
        if not in_document or not c.strip():
            # Blank line ends paragraph: an open single $ cannot cross a paragraph break in TeX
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
        # Scan $ and $$ tokens (ignoring \$)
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

        # \left / \right balance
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


def parse_latex_log(log_text: str, blg_text: str | None = None) -> dict[str, Any]:
    """Stateful file-stack .log parser separating root_cause vs cascade errors + layout/convergence diagnostics."""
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
        # Lightweight balanced parenthesis tracker for TeX log file opens/closes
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
            # Inspect next 3 lines for l.<num> context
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
            overfull.append({"kind": f"{m_ov.group(1)} {m_ov.group(2)}", "pt_overflow": float(m_ov.group(3)), "line": line.strip()})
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

    return {
        "passed": len(root_errors) == 0,
        "root_cause_errors": root_errors,
        "cascade_errors": cascade_errors,
        "suppressed_noise_count": suppressed_noise,
        "warnings": {
            "overfull_hbox_count": len(overfull),
            "max_overfull_pt": overfull[0]["pt_overflow"] if overfull else 0.0,
            "overfull_samples": overfull[:10],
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


def snapshot_aux_hashes(work_dir: Path, stem: str) -> dict[str, str]:
    """Compute deterministic SHA-256 hashes of .aux/.bbl/.toc/.lof/.lot/.out/.bcf files."""
    hashes: dict[str, str] = {}
    for ext in AUX_EXTS:
        fp = work_dir / f"{stem}{ext}"
        if fp.is_file():
            hashes[fp.name] = sha256_file(fp)
    # Also include any sub-chapter .aux files generated by \include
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
    tex_path: Path,
    out_dir: Path,
    project_root: Path | None = None,
    engine_opt: str = "auto",
    bib_opt: str = "auto",
    preview_dir: Path | None = None,
    max_passes: int = 6,
    total_timeout: int = 180,
    pass_timeout: int = 90,
) -> dict[str, Any]:
    """Isolated, subdirectory-safe multi-pass build with true SHA-256 aux/bbl/toc convergence and PNG rendering."""
    t0 = time.monotonic()
    deadline = t0 + max(10, total_timeout)
    env_probe = probe_env(tex_path, project_root)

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
                "error": "No TeX compiler (xelatex/pdflatex/lualatex) installed in environment.",
                "probe": env_probe,
            }

    bib_tool: str | None = None
    if bib_opt != "none":
        cand_bib = env_probe["recommended_bib"] if bib_opt == "auto" else bib_opt
        if env_probe["tools"].get(cand_bib):
            bib_tool = cand_bib

    source_sha256 = compute_project_source_sha256(tex_path, project_root)
    pass_history: list[dict[str, Any]] = []
    commands_run: list[list[str]] = []
    timed_out = False
    converged = False
    blg_text: str | None = None

    with tempfile.TemporaryDirectory(prefix="latex_iso_") as td:
        ws = prepare_isolated_workspace(tex_path, project_root, Path(td))
        iso_root = ws["isolated_root"]
        iso_tex = ws["isolated_tex"]
        cwd = iso_tex.parent
        stem = iso_tex.stem

        # Build subprocess env with TEXINPUTS / BIBINPUTS / BSTINPUTS covering cwd + project root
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
        diag: dict[str, Any] = {"passed": False, "root_cause_errors": [{"message": "Build did not execute"}], "cascade_errors": [], "warnings": {}}
        bib_executed = False

        for p_idx in range(1, max(2, max_passes) + 1):
            rc, dt, did_timeout = run_step(tex_cmd, f"tex_pass_{p_idx}")
            log_path = cwd / f"{stem}.log"
            blg_path = cwd / f"{stem}.blg"
            blg_text = read_text_robust(blg_path) if blg_path.is_file() else blg_text
            diag = parse_latex_log(read_text_robust(log_path), blg_text) if log_path.is_file() else {
                "passed": False,
                "root_cause_errors": [{"file": iso_tex.name, "line": None, "message": "No .log file produced", "kind": "root_cause"}],
                "cascade_errors": [],
                "warnings": {"rerun_needed": False},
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

            # Run bibtex/biber right after pass 1 if citations exist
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

            # Stop early if fatal error with no aux progress on pass 1
            if not diag["passed"] and not (cwd / f"{stem}.pdf").is_file() and p_idx >= 1:
                break

            # Require at least 2 tex passes if aux files exist or bib ran, then check true SHA-256 convergence
            if p_idx >= 2 and conv["converged"]:
                converged = True
                break

            # Also allow convergence on pass 1 only if no aux/bib/refs exist at all and no rerun requested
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
        previews: list[str] = []
        preview_status = "not_requested"

        out_dir.mkdir(parents=True, exist_ok=True)
        if log_path.is_file():
            shutil.copy2(log_path, out_dir / f"{stem}.log")

        if pdf_created:
            dst_pdf = out_dir / pdf_path.name
            shutil.copy2(pdf_path, dst_pdf)
            out_pdf_path = str(dst_pdf)
            pdf_sha256 = sha256_file(dst_pdf)
            page_count = count_pdf_pages(dst_pdf)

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
    status = "timeout" if timed_out else ("converged" if (passed and converged) else ("compiled_not_converged" if passed else "failed"))

    return {
        "passed": passed,
        "status": status,
        "converged": converged,
        "timed_out": timed_out,
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "project_root": str(infer_project_root(tex_path, project_root)),
        "main_tex": str(tex_path.resolve().relative_to(infer_project_root(tex_path, project_root)).as_posix()),
        "engine": engine,
        "engine_version": env_probe["tool_versions"].get(engine),
        "bib_tool": bib_tool,
        "commands_run": commands_run,
        "pass_count": sum(1 for p in pass_history if p["stage"] == engine),
        "pass_history": pass_history,
        "source_sha256": source_sha256,
        "pdf_created": pdf_created,
        "pdf_path": out_pdf_path,
        "pdf_sha256": pdf_sha256,
        "pdf_page_count": page_count,
        "preview_status": preview_status,
        "previews": previews,
        "diagnostics": diag,
    }


def run_self_test() -> int:
    """Adversarial self-test covering recursive \\input, package order, xeCJK+inputenc, tabular overflow, math imbalance, log root-vs-cascade, aux SHA-256 convergence & subdirectory isolation (runs cleanly without TeX Live)."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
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

        # 1. Probe test (magic comment precedence + recursive file discovery)
        pr = probe_env(main_tex, root)
        assert pr["recommended_engine"] == "xelatex" and pr["engine_reason"] == "magic_comment_%_!TEX_program", pr
        assert "sections/sec1.tex" in pr["included_files"], f"Recursive include missed: {pr['included_files']}"

        # 2. Static audit test
        sa = static_audit(main_tex, root)
        assert not sa["passed"], "Expected static_audit failure"
        cats = {it["category"] for it in sa["issues"] if it["severity"] == "error"}
        for expected_cat in (
            "package_order",
            "package_conflict",
            "duplicate_package",
            "environment_mismatch",
            "duplicate_label",
            "unresolved_ref",
            "unresolved_cite",
            "missing_graphic",
            "tabular_column_overflow",
            "math_delimiter_imbalance",
        ):
            assert expected_cat in cats, f"Missing expected category {expected_cat}; got {cats}\nIssues: {sa['issues']}"
        # Ensure valid ref (sec:ok) and valid graphic (figs/ok_plot) were NOT falsely flagged
        assert not any("sec:ok" in e for e in sa["errors"]), sa["errors"]
        assert not any("ok_plot" in e for e in sa["errors"]), sa["errors"]
        # Ensure subfile errors carry exact sections/sec1.tex:line provenance
        assert any(it["file"] == "sections/sec1.tex" and it["category"] == "tabular_column_overflow" for it in sa["issues"]), sa["issues"]

        # 3. Subdirectory isolation test (original root untouched)
        with tempfile.TemporaryDirectory() as iso_td:
            ws = prepare_isolated_workspace(main_tex, root, Path(iso_td))
            assert ws["isolated_tex"].is_file()
            assert ws["isolated_tex"].relative_to(ws["isolated_root"]).as_posix() == "chapters/main.tex"
            assert (ws["isolated_root"] / "refs.bib").is_file()

        # 4. Log parser: root_cause vs cascade + BibLaTeX noise suppression + Overfull pt extraction
        fake_log = (
            "(./chapters/main.tex\n"
            "Package biblatex Info: Trying to load configuration file...\n"
            "No file main.bbl.\n"
            "File `biblatex.cfg' not found.\n"
            "(./sections/sec1.tex\n"
            "./sections/sec1.tex:12: Undefined control sequence.\n"
            "l.12 \\midrule\n"
            "! Emergency stop.\n"
            "! Fatal error occurred, no output PDF file produced!\n"
            "LaTeX Warning: Citation `k2' on page 1 undefined.\n"
            "LaTeX Warning: Reference `fig:missing' on page 2 undefined.\n"
            "Overfull \\hbox (15.2pt too wide) in paragraph at lines 20--22\n"
            "Overfull \\hbox (4.5pt too wide) in paragraph at lines 30--31\n"
            "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n"
            "))\n"
        )
        diag = parse_latex_log(fake_log)
        assert not diag["passed"]
        assert len(diag["root_cause_errors"]) == 1 and diag["root_cause_errors"][0]["line"] == 12, diag
        assert len(diag["cascade_errors"]) == 2, diag
        assert diag["suppressed_noise_count"] >= 3, diag
        assert diag["warnings"]["max_overfull_pt"] == 15.2, diag
        assert "k2" in diag["warnings"]["undefined_citations"]
        assert "fig:missing" in diag["warnings"]["undefined_references"]
        assert diag["warnings"]["rerun_needed"] is True

        # 5. Aux/BBL/TOC SHA-256 convergence helper test
        conv_dir = root / "conv_test"
        conv_dir.mkdir()
        (conv_dir / "paper.aux").write_text("\\relax\n\\newlabel{sec:1}{{1}{1}}\n", encoding="utf-8")
        (conv_dir / "paper.toc").write_text("\\contentsline {section}{Intro}{1}\n", encoding="utf-8")
        h1 = snapshot_aux_hashes(conv_dir, "paper")
        c1 = check_convergence(None, h1, {"warnings": {"rerun_needed": True}})
        assert not c1["converged"]

        # Pass 2: aux changes
        (conv_dir / "paper.aux").write_text("\\relax\n\\newlabel{sec:1}{{1}{2}}\n", encoding="utf-8")
        h2 = snapshot_aux_hashes(conv_dir, "paper")
        c2 = check_convergence(h1, h2, {"warnings": {"rerun_needed": False}})
        assert not c2["converged"] and "paper.aux" in c2["changed_files"]

        # Pass 3: hashes identical, rerun_needed=True -> still NOT converged
        h3 = snapshot_aux_hashes(conv_dir, "paper")
        c3 = check_convergence(h2, h3, {"warnings": {"rerun_needed": True}})
        assert not c3["converged"]

        # Pass 4: hashes identical AND rerun_needed=False -> CONVERGED!
        c4 = check_convergence(h2, h3, {"warnings": {"rerun_needed": False}})
        assert c4["converged"] and c4["changed_files"] == []

    print("latex_build_and_audit.py V3 self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="LaTeX probe, recursive static auditor, log root-cause parser & isolated SHA-256 convergent builder (Writing-13 V3).")
    sub = ap.add_subparsers(dest="cmd")

    p_pr = sub.add_parser("probe", help="Detect installed TeX/CJK tools & recommend engine/bib backend")
    p_pr.add_argument("--tex", help="Optional main .tex path for magic-comment & CJK/biblatex detection")
    p_pr.add_argument("--project-root", help="Optional project root directory")
    p_pr.add_argument("--out", help="Write JSON output to file")

    p_sa = sub.add_parser("static-audit", help="Recursive pre-flight static audit across .tex/.bib project tree")
    p_sa.add_argument("--tex", required=True, help="Main .tex path")
    p_sa.add_argument("--project-root", help="Optional project root directory")
    p_sa.add_argument("--out", help="Write JSON output to file")

    p_pl = sub.add_parser("parse-log", help="Parse .log (and optional .blg) separating root_cause vs cascade errors")
    p_pl.add_argument("--log", required=True, help="Path to .log file")
    p_pl.add_argument("--blg", help="Optional path to .blg BibTeX/Biber log")
    p_pl.add_argument("--out", help="Write JSON output to file")

    p_bd = sub.add_parser("build", help="Isolated subdirectory-safe multi-pass build with SHA-256 convergence & PNG previews")
    p_bd.add_argument("--tex", required=True, help="Main .tex path")
    p_bd.add_argument("--out-dir", required=True, help="Output directory for compiled PDF and .log")
    p_bd.add_argument("--project-root", help="Optional project root directory (preserves subdir main .tex paths)")
    p_bd.add_argument("--engine", default="auto", choices=["auto", "pdflatex", "xelatex", "lualatex"], help="TeX compiler engine")
    p_bd.add_argument("--bib", default="auto", choices=["auto", "bibtex", "biber", "none"], help="Bibliography backend")
    p_bd.add_argument("--preview-dir", help="Optional directory to render PNG previews via pdftoppm -r 150")
    p_bd.add_argument("--max-passes", type=int, default=6, help="Maximum TeX passes for convergence (default: 6)")
    p_bd.add_argument("--timeout", type=int, default=180, help="Total build wall-clock timeout in seconds (default: 180)")
    p_bd.add_argument("--pass-timeout", type=int, default=90, help="Per-pass timeout in seconds (default: 90)")
    p_bd.add_argument("--report", help="Write JSON build report to file")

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
        res = static_audit(Path(args.tex), Path(args.project_root) if args.project_root else None)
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

    if args.cmd == "build":
        res = build_project(
            tex_path=Path(args.tex),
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
