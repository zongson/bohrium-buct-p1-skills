---
name: scientific-pdf-parser-precision
description: Span-aware layout-preserving scientific PDF parser for two-column reading order, academic three-line tables, equations, hierarchy, and verifiable anchors under Harbor contracts.
---

# Scientific PDF Parser — Precision Layout Micro-Engine（文献文档解析）

面向真实科研 PDF（无预提取答案层）的高精度版面与结构解析 Skill，做到**提得全、排得对、拆得清、核得回**。

## 触发边界

- **适用**：单栏/双栏/混排科研 PDF、含复杂表格/公式/参考文献/页眉页脚或扫描页的学术文档解析。
- **不适用**：脱离原 PDF 的主观推理、无依据补全缺失页或编造数据。

## 三步直连工作流

### 1. Span 级版面几何提取

```bash
python3 -B /skills/weekly-skill/scripts/pdf_helper.py extract \
  --input /input --out-dir /app/work/pdf_parsed
```

- 在 `/app/work` 运行，按 `pymupdf/fitz(dict) → pdfplumber → pypdf/PyPDF2 → pdftotext` 自动降级。
- **核心确定性能力**：动态纵栏缝检测（双栏/跨栏不串行）、连字符断词修复、字号/加粗驱动的标题与脚注识别、上下标（`^{}`/`_{}`）与编号公式 `[p.N eq.K]` 保真、三线表提取与正文去重内嵌 `[p.N t.K]`、跨页续表标记 `likely_continuation`、扫描/乱码页自动渲染 PNG（并按需标记 OCR 降级）。
- 产出 `reading_order.md`（带 `[p.N b.M]` / `[p.N t.K]` / `[p.N eq.K]` 锚点）、`pages.json`（含 `bbox`/表格/诊断）与 `doc_map.json`（章节、图表、公式、异常页总览）。

### 2. 直连契约组装结构化结果

- 读取 `/input/case.json` 与 `/input/task.md`，锁定 `case_id`、`output_contract` 与所需粒度。
- 先看 `doc_map.json` 掌握全局，再按 `reading_order.md` 逐节提取；表格行列或跨栏疑点回查 `pages.json`。
- 参照 `references/field_checklist.md` 覆盖标题、作者单位、摘要、章节层级、图表题注、表格、公式、脚注与参考文献。
- 直接写入 `/app/output/result.json`（完整覆盖 `output_contract`、`case_id`、`status`、源码定位锚点、`uncertainty`）与清洁可读 Markdown 至 `/app/output/`（零私有中间 JSON）。

### 3. 轻量复核与官方契约终检

```bash
python3 -B /skills/weekly-skill/scripts/pdf_helper.py audit \
  --result /app/output/result.json --parsed /app/work/pdf_parsed/pages.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`audit` 仅 JSON 非法/为空时返回非零，其余均为 `ADVISORY`（退出码 `0`）；以 `verify_contract.py` 通过为终检完成。

## 五条防错铁律

1. **实据与锚点**：每段正文、表格、公式、文献均源自实读提取并附 `[p.N b.M]` / `[p.N t.K]` / `[p.N eq.K]`，严禁脑补。
2. **防串栏与去噪**：严格遵循动态栏缝几何顺序；页眉页脚与页码隔离在元数据，绝不混入正文。
3. **表格与公式保真**：还原合并表头与跨页续表（核查 `likely_continuation`），保留公式编号、上下标与希腊字母。
4. **异常诚实降级**：遇加密、`scan_suspected`、`garbled_font` 或图片型表/公式，如实标 `partial`/`unverifiable`，在 `uncertainty` 记录页码、原因与 PNG 路径。
5. **预算内早落盘**：在单轮 16,384 tokens 内尽早写出合法首版 `/app/output/result.json`，再按 `audit` 提示增量完善。

## 随附资源

- `scripts/pdf_helper.py`：Span 级版面提取（`extract`）与轻量复核（`audit`）。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/field_checklist.md`：科研 PDF 结构字段、锚点规范与异常处理速查。
- `examples/minimal_example.md`：合成最小调用示例（明确标明为示例，非正式答案）。
