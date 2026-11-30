---
name: writing-latex-compiler
description: "Dual-mode academic LaTeX authoring, template adaptation, static auditing, root-cause repair, and reproducible compilation (写作13｜LaTeX 写作与编译). Supports both Mode A (from-scratch publication-grade LaTeX authoring from notes/Markdown/tables/formulas with anti-overflow booktabs/tabularx tables, amsmath/siunitx math, container-safe CJK preambles, and cross-ref/bib hygiene) and Mode B (existing single-file or multi-file .tex repair and compilation). Automatically discovers the master .tex file from --project-root (--tex optional), probes TeX/CJK fonts with % !TEX program precedence, runs journal-template-tolerant recursive static pre-flight checks (IEEEtran/ACM/Springer/RevTeX/ctexart), compiles in an isolated temp workspace with SHA-256 .aux/.bbl/.toc convergence, extracts root_cause vs cascade .log errors plus automatic suggested_cjk_font_replacement & auto_fix_hints, renders PNG previews via pdftoppm, and validates /app/output/result.json via verify_contract.py. Activate for LaTeX authoring, reformatting, debugging, compilation, or Harbor Writing-13 cases."
---

# Writing-13: LaTeX 出版级写作、自动诊断与可复现编译 (`writing-latex-compiler` V4)

## 1. 适用范围与双模式定位 / Dual-Mode Scope

- **何时触发 (Activate when)**：用户或 Harbor 案例要求：
  - **Mode A（从零写作 / 格式化迁移）**：基于研究笔记、Markdown、数据表、公式或目标期刊模板（`article`、`IEEEtran`、`acmart`、`llncs`、`revtex4-2`、`ctexart`），编写或重构单文件/多文件出版级 LaTeX 稿件与 `.bib` 并编译出干净 PDF。
  - **Mode B（排错修复 / 工程编译）**：修复已有单文件或子目录多文件 `.tex` 工程的编译报错、宏包冲突、缺字体、宽表溢出、未定义引用并完成多遍收敛编译与视觉巡检。
- **何时不触发 (Do NOT activate when)**：仅需纯 Markdown/纯文本文字润色且不涉及 LaTeX 源码或 PDF 编译的任务。

### 四大核心工程支柱 / Four Evaluation Pillars
1. **写得规范（Publication-Grade Authoring Playbook）**：无论单文件还是多文件，首版源码即满足抗溢出三线表、规范数学排版、容器安全中文导言区与交叉引用卫生，避免“先写崩再反复救火”。
2. **编译得通（Auto-Master Discovery, Container Resilience & SHA-256 Convergence）**：
   - `probe`、`static-audit`、`build` 的 `--tex` 均为**可选参数**；只需指定 `--project-root`，脚本即自动发现含 `\documentclass` + `\begin{document}` 的主文件（优先 `main.tex`/`paper.tex`/`manuscript.tex`，自动排除纯 `\input` 章节片段与 `subfiles` 子文件）。
   - 容器缺中文字体时，`build` / `parse-log` 自动调用 `fc-list :lang=zh` 并在报告中直接返回 `suggested_cjk_font_replacement` 与 `auto_fix_hints[]`。
   - 在隔离临时目录执行安全编译（不污染 `/input`），通过 `.aux`/`.bbl`/`.toc`/`.out` 的 **SHA-256 哈希稳定** + `.log` rerun 信号实现真正多遍收敛；即使存在告警或 Overfull，仍完整复制 `.pdf`、`.log` 并渲染 PNG 预览，同时报告 `max_overfull_pt` 与精确溢出源码行号（`overfull_locations`）。
3. **改得准（Journal-Template-Tolerant Static Audit & Root-Cause Isolation）**：
   - 严格区分阻塞性 `error`（环境失配、`cleveref` 早于 `hyperref`、`xeCJK`/`ctex` 混用 `inputenc`、缺失 `\includegraphics`、`tabular` 列数溢出、数学定界符失衡、重复 `\label`）与非阻塞 `warning`（样式建议、模板内置包选项提示），兼容 `IEEEtran`、`acmart`、`llncs`、`revtex4-2`、`ctexart`、自定义 `\newcolumntype` 及内联 `\bibitem`，零误报阻断。
   - `.log` 解析分离 `root_cause_errors[]` 与 `cascade_errors[]`，并过滤无害 BibLaTeX 噪音。
