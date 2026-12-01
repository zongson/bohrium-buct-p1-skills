---
name: scientific-pdf-parser
description: Layout-aware scientific PDF parsing for two-column reading order, tables, sections, equations, references, and verifiable anchors under Harbor contracts.
---

# Scientific PDF Parser（文献文档解析）

面向真实科研 PDF（无预提取答案层）的结构化解析 Skill，确保「提得全、排得对、拆得清、核得回」。

## 触发边界

- **适用**：论文、报告、双栏或扫描 PDF 的结构解析与溯源。
- **不适用**：脱离原 PDF 的主观推理或猜测补齐缺失数据。

## 三步工作流

### 1. 版面几何提取

```bash
python3 -B /skills/weekly-skill/scripts/pdf_helper.py extract \
  --input /input --out-dir /app/work/pdf_parsed
```

- 在 `/app/work` 下运行，按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 降级。
- 生成带 `[p.N b.M]` / `[p.N t.K]` 锚点的 `reading_order.md` 与含 `bbox`、表行列、诊断的 `pages.json`。
- 扫描/乱码页标 `scan_suspected` / `garbled_font` 并渲染 PNG 至 `pages_png/`。

### 2. 组装结构化结果

- 读 `/input/case.json` 与 `/input/task.md`，锁定 `case_id`、`output_contract` 与解析粒度。
- 以 `reading_order.md` 为主，表格或跨栏疑点回查 `pages.json`。
- 依 `references/field_checklist.md` 覆盖标题、作者、摘要、章节、题注、表格、公式与文献。
- 输出 `/app/output/result.json`（含 `output_contract`、`case_id`、`status`、锚点、`uncertainty`）与清洁 Markdown 至 `/app/output/`。

### 3. 轻量核验与契约终检

```bash
python3 -B /skills/weekly-skill/scripts/pdf_helper.py audit \
  --result /app/output/result.json --parsed /app/work/pdf_parsed/pages.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`audit` 仅 JSON 非法/为空时返回非零，其余为 `ADVISORY`；以 `verify_contract.py` 通过为终检完成。

## 五条防错铁律

1. **实据与锚点**：正文、表、公式、文献须源自实读文本并附 `[p.N b.M]`，禁脑补。
2. **防串栏与页眉**：双栏/跨栏依几何顺序读取；页眉页脚隔离在元数据。
3. **表格与公式**：还原行列并核查 `likely_continuation`；保留公式编号、上下标与希腊字母。
4. **异常降级**：遇加密、`scan_suspected`、`garbled_font` 或图片表/公式，标 `partial`/`unverifiable`，写 `uncertainty` 与 PNG 路径。
5. **增量落盘**：单轮 16384-token 内尽早落盘首版 `/app/output/result.json` 再迭代。

## 随附资源

- `scripts/pdf_helper.py`：版面提取（`extract`）与轻量核验（`audit`）。
- `scripts/verify_contract.py`：`output_contract` 官方契约校验。
- `references/field_checklist.md`：结构覆盖、锚点与异常速查。
- `examples/minimal_example.md`：合成最小示例（非正式答案）。
