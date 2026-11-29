---
name: reading-pdf-parser
description: "Parse scientific PDFs and academic documents into verifiable structured JSON and Markdown with guarded multi-column XY-Cut reading order, open/booktabs & whitespace table recovery, internal-text deduplication, selective OCR overlay on degraded/PUA/CID pages, visual page rendering, monotonic heading trees, formula-number pairing, and strict Harbor output_contract verification. Activate for 文献文档解析, PDF parsing, multi-column layout recovery, scientific table/formula extraction, scanned paper OCR, or Harbor Reading-01 cases."
---

# Reading-01｜科研文献文档解析 (`reading-pdf-parser` v3.0)

## 1. 定位与触发边界 / Purpose & Scope

- **何时触发 / Activate when**：需要将科研 PDF 或学术文档解析为可复核的结构化内容（阅读顺序重建、多栏/跨栏拆分、三线表/开放表/跨页表重建、章节层级树、公式与编号配对、页眉页脚隔离、扫描页或乱码页 OCR 恢复）。
- **何时不触发 / Do NOT activate when**：仅针对已有干净纯文本做观点问答或文献综述，或要求“补全/猜测”损坏扫描件中客观不可读的内容。

### 四大核心工程目标 / Four Engineering Pillars
1. **提得全（Complete & Clean）**：分离页眉/页脚/页码至 `marginalia[]`，对无文字层或 PUA/CID 乱码页自动触发定向 OCR 补全，不丢段、不把乱码当作正文。
2. **排得对（Guarded Reading Order）**：采用**带稀疏双栏守卫的递归 XY-Cut**，仅在左右两栏均具多行、足够垂直跨度与清晰中缝时分栏，避免居中标题或左右短语被误拆。
3. **拆得清（Tables, Hierarchy & Math）**：三层表格恢复（`pymupdf_find_tables` / `pdfplumber` → `booktabs_vector` 水平矢量线 → `whitespace_alignment` 空白列对齐）+ 表内正文块原子去重；严格单调章节层级（深度步进 ≤ +1）；公式编号配对与 LaTeX 平衡校验。
4. **核得回（Verifiable Provenance）**：每段文本、表格、公式均带 `page`、`block_id`/`table_id` 与 `bbox`；OCR 替换乱码块时保留 `garbled_provenance` 原文证据；客观不可读处标注 `[UNREADABLE: pN bbox=...]` 并写入 `uncertainty`。

---

## 2. 契约优先与预算纪律 / Contract-First & Budget Discipline

> **Harbor 运行约束**：64 次模型请求 / 900 秒 / 每次回复 16,384 tokens；严禁依据文件名或标签臆测 PDF 内容，严禁编造缺失数值或未报告字段。

1. **先读真实契约与输入**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）并列出 `/input/` 全部真实文件，确认 `case_id` 与 `output_contract` 的每一项字段、类型与枚举约束。
2. **目录分工**：
   - 中间探测、页面渲染与核验报告 → `/app/work/`
   - 最终交付物 → `/app/output/result.json`（含 `case_id`、全部 `output_contract` 字段、`status`、`sources`、`uncertainty`、`change_records`）、`/app/output/document_structure.json`、`/app/output/parsed_document.md`。
3. **早落盘（Early Honest Checkpoint）**：完成首轮确定性解析后（约 25–35% 预算内），立即写入首版合法 `/app/output/result.json`；再针对被标红的复杂表格、公式与 OCR 页做定向视觉核查与增量修补。

---

## 3. 标准执行流水线 / End-to-End SOP

> 详细 IR 字段阈值与现场边界核对规则见 `references/schema_and_rules.md` 与 `references/field_checklist.md`。

### Step 1：探测后端能力与文档健康度 (`probe`)
```bash
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py probe \
  --input /input/<target.pdf> \
  --out /app/work/probe.json
```
根据 `probe.json` 分流：
- `is_encrypted == true` 或无法打开 → 直接设置 `status: "refused"` 或 `"unverifiable"`，写清原因至 `uncertainty`，绝不伪造文本。
- `recommended_ocr_pages` 为空且 `chars_per_page >= 80` → 使用 `--mode native` 或 `--mode auto`。
- 存在无文字层页或 PUA/CID 乱码页（`recommended_ocr_pages` 非空）→ 使用 `--mode auto`，必要时显式指定 `--ocr-pages`。

