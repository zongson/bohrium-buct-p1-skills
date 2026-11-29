# LaTeX Diagnostics, Package Load Order & Reproducible Recipes (`writing-latex-compiler` V3)

## 1. Preamble Package Load-Order & Mutual-Exclusion Rules
1. Load core math, graphics, and table packages early: `amsmath`, `amssymb`, `graphicx`, `booktabs`, `tabularx`, `xcolor`, `microtype`.
2. **XeLaTeX / LuaLaTeX CJK exclusion**: Never load `inputenc` alongside `xeCJK`, `ctex`, or `fontspec`; avoid `fontenc` as well under XeLaTeX/LuaLaTeX.
3. **Late `hyperref` rule**: Load `float`, `algorithm`, `algorithm2e`, `subcaption`, `natbib`, `biblatex` **strictly before** `hyperref`.
4. **Post-`hyperref` rule**: Load `cleveref` and `glossaries` **strictly after** `hyperref`.
5. **No conflicting duplicate `\usepackage`**: If two packages pass different options to `xcolor` or `hyperref`, consolidate via `\PassOptionsToPackage{...}{xcolor}` before `\documentclass`.

## 2. Root-Cause vs. Cascade `.log` Diagnosis

| Log Pattern | Classification | Typical Root Fix |
|---|---|---|
| `sections/s1.tex:42: Undefined control sequence \midrule` | `root_cause` | Load missing `booktabs` package or fix macro typo at `sections/s1.tex:42` |
| `Missing $ inserted` / `Display math should end with $$` | `root_cause` | Escape raw `_` / `^` in prose or close unmatched `$` / `\[...\]` |
| `LaTeX Error: Environment foo undefined` | `root_cause` | Load defining package or fix `\begin{...}` name |
| `Extra alignment tab has been changed to \cr` | `root_cause` | Fix row `&` count exceeding `tabular`/`tabularx` column spec (remember `\&` for literal ampersands) |
| `Emergency stop.` / `Fatal error occurred, no output PDF` | `cascade` | Symptom only — fix earliest `root_cause` above it |
| `Too many }'s` / `Missing \endgroup` / `Ended by \end{document}` | `cascade` (after root error) | Fix earliest unclosed `{` or `\begin{...}` |
| `File 'biblatex.cfg' not found` / `Package biblatex Info:` / `No file *.bbl.` | `suppressed_noise` | Harmless first-pass or optional-config noise; suppressed automatically |
| `Overfull \hbox (18.4pt too wide)` | `layout_warning` | Replace rigid `tabular` with `tabularx{\linewidth}{...}`/`p{...}` or break long equation/URL |
| `Missing character: There is no ... in font` | `font_warning` | Switch to `xelatex` + installed CJK/Unicode font from `probe.json` (`cjk_fonts.samples`) |

## 3. True Multi-Pass Convergence Criteria (`build`)
- **BibTeX**: `engine` -> `bibtex` (triggered automatically when `.aux` has `\citation` + `\bibdata`) -> `engine` -> repeat until `.aux`/`.bbl`/`.toc`/`.out` SHA-256 hashes stabilize AND `.log` has zero rerun signals.
- **BibLaTeX**: `engine` -> `biber` (triggered automatically when `.bcf` exists) -> `engine` -> repeat until SHA-256 convergence.
- Always compile with `-no-shell-escape -interaction=nonstopmode -file-line-error` inside an isolated temporary workspace preserving subdirectory paths (`--project-root`).
