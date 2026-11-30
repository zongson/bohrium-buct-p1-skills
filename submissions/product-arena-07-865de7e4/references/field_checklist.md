# 边界现场核对卡 — Writing-13 V4（双模式写作/排错、自动主文件发现、容器字体与视觉巡检）

- **典型陷阱（虚构示意）**：
  1. 从零写 LaTeX 时直接用死板 `tabular` 导致宽表严重溢出页边，或把 `\label` 写在 `\caption` 前导致引用编号错乱，或在 XeLaTeX 中误加 `\usepackage[utf8]{inputenc}`。
  2. 容器内未安装 Windows/macOS 专有中文字体（如 `SimSun`、`STSong`），导致 XeLaTeX 报 `Package fontspec Error: The font ... cannot be found`。
  3. 工程主文件命名各异（`main.tex`、`paper.tex`、`manuscript.tex` 或位于子目录），或使用 `IEEEtran`/`acmart`/`revtex4-2` 等期刊模板自定义 `\newcolumntype` 与内联 `\bibitem`。
  4. 编译退出码为 0 但只编了一遍留下 `[?]`/`??`，或正文公式/表格数值与原始输入材料不符。
- **脚本自动处理（`scripts/latex_build_and_audit.py` V4）**：
  1. **自动主文件发现**：`probe`、`static-audit`、`build` 的 `--tex` 均可选；传入 `--project-root` 即可自动定位含 `\documentclass` + `\begin{document}` 的主文件（自动排除纯 `\input` 章节片段与 `subfiles` 子文件）。
  2. **期刊模板容错静态审计 (`static-audit`)**：严格拦截 `error`（环境失配、`cleveref` 早于 `hyperref`、`xeCJK`/`ctex` 混用 `inputenc`、缺图、`tabular` 列溢出、数学定界符失衡、重复 `\label`），同时兼容 `IEEEtran`/`acmart`/`llncs`/`revtex4-2`/`ctexart`、自定义 `\newcolumntype`、表内嵌套 `cases`/`matrix` 与内联 `\bibitem`。
  3. **容器韧性构建 (`build`)**：隔离临时目录多遍 SHA-256 收敛编译；遇缺字体自动查 `fc-list :lang=zh` 输出 `suggested_cjk_font_replacement` 与 `auto_fix_hints[]`；即使有告警或 Overfull 仍完整导出 `.pdf`、`.log`、PNG 预览及 `max_overfull_pt` + `overfull_locations[]`。
- **Agent 必须执行的视觉、语义与契约裁定**：
  1. 查看渲染 PNG 并对照 `max_overfull_pt` 与 `overfull_locations[]` 确认无宽表裁切、无公式溢出、无中文缺字。
  2. 编译返回 0 不等于语义正确，须逐项核对公式符号、表格数值、单位与原始输入完全一致。
  3. 最终交付前运行 `scripts/verify_contract.py /input/case.json /app/output/result.json` 校验契约。