### Step 2：确定性版面与结构解析 (`parse`)
```bash
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/<target.pdf> \
  --mode auto \
  --out-json /app/output/document_structure.json \
  --out-md /app/output/parsed_document.md
```
若需对特定页面（如含扫描插表或乱码字体的第 1、3–5 页）强制执行非重叠 OCR 覆盖：
```bash
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py parse \
  --input /input/<target.pdf> \
  --mode auto \
  --ocr-pages 1,3-5 \
  --ocr-dpi 240 \
  --ocr-lang eng+chi_sim \
  --out-json /app/output/document_structure.json \
  --out-md /app/output/parsed_document.md
```
脚本自动执行：稀疏双栏守卫 XY-Cut 排序、页眉/页脚/页码隔离、booktabs/空白列开放表重建、表内文本块去重（覆盖率 ≥ 0.85）、仅在中心点不与健康原生块重叠处合入 OCR 行（保留 `garbled_provenance`）、连字与断词连字符修复、章节层级单调约束及公式配对。

### Step 3：早落盘 + 定向视觉复核 (`render`)
1. 先依据 `document_structure.json` 与 `case.json` 的 `output_contract` 生成首版诚实的 `/app/output/result.json`。
2. 仅对存疑页面（跨页续表 `continues_prev: true`、无框三线表合并单元格、复杂公式、OCR 低置信页）渲染高清 PNG 供视觉核对（详见 `references/field_checklist.md`）：
```bash
python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
  --input /input/<target.pdf> \
  --pages 1,3 \
  --dpi 180 \
  --out-dir /app/work/pages
```
3. 核对负号、上下标、希腊字母、合并单元格空位与跨页续表行边界（不确定时默认保守不合并），将所有人工/视觉修订记入 `change_records`，客观无法辨认处标注 `[UNREADABLE: pN bbox=[...]]` 并写入 `uncertainty`。

### Step 4：双脚本自动验收 (`validate_output.py` + `verify_contract.py`)
```bash
python3 /skills/weekly-skill/scripts/validate_output.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --structure /app/output/document_structure.json \
  --report /app/work/audit_report.json

python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
逐项修复任何 `ERROR` 并重跑，直至两个脚本均返回 `passed: true`（退出码 `0`）。

---

## 4. 异常处理矩阵 / Failure & Edge-Case Handling

| 异常情形 | 判定信号 | 强制处置动作 |
|---|---|---|
| 加密/损坏 PDF | `probe.is_encrypted == true` 或打开失败 | 置 `status: "refused"` / `"unverifiable"`，记录原因至 `uncertainty`，零编造。 |
| 无文字层扫描页 | `native_chars < 80` | `parse --mode auto` 自动调用 OCR；若容器无 `tesseract`，`render` 截图视觉核对或在 `uncertainty` 标明页码范围并置 `partial`。 |
| 字体 CMap 乱码 | `pua_cid_garbled` 或 `(cid:\d+)` | OCR 覆盖并保留 `garbled_provenance`，绝不把原乱码当作有效正文交付。 |
| 开放式/图片型表格 | `find_tables` 漏检但存在横线或表题 | 依赖 `booktabs_vector` / `whitespace_alignment` 恢复并用 `render` 视觉复核；纯图且无法准确还原时记录表题+bbox 并入 `uncertainty`。 |
| 跨页续表/跨栏断句 | `continues_prev: true` 或段尾无句末标点 | 保留原页码与 `bbox`，仅在结构明确时续接并在 `change_records` 留痕。 |

---

## 5. 附带资源索引 / Bundled Resources

- `scripts/pdf_parser_toolkit.py`：`probe` / `parse` / `render` 与 `--self-test` 确定性解析引擎。
- `scripts/validate_output.py`：面向 Reading-01 的结构完整性、锚点覆盖、阅读顺序单调性与乱码诚实性审计器（`--self-test`）。
- `scripts/verify_contract.py`：递归校验 `case_id` 类型/值及 `output_contract` 全字段规范（`--self-test`）。
- `references/schema_and_rules.md`：完整 IR Schema、阈值规则与 QA 清单。
- `references/field_checklist.md`：混合扫描页、稀疏双栏与无框三线表边界核对卡。
- `examples/minimal_example.md`：最小合成调用示例（**示例 — 非正式评测答案**）。
