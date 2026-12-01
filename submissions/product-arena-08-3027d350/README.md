# Scientific PDF Parser Skill

面向科研 PDF 的轻量 Agent Skill，确保「提得全、排得对、拆得清、核得回」，通过版面重排、页眉隔离、表格提取与异常诊断降低双栏串行与幻觉。

## 目录结构
```text
.
├── SKILL.md                 # 核心工作流与铁律
├── README.md                # 使用说明
├── GITHUB_URL.txt           # 公开仓库地址
├── scripts/
│   ├── pdf_helper.py        # 版面提取与轻量审计
│   └── verify_contract.py   # output_contract 校验
├── references/
│   └── field_checklist.md   # 字段、锚点与异常速查
└── examples/
    └── minimal_example.md   # 合成最小示例
```

## 依赖与降级
- **零强依赖**：Python 3.9+ 标准库。
- **PDF 后端**：`pymupdf`/`fitz` → `pdfplumber` → `pypdf`/`PyPDF2` → `pdftotext`。
- **异常渲染**：`pymupdf` 优先，缺省探测 `pdftoppm`。

## 三步用法
1. 版面提取：
   ```bash
   python -B scripts/pdf_helper.py extract --input <pdf_or_dir> --out-dir /app/work/pdf_parsed
   ```
2. 依 `reading_order.md`、`pages.json` 与 `references/field_checklist.md` 生成 `/app/output/result.json` 与 Markdown。
3. 核验：
   ```bash
   python -B scripts/pdf_helper.py audit --result /app/output/result.json --parsed /app/work/pdf_parsed/pages.json
   python -B scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 自检与限制
- 自检：`python -B scripts/pdf_helper.py --self-test`、`python -B scripts/verify_contract.py --self-test`。
- 加密、扫描或乱码页自动标异常并渲染 PNG 供视觉/OCR 接管，绝不靠猜。
- 不含预置答案或正式测试集，可直接复用于本地 PDF 解析。
