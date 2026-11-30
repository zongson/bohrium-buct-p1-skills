# Reading-15 V5：KG Schema, Evidence, Alignment & Audit Rules

## 1. Direct `result.json`

推荐根结构：

```json
{
  "case_id": "exact-input-case-id",
  "status": "completed|partial|unverifiable|refused",
  "papers": [],
  "knowledge_graph": {"entities": [], "relations": []},
  "alignment_decisions": [],
  "queries": [],
  "sources": [],
  "uncertainty": [],
  "change_records": []
}
```

引擎也接受根级或其他常见 wrapper 下的 `nodes/entities`、`edges/relations/triples`、`alignment_decisions/alignments`、`queries/query_results`。正式输出必须以原 `output_contract` 的**具名**字段为准，不能只依赖别名兼容。

## 2. 节点和证据

类型：`Researcher Material Method Task Metric Finding Condition Dataset Concept`。

每个实质节点至少有唯一 `id/name/type(evidence)/evidence`。每条证据：

```json
{
  "source_id": "primary",
  "paragraph_id": "p1",
  "locator_type": "jats_paragraph_id",
  "quote": "verbatim short substring from this exact source paragraph"
}
```

`p1` 是合法 JATS 段 ID。若它存在于 `source_id::p1` 索引，不能误判为 PDF 页。反之，JATS-only 下的 `page/pdf_page/page_1` 是客观硬错。每个证据锚点分别核名/别名，不能把两篇文本拼接后接地。

归一化只用于匹配：希腊字母、Unicode 上下标、连字符/破折号和适度英文单复数。完整匹配为 PASS；50–75% 为 `REVIEW_WARN`；更低为 `unmentioned_hallucinated_node`。近似短引仍须人工复核，短引含指定段不存在的数值时是 `quote_numeric_conflict`。

`Finding` 可额外携带 `subject`、`metric`、`condition`、`value`、`unit`，用于确定性冲突检查。相同 source/对象/指标/条件下不同 value 必须由同一对节点的 `conflict_kept_separate` 决策和 `contradicts` 边共同保留；此时 REVIEW rc=0。缺一为硬错。不同条件/样品/时间段不得套用这一冲突判据。

## 3. 边与闭世界

受控关系：`uses compares outperforms supports contradicts measured_by under_condition evaluated_on/evaluates_on reports cites_as_prior_work produces part_of cites`。

每条边有唯一 `id/source/target/relation_type/condition/evidence`。禁止自环、悬空端点、重复节点/边 ID。`weight` 若存在，应有限且不小于不同证据锚点数；非标准类型、权重疑点仅提示，不将语义启发式升级为硬错。

跨篇 `outperforms` 需要同条件直接证据。不得从不同论文的不可比数值自动生成 superiority、因果或 averaged finding。

## 4. 两篇与格式隔离

- manifest 中 DOI/hash/title/authors/files 属于各自 `source_id`；根元数据仅属 primary。
- 同一 `source_id` 下 JSON/XML/MD 为同篇多格式，记入 `duplicate_format_groups`，不增加独立论文数。
- DOI 比较剥离 `https://doi.org/`、`doi:` 并统一大小写。输出 DOI 与 manifest 不符或把 Paper 1 DOI 放到 Paper 2 是硬错。
- 相同 DOI/hash 的不同 source_id 形成身份警示并合并独立性估算分量；这只是闭世界身份线索，不是冒充真实跨篇证据的理由。
- `cross_paper_shared_candidate_entities` 是 Pass 1/Pass 2 共同候选表：`source_count_independent >=2`、逐篇 source mentions 和短引齐全。它不是自动 merge 决策。

## 5. 对齐决策

允许：`merge/merged`、`do_not_merge`、`conflict_kept_separate`、`same_paper_duplicate_format`。

- 标准反应、指标和普通方法概念可在双篇证据支持时 merge；测量实例/结果不随之合并。
- 同名材料、样品、模型、数据集、条件通常保留 paper-scoped ID，写明 `condition_difference`。
- 真冲突保留两个 finding、原值和条件，不能平均。明确已保留冲突是非阻塞 REVIEW。
- 同篇 JSON+XML 绝不登记为独立跨篇 merge。

## 6. 查询、更新和限制

`query --auto --write-back` 执行 compare、path、neighborhood、alias（有歧义）或 verify_relation（无歧义）四模式。结果须含唯一 query_id、合法 type/status 及一致形状： answered path 有边和 hop_count，compare 有 matched_nodes/by_paper，neighborhood 有子图，ambiguous 至少两个候选。indeterminate 合法，无需编造答案。三条合法自定义同模式查询不能被误阻塞，仅给模式覆盖 REVIEW。

增量更新保持既有 ID，追加证据而不截断，记录 node/edge/merge/conflict 的 `change_records`。词面候选、数值槽位和结构查询不能替代语义抽取、原文阅读或官方 Harness 评价。
