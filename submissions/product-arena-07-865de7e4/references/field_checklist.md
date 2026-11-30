# 边界现场核对卡 — Writing-13 V5（双模式、自动主文件、多遍收敛与 PDF 几何/字体审计）

- **典型陷阱（虚构示意）**：
  1. 从零写 LaTeX 时直接用死板 `tabular` 导致宽表严重溢出页边，或把 `\label` 写在 `\caption` 前导致引用编号错乱，或在 XeLaTeX 中误加 `\usepackage[utf8]{inputenc}`。
  2. 容器内未安装 Windows/macOS 专有中文字体（如 `SimSun`、`STSong`），导致 XeLaTeX 报 `Package fontspec Error: The font ... cannot be found`。
  3. 工程主文件命名各异（`main.tex`、`paper.tex`、`manuscript.tex` 或位于子目录），或使用 `IEEEtran`/`acmart`/`revtex4-2` 等期刊模板自定义 `\newcolumntype` 与内联 `\bibitem`。
  4. 编译退出码为 0 但只编了一遍留下 `[?]`/`??`，或正文公式/表格数值与原始输入材料不符。
- **脚本自动处理（`scripts/latex_build_and_audit.py` V5）**：
  1. **自动主文件发现**：`probe`、`static-audit`、`build` 的 `--tex` 均可选；传入 `--project-root` 即可自动定位含 `\documentclass` + `\begin{document}` 的主文件（自动排除纯 `\input` 章节片段与 `subfiles` 子文件）。
  2. **期刊模板容错静态审计 (`static-audit`)**：严格拦截 `error`（环境失配、`cleveref` 早于 `hyperref`、`xeCJK`/`ctex` 混用 `inputenc`、缺图、`tabular` 列溢出、数学定界符失衡、重复 `\label`），同时兼容 `IEEEtran`/`acmart`/`llncs`/`revtex4-2`/`ctexart`、自定义 `\newcolumntype`、表内嵌套 `cases`/`matrix` 与内联 `\bibitem`。
  3. **容器韧性构建 (`build`)**：隔离临时目录多遍 SHA-256 收敛编译；遇缺字体自动查 `fc-list :lang=zh` 输出 `suggested_cjk_font_replacement` 与 `auto_fix_hints[]`；即使有告警或 Overfull 仍完整导出 `.pdf`、`.log`、PNG 预览及 `max_overfull_pt` + `overfull_locations[]`。
  4. **V5 真实 PDF 审计 (`pdf-audit`，且 `build` 自动调用)**：检查逐页文本 bbox 超页、畸形 bbox、保守极端字号、PUA/CID/U+FFFD 缺字风险和 `pdffonts` 未嵌入字体；输出 `pdf_layout_audit.json`。缺 `fitz` 回退 `pdftotext -bbox-layout`，缺工具则 `partial/unavailable`，不伪造通过。
  5. **两级严重度**：只有客观硬错 rc=1；上述几何、缺字风险和 `emb=no` 均为 `ADVISORY_WARN`，默认 rc=0，避免为追求零警告而破坏正确稿件。
- **Agent 必须执行的视觉、语义与契约裁定**：
  1. 先按 `pdf_layout_audit.json` 的页码/bbox/字体名定位，再查看渲染 PNG 并对照 `max_overfull_pt` 与 `overfull_locations[]` 确认宽表裁切、公式溢出和中文缺字；几何风险不是自动改稿命令。
  2. 编译返回 0 不等于语义正确，须逐项核对公式符号、表格数值、单位与原始输入完全一致。
  3. 最终交付前运行 `scripts/verify_contract.py /input/case.json /app/output/result.json` 校验契约。
