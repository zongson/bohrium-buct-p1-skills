# LaTeX 编译与交付速查清单

## 1. 复现必录字段

- **环境**：`xelatex`/`pdflatex` 版本、`bibtex`/`biber` 与 `pdftoppm`/`PyMuPDF` 状态。
- **结构**：主/子 `.tex`、`.bib`/`.cls`/`.sty` 与图清单。
- **构建**：命令（含 `-interaction=nonstopmode -file-line-error`）、轮次与退出码。
- **产物**：可编辑 `.tex`、`.pdf`、PNG 预览（或跳过原因）及无 `??` 确认。

## 2. 常见报错根因

- **未闭合环境/括号**：按 `inspect` 环境栈配对 `\begin`/`\end` 与 `{`/`}`。
- **Undefined control sequence**：核拼写或补 `amsmath`/`graphicx`/`booktabs`。
- **Missing `$` / Extra alignment tab**：转义 `_`/`%`/`&`/`#`，核列数与 `&`。
- **Reference/Citation undefined**：核 `.bib` 键，`\label` 放 `\caption` 后，跑满多遍。
- **中文或字体错**：中文/`xeCJK`/`ctex`/`fontspec` 用 `xelatex`，缺字体切可用字体。

## 3. 公式与三线表

- **公式**：多行用 `align`/`split` 对齐；变量斜体、单位/算符正体，符号一致。
- **三线表**：用 `booktabs` 禁竖线；宽表用 `tabularx`/`p{}`/`\tabcolsep`/`\small`，勿盲目 `\resizebox`。
- **浮动体**：表题在上、图题在下，`\label` 紧跟 `\caption`。

## 4. 缺依赖与缺口边界

- **缺宏包/字体**：不伪造安装；换等效标准宏包或可用字体并留痕。
- **缺 `.cls`**：用标准类保编译，将缺失模板列为人工确认项。
- **材料不足/冲突**：禁补造 `/input/` 外数据或文献，记入 `uncertainty`。
