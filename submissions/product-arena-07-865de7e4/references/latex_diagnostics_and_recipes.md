# Publication-Grade LaTeX Authoring Recipes, Load-Order Rules & Diagnostics (`writing-latex-compiler` V4)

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