4. **交得可复现（Editable Source + Visual PNG Check + Contract Gate）**：
   - 交付干净可编辑 `.tex`/`.bib`、收敛 `.pdf`、`.log`、逐页 PNG 预览图，并在 `/app/output/result.json` 中记录完整构建溯源后通过 `verify_contract.py` 校验。

---

## 2. 出版级 LaTeX 写作手册 / Publication-Grade Authoring Playbook (Mode A & B)

> 详细代码配方与期刊适配要点见 `references/latex_diagnostics_and_recipes.md`。

1. **抗溢出三线表（Anti-Overflow Tables）**：
   - 始终使用 `booktabs`（`\toprule` / `\midrule` / `\bottomrule`，禁竖线 `|`）。
   - 多列表格优先使用 `tabularx{\linewidth}{l X c}`；宽数据表外包 `\resizebox{\linewidth}{!}{...}` 或局部 `\small\setlength{\tabcolsep}{4pt}`，杜绝 `Overfull \hbox > 5pt`。
2. **规范数学与物理量（Clean Math & Units）**：
   - 多行公式使用 `amsmath` 的 `align` / `split` / `cases`（禁用过时的 `eqnarray` 与 `$$...$$`）；行内长公式适时断行。
   - 物理量与单位优先使用 `siunitx`（`\SI{6}{s}` / `\qty{6000}{ms}`）或正体 `\mathrm{...}`（如 `6\,\mathrm{s}`、`\mathrm{max}`），绝不把多字母英文单词或单位直接裸写在数学斜体中。
3. **容器安全中英双语导言区（Safe Chinese / Bilingual Preamble）**：
   - 先运行 `probe` 查看 `cjk_fonts.samples`。中文稿优先使用 `\documentclass[UTF8]{ctexart}`（默认适配 TeX Live 内置 Fandol 字体），或使用 `xeCJK` + `\setCJKmainfont{<probe确认已安装字体>}`（如 `Noto Serif CJK SC`、`FandolSong`）。
   - **XeLaTeX / LuaLaTeX 下严禁加载 `inputenc`**（亦应避免 `fontenc`）；顶部可写 `% !TEX program = xelatex` 锁定引擎。
4. **交叉引用与参考文献卫生（Cross-Ref & Bib Hygiene）**：
   - `\label{tab:...}` / `\label{fig:...}` 必须紧跟在 `\caption{...}` **之后**（绝不能放在 `\caption` 之前）。
   - 宏包顺序：`amsmath`/`graphicx`/`booktabs`/`tabularx`/`float`/`natbib`/`biblatex` -> `hyperref` -> `cleveref`（`cleveref` 必须晚于 `hyperref`）。
   - 每条 `\cite{key}` 必须与 `.bib` 条目或 `\bibitem{key}` 精确大小写匹配。

---

## 3. Harbor 契约优先工作流 / Contract-First Runtime Rules

1. **先读真实契约与输入**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）及 `/input/` 全部材料，确认是 **Mode A（新建/转换）** 还是 **Mode B（修复/编译）**，以及 `output_contract` 要求的交付文件名与字段。
2. **读现场核对卡与配方表**：阅读 `references/field_checklist.md` 与 `references/latex_diagnostics_and_recipes.md`。
3. **工作区与交付路径**：
   - 统一在 `/app/work/project/` 中搭建或复制工程副本（保留 `/input/` 只读不被污染）。
   - 最终产物按 `output_contract` 写入 `/app/output/`：可编辑 `.tex`/`.bib` 源码、`<main>.pdf`、`<main>.log`、视觉预览 `/app/output/previews/page-*.png` 以及 `/app/output/result.json`（含精确 `case_id`、全部 `output_contract` 字段、诚实 `status`、`sources`、`uncertainty`、`change_records`、`build_provenance`）。
4. **预算纪律（64 次模型请求 / 900 秒 / 16,384 tokens）**：
   - **Mode A**：先运行 `probe` 查容器工具与中文字体 -> 按 Playbook 一次写出干净 `/app/work/project/main.tex`（或题目指定文件名）-> `static-audit` -> `build` -> 视觉与语义核对 -> `verify_contract.py`。
   - **Mode B**：先复制 `/input/` 至 `/app/work/project/` -> `probe` + `static-audit`（均无需硬编码主文件名）-> 单轮消除静态错误 -> `build` -> 按 `root_cause_errors` / `auto_fix_hints` 精准修复 -> `verify_contract.py`。

---

