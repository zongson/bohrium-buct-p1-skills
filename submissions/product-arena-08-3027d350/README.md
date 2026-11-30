# Reading-01｜科研文献文档解析 Skill (`reading-pdf-parser` v4.0)

面向 Harbor DeepSeek Harness（64 请求 / 900 秒预算）的零强制依赖科研 PDF 文档解析 Skill，将原始学术 PDF 稳定还原为**提得全、排得对、拆得清、核得回**的结构化 JSON 与 Markdown 稿件。

---

## 1. V4 核心升级与架构 / Architecture & V4 Upgrades

```text
/input/case.json + /input/task.md + /input/<paper.pdf>
        │
        ▼  [Step 1] pdf_parser_toolkit.py probe
  后端检测 (fitz / pdfplumber / pdftotext / pdftoppm / tesseract) + 逐页健康扫描 (加密 / 稀疏文本 / PUA-CID 乱码)
        │
        ▼  [Step 2] pdf_parser_toolkit.py parse --mode auto [--ocr-pages ...]
  ┌─────────────────────────────────────────────────────────────────────────┐
  │ • 三层表格重建: find_tables → booktabs 水平矢量线 → 空白列对齐            │
  │ • 表内文本块原子去重 (coverage >= 0.85) + 跨页续表标记 (continues_prev)   │
  │ • 定向非重叠 OCR 覆盖 (中心点避开健康原生行 + 保留 garbled_provenance)    │
  │ • 安全页眉/页脚过滤: 仅隔离复现页眉页脚/页码；永不误删脚注/题注/公式/续行 │
  │ • 稀疏双栏守卫递归 XY-Cut 阅读顺序排序                                   │
  │ • [NEW V4] 逐页原生文本覆盖率对账 (coverage_ratio < 0.88):               │
  │   → 自动记录 low_coverage_pages[] + missing_lines[]                      │
  │   → 自动追加 block_type="recovered_fallback" (needs_review=true + bbox)  │
  └─────────────────────────────────────────────────────────────────────────┘
        │
        ▼  [Step 2b] 仅对标红页执行 pdf_parser_toolkit.py render
  仅渲染 low_coverage_pages / continues_prev 表 / OCR 乱码页 PNG 供定向视觉复核
        │
        ▼  [Step 3] /app/output/result.json + validate_output.py + verify_contract.py
  --structure 可选：直接适配任意 /input/case.json output_contract 与溯源门禁
```

---

## 2. 开源标杆综合与创新增量 / OSS Benchmarks & Innovation Deltas

| 开源标杆项目 | 借鉴的核心设计 | 本 Skill (V4) 针对 Harbor 容器环境的创新增量 |
|---|---|---|
| `opendatalab/MinerU` (~30k★) | PUA/CID 乱码信号阈值、表内文本原子去重、跨页续表保守边界、单调标题层级钳制、页眉页脚几何复现过滤 | 零 GPU 纯 Python 确定性几何引擎；**V4 新增逐页覆盖率对账与 `recovered_fallback` 自动补回**、**脚注/题注/公式/续行安全过滤保护** |
| `docling-project/docling` (~70k★) | 统一文档 IR（blocks / tables / equations / marginalia）与结构化导出契约 | `validate_output.py` 将 `--structure` 改为可选，直接适配任意 Harbor `case.json` 的 `output_contract` |
| `datalab-to/marker` (~41k★) | 混合 PDF 的逐页 OCR 路由与公式/段落清理 | **中心点非重叠选择性 OCR 覆盖**（`--ocr-pages` + 自动触发），保留 `garbled_provenance` 并配合标红页 `render` 复核 |
| `pymupdf/pymupdf4llm` | 快速原生块/词/矢量绘图提取 | **稀疏双栏守卫** + **booktabs 矢量横线 & 空白列对齐**开放科研表恢复 |

---

## 3. 依赖与快速使用 / Dependencies & Quick CLI Reference

- **必需依赖**：仅 Python 3.10+ 标准库（零外部强制依赖，任何 Python 环境均可运行 `--self-test`）。
- **可选增强后端（自动探测、优雅降级）**：`PyMuPDF` (`fitz`)、`pdfplumber`、`pdftotext`、`pdftoppm`、`tesseract` / `pytesseract`。

```bash
# Step 1: 探测环境与文档健康度
python3 -B scripts/pdf_parser_toolkit.py probe --input paper.pdf --out /app/work/probe.json

# Step 2: 解析 + 逐页覆盖率对账与缺失行自动补回
python3 -B scripts/pdf_parser_toolkit.py parse \
  --input paper.pdf --mode auto \
  --out-json /app/work/document_structure.json \
  --out-md /app/output/parsed_document.md

# Step 2b: 仅对标红存疑页（low_coverage_pages / 跨页表 / OCR 页）渲染 PNG
python3 -B scripts/pdf_parser_toolkit.py render \
  --input paper.pdf --pages 1,3 --dpi 180 --out-dir /app/work/pages

# Step 3: 契约与结构双验收（--structure 可按需省略）
python3 -B scripts/validate_output.py \
  --case /input/case.json --result /app/output/result.json \
  --structure /app/work/document_structure.json --report /app/work/audit_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

---

## 4. 自测验收 / Self-Tests

```bash
python3 -B scripts/pdf_parser_toolkit.py --self-test
python3 -B scripts/validate_output.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测覆盖：稀疏双栏守卫、真实双栏 XY-Cut、安全页眉页脚过滤（保护脚注/题注/公式/断句续行）、逐页覆盖率对账与 `recovered_fallback` 自动补回、booktabs/空白列无框表恢复与表内去重、选择性非重叠 OCR 覆盖、PUA/CID 与 LaTeX 平衡、`validate_output.py` 无 `--structure` 模式及 `verify_contract.py` 递归校验。

---

## 5. 维护信息 / Maintenance Metadata

- **Skill ID**: `reading-pdf-parser` (`product-arena-08-3027d350`)
- **Version**: `v4.0.0`
- **Repository**: `https://github.com/zongson/bohrium-buct-p1-skills/tree/main/submissions/product-arena-08-3027d350`
