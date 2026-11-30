---
name: reading-literature-kg
description: "Build evidence-grounded dual-paper scientific literature knowledge graphs (文献知识图谱构建 V5) from JATS/JSON/XML/Markdown via direct result.json authoring; one-step isolated ingest plus shared cross-paper candidate entities for two extraction passes, 4-mode real query --auto --write-back, normalized mention grounding, source-condition conflict handling, closed-world audit, and GraphML/JSON export. Trigger for literature knowledge graph construction or Reading-15."
---

# Reading-15：双篇文献知识图谱（V5）

> 面向 Harbor Reading-15 的 V5 标准 Skill 资源。零第三方 Python 依赖；确定性检查通过不代表科学语义或正式评测通过。

## 1. 硬约束

1. **两篇独立论文，不是两个文件**：先读 `corpus-manifest.json`。`source_id` 是论文身份和证据主键；根 DOI/title/authors 仅属第一篇。相同 `source_id` 的 JSON、XML、Markdown 是 `same_paper_duplicate_format`，不得冒充跨篇证据。DOI/hash 身份组用于估算 `independent_paper_count`，但不能替代语义复核。
2. **条件级抽取**：同一材料/方法名不等于同一样品、模型实例、数据集或实验条件。概念可经证据合并，论文特定 finding、条件、样品保留独立 ID；记录 `merge`、`do_not_merge`、`conflict_kept_separate` 与 `condition_difference`。禁止跨条件推断 `outperforms` 或平均冲突值。
3. **逐锚点可回查**：每个实质节点/边使用 `{source_id, paragraph_id, quote, locator_type:"jats_paragraph_id"}`。组织方的合法 `p1`/`p2` 是段 ID，不是 PDF 页；JATS-only 输入禁止 `page`、`pdf_page`、伪造 `page_1`。每条证据本身都必须提及该节点的一个名称/别名，不能用另一篇的段落替它接地。保留全部原始 DOI 和 source_id。
4. **希腊/上下标/单复数仅作接地归一**：`α↔alpha`、`μ↔mu`、`CO₂↔CO2`、连字符与英文单复数可辅助匹配。完整匹配 PASS；50–75% 词项重合为 `REVIEW_WARN`，rc=0；真实未提及节点为硬错，rc=1。近似不等于可改写原文短引，数值不在指定段落中是硬错。
5. **闭世界与真查询**：节点/边 ID 唯一，零自环、零悬空边。至少三次真实执行需有 `query_id/type/status` 和与状态一致的结果形状；`indeterminate`/`ambiguous` 是诚实结果。`query --auto` 固定执行 compare/path/neighborhood/alias（或无歧义时 verify_relation）四模式并回写，不能放三个空对象凑数。

## 2. 三步直出（不需要 kg_draft 或 query_specs）

### Step 1：契约 + 一步入库 + 两轮抽取共用候选表

读 `/input/case.json` 的全部 `output_contract` 和 `/input/task.md`，并核对 `references/field_checklist.md`，然后：

```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py ingest \
  --input-dir /input --out /app/work/corpus_index.json
```

同一输出包含：
- `papers`、`paragraphs`：按 `source_id::paragraph_id` 隔离的可回查索引；采用 `(source_id, paragraph_id, normalized_quote)` 公式的匿名实现为 `(源, 定位, 规范化文本)` 三元组键。
- `duplicate_format_groups`、`independent_paper_count`、`identity_warnings`：同篇格式和 DOI/hash 身份异常。
- `cross_paper_shared_candidate_entities[]`：跨独立 `source_id` 的词面共享候选，含 `surface_forms` 与逐篇 `source_mentions/evidence`，供 Pass 1 和 Pass 2 共同查阅；**不是自动 merge**。
- `paragraph_variants`、`same_paper_numeric_variant_conflicts`：相同锚点不同格式/数值的核查线索。

执行两轮抽取：Pass 1 逐篇核心实体、关系和条件；Pass 2 用共享候选表补漏别名、条件、冲突和不可合并项。直接按契约保存 `/app/output/result.json` 检查点，确保根级具名 `queries`、`alignment_decisions`、`sources`、`uncertainty`、`change_records` 与 `knowledge_graph`。

### Step 2：直接在 result.json 上执行四模式真查询并回写

```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py query \
  --kg /app/output/result.json --auto \
  --out /app/work/query_results.json --write-back
```

核对四个实际结果而非仅看 rc：Q1 跨篇分条件比较，Q2 可执行证据路径，Q3 带引文邻域，Q4 同名歧义或无证据关系探测。需要用户指定的特定查询时才使用 `--queries`，不是默认摩擦。可选 `align --kg /app/output/result.json --corpus ...` 辅助语义裁定，不要求私有中间 schema。

### Step 3：审计、导出、契约终检

```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py audit \
  --corpus /app/work/corpus_index.json --kg /app/output/result.json \
  --case /input/case.json \
  --out-graphml /app/output/knowledge_graph.graphml \
  --out-json /app/output/knowledge_graph.json \
  --report /app/work/audit_report.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

只有客观错误阻断：伪造页码/锚点、JATS 定位类型错、DOI 与 manifest 不符、数值错引、幻觉节点、ID 重复、自环/悬空边、同篇格式伪跨篇、未解决的结构化同槽数值冲突、缺失/畸形查询。近似短语、已配对的 `conflict_kept_separate + contradicts` 源内冲突和非标准类型提示为 REVIEW/ADVISORY，rc=0。

## 3. 输出与限制

- 必须保留 `/app/output/result.json` 的真实 `case_id`、全部契约字段及诚实 `status/sources/uncertainty/change_records`。
- GraphML 与 JSON 均含节点/边及证据锚点；GraphML 同时保留逐条证据 JSON。
- 共享候选是确定性词面召回工具，不是 NER 模型，也不证明同物。一般科学实体识别、关系方向、因果/转述归属、条件可比性仍需 Agent 阅读证据裁决。
- 结构化冲突仅检查显式 `Finding.subject/metric/condition/value`，不声称发现所有自然语言矛盾。查询形状审计排除空壳，但不能密码学证明 Agent 真正阅读全文。
- 不推断 PDF 页码、图像像素、补充附件或缺失实验数值。材料缺失时先保存部分结果及限制，再增量修复。

## 4. 自测

```bash
python3 -B /skills/weekly-skill/scripts/kg_engine.py --self-test
python3 -B /skills/weekly-skill/scripts/verify_contract.py --self-test
python3 -B /skills/weekly-skill/scripts/kg_engine.py --help
```

上述命令均为包内可直接运行的接口。使用真实双篇材料时仍须逐条复核证据和查询结果；自检通过不代表正式案例答案或科学语义已经验证。
