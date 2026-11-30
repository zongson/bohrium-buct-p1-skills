---
name: reading-pdf-parser
description: "Parse scientific PDFs and academic documents into verifiable structured JSON and Markdown with page-level native-text coverage reconciliation & missing-line auto-recovery (recovered_fallback), footnote/caption/equation-safe header-footer filtering, guarded multi-column XY-Cut reading order, open/booktabs & whitespace table recovery, internal-text deduplication, selective OCR overlay on degraded/PUA/CID pages, targeted visual page rendering, and Harbor output_contract verification. Activate for 文献文档解析, PDF parsing, multi-column layout recovery, scientific table/formula extraction, scanned paper OCR, or Harbor Reading-01 cases."
---

# Reading-01｜科研文献文档解析 (`reading-pdf-parser` v4.0)

## 1. 触发边界与四大工程红线 / Scope & Four Engineering Pillars

- **何时触发 / Activate when**：需要将科研 PDF 或学术文档解析为可溯源的结构化 JSON / Markdown（阅读顺序重建、多栏/跨栏拆分、三线表/开放表/跨页续表重建、章节层级树、公式与编号配对、页眉页脚安全隔离、扫描页或乱码页定向 OCR 恢复、逐页文本覆盖率核对防漏行）。
- **何时不触发 / Do NOT activate when**：仅针对已有干净纯文本做观点问答，或要求凭空补全/猜测客观不可读的损坏扫描区域。

严守四大核心工程红线：
1. **提得全（Zero Silent Drops via Coverage Reconciliation + Safer Marginalia）**：
   - 每次 `parse` 自动对全部原生文本页执行**逐页覆盖率核对**（`parsed_blocks + tables + marginalia` vs 原始原生文本非空白字符比 `coverage_ratio`）；凡 `coverage_ratio < 0.88` 自动记入 `low_coverage_pages[]`、列出精确 `missing_lines[]` 并默认追加 `block_type: "recovered_fallback"`（`needs_review: true`，含精确页码与 `bbox`），杜绝静默丢正文、图注或脚注。
   - **安全页眉/页脚过滤**：仅隔离真正跨页复现的页眉/页脚或独立页码；凡含**脚注标记（`1`, `*`, `†`, `注：`）、图表题注（`Fig.`, `Table`, `图`, `表`）、公式编号 `(1)` 或正文断句续行**一律保护，绝不误删。
2. **排得对（Guarded XY-Cut Reading Order）**：采用**带稀疏双栏守卫的递归 XY-Cut**，仅当左右两栏均有多行、足够垂直跨度且中缝清晰时才分栏，避免居中标题或左右短语被误拆。
3. **拆得清（3-Tier Tables, Monotonic Headings & Math）**：三层表格恢复（`pymupdf_find_tables` / `pdfplumber` → `booktabs_vector` 水平矢量线 → `whitespace_alignment` 空白列对齐）+ 表内文本块原子去重；单调章节层级（深度步进 ≤ +1）；公式编号配对与 LaTeX 平衡校验。
4. **核得回（Verifiable Provenance & Contract Adaptation）**：每块文本/表格/公式均带 `page` 与 `bbox`；OCR 覆盖乱码时保留 `garbled_provenance`；直接按 `/input/case.json` 的 `output_contract` 输出 `/app/output/result.json`，客观不可读处标注 `[UNREADABLE: pN bbox=...]` 并写入 `uncertainty`。

---

## 2. 契约优先三步工作流 / 3-Step Contract-First SOP (64 req / 900s)

> **核心纪律**：先读 `/input/case.json`（确认精确 `case_id` 与 `output_contract` 所需字段）及 `task.md`，并列出 `/input/` 全部真实文件；严禁臆测 PDF 内容或编造缺失数值；完成首轮解析后即落盘 `/app/output/result.json` 检查点，仅对标红存疑页做视觉核查。

### Step 1：探测后端能力与文档健康度 (`probe`)
```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py probe \
  --input /input/<target.pdf> \
  --out /app/work/probe.json
```
按 `probe.json` 分流：
- `is_encrypted == true` 或无法打开 → 直接在 `/app/output/result.json` 置 `status: "refused"` / `"unverifiable"` 并写清 `uncertainty`，零编造。
- `recommended_ocr_pages` 为空且 `chars_per_page >= 80` → `--mode native` 或 `--mode auto`。
- 存在无文字层页或 PUA/CID 乱码页（`recommended_ocr_pages` 非空）→ `--mode auto`（或显式指定 `--ocr-pages 1,3-5`）。

