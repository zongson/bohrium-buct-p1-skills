# 边界现场核对卡 — Writing-13（子目录主文件、SHA-256 收敛与视觉巡检）

- **典型陷阱（虚构示意）**：
  1. 主文件位于子目录（如 `chapters/main.tex` 或 `src/paper.tex`），直接在其所在目录编译丢失根目录的 `.bib`/图片或污染原始 `/input` 目录。
  2. 只编译一遍留下 `[?]` / `??` 交叉引用与未更新目录；或 BibLaTeX 检索 `biblatex.cfg` 等可选配置产生无害日志噪音干扰排错。
  3. 编译退出码为 0，但宽表在 PDF 中严重溢出页边、公式断行异常、或存在语义错误（如正文把半径误写为直径）。
- **脚本自动处理（`scripts/latex_build_and_audit.py`）**：
  1. `probe` 探测 `xelatex`/`pdflatex`/`lualatex`/`bibtex`/`biber`/`chktex`/`pdftoppm`/`gs`/`fc-list` 路径与可用中文字体，并按 `% !TEX program` > `xeCJK`/`ctex`/`fontspec` > CJK 正文优先级给出推荐引擎。
  2. `static-audit` 递归跟踪 `\input`/`\include`/`\subfile`，按精确 `file:line` 拦截宏包顺序冲突（`cleveref` 晚于 `hyperref`、`float` 早于 `hyperref`、`xeCJK`/`ctex` 禁用 `inputenc`、冲突重复 `\usepackage`）、环境失配、重复 `\label`、未解析 `\ref`/`\cite`、缺失 `\includegraphics`、`tabular`/`tabularx` 列数溢出以及 `$`/`\[...\]`/`\left`/`\right` 数学定界符失衡。
  3. `build` 将完整工程根目录复制到隔离临时目录，保留子目录相对路径并注入 `TEXINPUTS`/`BIBINPUTS`，强制 `--timeout` 截止时间，基于 `.aux`/`.bbl`/`.toc`/`.lof`/`.lot`/`.out` 的 SHA-256 哈希稳定 + `.log` rerun 信号完成真实多遍收敛；自动分离 `root_cause` 与 `cascade` 错误、过滤 BibLaTeX 可选配置噪音，输出源码/PDF SHA-256、页数并调用 `pdftoppm -r 150 -png` 渲染预览图。
- **Agent 必须执行的视觉、语义与契约裁定**：
  1. 打开渲染 PNG 并对照 `Overfull \hbox`（pt 溢出量）检查宽表裁切、公式断行、图题位置与中文缺字。
  2. 语义正确性不能靠编译返回 0 替代，须对照原始底稿/数据逐项核验公式符号、表内数值与模板必填项。
  3. 最终交付前运行 `scripts/verify_contract.py /input/case.json /app/output/result.json` 校验契约。