## 4. 端到端执行 SOP / End-to-End Execution Pipeline

> 以下所有命令与 `scripts/latex_build_and_audit.py` 及 `scripts/verify_contract.py` 的真实 CLI 参数 100% 一致；`--tex` 均可省略，由 `--project-root` 自动发现主 `.tex` 文件（单文件场景亦可直接传 `--tex /app/work/project/main.tex`）。

### Step 1: 探测编译环境、中文字体与自动主文件发现 (`probe`)
```bash
# Mode A 起草前可先仅探测容器工具与中文字体（无需已有 .tex）：
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --out /app/work/probe.json

# 工程就绪后（单文件或子目录多文件均可），自动发现主 .tex 并推荐引擎与 bib 后端：
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project \
  --out /app/work/probe.json
```
核查 `discovered_main_tex`、`cjk_fonts.samples`、`recommended_engine`、`recommended_bib` 与 `included_files`。

### Step 2: 跨文件静态预检 (`static-audit`)
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project \
  --out /app/work/static_audit.json
```
优先一次性修复全部 `severity: "error"` 项（环境失配、`cleveref`/`hyperref` 顺序、`xeCJK`+`inputenc` 冲突、缺失图片、`tabular` 列溢出、数学定界符失衡、重复 `\label`），同时审视 `warnings[]` 中的引用与样式提示。

### Step 3: 隔离多遍 SHA-256 收敛编译、字体修复提示与 PNG 渲染 (`build`)
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --project-root /app/work/project \
  --out-dir /app/output \
  --preview-dir /app/output/previews \
  --engine auto \
  --bib auto \
  --max-passes 6 \
  --timeout 180 \
  --pass-timeout 90 \
  --report /app/work/build_report.json
```
核查 `build_report.json`：
- 若失败，先看 `diagnostics.root_cause_errors[]`（忽略下游 `cascade_errors[]`）与 `auto_fix_hints[]`。
- 若出现 `suggested_cjk_font_replacement`，按其中 `latex_snippet` 替换为容器已安装中文字体后重新 `build`。
- 若 `pdf_created: true` 且 `max_overfull_pt > 5.0`，按 `overfull_locations[]` 定位精确源码行，改用 `tabularx` / `\resizebox` / `align` 消除溢出。

### Step 4: 独立 `.log`/`.blg` 根因解析（按需 `parse-log`）
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log \
  --out /app/work/log_diag.json
```

### Step 5: 视觉巡检、语义复核与契约验收 (`verify_contract.py`)
1. 检查渲染图 `/app/output/previews/page-*.png` 与 `references/field_checklist.md`：确认无宽表裁切、无中文缺字、无 `[?]`/`??`、公式数值与原始底稿完全一致。
2. 将最终可编辑 `.tex`/`.bib` 同步至 `/app/output/`，并生成诚实的 `/app/output/result.json`。
3. 执行递归契约校验（最终交付前必须通过）：
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 5. 异常与降级处理 / Edge-Case Handling

- **容器缺少 TeX 编译器或特定 `.cls`/`.sty`**：`build` 返回 `status: "compiler_unavailable"` 或在 `auto_fix_hints[]` 标明缺失文件。绝不伪造编译通过；若允许回退标准模板（如 `article`/`ctexart`）则按提示替换并在 `change_records` 披露，否则如实标记 `status: "partial"` 或 `"unverifiable"` 并交付已通过 `static-audit` 的干净可编辑源码。
- **XeLaTeX 缺少中文字体**：直接采纳 `suggested_cjk_font_replacement.latex_snippet`（或 `\documentclass[fontset=fandol]{ctexart}`），并在 `change_records` 记录字体替换。
- **缺少 `pdftoppm`**：`build_report.json` 记录 `preview_status: "pdftoppm_unavailable"`，如实写入 `uncertainty`。

---

## 6. 随附资源 / Bundled Resources

- `scripts/latex_build_and_audit.py`：零依赖 Python 3 工程脚本（自动主文件发现 + `probe` / `static-audit` / `parse-log` / `build` / `--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（双模式写作/排错、容器字体、aux 收敛与视觉语义巡检）。
- `references/latex_diagnostics_and_recipes.md`：出版级写作代码配方（抗溢出表、数学、中英导言区、引用卫生）与根因/级联日志对照表。
- `examples/minimal_example.md`：双模式合成最小调用示例（**示例 — 非正式评测答案**）。
- `README.md`：架构说明、依赖与自检指南。
