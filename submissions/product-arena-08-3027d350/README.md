# Reading-01｜科研文献文档解析 Skill (`reading-pdf-parser` v3.0)

面向 Harbor DeepSeek Harness（64 请求 / 900 秒预算）的零强制依赖科研 PDF 文档解析 Skill，将原始学术 PDF 稳定还原为**可溯源、排得对、拆得清、核得回**的结构化 JSON IR 与 Markdown 稿件。

---

## 1. 架构总览 / Architecture

```text
/input/case.json + /input/task.md + /input/<paper.pdf>
        │
        ▼  [1] pdf_parser_toolkit.py probe
  后端检测 (fitz / pdfplumber / pdftotext / pdftoppm / tesseract) + 逐页健康扫描 (加密 / 稀疏文本 / PUA-CID 乱码)
        │
        ▼  [2] pdf_parser_toolkit.py parse --mode auto [--ocr-pages ...]
  ┌─────────────────────────────────────────────────────────────────────┐
  │ • 三层表格重建: find_tables → booktabs 水平矢量线 → 空白列对齐        │
  │ • 表内文本块原子去重 (coverage >= 0.85) + 跨页续表标记               │
  │ • 定向非重叠 OCR 覆盖 (中心点避开健康原生行 + 保留 garbled_provenance)│
  │ • 页眉/页脚/页码跨页复现隔离 → marginalia[]                          │
  │ • 稀疏双栏守卫递归 XY-Cut 阅读顺序排序                               │
  │ • 连字/断词连字符修复 + 单调章节层级树 + 公式编号与 LaTeX 平衡校验    │
  └─────────────────────────────────────────────────────────────────────┘
        │
        ▼  [3] Early Checkpoint (/app/output/result.json) + pdf_parser_toolkit.py render
  对存疑三线表/公式/OCR页输出 PNG 供视觉复核与定向修补
        │
        ▼  [4] validate_output.py + verify_contract.py
  自动核验 output_contract、case_id、页码/bbox 锚点、阅读顺序单调性与乱码诚实性
```

---

## 2. 开源标杆综合与创新增量 / OSS Benchmarks & Innovation Deltas

| 开源标杆项目 | 借鉴的核心设计 | 本 Skill (V3) 针对 Harbor 容器环境的创新增量 |
|---|---|---|
| `opendatalab/MinerU` (~30k★) | PUA/CID 乱码信号阈值、表内文本原子去重、跨页续表保守边界、单调标题层级钳制、页眉页脚几何复现过滤 | 无需 GPU/深度学习权重，以纯 Python 确定性几何引擎实现同等保护；新增 `garbled_provenance` 溯源记录 |
| `docling-project/docling` (~70k★) | 统一文档 IR（blocks / tables / equations / marginalia）与结构化导出契约 | 原生绑定 Harbor `case.json` 的 `output_contract` 与 `validate_output.py` + `verify_contract.py` 双重门禁 |
| `datalab-to/marker` (~41k★) | 混合 PDF 的逐页 OCR 路由与公式/段落清理 | 新增**中心点非重叠选择性 OCR 覆盖**（`--ocr-pages` + 自动触发），保留健康原生文本零重复，且支持 `render` 视觉复核 |
| `pymupdf/pymupdf4llm` | 快速原生块/词/矢量绘图提取 | 新增**稀疏双栏守卫**（要求左右栏多行、垂直跨度充足且中缝清晰）+ **booktabs 矢量横线 & 空白列对齐**开放科研表恢复 |

---

## 3. 依赖与运行环境 / Dependencies

- **必需依赖**：仅 Python 3.9+ 标准库（零外部强制依赖，任何 Python 环境均可运行 `--self-test` 与文本回退）。
- **可选增强后端（自动探测、优雅降级）**：
  - PDF 几何与表格：`PyMuPDF` (`fitz`)、`pdfplumber`、`pdftotext` (Poppler)
  - 视觉渲染与 OCR：`pdftoppm` (Poppler)、`tesseract`（及 `chi_sim`/`eng` 语言包）或 `pytesseract`

---

## 4. 快速使用 / Usage

```bash
# 1) 探测环境与文档健康度
python3 scripts/pdf_parser_toolkit.py probe --input paper.pdf --out /app/work/probe.json

# 2) 解析为结构化 IR 与带锚点 Markdown（自动路由乱码/扫描页 OCR）
python3 scripts/pdf_parser_toolkit.py parse \
  --input paper.pdf --mode auto \
  --out-json /app/output/document_structure.json \
  --out-md /app/output/parsed_document.md

# 2b) 对指定页面强制执行定向 OCR 覆盖
python3 scripts/pdf_parser_toolkit.py parse \
  --input paper.pdf --mode auto --ocr-pages 1,3-5 --ocr-dpi 240 \
  --out-json /app/output/document_structure.json \
  --out-md /app/output/parsed_document.md

# 3) 渲染存疑页面为 PNG 供视觉核对
python3 scripts/pdf_parser_toolkit.py render \
  --input paper.pdf --pages 1,3 --dpi 180 --out-dir /app/work/pages

# 4) 契约与结构双验收
python3 scripts/validate_output.py \
  --case /input/case.json --result /app/output/result.json \
  --structure /app/output/document_structure.json --report /app/work/audit_report.json
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

---

## 5. 自测验收 / Self-Tests

所有脚本内置零外部依赖单元测试（使用 `python3 -B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/pdf_parser_toolkit.py --self-test
python3 -B scripts/validate_output.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测覆盖：稀疏双栏守卫 vs 真实双栏 XY-Cut、booktabs 矢量表重建与表内文本去重、纯空白列无框表恢复、选择性非重叠 OCR 覆盖与乱码溯源保留、PUA/CID 检出、连字/断词修复、公式配对与 LaTeX 平衡、标题层级钳制、以及 Harbor `output_contract` 递归校验。

---

## 6. 适用范围与局限 / Scope & Limitations

- **适用**：单栏/双栏/混合跨栏科研论文、含开放三线表的化学/生物/工程/AI 文献、局部字体乱码或含少量扫描页的混合 PDF。
- **局限**：
  - 高度倾斜的纯照片扫描件、手写批注或极复杂多级嵌套合并单元格表格仍需借助 `render` 输出 PNG 并结合 Agent 视觉复核。
  - 若运行容器未预装 `tesseract`，工具不会伪造 OCR 结果，而是如实写入 `uncertainty` 并指导视觉核对或标注 `[UNREADABLE]`。

---

## 7. 维护信息 / Maintenance Metadata

- **Skill ID**: `reading-pdf-parser` (`product-arena-08-3027d350`)
- **Version**: `v3.0.0`
- **License / Reuse**: 自包含 UTF-8 文本与标准库脚本，可直接迁移至任意科研文献解析管线。