### Step 2：确定性解析 + 标红页定向视觉复核 (`parse` → targeted `render`)
```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/<target.pdf> \
  --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md
```
*(若需对特定页强制非重叠 OCR 覆盖，加 `--ocr-pages 1,3-5 --ocr-dpi 240 --ocr-lang eng+chi_sim`；若任务契约同时要求交付 IR，可将 `--out-json` 写至 `/app/output/document_structure.json`。)*

解析完毕后，**立即检查 `document_structure.json` 中的四类标红信号**：
1. `low_coverage_pages[]`（`coverage_ratio < 0.88` 及自动补回的 `recovered_fallback` 块，核对是否含被压平的脚注、题注或边栏表格单元格）；
2. `tables[]` 中 `continues_prev: true` 的跨页续表或无框三线表；
3. `quality_summary.garbled_blocks_remaining > 0` 或 `ocr_pages_applied` 涉及页；
4. `equations[]` 中 `latex_balanced == false` 的复杂公式。

**仅对上述被标红的存疑页**运行 `render` 渲染高清 PNG 进行视觉核对（节省预算，详见 [field_checklist.md](references/field_checklist.md)）：
```bash
python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
  --input /input/<target.pdf> \
  --pages <flagged_pages> \
  --dpi 180 \
  --out-dir /app/work/pages
```
核对负号、上下标、希腊字母、合并单元格空位与跨页续表行边界；将所有修订记入 `change_records`，客观无法辨认处标注 `[UNREADABLE: pN bbox=[...]]` 并记入 `uncertainty`。

### Step 3：按契约落盘与双脚本自动验收 (`validate_output.py` + `verify_contract.py`)
严格按照 `/input/case.json` 的 `output_contract` 字段组织并写入 `/app/output/result.json`（保留精确 `case_id`、`sources`、`uncertainty` 与 `change_records`）与 `/app/output/parsed_document.md`，随后运行双门禁校验（`--structure` 为可选项，未要求独立 IR 文件时可省略）：
```bash
python3 -B /skills/weekly-skill/scripts/validate_output.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --structure /app/work/document_structure.json \
  --report /app/work/audit_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
逐项修复任何 `ERROR` 并重跑，直至两脚本均返回 `passed: true`（退出码 `0`）。

---

## 3. 异常处理矩阵 / Failure & Edge-Case Handling

| 异常情形 | 判定信号 | 强制处置动作 |
|---|---|---|
| 加密/损坏 PDF | `probe.is_encrypted == true` 或打开失败 | 置 `status: "refused"` / `"unverifiable"`，记录原因至 `uncertainty`，零编造。 |
| 某页原生文本疑似漏提 | `low_coverage_pages` 非空（`coverage_ratio < 0.88`） | 核查 `missing_lines` 与自动补回的 `recovered_fallback` 块，对该页运行 `render` 视觉核实并融入最终输出。 |
| 无文字层扫描页 / 字体乱码 | `native_chars < 80` 或 `pua_cid_garbled` / `(cid:\d+)` | `parse --mode auto` 或 `--ocr-pages` 定向非重叠 OCR 覆盖并保留 `garbled_provenance`；无 `tesseract` 时 `render` 视觉复核或在 `uncertainty` 说明并置 `partial`。 |
| 开放三线表 / 跨页续表 | `booktabs_vector` / `whitespace_alignment` / `continues_prev: true` | 对标红页运行 `render` 复核表头、空单元格与行边界，保守合并并在 `change_records` 留痕。 |

---

## 4. 随附资源索引 / Bundled Resources

- `scripts/pdf_parser_toolkit.py`：V4 `probe` / `parse` / `render` 与 `--self-test` 确定性解析引擎（含逐页覆盖率对账与安全页眉页脚过滤）。
- `scripts/validate_output.py`：面向 Reading-01 的契约与溯源审计器（`--structure` 可选，直接适配任意 `output_contract`，含 `--self-test`）。
- `scripts/verify_contract.py`：递归校验 `case_id` 类型/值及 `output_contract` 全字段规范（`--self-test`）。
- `references/schema_and_rules.md`：V4 IR Schema（含 `low_coverage_pages` 与 `recovered_fallback`）、阈值规则与 QA 清单。
- `references/field_checklist.md`：覆盖率对账、脚注/题注保护、稀疏双栏与无框三线表现场核对卡。
- `examples/minimal_example.md`：最小合成调用示例（**示例 — 非正式评测答案**）。
