# Publication-Grade LaTeX Authoring Recipes, Load-Order Rules & Diagnostics (`writing-latex-compiler` V5)

## 1. Publication-Grade Authoring Playbook (Copy-Ready Recipes)

### A. Anti-Overflow Tables (`booktabs` + `tabularx` / `\resizebox`)
```latex
\begin{table}[htbp]
  \centering
  \caption{Summary of experimental results across matched budgets.}
  \label{tab:results}
  \small
  \setlength{\tabcolsep}{4pt}
  \begin{tabularx}{\linewidth}{l X c c}
    \toprule
    Method & Configuration Summary & Accuracy (\%) & Latency (ms) \\
    \midrule
    Baseline & Default schedule, 50 epochs & 88.4 $\pm$ 0.3 & 14.2 \\
    Proposed & Matched budget, 50 epochs & \textbf{91.2 $\pm$ 0.2} & 13.8 \\
    \bottomrule
  \end{tabularx}
\end{table}
```
- For wide numerical tables with many fixed columns (`l *{8}{c}`), wrap `tabular` inside `\resizebox{\linewidth}{!}{...}` so `Overfull \hbox` stays at `0pt`.
- Never use vertical rules (`|`) with `booktabs`.

### B. Clean Math & Physical Units (`amsmath` + `siunitx`)
```latex
\begin{align}
  \mathcal{L}(\theta) &= \frac{1}{N}\sum_{i=1}^{N} \ell\!\left(f_\theta(x_i), y_i\right)
    + \lambda \|\theta\|_2^2, \label{eq:loss} \\
  \mathrm{SNR}_{\mathrm{dB}} &= 10 \log_{10}\!\left(\frac{P_{\mathrm{sig}}}{P_{\mathrm{noise}}}\right). \label{eq:snr}
\end{align}
```
- Use `\SI{6}{s}` / `\qty{6000}{ms}` (with `siunitx`) or upright `\mathrm{...}` (`6\,\mathrm{s}`) for units and text subscripts; use `cases` for piecewise functions; never use obsolete `eqnarray` or bare `$$...$$`.

### C. Container-Safe Chinese / Bilingual Preamble (XeLaTeX)
```latex
% !TEX program = xelatex
\documentclass[UTF8]{ctexart}
\usepackage{amsmath,amssymb,graphicx,booktabs,tabularx,siunitx}
\usepackage{hyperref}
\usepackage{cleveref}
% If explicit CJK font is needed, pick a family confirmed by `probe` (cjk_fonts.samples):
% \setCJKmainfont{Noto Serif CJK SC}
```
- **Mutual exclusion**: NEVER load `inputenc` (and avoid `fontenc`) alongside `ctex`, `xeCJK`, or `fontspec` under XeLaTeX/LuaLaTeX.
- If a container reports `Package fontspec Error: The font "SimSun" cannot be found`, switch to `suggested_cjk_font_replacement.latex_snippet` from `build_report.json` or `\documentclass[fontset=fandol]{ctexart}`.

### D. Cross-Reference, Figure & Bibliography Hygiene
- Place `\label{tab:...}` / `\label{fig:...}` **strictly after** `\caption{...}` (never before `\caption`).
- Preamble load order:
  1. Core packages: `amsmath`, `amssymb`, `graphicx`, `booktabs`, `tabularx`, `siunitx`, `xcolor`, `microtype`.
  2. Pre-`hyperref`: `float`, `algorithm`, `algorithm2e`, `subcaption`, `natbib`, `biblatex`.
  3. `hyperref`.
  4. Post-`hyperref`: `cleveref`, `glossaries`.
- For conflicting package options (e.g., `xcolor` in journal classes like `IEEEtran` or `acmart`), pass `\PassOptionsToPackage{dvipsnames}{xcolor}` before `\documentclass`.

---

## 2. Root-Cause vs. Cascade `.log` Diagnosis

