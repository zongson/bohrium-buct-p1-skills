# Scientific PDF Parser — Precision Layout Micro-Engine (`vA`)

面向真实科研 PDF 的轻量高精度版面解析 Skill，聚焦**双栏阅读序还原、三线表内嵌提取、上下标与公式保真、结构层级与可核验锚点**。

## 核心特点

- **Span 级几何解析 (`scripts/pdf_helper.py`)**：基于 PyMuPDF `dict` 提取字号、粗体与基线偏移，自动识别标题、脚注、上下标 (`^{}`/`_{}`)、编号公式 (`[p.N eq.K]`) 与题注，动态检测双栏纵缝并修复跨行连字符。
- **表格去重内嵌 + 续表检测**：结合 PyMuPDF 与 `pdfplumber`（支持学术三线表）提取表格，自动剔除重复正文块并按真实纵向位置内嵌，跨页同列宽表格标记 `likely_continuation`。
- **异常诚实降级**：自动识别加密、扫描页 (`scan_suspected`) 与乱码字体 (`garbled_font`)，渲染 PNG 并在可用时按需触发 `tesseract` OCR 标记。
- **两级严控审计**：`audit` 仅在 JSON 非法/为空时返回非零，其余均为 `ADVISORY`（退出码 `0`）；`verify_contract.py` 执行递归契约终检。

## 依赖与运行

- Python 3.10+（核心仅标准库）；按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 优雅降级，可选 `tesseract` / `pdftoppm`。
- 快速自测：`python3 -B scripts/pdf_helper.py --self-test`、`python3 -B scripts/verify_contract.py --self-test`。
