# 边界现场核对卡 — Reading-01（混合扫描页、稀疏双栏与无框三线表）

- **典型陷阱（虚构示意）**：第 3 页存在原生表题和页脚，但正文/表体为扫描图像或无竖线 booktabs 三线表；或某页左右仅有少量短行（稀疏双栏，如投稿日期与 DOI 左右排布），错误拆成双栏顺序，或把表内文本重复混入正文。
- **脚本自动处理（`pdf_parser_toolkit.py` v3.0）**：
  1. **稀疏双栏守卫**：要求左右两侧均存在多行（≥ 2 行）、垂直跨度充分（≥ max(36pt, 0.06×页高)）、垂直区间存在重叠且中央留白清晰（≥ max(12pt, 0.025×页宽)），避免将对齐短语误判为双栏。
  2. **开放式三线表恢复与去重**：除原生 `find_tables` / `pdfplumber` 外，依次启用矢量横线几何（`booktabs_vector`）与空白列对齐（`whitespace_alignment`）恢复开放科研表格，并原子过滤覆盖率 ≥ 0.85 的表内重复文本块。
  3. **定向非重叠 OCR 覆盖**：对无文字层（`< 80` 字符）、PUA/CID 乱码或显式 `--ocr-pages 1,3-5` 页面调用 `pdftoppm`/`fitz` + `tesseract`（或 `pytesseract`），仅在中心点不与健康原生块重叠处补入 OCR 行，并将被替换的原始乱码文本保留在 `garbled_provenance`。
- **Agent 必须视觉裁定**：使用 `render` 子命令渲染存疑页：
  ```bash
  python3 /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
    --input /input/<target.pdf> --pages 3 --dpi 180 --out-dir /app/work/pages
  ```
  核对合并单元格空位、负号、上下标、希腊字母及跨页续表（`continues_prev: true`）首尾行归属；客观看不清处标注 `[UNREADABLE: pN bbox=...]` 并如实写入 `uncertainty`，最后跑完 `validate_output.py` 与 `verify_contract.py`。
