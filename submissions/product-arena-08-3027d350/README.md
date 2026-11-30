# Reading-01 V5：可审计科研 PDF 版式解析

将真实科研 PDF 解析为可回到页码与 `bbox` 的结构化 JSON、Markdown 和自动版式质量报告，重点处理双栏混排、页眉页脚隔离、开放表与跨页续表。解析结果与质量报告用于人工复核，不替代视觉确认或科研语义判断。

## V5 功能

- 行级双栏分带：兼顾短居中标题、全宽分隔、左右栏纵向重叠与稀疏元数据守卫。
- 复现页眉页脚隔离，脚注/题注/公式/续行强制保护。
- 开放 booktabs 横线表、严格数值空白表与跨页表 `table_groups` 行级来源链接。
- `page_coverage` 覆盖所有页并分别报告初始/最终覆盖率；缺失行重排回补而非堆到页尾。
- **单个 `parse` 默认同时生成 `layout_quality_report.md`**，列出低覆盖、跨页表、公式/字体/几何异常、OCR 尝试/成功页和未执行检查。
- 标准库即可自测；实际探测 `fitz/pdfplumber/pypdf/pdftotext/pdftoppm/tesseract`，无引擎不伪造 OCR/视觉状态。

## 调用步骤

```bash
python3 -B scripts/pdf_parser_toolkit.py probe --input paper.pdf --out /app/work/probe.json
python3 -B scripts/pdf_parser_toolkit.py parse --input paper.pdf --mode auto \
  --out-json /app/work/document_structure.json --out-md /app/output/parsed_document.md
# 默认第三产物：/app/work/layout_quality_report.md
python3 -B scripts/validate_output.py --case /input/case.json \
  --result /app/output/result.json --structure /app/work/document_structure.json \
  --report /app/work/audit_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 依赖、限制与复用

必需环境为 Python 3.10+ 标准库。按实际可用性选择 `fitz/pdfplumber/pypdf/pdftotext` 提取后端，`fitz/pdftoppm` 渲染后端；OCR 需要真实 tesseract。不得在 Skill 运行时静默联网安装依赖。

`pypdf` 和 `pdftotext` 是真实但几何近似/表格受限的降级后端，不与 PyMuPDF 的完整能力混为一谈。`ocr_pages_attempted` 与 `ocr_pages_applied` 分列。`render` 只生成图片，并不宣称看过图片；扫描页、复杂几何或 OCR 失败必须保留 `partial/unverifiable` 与具体不确定性。

复用时将工作中间件放在 `/app/work`，按原任务契约维护 `/app/output/result.json` 的 `case_id`、必需字段、`status/sources/uncertainty/change_records`，并对标红页执行实际渲染与人工查看。现有 IR、表格来源链接和质量报告可供后续增量修复，不要重排后丢弃原始定位。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python3 -B scripts/pdf_parser_toolkit.py --self-test
python3 -B scripts/validate_output.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测只验证确定性逻辑，不代表真实 PDF 的完整版式恢复、视觉合格、科学语义正确或正式评测结果。
