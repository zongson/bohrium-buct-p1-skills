---
name: reading-literature-kg
description: "Build evidence-grounded, multi-paper scientific literature knowledge graphs (文献知识图谱构建) from JATS/JSON/XML/Markdown corpora with strict per-paper metadata isolation, JATS paragraph_id verbatim grounding, entity-mention verification, conservative cross-paper alignment (merge + do_not_merge), 5-mode deterministic querying (including ambiguous-alias protection), GraphML/JSON export, and Harbor output_contract verification. Trigger for literature knowledge graph construction or Reading-15 tasks."
---

# Reading-15: 文献知识图谱构建 (`reading-literature-kg`)

## 1. 触发边界与核心四原则 / Scope & Four Engineering Pillars

- **触发条件 / Activate**: 从单篇或多篇科研论文抽取实体与关系、开展跨篇实体对齐与冲突记录、执行可回溯图谱查询、导出 GraphML/JSON 图谱，或执行 Harbor Reading-15 案例。
- **不触发 / Do NOT Activate**: 独立 RDF 纳米出版物生成或纯摘要型文献笔记。

融合 `HKUDS/LightRAG`（两轮抽取与全图溯源修复）、`microsoft/graphrag`（多文档结构化图谱与条件隔离）及 `Future-House/paper-qa`（原文片段硬锚定）的设计原则，严守四条红线：
1. **抽得准（Evidence-Only Grounding）**：每个节点的 `name` 或至少一个 `alias` 必须真实出现在其引用段落原文中；严禁凭常识补造背景概念，区分 `author_claim` 与 `cited_prior_work`。
2. **连得对（Directed Condition-Scoped Relations）**：有向带类型边（`uses`, `compares`, `outperforms`, `supports`, `contradicts`, `measured_by`, `under_condition`, `evaluated_on`, `reports`, `cites_as_prior_work`），闭世界端点，禁止自环与悬空边。
3. **对得齐（Metadata Isolation & Conservative Alignment）**：
   - `corpus-manifest.json` 独立定义每篇论文的 `source_id`/`doi`/`title`/`authors`/`sha256`；根级 DOI/title/authors 仅属第一篇，**严禁复制到第二篇**。
   - 同一篇论文的多格式文件（如 `secondary-material.json` 与 `secondary-publisher.xml`）属 `same_paper_duplicate_format`，**绝不算跨篇证据**。
   - 共享通用方法/材料术语不代表同一物理样品、模型实例或实验条件；必须同时记录有依据的 `merge` 与 `do_not_merge`（含条件差异/同名冲突）。
4. **查得到、回得去（JATS Provenance & 5-Mode Queries）**：
   - 每条节点/边必须带 `{source_id, paragraph_id, quote, locator_type}`。JATS-only 语料固定使用 `locator_type: "jats_paragraph_id"`，**严禁伪造 `pdf_page` 或自建“第 1 页”**。
   - 至少执行 **3 个真实查询**（`compare`, `path`, `neighborhood`, `verify_relation`, `alias`），同名歧义返回 `status: "ambiguous"`，无证据关系明确标 `indeterminate`。

---

## 2. 契约优先工作流 / Contract-First Execution SOP (64 req / 900s)

> **核心纪律**：第一步先读 `/input/case.json` 的 `case_id` 与 `output_contract` 以及 `task.md`，直接按契约字段组织数据结构，避免多轮格式返工；完成初版图谱后先落盘 `/app/output/result.json` 检查点，再审计修补。

### Step 0: 读取输入契约与核对卡 / Read Contract & Checklist
1. 读取 `/input/case.json`（锁定 `case_id` 与全部 `output_contract` 字段）及 `/input/task.md`。
2. 速览 [field_checklist.md](references/field_checklist.md) 与 [kg_schema_and_alignment_rules.md](references/kg_schema_and_alignment_rules.md)。

### Step 1: 模式自适应多篇语料入库 / Schema-Adaptive Corpus Ingestion
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py ingest \
  --input-dir /input \
  --out /app/work/corpus_index.json