| Log Pattern | Classification | Typical Root Fix |
|---|---|---|
| `Package fontspec Error: The font "SimSun" cannot be found` | `root_cause` + `suggested_cjk_font_replacement` | Replace with container-installed font from `suggested_cjk_font_replacement` (`Noto Serif CJK SC` / `FandolSong`) or `ctexart` with `fontset=fandol` |
| `sections/s1.tex:42: Undefined control sequence \midrule` | `root_cause` | Load missing `booktabs` package or fix macro typo at `sections/s1.tex:42` |
| `Missing $ inserted` / `Display math should end with $$` | `root_cause` | Escape raw `_` / `^` in prose or close unmatched `$` / `\[...\]` |
| `LaTeX Error: Environment foo undefined` | `root_cause` | Load defining package or fix `\begin{...}` name |
| `Extra alignment tab has been changed to \cr` | `root_cause` | Fix row `&` count exceeding `tabular`/`tabularx` column spec (remember `\&` for literal ampersands) |
| `Emergency stop.` / `Fatal error occurred, no output PDF` | `cascade` | Symptom only — fix earliest `root_cause` above it |
| `Too many }'s` / `Missing \endgroup` / `Ended by \end{document}` | `cascade` (after root error) | Fix earliest unclosed `{` or `\begin{...}` |
| `File 'biblatex.cfg' not found` / `Package biblatex Info:` / `No file *.bbl.` | `suppressed_noise` | Harmless first-pass or optional-config noise; suppressed automatically |
| `Overfull \hbox (18.4pt too wide) in paragraph at lines 20--22` | `layout_warning` (`overfull_locations`) | Replace rigid `tabular` with `tabularx{\linewidth}{...}`/`\resizebox{\linewidth}{!}` or break long equation/URL |
| `Missing character: There is no ... in font` | `font_warning` + `suggested_cjk_font_replacement` | Switch to `xelatex` + installed CJK/Unicode font from `probe` / `suggested_cjk_font_replacement` |

---

## 3. True Multi-Pass Convergence Criteria (`build`)
- **Auto-Master Discovery**: Pass `--project-root /app/work/project` (with `--tex` optional); `build` automatically discovers the master `.tex` containing `\documentclass` + `\begin{document}` while excluding `\input`-only chapter fragments and `subfiles` children.
- **BibTeX / BibLaTeX**: `engine` -> `bibtex`/`biber` (triggered automatically from `.aux`/`.bcf`) -> repeat `engine` until `.aux`/`.bbl`/`.toc`/`.out` SHA-256 hashes stabilize AND `.log` has zero rerun signals.
- Always compiles with `-no-shell-escape -interaction=nonstopmode -file-line-error` inside an isolated temporary workspace preserving relative paths.

---

## 4. V5 Non-Multimodal PDF Geometry & Font Audit

`build` automatically audits every successfully copied PDF and writes `<out-dir>/pdf_layout_audit.json`; the same object is embedded as `build_report.pdf_layout_audit`. For an existing PDF, run:

```bash
python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py pdf-audit \
  --pdf /app/output/main.pdf \
  --out /app/work/pdf_layout_audit.json
```

### Backends and honest degradation

1. **PyMuPDF (`fitz`)**: preferred page rectangle + text-span bbox/font/size backend.
2. **Poppler `pdftotext -bbox-layout`**: standard-library XML parsing fallback for page/word bboxes; it cannot provide font sizes, so size fields are `null` rather than invented.
3. **Poppler `pdffonts`**: parses variable-width font rows and records `embedded`, `subset`, and `to_unicode`; absence produces `font_audit.status: "unavailable"` and a limitation.
4. No third-party Python package is mandatory. If no geometry backend exists, the audit returns `status: "partial"` with rc=0 for an existing input and makes no layout-pass claim. A missing PDF or failure of every available geometry backend is an objective input/audit error with rc=1.

### Metrics and anti-false-positive policy

| Check | Deterministic signal | Severity / action |
|---|---|---|
| `text_bbox_page_overflow` | Observed text bbox exceeds page rectangle by **> 2 pt** | `ADVISORY_WARN`; distinguish actual clipping from intentional bleed before editing |
| `malformed_text_bbox` | Non-finite, inverted, or incomplete backend bbox | `ADVISORY_WARN`; inspect extraction/backend and PDF |
| `extreme_font_size_risk` | `<4 pt`, or `>max(36 pt, 4× page median)` below top 20% with at least 8 sized items | `ADVISORY_WARN`; normal titles and 7 pt footnotes are not flagged |
| `missing_glyph_or_broken_tounicode_risk` | At least 2 PUA/CID signals or any U+FFFD in extracted page text | `ADVISORY_WARN`; CJK/Greek Unicode alone is never an error signal |
| `font_not_embedded` | `pdffonts` row has `emb=no` | `ADVISORY_WARN`; portability/substitution risk, not automatic rc=1 |

Warnings are capped at 200 detailed entries, while per-page counts retain all detections. Geometry/font warnings never change a successful build's `passed` flag. They direct visual review to exact pages/bboxes instead of replacing that review. PDF text extraction cannot prove semantic correctness, detect every `.notdef` rendering failure, or judge figure pixels; retain PNG inspection and source/material reconciliation.
