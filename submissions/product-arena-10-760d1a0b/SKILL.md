---
name: reading-literature-kg
description: "Build evidence-grounded, multi-paper scientific literature knowledge graphs (文献知识图谱构建 v5.0) from JATS/JSON/XML/Markdown corpora via a crisp 3-step direct-on-output pipeline: schema-adaptive ingestion with strict per-paper metadata isolation, direct /app/output/result.json authoring with flexible alias unwrapping, conservative merge + do_not_merge alignment, 1-command `query --auto` (4 deterministic evidence-backed queries), smart Greek/plural/hyphen-tolerant entity-mention grounding, GraphML/JSON export, and Harbor output_contract verification. Trigger for literature knowledge graph construction or Reading-15 tasks."
---

# Reading-15: 文献知识图谱构建 (`reading-literature-kg` v5.0)

## 1. 触发边界与核心四原则 / Scope & Four Engineering Pillars

- **触发条件 / Activate**: 从单篇或多篇科研论文抽取实体与关系、执行跨篇对齐与冲突记录、开展可回溯图谱查询、导出 GraphML/JSON 图谱，或执行 Harbor Reading-15 案例。
- **不触发 / Do NOT Activate**: 独立 RDF 纳米出版物构建（用 `reading-nanopublication`）或纯摘要型文献笔记。

融合 `HKUDS/LightRAG`、`microsoft/graphrag` 与 `Future-House/paper-qa` 的核心工程防线，严守四条红线：
1. **抽得准（Smart Normalized Evidence-Only Grounding）**：节点名或别名须在引用段落原文中接地。V5 引擎自动归一化希腊字母（`α↔alpha`, `β↔beta`, `μ↔mu`）、上下标（`CO₂↔CO2`）、连字符、英文单复数与篇别后缀（`(Paper 1)`/`[primary]`）：子串命中或词项重合 `>= 75%` 即 **PASS**，`50%–75%` 仅给 `REVIEW_WARN: partial_mention_match`（不误杀规范概念名），`< 50%` 才报 `HARD_ERROR: unmentioned_hallucinated_node` 拦截幻觉节点。区分 `author_claim` 与 `cited_prior_work`。
2. **连得对（Directed Condition-Scoped Relations）**：有向带类型边（`uses`, `compares`, `outperforms`, `supports`, `contradicts`, `measured_by`, `under_condition`, `evaluated_on`/`evaluates_on`, `reports`, `cites_as_prior_work`），闭世界端点，禁止自环与悬空边。
3. **对得齐（Metadata Isolation & Conservative Alignment）**：
   - `corpus-manifest.json` 独立定义每篇论文的 `source_id`/`doi`/`title`/`authors`/`sha256`；根级元数据仅属第一篇，**严禁复制到第二篇**。
   - 同篇多格式文件（如 `secondary-material.json` + `secondary-publisher.xml`）属 `same_paper_duplicate_format`，**绝不算跨篇证据**。
   - 共享通用方法/材料术语不代表同一物理样品或条件；多篇图谱必须同时记录 `merge`（概念/指标级）与 `do_not_merge`（样品/条件差异级）。
4. **查得到、回得去（JATS Provenance & 1-Command Auto-Query）**：
   - 每条节点/边必须带 `{source_id, paragraph_id, quote, locator_type}`。JATS-only 语料固定使用 `locator_type: "jats_paragraph_id"`，**严禁伪造 `pdf_page` 或 `"Page 1"`**。
   - `query --auto --write-back` 一条命令自动执行 **4 个真实确定性查询**（`compare`, `path`, `neighborhood`, `alias` 歧义检测或 `verify_relation` `indeterminate` 探测）并直接写回结果 JSON，零手工 `query_specs.json` 摩擦。

---

## 2. 极简三步直出流水线 / Crisp 3-Step Direct Pipeline (64 req / 900s)

> **V5 省轮次核心机制**：`align`、`query`、`audit` 全部支持直接读取 `/app/output/result.json`（自动解包根级或 `knowledge_graph`/`graph`/`kg`，兼容 `nodes`/`entities`、`edges`/`relations`/`triples`、`alignment_decisions`/`alignments`、`queries`/`query_results`），彻底省去中间草稿反复改写！

### Step 1: 读契约 + 一键多篇语料入库 (`ingest`)
先读取 `/input/case.json`（锁定 `case_id` 与全部 `output_contract` 字段）、`/input/task.md` 以及 [field_checklist.md](references/field_checklist.md)，然后执行入库：
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py ingest \
  --input-dir /input \
  --out /app/work/corpus_index.json
