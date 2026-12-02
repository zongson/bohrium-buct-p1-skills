# Literature Translation Skill — Invariant-Masked Engine (`vB`)

面向科研文献的**不变量掩码保护与双通道审校翻译引擎**。相比纯提示词翻译，将容易被 LLM 顺手改坏的公式、引用、图表编号、长文分块边界与跨章节术语一致性下沉为确定性 Python 引擎。

## 核心架构优势
1. **确定性不变量掩码与还原 (`extract` + `verify --restore`)**：自动将 `$...$`/`$$...$$`、`\cite{}`/`[1-3]`/`(Author, YYYY)`、`Fig./Table/Eq.` 锁为不可变占位符 `⟦FORM_k⟧`/`⟦CITE_k⟧`/`⟦REF_k⟧`，译完一键精确还原。
2. **跨栏分段 + 分块续译 (`chunks`)**：双栏 PDF 阅读顺序校正、跨页续段标记、3,500 字符安全分块与 `section_role` 标注。
3. **跨章节术语回扫 + 否定/让步极性审校 + 一键双语渲染**：输出结构化 `ADVISORY`（退出码 `0`）报告并同步生成 `/app/output/bilingual_translation.md`。

## 依赖与自检
- Python 3.9+（零强制第三方依赖；PDF 自动适配 `fitz`/`pdfplumber`/`pypdf`/`pdftotext`）。
- 完整流程见 [SKILL.md](SKILL.md)，自检命令：`python3 -B scripts/trans_engine.py --self-test`。
