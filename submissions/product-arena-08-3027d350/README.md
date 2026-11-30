# Reading-01｜科研文献文档解析 Skill (`reading-pdf-parser` v5.0)

面向 Harbor DeepSeek Harness 的零强制依赖科研 PDF 解析 Skill。保留 V4 的稀疏双栏守卫 XY-Cut、三层开放表恢复、表内去重、安全页眉页脚隔离、选择性 OCR 和逐页覆盖率补回；V5 让 `parse` **一步同时交付 `layout_quality_report.md`**，无需多模态即可定位版面风险。

## 架构与 V5 增量

```text
/input/case.json + task.md + 真实 PDF
  → probe（后端、加密、字符密度、PUA/CID、OCR 路由）
  → parse --mode auto
       ├─ document_structure.json（带 page/bbox 的 IR）
       ├─ parsed_document.md
       └─ layout_quality_report.md [V5]
            ├─ 每页恢复前覆盖率；扫描/稀疏页标 n/a
            ├─ 相邻页续表候选配对（不自动合并）
            ├─ 公式编号/页码/bbox 索引
            └─ bbox 溢出、极端字号、PUA/CID/U+FFFD 风险
  → 仅对标红页 render + 人工/Agent 复核
  → result.json + validate_output.py + verify_contract.py
```

### 布局报告的确定性与防误报设计

| 项目 | 规则 | 退出行为 |
|---|---|---|
| 页面覆盖率 | 原生文本页按 `parsed_blocks + tables + marginalia` 与原始行对账；报告值是 `recovered_fallback` 前覆盖率 | 低覆盖记录并自动补回，不报假零覆盖 |
| 跨页续表 | 相邻页、同列数、前表近页底、后表近页顶；记录表头 Jaccard 和原 `continues_prev` 信号 | `candidate_requires_review`，不自动合并行列 |
| 公式/页码索引 | `eq_id`、页码、印刷编号、bbox、LaTeX 平衡状态 | 索引与定向复核，不猜公式语义 |
| 页面 bbox 溢出 | 后端观测文本 bbox 超页矩形 >2 pt | `ADVISORY_WARN`，parse 默认 rc=0 |
| 极端字号 | <4 pt，或页内至少 8 个有字号元素时 >max(36 pt, 4×中位数)且不在页首 20% | `ADVISORY_WARN`；普通标题/脚注不误报 |
| 缺字/CMap 风险 | 强 PUA/CID 或 U+FFFD 信号 | `ADVISORY_WARN`；CJK/希腊字母本身不触发 |

只有 PyMuPDF spans 或 pdfplumber chars 的真实几何用于判断；合成文本 bbox 不作为溢出证据。`pdftotext` 单独回退时报告几何不可用。详细阈值与 Schema 见 `references/schema_and_rules.md`。

## 方法来源与保留能力

- 借鉴 MinerU 的 PUA/CID 路由、原子表内去重、保守跨页边界与标题层级钳制；本实现无 GPU/模型权重依赖。
- 借鉴 docling 的统一 IR、marker 的逐页 OCR 路由和 pymupdf4llm 的原生块/词/矢量提取。
- 保留三层表格恢复：`find_tables` → booktabs 矢量横线 → 空白列对齐，并抑制重叠正文块。
- 保留安全页眉页脚过滤：脚注、图表题注、公式编号和跨行续句受保护；保留 `garbled_provenance` 与非重叠 OCR 叠加。

## 依赖与调用

必需仅 Python 3.10+ 标准库。可选增强后端自动探测并降级：PyMuPDF (`fitz`)、`pdfplumber`、`pdftotext`、`pdftoppm`、`tesseract`/`pytesseract`。

```bash
python3 -B scripts/pdf_parser_toolkit.py probe \
  --input paper.pdf --out /app/work/probe.json

python3 -B scripts/pdf_parser_toolkit.py parse \
  --input paper.pdf --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md \
  --layout-report /app/output/layout_quality_report.md

python3 -B scripts/pdf_parser_toolkit.py render \
  --input paper.pdf --pages 1,3 --dpi 180 --out-dir /app/work/pages

python3 -B scripts/validate_output.py \
  --case /input/case.json --result /app/output/result.json \
  --structure /app/work/document_structure.json --report /app/work/audit_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

省略 `--layout-report` 时默认写到 `--out-md` 同目录的 `layout_quality_report.md`。所有新增参数在 `SKILL.md` 与 `examples/minimal_example.md` 中一致。

## 自测、限制与维护

```bash
python3 -B scripts/pdf_parser_toolkit.py --self-test
python3 -B scripts/validate_output.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测覆盖全部 V4 核心路径，并新增正常标题/脚注/CJK/希腊字母零误报、合成溢出/极端字号/缺字风险可检出、续表候选配对、公式页码索引和报告章节检查。

限制：无精确几何后端时不能推断溢出或字号；OCR 与公式结构仍可能需视觉复核；续表配对是候选而非语义证明；布局启发式永不自动删改正确文本。维护 ID：`reading-pdf-parser` / `product-arena-08-3027d350`；版本 `v5.0.0`。