```
自动递归解析双独立论文及其 JSON/JATS/XML/MD/TXT 材料，输出隔离后的 `papers`、`duplicate_format_groups` 与 `(source_id, paragraph_id) -> text` 索引。V5 同步在 `corpus_index.json` 写入 `shared_entity_candidates[]` / `alignment_suggestions[]`，并默认生成 `/app/work/shared_entity_candidates.md`（可用 `--candidates-out` 改路径）：含跨篇频次、篇级 `source_id`、真实 `paragraph_id` 与短引。**全部仅是 `decision: candidate`、`auto_merge: false` 的检索提示，绝不自动合并**；同篇多格式不计跨篇频次。行内公式存疑时回查 `secondary-publisher.xml`。

### Step 2: 直写 `/app/output/result.json` + 对齐与一键查询 (`align` & `query --auto`)
按 `/input/case.json` 的 `output_contract` 与 [kg_schema_and_alignment_rules.md](references/kg_schema_and_alignment_rules.md) 直接落盘 `/app/output/result.json`（两轮抽全核心实体、有向条件边、独立 `papers[]` 与初步 `alignment_decisions[]`），随后直接对 `/app/output/result.json` 运行对齐候选检测与 4 路确定性自动查询：
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py align \
  --kg /app/output/result.json \
  --corpus /app/work/corpus_index.json \
  --out /app/work/alignment_candidates.json

python3 -B /skills/weekly-skill/scripts/kg_engine.py query \
  --kg /app/output/result.json \
  --auto \
  --out /app/work/query_results.json \
  --write-back
```
- 联合审阅 ingest 的共享候选表与 `/app/work/alignment_candidates.json`，在 `/app/output/result.json` 的 `alignment_decisions[]` 中补齐有双篇证据的 `merge`、有 `condition_difference` 的 `do_not_merge` 及 `same_paper_duplicate_format`；候选本身不是合并决定。
- 若任务指定了特定问题，可改用 `--queries /app/work/query_specs.json --write-back` 替代 `--auto`。

### Step 3: 全图审计导出 GraphML/JSON + 契约终检 (`audit` & `verify_contract.py`)
```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py audit \
  --corpus /app/work/corpus_index.json \
  --kg /app/output/result.json \
  --case /input/case.json \
  --out-graphml /app/output/knowledge_graph.graphml \
  --out-json /app/output/knowledge_graph.json \
  --report /app/work/audit_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
- `audit` 强制两篇均有实质节点和独立 `papers[]` 元数据；每条节点/边具有 `source_id`、真实 `paragraph_id`、连续规范化原文短引。合法且已入库的 JATS `p1`/`p2` 不当 PDF 页码，虚假 `page_1`/`pdf_page` 才是硬错。另拦截 DOI 串篇、自环/悬空边、同篇多格式冒充跨篇、只有条件文字却没有 `do_not_merge` 决策，以及少于 3 条或空载荷/重复 ID 的伪查询。`--auto` 正常仍回写 4 条真实查询。
- 若任一门禁返回非零退出码，按报错逐条修复 `/app/output/result.json` 后重跑直至双双 `passed: true`。

---

## 3. 交付物与异常处理 / Deliverables & Fallbacks

- `/app/output/result.json`（精确 `case_id` + 全部 `output_contract` 字段 + 图谱主结果 + 诚实 `status`（`completed` | `partial` | `unverifiable` | `refused`）/`sources`/`uncertainty`/`change_records`）
- `/app/output/knowledge_graph.json` 与 `/app/output/knowledge_graph.graphml`（含节点 `source_ids` 与边 `evidence_anchors`）
- **异常边界**：材料缺失、公式无法唯一还原、跨篇数值矛盾或实体同名歧义，一律诚实写入 `uncertainty` 并在查询中标 `indeterminate`/`ambiguous`，绝不猜测补全。

## 4. 随附资源 / Bundled Resources

- `scripts/kg_engine.py`：零依赖 Python 3 V5 图谱入库、直读 `result.json` 对齐、1 命令 `query --auto` + 5 模式查询、智能归一化接地审计与 GraphML/JSON 导出引擎（`--self-test`）。
- `scripts/verify_contract.py`：递归校验 `/app/output/result.json` 与 `/input/case.json` 契约一致（`--self-test`）。
- `references/field_checklist.md`：高频失分陷阱与自动/语义分工核对卡。
- `references/kg_schema_and_alignment_rules.md`：实体/关系本体、跨篇对齐矩阵、JATS 溯源与增量更新规范。
- `examples/minimal_example.md`：V5 三步直出最小端到端示例（**示例 — 非正式评测答案**）。
