# Writing-13: `writing-latex-compiler` (V5)

双模式学术 LaTeX 写作、模板迁移与工程排错 Skill：保留 V4 的自动主文件发现、期刊模板容错静态审计、根因/级联日志分离、隔离多遍 SHA-256 收敛与 PNG 预览，新增**不依赖多模态的真实 PDF bbox/字号/缺字风险/字体嵌入审计**。

## V5 架构与增量

```text
/input 材料或已有工程
  → /app/work/project（只编辑副本）
  → probe（TeX/CJK/PDF 工具 + 自动主文件 + 引擎/Bib 推荐）
  → static-audit（跨文件客观硬错与非阻塞建议）
  → build（隔离、多遍、aux/bbl/toc/out 哈希收敛）
       ├─ PDF + LOG + PNG（可用时）
       └─ pdf_layout_audit.json（自动）
  → pdf-audit（可对既有 PDF 独立复跑）
  → 视觉/语义复核 + verify_contract.py
```

1. **双模式**：Mode A 从笔记/Markdown/数据表生成出版级源码；Mode B 修复既有单文件或多文件工程。
2. **自动主文件**：`probe`、`static-audit`、`build` 均可省略 `--tex`，从 `--project-root` 识别主文件并排除 `subfiles` 子文件。
3. **真实收敛**：编译在隔离目录以 `-no-shell-escape` 运行，要求辅助文件 SHA-256 稳定且无 rerun 信号；不以单次编译 rc=0 冒充完成。
4. **V5 PDF 几何**：逐页文本 bbox 超页（2 pt 容差）、畸形 bbox、保守极端字号、PUA/CID/U+FFFD 缺字风险，提供页码/bbox 定位。
5. **V5 字体可移植性**：解析 `pdffonts` 的可变宽度行，列出 `emb=no` 字体；不把未嵌入或缺字风险当作客观编译失败。
6. **两级严重度**：缺失/不可读输入和真实源码/编译硬错 rc=1；几何、缺字、未嵌入字体等启发式 `ADVISORY_WARN` 默认 rc=0，避免误报驱动过度修改。

## 依赖与降级

- Python 3.9+ 标准库；零强制 `pip` 依赖。
- 可选 TeX：`xelatex`/`pdflatex`/`lualatex`/`bibtex`/`biber`；缺失时 `build` 诚实返回 `compiler_unavailable`。
- 可选几何后端：PyMuPDF (`fitz`) 优先；否则 `pdftotext -bbox-layout` 提供页/词 bbox，但字号字段为 `null`。
- 可选 `pdffonts`：缺失时 `font_audit.status="unavailable"`；可选 `pdftoppm`：缺失时不伪造 PNG 预览。
- 现有 PDF 但无几何工具时审计为 `partial`、rc=0；PDF 不存在或所有可用后端均无法读取时 rc=1。

## 调用摘要

```bash
python3 -B scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project --out /app/work/probe.json
python3 -B scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project --out /app/work/static_audit.json
python3 -B scripts/latex_build_and_audit.py build \
  --project-root /app/work/project --out-dir /app/output \
  --preview-dir /app/output/previews --engine auto --bib auto \
  --max-passes 6 --timeout 180 --pass-timeout 90 \
  --report /app/work/build_report.json
python3 -B scripts/latex_build_and_audit.py pdf-audit \
  --pdf /app/output/main.pdf --out /app/work/pdf_layout_audit.json
python3 -B scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log --out /app/work/log_diag.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

完整参数、双模式执行顺序与交付字段见 `SKILL.md`；逐字一致的最小合成示例见 `examples/minimal_example.md`。写作配方、审计阈值和限制见 `references/latex_diagnostics_and_recipes.md`，现场复核见 `references/field_checklist.md`。

## 自测

```bash
python3 -B scripts/latex_build_and_audit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

主自测覆盖 V4 的自动发现、递归引用、模板容错、表格/数学硬错、日志根因、字体替换建议与收敛；V5 另覆盖正常 18 pt 标题/7 pt 脚注/CJK/希腊字母零误报，合成 bbox 溢出/极端字号/缺字风险可检出，`pdffonts` 嵌入列解析，以及缺失 PDF 的客观错误。自测不需要 TeX 或真实科研案例。

## 限制与维护

- 文本 bbox 不能证明图像内容、语义或所有 `.notdef` 渲染均正确；审计用于定位复核，不替代视觉与事实核对。
- 未嵌入 Base-14 等字体可能是可接受的便携性权衡，因此只警告；续表/排版风格也不由几何信号自动改写。
- Skill ID：`writing-latex-compiler`；Challenge：`product-arena-07-865de7e4`；版本：`v5.0.0`。
