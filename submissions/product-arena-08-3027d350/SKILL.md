---
name: reading-pdf-parser
description: "Parse scientific PDFs into verifiable structured JSON/Markdown plus an automatic layout_quality_report.md. Provides line-level guarded dual-column ordering with sparse/title guards, footnote-safe marginalia isolation, no-vertical-rule and cross-page table provenance, every-page initial/final coverage reconciliation, formula/font/geometry anomaly reporting, real dependency probing (fitz/pdfplumber/pypdf/pdftotext/pdftoppm/tesseract), honest OCR degradation, and strict Harbor output_contract checks. Activate for 文献文档解析, scientific PDF parsing, multi-column/table recovery, scanned-page health checks, or Reading-01."
---

# Reading-01 V5：科研文献 PDF 版式解析

## 1. 边界与目标

用于把真实科研 PDF 解析成可回到页码和 `bbox` 的 IR、Markdown 和版式质量报告。重点处理双栏混排、短居中标题、稀疏元数据、页眉页脚与脚注保护、开放三线表和跨页续表。不要用于凭空补全不可读文字；`parse` 不等于视觉复核，没有实际 OCR 输出时不得声称识别完成。

四个动作必须闭环：

1. **提得全**：`page_coverage` 每页恰好一行，包括无文字层页；原生页记录初始/最终覆盖率、缺失行和带 `needs_review=true` 的回补块。
2. **排得对**：先按完整横版和居中标题分带，再以真实行几何判定双栏；左栏读完后读右栏。短投稿日期/DOI 等稀疏左右文本不得触发分栏。
3. **拆得清**：原生表格 → 横线 booktabs → 严格数值空白表三级保守恢复；表内行只保留表格事件，跨页组成员保留逐行页码/来源表。
4. **核得回**：自动质量报告覆盖每页、低覆盖页、跨页表、公式/字体/几何异常及未完成事项。所有 Agent 改动写入 `change_records`。

## 2. 契约优先

1. 读 `/input/case.json`、`task.md` 和 `/input/` 真实文件列表，核对精确 `case_id`、全部 `output_contract` 字段和输入 PDF；不可根据文件名猜内容。
2. 工作中间件放 `/app/work`，最终 `/app/output/result.json` 必须含全部契约字段、`case_id`、诚实的 `status`、`sources`、`uncertainty`、`change_records`。最终需要的可编辑解析稿放 `/app/output`。
3. 首轮确定性解析后尽早落盘部分合法结果，再只对标红页做实际可用的工具/视觉核查。预算遵守 64 请求 / 900 秒。
4. `partial` 必须说明未解决页和人工接管位置；不得把 `layout_quality_report.md` 中的“未检测到异常”写成原文正确性的证明。

## 3. 标准调用

### 3.1 探测，不在此步骤暗称已 OCR

```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py probe \
  --input /input/<target.pdf> --out /app/work/probe.json
```

检查 `backends`、`selected_backend`、`recommended_ocr_pages` 和 `page_health`。`tesseract: false` 或无渲染后端时必须计划降级；`probe` 只探测，不运行 OCR。

### 3.2 一条 parse 直接生成三份产物

```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/<target.pdf> --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md
```

第三个文件默认是 **`/app/work/layout_quality_report.md`**，也可用 `--quality-report` 指定。若需 OCR，可加 `--ocr-pages 1,3-5 --ocr-dpi 240 --ocr-lang eng+chi_sim`；仅真实 tesseract 成功才写 `ocr_applied=true`。无 OCR 引擎时命令仍输出诚实 IR，`run_status=partial` 并记录失败，rc=0 不代表扫描文字已恢复。

依次查看：

- `page_coverage[]` / `low_coverage_pages[]`：初始 `coverage_ratio < 0.88` 的原生页；`final_coverage_ratio` 包含回补结果。扫描页的比率是 `null/n/a`，不是 100%。
- `table_groups[]`：`cross_page=true` 的组，核对 `members/pages/rows_with_provenance`，不要只凭相同列数强行合并。
- `quality_anomalies.formula/font/geometry`：LaTeX 定界符、PUA/CID/U+FFFD、越界/异常小字体线索。
- `quality_summary.ocr_pages_attempted` 与 `ocr_pages_applied`：前者不是成功证据。
- `uncertainty`：所有后端降级和未成功 OCR 的边界。

### 3.3 只对存疑页渲染并进行真实复核

```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
  --input /input/<target.pdf> --pages <flagged_pages> --dpi 180 \
  --out-dir /app/work/pages
```

`render` 仅产生 PNG，不能代替 Agent 看图。实际看图后核对表头、上下标、负号、希腊字母、跨页首末行及 `recovered_fallback`；未看图不得记录“视觉确认”。看不清则标 `[UNREADABLE: pN bbox=...]` 并写入不确定性。

### 3.4 按原始契约组装 result.json 并双验收

解析 IR 是证据源，不替代题目要求的科研回答或字段。把 IR/视觉复核所得映射成 `case.json` 指定的结构，保留来源页码和区块，再运行：

```bash
python3 -B /skills/weekly-skill/scripts/validate_output.py \
  --case /input/case.json --result /app/output/result.json \
  --structure /app/work/document_structure.json \
  --report /app/work/audit_report.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

修复所有错误并重跑。结构校验器额外检查每页覆盖行、连续阅读顺序、异常清单和跨页行溯源；但 `passed=true` 仍不代表科学语义已经人工复核。

## 4. 后端与降级

必需仅 Python 3.10+ 标准库。按 `fitz → pdfplumber → pypdf → pdftotext` 自动选择首个可用提取后端，`fitz → pdftoppm` 渲染，tesseract 独立探测。`pdfplumber`/`pypdf`/`pdftotext` 降级在复杂几何、字体或表格能力上有限，报告如实标注；不得在 Skill 运行时静默联网安装。

| 场景 | 处置 |
|---|---|
| 加密/损坏/无后端 | 输出可审计失败或部分结果，精确记录后端错误；无法读则 `unverifiable/refused`。 |
| 稀疏元数据 | 短行数、总字符数、跨度和中缝守卫；保持原视觉行顺序。 |
| 低覆盖 | 列出原行 `text+bbox`，回补权重排阅读顺序并标 `needs_review`；未解决保留 `partial`。 |
| 无竖线/跨页表 | 使用横线与词几何；仅连续页、同列数、上页底/本页顶满足时链接，行级证据不丢。 |
| 扫描或乱码 | 有 tesseract 才实际 OCR；缺引擎/语言/渲染时诚实降级，绝不生成伪识别文本。 |

## 5. 自测与资源

```bash
python3 -B scripts/pdf_parser_toolkit.py --self-test
python3 -B scripts/validate_output.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

- `scripts/pdf_parser_toolkit.py`：`probe/parse/render`、自动质量报告和可选后端。
- `scripts/validate_output.py`：IR/结果诚实性与 V5 确定性几何检查。
- `scripts/verify_contract.py`：通用递归 Harbor 契约检查。
- `references/schema_and_rules.md`、`references/field_checklist.md`：字段、阈值及复核边界。
- `examples/minimal_example.md`：非正式答案的合成调用示例。
- `README.md`：用途、依赖、标准调用、限制、复用与内置自测说明。
