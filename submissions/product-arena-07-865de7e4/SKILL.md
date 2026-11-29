---
name: writing-latex-compiler
description: "Author, repair, statically audit, and reproducibly compile academic LaTeX manuscripts (写作13｜LaTeX 写作与编译). Probes installed TeX/CJK/PDF tools with authoritative % !TEX program precedence over CJK/fontspec detection, runs recursive multi-file static pre-flight audits across \\input/\\include trees (package load-order & xeCJK+inputenc conflicts, environment/math-delimiter balance, duplicate \\label, unresolved \\ref/\\cite, missing \\includegraphics, tabular/tabularx column overflow), compiles in an isolated subdirectory-safe temporary workspace with hard --timeout and true .aux/.bbl/.toc SHA-256 convergence, isolates root_cause vs cascade .log errors with BibLaTeX noise suppression, renders PNG previews via pdftoppm for visual layout verification, and validates /app/output/result.json via verify_contract.py. Activate for LaTeX authoring, error repair, template adaptation, or Harbor Writing-13 cases."
---

# Writing-13: LaTeX 写作、静态审计与可复现编译 (`writing-latex-compiler` V3)

## 1. 适用范围与核心目标 / Purpose & Trigger Scope

- **何时触发 (Activate when)**：用户或 Harbor 案例要求撰写、修改、模板迁移、排错或可复现编译学术 LaTeX 工程（`.tex`、`.bib`、`.cls`/`.sty`、图表资源与子目录分章节工程）。
- **何时不触发 (Do NOT activate when)**：仅需纯 Markdown/纯文本润色且不涉及 LaTeX 源码结构或编译的任务。

### 四大核心工程支柱 / Four Evaluation Pillars
融合 `James-Yu/LaTeX-Workshop`（文件栈 `.log`/`.blg` 解析、魔术注释优先）、`WGUNDERWOOD/tex-fmt` / `chktex`（静态规范）、与 `bahayonghang/academic-writing-skills`（多文件溯源与视觉验收门禁）：

1. **编译得通（Root-Cause Compilation & True SHA-256 Convergence）**：
   - 先运行 `probe` 识别真实环境与推荐引擎（`% !TEX program` 严格优先于 `xeCJK`/`ctex`/`fontspec` 与中文字符探测），避免误用 `pdflatex` 编中文或因中文注释误切引擎。
   - 在**隔离临时目录**中完整复制工程根目录，支持子目录主文件（如 `chapters/main.tex`、`src/paper.tex`），通过 `TEXINPUTS`/`BIBINPUTS` 保护相对路径且绝不污染 `/input/`。
   - 追踪 `.aux`/`.bbl`/`.toc`/`.lof`/`.lot`/`.out`/`.bcf` 的 **SHA-256 哈希稳定性**与 `.log` rerun 信号，执行真正的多遍收敛编译；解析 `.log` 严格分离 **`root_cause`** 与 **`cascade`** 报错，并静默无害的 BibLaTeX 可选配置噪音。
2. **改得对（Recursive Static & Semantic Accuracy）**：
   - 递归跟踪 `\input`/`\include`/`\subfile`，在首次编译前拦截宏包顺序与互斥错误（`cleveref` 必须晚于 `hyperref`、`float` 必须早于 `hyperref`、`xeCJK`/`ctex` 禁止混用 `inputenc`、冲突重复 `\usepackage`）、环境失配、重复 `\label`、未解析 `\ref`/`\cite`、缺失 `\includegraphics`、`tabular`/`tabularx` 列数溢出与数学定界符失衡（`$`、`\[...\]`、`\left`/`\right`）。
   - 编译通过不等于语义正确：公式符号、数值、单位与模板必填项须对照原始输入材料逐项核验。
3. **交得可用（Editable Source + Visual PNG Inspection）**：
   - 交付结构清晰、可继续编辑的 `.tex`/`.bib` 源码、编译生成的 `.pdf`，以及 `pdftoppm -r 150 -png` 渲染的逐页预览图。
   - 必须结合渲染 PNG 与 `Overfull \hbox`（含 pt 溢出量）检查宽表裁切、公式断行、图题位置与缺字问题。
4. **复现得了（Cryptographic Build Provenance & Contract Verification）**：
   - 在 `/app/output/result.json` 中记录完整构建溯源（引擎及版本、参考文献后端、执行命令与轮次、`pass_history`、收敛状态、`source_sha256`、`pdf_sha256`、页数、渲染预览列表与修改记录），并在交付前用 `verify_contract.py` 递归校验 `output_contract` 与 `case_id`。

---

## 2. Harbor 契约优先工作流 / Contract-First Runtime Rules

1. **先读真实契约与输入**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）以及 `/input/` 下所有 `.tex`/`.bib`/`.cls`/`.sty`/图片与数据说明；绝不凭标签猜测内容。
2. **读边界核对卡与诊断表**：开始修改前阅读 `references/field_checklist.md`（子目录主文件、aux 收敛与视觉巡检陷阱）和 `references/latex_diagnostics_and_recipes.md`。
3. **工作区与交付路径**：
   - 在 `/app/work/project/` 下复制并编辑工程副本，保留 `/input/` 只读不被污染。
   - 所有最终产物写入 `/app/output/`：
     - 可编辑源码（主 `.tex` 及修改后的子文件、`.bib`）
     - 编译产物 `<main>.pdf` 与 `<main>.log`
     - 视觉巡检图 `/app/output/previews/page-*.png`
     - `/app/output/result.json`（含精确 `case_id`、全部 `output_contract` 字段、诚实 `status`：`completed` | `partial` | `unverifiable` | `refused`、`sources`、`uncertainty`、`change_records`、`build_provenance`）。
