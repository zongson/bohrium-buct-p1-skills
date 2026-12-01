# LaTeX 写作与编译 Skill (`latex-writing-compilation`)

面向科研论文的 LaTeX 写作、模板适配、排错与可复现编译 Skill，紧扣**编译得通、改得对、交得可用、复现得了**。

## 适用与限制
- **适用**：新稿撰写、模板迁移、公式对齐、三线表控宽、`\cite`/`\ref` 核对、多遍编译与排错。
- **限制**：不硬编码文件名；缺依赖或素材不足时降级并标明人工确认项，不编造事实。

## 环境依赖
- **必需**：Python 3.8+（零第三方依赖）、TeX Live / MiKTeX（`xelatex`/`pdflatex`、`bibtex`/`biber`）。
- **可选**：`pdftoppm` 或 PyMuPDF (`fitz`)，缺失时记 `ADVISORY` 跳过预览。

## 目录结构
```text
├── SKILL.md                 # 核心指令与 3 步工作流
├── README.md                # 说明文档
├── scripts/
│   ├── tex_helper.py        # 探测 + 多遍编译/日志解析/PNG
│   └── verify_contract.py   # result.json 契约校验
├── references/
│   └── field_checklist.md   # 复现字段与规范速查
└── examples/
    └── minimal_example.md   # 合成最小示例
```

## 三步用法
1. 探测结构与环境：
   ```bash
   python -B scripts/tex_helper.py inspect --dir /input
   ```
2. 在 `/app/work` 撰写或修复源码，将完整 `.tex`/`.bib`/配套文件写入 `/app/output/`。
3. 编译并终检：
   ```bash
   python -B scripts/tex_helper.py build --tex /app/output/<main.tex> --out-dir /app/output --engine auto
   python -B scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 自检与复用
```bash
python -B scripts/tex_helper.py --self-test
python -B scripts/verify_contract.py --self-test
```
纯文本零依赖包，可直接挂载至 Agent 或作为命令行工具复用。
