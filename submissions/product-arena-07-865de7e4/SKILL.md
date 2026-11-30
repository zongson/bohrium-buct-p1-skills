---
name: writing-latex-compiler
description: "Dual-mode academic LaTeX authoring, template adaptation, static auditing, root-cause repair, strict reproducible compilation, and PDF/font/bbox/PNG auditing (写作13｜LaTeX 写作与编译). Supports Mode A from-scratch authoring and Mode B existing-project repair; auto-discovers the master .tex, probes TeX/CJK tools, recursively audits journal-tolerant sources, builds in isolation with aux/bbl/toc/out convergence, rejects false success from failed TeX passes or missing glyphs, and audits real PDF fonts, geometry, Overfull and fresh previews. Activate for LaTeX authoring, reformatting, debugging, compilation, or Harbor Writing-13 cases."
---

# Writing-13 V5：LaTeX 写作、严格构建与 PDF 审计

## 1. 适用范围

- **Mode A（从零写作/格式迁移）**：根据真实研究笔记、Markdown、表格、公式和期刊模板创建可编辑 `.tex`/`.bib`，再静态检查、隔离编译、PDF 审计与契约校验。
- **Mode B（既有工程修复）**：修复单文件或子目录多文件工程的编译错误、宏包冲突、引用、参考文献、字体与宽表问题。
- 纯 Markdown/文本润色且不涉及 LaTeX 源码或 PDF 时，不启用本 Skill。

V5 保留 V4 的自动主文件发现、期刊自定义宏/列类型容错与 BibTeX/Biber 支持，并明确三条不可混淆的门禁：

1. **构建是否收敛成功**：PDF 存在不够，最后一遍 TeX 与文献后端必须成功，且无根因错误、未定义引用/引文、缺字或超时。
2. **PDF 技术/几何审计是否通过**：独立记录未嵌入字体、Type 3、文本 bbox、Overfull 和 PNG 新鲜性/文件结构。
3. **Agent 视觉与语义复核**：PNG 技术可用、Poppler bbox 为零都不证明内容正确；必须看图，并核对真实底稿。

## 2. 写作首版规范

1. 表格使用 `booktabs + tabularx/longtable`，优先合理固定列宽、缩写表头、拆表/续表和减小列间距。**不得用 `\resizebox` 整体缩小来掩盖溢出**；若用户明确允许局部缩放，仍需最小字号门禁与 PDF 复验。
2. 数学使用 `amsmath` 的 `align/split/cases`，物理量与单位使用 `siunitx` 或正体 `\mathrm{...}`，长公式主动分行。
3. 先运行 `probe` 检查工具、CJK 字体与推荐引擎。XeLaTeX/LuaLaTeX 下不要在 `ctex/xeCJK/fontspec` 旁加载 `inputenc`。日志出现 `Support package 'expl3'/'fontspec' too old` 时先更新发行版和格式文件，不随意替换合法字体或模板。
4. `\label` 紧跟 `\caption` 之后；宏包顺序以 `hyperref` 后接 `cleveref` 为准；引用键与 `.bib`/`\bibitem` 精确匹配。所有科学数值必须能回溯到真实输入，禁止编造。

## 3. 最少工作流（3 条工程命令 + 1 条最终契约命令）

```bash
# 1. Mode A 写作前可不传 --project-root；Mode B/工程就绪后传入工程根目录。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project --out /app/work/probe.json

# Agent 根据真实材料创建/修复可编辑工程，然后执行静态预检。
# 2. --tex 可省略；仅有一个明确主文件时自动发现。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project --out /app/work/static_audit.json

# 3. 隔离多遍构建；PDF 字体/bbox/Overfull/PNG 检查已并入 build。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --project-root /app/work/project --out-dir /app/output \
  --preview-dir /app/output/previews --report /app/work/build_report.json

# 4. 最终 Harbor 契约校验。
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

- Mode A 的零参数 `probe` 只验证写作前环境入口，不代表稿件已经完成。
- 静态审计出现确证 `error` 时先修复；本地暂时无法判定的跨工程引用只作 `warning`，但最终 build 仍须阻断真正未定义引用。
- 自动发现存在多个同权重强候选时，Agent 必须根据魔术注释/工程结构确认并显式传 `--tex`，不得把字典序选择当成用户意图。

## 4. 构建结果的正确解读

`build_report.json` 必须分别保留 `passed/status/converged/blocking_reasons` 与 `pdf_audit.status/passed`。只有下列条件同时满足，构建才能为 `passed=true`：

- PDF 已创建；最后一遍 TeX `returncode == 0`；文献后端返回码均成功；
- 无 `root_cause_errors`、未定义引用/引文、缺中文字形、超时；
- 全部辅助文件哈希稳定，且日志没有 rerun 信号。

确定性的 fatal root error 在日志与辅助文件落盘后即可停止，相同输入的重复失败不是修复。失败 PDF、日志与 PNG 可以保留取证，但不得声称编译成功。

### 独立 PDF 复查（仅按需，不增加正常流程命令）

```bash
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py pdf-audit \
  --pdf /app/output/main.pdf --log /app/output/main.log \
  --preview-dir /app/output/previews --render-previews \
  --report /app/work/pdf_audit.json
```

- `pdffonts` 检出未嵌入字体或 Type 3 时，审计返回失败并列出字体名。
- `pdftotext -bbox-layout` 的 `out_of_page_word_count=0` 仅表示 Poppler 返回的词框未越界；完全离页文字可能被省略，不能据此宣称无裁切。
- `pdftoppm` 必须返回 0；预览仅在本次全新临时目录生成后复制，并检查 PNG 签名、IHDR 和正尺寸。旧 PNG 不能掩盖本次失败。
- 工具缺失时输出 `partial/*_unavailable`，渲染失败时输出 `failed/render_failed`，均不能写成成功。
- Overfull 文件归属保留日志原值；文件栈未可靠映射前，不宣称“精确源码行”。

## 5. 交付与降级

1. 工作副本放在 `/app/work/project`，最终可编辑 `.tex`/`.bib`、PDF、日志、预览与 `result.json` 按 `output_contract` 写入 `/app/output`。
2. Agent 必须查看每页 PNG，检查宽表裁切、中文缺字、`[?]/??`、公式与数值。构建成功不替代视觉/科学语义验收。
3. 无 TeX 编译器时返回 `compiler_unavailable` 与 `pdf_created=false`；无 Poppler 或部分工具失败时如实写 `partial/unverifiable`，仍交付可编辑源码及结构化证据，不伪造编译或渲染成功。
4. `result.json` 必须原样保留 `case_id` 与全部 `output_contract` 字段，并如实记录 `status/sources/uncertainty/change_records/build_provenance`，再运行 `verify_contract.py`。

## 6. 随附资源

- `scripts/latex_build_and_audit.py`：零依赖 CLI（`probe/static-audit/parse-log/pdf-audit/build`、`--self-test`）。
- `scripts/verify_contract.py`：递归 Harbor 契约校验器（`--self-test`）。
- `references/field_checklist.md`：构建、几何、视觉与语义最终核对卡。
- `references/latex_diagnostics_and_recipes.md`：写作配方、根因诊断与状态边界。
- `examples/minimal_example.md`：最小调用与结果解释示例。
- `README.md`：目录、依赖与自检说明。
