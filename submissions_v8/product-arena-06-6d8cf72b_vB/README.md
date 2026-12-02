# 文献总结与结构化笔记 — 深度论证骨架与证据原子引擎 (`vB`)

面向真实科研论文的深度结构化笔记 Skill，通过确定性前置证据抽取 + 多维可复用卡片合成，确保**章节论证对得上、前提边界留得住、段落锚点找得回、知识条目用得上**。

## 架构组件

- `scripts/paper_indexer.py`：双栏感知解析器 + 确定性证据原子预抽取器（`sections`、`glossary_candidates`、`evidence_atoms`、`boundary_cues`、`figure_table_map`）与带 `[Sxx p.N ¶M]` 锚点的 `anchored_text.md`。
- `scripts/note_auditor.py`：交叉核验章节 ID 与页码锚点合法性、章节/数值召回、缩写首现展开、核心要素与机/人审边界（全部启发式检查仅输出 `ADVISORY`，退出码 `0`）。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/note_schema_guide.md` 与 `examples/minimal_example.md`：Schema 规范与合成调用示例。

## 依赖与自测

- Python 3.10+（核心零硬依赖），PDF 解析按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 降级。
- 自测：`python3 -B scripts/paper_indexer.py --self-test`、`python3 -B scripts/note_auditor.py --self-test`。
