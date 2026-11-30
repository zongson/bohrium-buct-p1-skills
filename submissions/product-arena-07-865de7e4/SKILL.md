---
name: writing-latex-compiler
description: "Dual-mode academic LaTeX authoring and repair (写作13): from-scratch publication-grade writing or existing-project debugging; optional --tex with automatic master discovery, journal-tolerant static audit, isolated multi-pass SHA-256 convergence, root-cause log diagnostics, CJK font hints, PNG previews, and V5 non-multimodal PDF bbox/font-size/missing-glyph/font-embedding audit. Activate for LaTeX writing, template migration, compilation, layout verification, or Harbor Writing-13."
---

# Writing-13｜LaTeX 写作与可复现编译 (`writing-latex-compiler` V5)

## 1. 路由与不可违背规则

| 模式 | 适用输入 | 目标 |
|---|---|---|
| Mode A：从零写作/迁移 | 笔记、Markdown、表格、公式、目标模板 | 生成可编辑 `.tex`/`.bib`，再静态审计、编译和 PDF 审计 |
| Mode B：已有工程排错 | 单文件或多文件 `.tex` 工程 | 保留模板与事实，修根因并完成多遍收敛与布局核验 |

- 先读 `/input/case.json`、`task.md` 和全部真实材料；严格保持 `case_id` 与 `output_contract`，不得补造科学事实、编译状态或评测结果。
- 在 `/app/work/project/` 编辑副本，不污染 `/input/`；尽早写出可编辑源码与诚实 `result.json` 检查点。
- `probe`、`static-audit`、`build` 的 `--tex` 均可省略；用 `--project-root` 自动发现含 `\documentclass` 与 `\begin{document}` 的主文件。
- 写作细则、期刊模板兼容和日志配方见 `references/latex_diagnostics_and_recipes.md`；现场核查见 `references/field_checklist.md`。
- **两级严重度**：客观语法/环境/资源硬错才为 `error`、rc=1；布局启发式、缺字风险、未嵌入字体与样式建议均为 `ADVISORY_WARN`/`warning`，默认 rc=0。
- 缺 TeX、`fitz`、Poppler 或字体工具时诚实降级并写入 `uncertainty`；绝不声称未执行的检查已通过。

## 2. 写作与修复的最小质量标准

1. 表格优先 `booktabs` + `tabularx{\linewidth}{...}`；必要时报表内 `\small`、缩短表头或安全缩放，不用竖线掩盖列宽问题。
2. 数学用 `amsmath` 的 `align`/`split`/`cases`，单位用 `siunitx` 或正体；避免 `eqnarray`、裸 `$$` 与不断行的长公式。
3. 中文优先容器可用 `ctexart`/`xeCJK`；字体必须来自 `probe` 实测，XeLaTeX/LuaLaTeX 不混用 `inputenc`。
4. `\label` 紧跟 `\caption` 之后；`cleveref` 在 `hyperref` 后；引用键与 `.bib`/`\bibitem` 精确匹配。
5. 修复时先处理 `root_cause_errors[]`，不要追逐 `cascade_errors[]`；每轮保留变更记录并复核数值、符号和来源。

## 3. 端到端 SOP（64 请求 / 900 秒）

### Step 1：环境、字体与主文件探测

Mode A 起草前可无工程运行 `probe --out ...`；工程就绪后：

```bash
python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project \
  --out /app/work/probe.json
```

核查 `discovered_main_tex`、`recommended_engine`、`recommended_bib`、`cjk_fonts.samples`、`included_files` 和 PDF 工具可用性。

### Step 2：递归静态预检

```bash
python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project \
  --out /app/work/static_audit.json
```

一次修复全部客观 `error`（环境失配、宏包冲突、缺文件/图、重复标签、列数溢出、数学定界符失配）；引用与样式提示保持非阻塞。

### Step 3：隔离多遍收敛编译 + 自动 PDF 审计

```bash
python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --project-root /app/work/project \
  --out-dir /app/output \
  --preview-dir /app/output/previews \
  --engine auto --bib auto \
  --max-passes 6 --timeout 180 --pass-timeout 90 \
  --report /app/work/build_report.json
```

- 以 `.aux`/`.bbl`/`.toc`/`.out` SHA-256 稳定且无 rerun 信号判定收敛；不能用一次 rc=0 代替收敛。
- PDF 生成后自动执行几何/字体审计并写 `/app/output/pdf_layout_audit.json`，同时嵌入 `build_report.pdf_layout_audit`。
- 若失败，先看 `root_cause_errors[]`、`auto_fix_hints[]` 和 `suggested_cjk_font_replacement`；不得伪造 PDF 或收敛状态。

### Step 4：独立 PDF 与日志复核

```bash
python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py pdf-audit \
  --pdf /app/output/main.pdf \
  --out /app/work/pdf_layout_audit.json

python3 -B /skills/weekly-skill/scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log \
  --out /app/work/log_diag.json
```

`pdf-audit` 检查逐页文本 bbox 溢出、极端字号、PUA/CID/U+FFFD 缺字风险及 `pdffonts` 未嵌入字体。缺 `fitz` 时回退 `pdftotext -bbox-layout`（无字号指标）；缺 `pdffonts` 时字体嵌入项标 `unavailable`。

### Step 5：视觉/语义复核与契约终检

1. 对照 `pdf_layout_audit`、Overfull 位置和 PNG 检查裁切、缺字、图题与引用；几何候选不是自动改稿依据。
2. 核对公式、表格数值与原始底稿；交付可编辑 `.tex`/`.bib`、PDF、日志、审计 JSON 和可用时的 PNG。
3. `result.json` 写入真实 `status`、`sources`、`uncertainty`、`change_records`、`build_provenance`；启发式警告不必清零。

```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 4. 异常与资源

- `compiler_unavailable`、超时、缺 `.cls`/`.sty`、无可读 PDF 是真实失败或部分完成；按证据标 `partial`/`unverifiable`，不阻塞已可交付的诚实源码。
- 无 `pdftoppm` 时 `preview_status: "pdftoppm_unavailable"`；无 PDF 后端时 `pdf_layout_audit.status: "partial"`，这些能力缺口不制造布局通过结论。
- `scripts/latex_build_and_audit.py`：`probe`/`static-audit`/`build`/`parse-log`/`pdf-audit`/`--self-test`，仅标准库，外部工具均可选。
- `scripts/verify_contract.py`：递归契约校验与 `--self-test`。
- `references/`、`README.md`、`examples/minimal_example.md`：细节配方、核对卡、依赖/限制和一致的最小合成示例。
