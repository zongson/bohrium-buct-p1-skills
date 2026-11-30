# Writing-13: `writing-latex-compiler` (V4)

双模式学术 LaTeX 出版级写作、自动主文件发现、期刊模板容错静态审计、容器韧性排错与隔离多遍 SHA-256 收敛编译 Skill（面向 Harbor 评测与科研日常 LaTeX 写作/维护）。

## 核心能力与 V4 升级亮点

综合参考 `James-Yu/LaTeX-Workshop`（文件栈 `.log`/`.blg` 解析与魔术注释优先级）、`WGUNDERWOOD/tex-fmt`、`chktex` 及 `bahayonghang/academic-writing-skills`（多文件溯源与视觉预览门禁），在 V4 中重构为**写作 + 编译双模式**零第三方依赖工程闭环：

1. **双模式覆盖（Mode A 从零出版级写作 + Mode B 已有工程排错编译）**：
   - `SKILL.md` 与 `references/latex_diagnostics_and_recipes.md` 内置出版级写作手册：抗溢出三线表（`booktabs` + `tabularx` / `\resizebox`）、规范数学与单位（`amsmath` + `siunitx`）、容器安全中英导言区（`ctexart` / `xeCJK` 禁 `inputenc`）及交叉引用/参考文献卫生。
2. **自动主 `.tex` 发现（`--tex` 全程可选）**：
   - `probe`、`static-audit`、`build` 均支持仅传 `--project-root` 自动定位含 `\documentclass` + `\begin{document}` 的主文件（优先 `main.tex`/`paper.tex`/`manuscript.tex`，自动排除纯 `\input` 章节片段与 `subfiles` 子文件），单文件与子目录工程无缝通用。
3. **容器字体/宏包韧性与自动修复提示 (`auto_fix_hints` & `suggested_cjk_font_replacement`)**：
   - 遇 XeLaTeX/fontspec 缺失中文字体时，自动查询 `fc-list :lang=zh` 并在 JSON 报告中给出推荐已安装字体与 `\setCJKmainfont{...}` 替换代码；遇宽表溢出自动报告 `max_overfull_pt` 与精确溢出源码行号（`overfull_locations[]`），且即使含告警仍完整保留 `.pdf`、`.log` 与 PNG 预览图。
4. **期刊模板容错静态审计 (`static-audit`)**：
   - 严格区分阻塞性 `error`（环境失配、`cleveref` 早于 `hyperref`、`xeCJK`+`inputenc`、缺图、`tabular` 列溢出、数学定界符失衡、重复 `\label`）与非阻塞 `warning`，兼容 `IEEEtran`、`acmart`、`llncs`、`revtex4-2`、`ctexart`、自定义 `\newcolumntype`、表内嵌套数学环境与内联 `\bibitem`。
5. **隔离多遍 SHA-256 收敛编译 + 契约验收 (`build` & `verify_contract.py`)**：
   - 在隔离临时目录安全构建（`-no-shell-escape`），基于 `.aux`/`.bbl`/`.toc`/`.out` 的 SHA-256 哈希稳定完成多遍收敛并渲染 PNG 预览，交付前通过 `verify_contract.py` 递归校验 `/app/output/result.json`。

## 环境与依赖

- **Python 脚本依赖**：Python 3.9+ 标准库（零第三方 `pip` 依赖）。
- **可选系统工具**（容器内按可用性自动探测与降级）：TeX Live / MiKTeX（`xelatex` / `pdflatex` / `lualatex` / `bibtex` / `biber`）、`pdftoppm`（`poppler-utils`）、`fc-list`（`fontconfig`）、`chktex`。

## 目录结构

- `SKILL.md`：双模式 Agent 执行入口规范、出版级写作手册与端到端 SOP
- `scripts/latex_build_and_audit.py`：核心 CLI（自动主文件发现 + `probe` / `static-audit` / `parse-log` / `build` / `--self-test`）
- `scripts/verify_contract.py`：Harbor `output_contract` 递归校验器
- `references/field_checklist.md`：边界现场核对卡
- `references/latex_diagnostics_and_recipes.md`：出版级写作配方、宏包顺序黄金法则与根因/级联日志对照表
- `examples/minimal_example.md`：合成最小调用示例（示例 — 非正式评测答案）

## 快速自检

```bash
python3 -B scripts/latex_build_and_audit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

两项自检均无需本机安装 TeX Live 即可独立运行并通过。