```
自动递归解析 `corpus-manifest.json`、`primary-material.json`、`secondary-material.json`、`material.json`、JATS `*.xml`（`<p>`, `<sec>`, `<abstract>`, `<caption>`）及 `.md`/`.txt` 回退格式，输出隔离后的 `papers`、`duplicate_format_groups` 和 `(source_id, paragraph_id) -> text` 索引。行内公式/上下标存疑时核对 `secondary-publisher.xml`；不推断缺失图像像素或未提供的补充附件数值。

### Step 2: 两轮抽取与保守跨篇对齐 / Grounded Extraction & Alignment
按 [kg_schema_and_alignment_rules.md](references/kg_schema_and_alignment_rules.md) 分两轮构造 `/app/work/kg_draft.json`（Pass 1 逐篇抽取核心实体与关系；Pass 2 补漏实验条件、指标与比较边界），随后检测候选对齐对：
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py align \
  --kg /app/work/kg_draft.json \
  --corpus /app/work/corpus_index.json \
  --out /app/work/alignment_candidates.json
```
逐对人工/语义裁定并写入 `alignment_decisions[]`：明确区分概念级 `merge`、不同样品/条件的 `do_not_merge`（附 `condition_difference`）以及 `same_paper_duplicate_format`。

### Step 3: 执行 ≥3 个确定性图谱查询 / Execute ≥3 Deterministic Queries
构造 `/app/work/query_specs.json` 并运行（覆盖 `compare`、`path`、`verify_relation`、`neighborhood`、`alias`）：
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py query \
  --kg /app/work/kg_draft.json \
  --queries /app/work/query_specs.json \
  --out /app/work/query_results.json
```
将执行结果写回 `/app/work/kg_draft.json` 的 `queries[]`：
- 至少包含 1 个跨篇分条件对比（`compare`）、1 个多跳证据路径（`path`）与 1 个未报告/歧义探测（`verify_relation` 返回 `indeterminate` 或 `alias` 对跨篇同名简称返回 `ambiguous`）。

### Step 4: 全图溯源与提及接地审计 + 导出 / Audit & Export
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py audit \
  --corpus /app/work/corpus_index.json \
  --kg /app/work/kg_draft.json \
  --case /input/case.json \
  --out-graphml /app/output/knowledge_graph.graphml \
  --out-json /app/output/knowledge_graph.json \
  --report /app/work/audit_report.json
```
强制校验：实体名/别名在引文段落真实出现（拦截 `unmentioned_hallucinated_node`）、原文短引匹配、零伪造 PDF 页码、零 Paper-1→Paper-2 元数据污染、零自环/悬空边、零同篇多格式冒充跨篇、`alignment_decisions` 完整以及 `>=3` 条真实查询。若返回非零退出码，逐条修复 `errors` 后重跑直至 `passed: true`。

### Step 5: 写入 `/app/output/result.json` 并做契约终检 / Contract Gate
将 `case_id`、全部 `output_contract` 字段、图谱主结果、`status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty` 与 `change_records` 写入 `/app/output/result.json`，执行终检：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 3. 交付物与异常处理 / Deliverables & Fallbacks

- `/app/output/result.json`（契约全字段 + `case_id` + 诚实 `status`/`sources`/`uncertainty`/`change_records`）
- `/app/output/knowledge_graph.json` 与 `/app/output/knowledge_graph.graphml`（含节点 `source_ids` 与边 `evidence_anchors`）
- **异常边界**：材料缺失、公式无法唯一还原、跨篇数值矛盾或实体同名歧义，一律诚实写入 `uncertainty` 并在查询中标 `indeterminate`/`ambiguous`，绝不猜测补全。

## 4. 随附资源 / Bundled Resources

- `scripts/kg_engine.py`：零依赖 Python 3 图谱入库、对齐候选、5 模式查询、全图审计与 GraphML/JSON 导出引擎（`--self-test`）。
- `scripts/verify_contract.py`：递归校验 `/app/output/result.json` 与 `/input/case.json` 契约一致（`--self-test`）。
- `references/field_checklist.md`：高频失分陷阱与自动/语义分工核对卡。
- `references/kg_schema_and_alignment_rules.md`：实体/关系本体、跨篇对齐矩阵、JATS 溯源与增量更新规范。
- `examples/minimal_example.md`：最小端到端调用示例（**示例 — 非正式评测答案**）。
