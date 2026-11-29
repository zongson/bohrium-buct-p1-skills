# Writing-13: `writing-latex-compiler` (V3)

学术 LaTeX 写作、跨文件静态预检、根因日志诊断与隔离多遍 SHA-256 收敛编译 Skill（面向 Harbor 评测与科研日常 LaTeX 工程维护）。

## 核心能力与开源方法综合

综合参考 `James-Yu/LaTeX-Workshop`（文件栈 `.log`/`.blg` 解析与魔术注释优先级）、`WGUNDERWOOD/tex-fmt`、`chktex` 及 `bahayonghang/academic-writing-skills`（多文件溯源与视觉预览门禁），并在 V3 中强化为单脚本零依赖闭环：

1. **环境与字体精准探测 (`probe`)**：检测 `latexmk` / `xelatex` / `pdflatex` / `lualatex` / `bibtex` / `biber` / `chktex` / `pdftoppm` / `gs` / `fc-list` 的实际路径与版本，识别可用中文字体，并按 `% !TEX program` > `xeCJK`/`ctex`/`fontspec` > CJK 正文的权威优先级推荐引擎。
2. **跨子文件深度静态审计 (`static-audit`)**：递归展开 `\input`/`\include`/`\subfile`，带精确 `file:line` 拦截宏包加载顺序与互斥冲突（`cleveref` 晚于 `hyperref`、`float` 早于 `hyperref`、`xeCJK`/`ctex` 禁用 `inputenc`、冲突重复 `\usepackage`）、环境失配、重复 `\label`、未解析 `\ref`/`\cite`、缺失 `\includegraphics`、`tabular`/`tabularx` 列数溢出以及数学定界符失衡（`$`、`\[...\]`、`\left`/`\right`）。
3. **隔离式子目录安全构建与真实 SHA-256 收敛 (`build`)**：复制完整工程根目录至隔离临时目录（不污染 `/input`），支持 `chapters/main.tex` 等子目录入口并通过 `TEXINPUTS`/`BIBINPUTS` 保持相对路径解析；强制 `--timeout` 截止时间，基于 `.aux`/`.bbl`/`.toc`/`.lof`/`.lot`/`.out` 的 SHA-256 哈希稳定性与 `.log` rerun 信号执行真实多遍收敛；输出源码/PDF SHA-256、页数并调用 `pdftoppm -r 150 -png` 渲染视觉巡检图。
4. **根因 vs 级联错误分离 (`parse-log`)**：区分首个真实 `root_cause` 与后续 `cascade` 症状，静默无害 BibLaTeX 可选配置噪音，按溢出 pt 降序报告 `Overfull \hbox`、未定义引用与缺字告警。
5. **契约自动化验收 (`verify_contract.py`)**：递归校验 `/app/output/result.json` 的 `case_id` 精确类型/值及 `output_contract` 字段结构。

## 环境与依赖

- **Python 脚本依赖**：Python 3.9+ 标准库（零第三方 `pip` 依赖）。
- **可选系统工具**（容器内按可用性自动探测与降级）：TeX Live / MiKTeX（`xelatex` / `pdflatex` / `lualatex` / `bibtex` / `biber`）、`pdftoppm`（`poppler-utils`）、`fc-list`（`fontconfig`）、`chktex`。

## 目录结构

- `SKILL.md`：Agent 执行入口规范与端到端 SOP
- `scripts/latex_build_and_audit.py`：核心 CLI（`probe` / `static-audit` / `parse-log` / `build` / `--self-test`）
- `scripts/verify_contract.py`：Harbor `output_contract` 递归校验器
- `references/field_checklist.md`：边界现场核对卡（子目录主文件、aux 收敛、视觉与语义检查）
- `references/latex_diagnostics_and_recipes.md`：宏包顺序黄金法则、日志根因表与编译配方
- `examples/minimal_example.md`：合成最小调用示例（示例 — 非正式评测答案）

## 快速自检

```bash
python3 -B scripts/latex_build_and_audit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

两项自检均无需本机安装 TeX Live 即可独立运行并通过。