4. **预算纪律（64 次模型请求 / 900 秒 / 16,384 tokens）**：
   - 第 1 步即运行 `probe` + `static-audit`，单轮消除静态与顺序类错误。
   - 在消耗约 40% 预算前写出一次可复核的中间 checkpoint（已修复源码 + 诚实 `result.json`），随后完成多遍收敛、PNG 视觉复核与最终契约校验。

---

## 3. 端到端执行 SOP / End-to-End Execution Pipeline

> 以下所有命令与 `scripts/latex_build_and_audit.py` 及 `scripts/verify_contract.py` 的真实 CLI 参数 100% 一致。

### Step 1: 探测编译环境、字体与推荐引擎 (`probe`)
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --tex /app/work/project/chapters/main.tex \
  --project-root /app/work/project \
  --out /app/work/probe.json
```
输出 `tool_paths`、`tool_versions`、`cjk_fonts`（`fc-list :lang=zh`）、`recommended_engine`、`engine_reason`、`recommended_bib` 及递归发现的 `included_files`。若主文件就在根目录，可省略 `--project-root`。

### Step 2: 跨子文件静态预检 (`static-audit`)
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --tex /app/work/project/chapters/main.tex \
  --project-root /app/work/project \
  --out /app/work/static_audit.json
```
返回 `passed`、`errors[]`、`warnings[]` 及带精确 `file:line` 与 `category` 的 `issues[]`。优先一次性修复所有 `severity: "error"` 项（宏包顺序、互斥冲突、环境失配、重复 `\label`、未解析 `\ref`/`\cite`、缺图、`tabular`/`tabularx` 列溢出、数学定界符失衡）。

### Step 3: 隔离多遍 SHA-256 收敛编译与 PNG 渲染 (`build`)
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --tex /app/work/project/chapters/main.tex \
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
- 在隔离临时目录执行安全编译（`-no-shell-escape -interaction=nonstopmode -file-line-error`），自动在首遍后按 `.aux`/`.bcf` 触发 `bibtex`/`biber`，循环至 `.aux`/`.bbl`/`.toc`/`.out` 的 SHA-256 哈希全部稳定且 `.log` 无 rerun 信号（`converged: true`）。
- 自动输出 `source_sha256`、`pdf_sha256`、`pdf_page_count`、`preview_status`、`previews[]` 以及完整的 `diagnostics`。

### Step 4: 独立 `.log`/`.blg` 根因解析（按需 `parse-log`）
若需分析已有构建日志或单独定位错误：
```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log \
  --blg /app/work/main.blg \
  --out /app/work/log_diag.json
```
**修复原则**：只先修 `root_cause_errors[]` 中最早出现的根因行，`cascade_errors[]`（如 `Emergency stop`、`Fatal error`、`Too many }'s`）通常随之自动消失。随后复查 `Overfull \hbox`（重点处理 `pt_overflow > 5pt`）、`undefined_references`、`undefined_citations` 与 `missing_characters_count`。

### Step 5: 视觉巡检、语义复核与契约验收 (`verify_contract.py`)
1. 检查 `references/field_checklist.md`：核验渲染 PNG 的宽表溢出、公式断行、图题位置与中文显示；逐项核对正文/表格/公式中的数字与原始材料一致。
2. 将最终修改好的 `.tex`/`.bib` 同步至 `/app/output/`，并生成 `/app/output/result.json`。
3. 执行递归契约校验（必须在最终交付前通过）：
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 4. 异常与降级处理 / Edge-Case Handling

- **容器缺少 TeX 编译器或特定 `.cls`/`.sty`**：`build` 返回 `status: "compiler_unavailable"` 或在 `root_cause_errors` 精确指出缺失文件。绝不伪造编译通过；如实记录于 `uncertainty`，标记 `status: "partial"` 或 `"unverifiable"`，仍交付已通过 `static-audit` 的干净可编辑 `.tex` 源码。
- **XeLaTeX 缺少中文字体**：先查 `probe.json` 中的 `cjk_fonts.samples`，优先替换为容器内真实已安装的 CJK 字体（如 `Noto Serif CJK SC`、`FandolSong`），并在 `change_records` 记录字体替换。
- **缺少 `pdftoppm`**：`build_report.json` 会诚实记录 `preview_status: "pdftoppm_unavailable"`，须写入 `uncertainty` 中说明未执行视觉渲染复核。
- **超时保护**：若工程因死循环宏触发 `--timeout`（`timed_out: true`），检查宏递归定义与 `pass_history` 中耗时异常的轮次。

---

## 5. 随附资源 / Bundled Resources

- `scripts/latex_build_and_audit.py`：零依赖 Python 3 工程脚本（`probe` / `static-audit` / `parse-log` / `build` / `--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（子目录主文件、aux 收敛、视觉与语义巡检）。
- `references/latex_diagnostics_and_recipes.md`：宏包加载顺序黄金法则、根因/级联对照表与多遍编译配方。
- `examples/minimal_example.md`：最小合成调用示例（**示例 — 非正式评测答案**）。
- `README.md`：方法架构、依赖说明与自检指南。
