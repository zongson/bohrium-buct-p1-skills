# 文献总结与结构化笔记 — 精准锚定精锐版 (`vA`)

面向真实科研论文的结构化笔记 Skill，确保**章节对得上、条件留得住、锚点找得回、笔记用得上**。

## 核心特点

- **双栏感知与段落级锚点索引 (`scripts/notes_helper.py`)**：自动处理双栏 PDF 阅读序并去除重复页眉页脚，同步生成原文章节骨架 `outline.json`（含定量指标、图表引用、条件/局限线索、术语缩写）与逐段带 `[Sxx p.N ¶M]` 锚点的 `indexed_paper.md`。
- **零中间层直出双产物**：直连 `/input/` 与 `/app/output/result.json` + `/app/output/structured_notes.md`，涵盖论文卡片、章节对齐笔记、归并知识点、机/人审边界与诚实留白。
- **防卡死复核**：`audit` 核查章节覆盖、数值保留、页码锚点合法性与核心要素，全部启发式检查仅输出 `ADVISORY`（退出码 `0`）；`verify_contract.py` 执行递归契约终检。

## 依赖与自测

- Python 3.10+（零硬依赖），PDF 解析按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 降级。
- 自测：`python3 -B scripts/notes_helper.py --self-test`、`python3 -B scripts/verify_contract.py --self-test`。
