# 深度结构化笔记 Schema 与复核指南（Note Schema Guide）

## 1. 四层可复用知识结构

1. **论文卡片（Paper Card — 跨论文横向可比）**
   - `research_question` / `data_and_sample` / `method_and_preconditions` / `quantitative_findings`（数值+单位+基线+统计量）/ `conclusions_and_limitations`。
2. **章节对齐笔记（Section-Aligned Notes — 忠实原论证链）**
   - 严格遵循 `paper_index.json` 的 `sections` 顺序（`sec_id`、`title`），记录每节目的、关键论断、引用的 `Fig./Table`、以及 `follows_from` / `leads_to` 承接关系。
3. **原子知识点（Claim–Condition–Evidence Triples）**
   - 按 `concept` / `variable` / `method` / `finding` / `limitation` 分类。
   - 每条包含：`canonical_term`（首现 `全称 (ABBR)`）、`aliases`、`claim`、`validity_conditions`、`evidence_anchor`（`[Sxx p.N ¶M]`）。
4. **复核与异常边界**
   - `machine_verifiable`：标题、章节号、精确数值与单位、图表编号、段落锚点、缩写展开一致。
   - `human_review_required`：研究新颖性、外部泛化性、未明说假设、实验设计公平性。
   - 未报告项统一写 `not_reported`，不确定/材料冲突项写 `uncertain` 并附双方锚点。
