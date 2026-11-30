# Reading-15 V5：双篇证据知识图谱构建

从 JATS/JSON/XML/Markdown 真实材料构建双篇证据知识图谱，支持条件级对齐、逐锚点接地、四模式真实查询、闭世界审计与 GraphML/JSON 导出。Python 3.10+ 标准库，无第三方运行依赖。

## V5 功能

| 能力 | 输出/门禁 | 边界 |
|---|---|---|
| 一步双篇入库 | `independent_paper_count`、`duplicate_format_groups`、`identity_warnings` | DOI/hash 是身份线索，最终语义身份仍需复核 |
| 两轮抽取共享候选 | `cross_paper_shared_candidate_entities`：规范化词面、原表面形、逐独立 source 证据 | 词面召回而非 NER，不自动合并 |
| 逐锚点接地 | 每条节点证据独立核名/别名，拒绝跨篇证据洗涤 | 50–75% 近似仅 REVIEW |
| 更强闭世界与溯源 | DOI URL 规范化、重复 ID、JATS 定位类型、数值错引硬错 | 不检查任意自然语言事实的全部真值 |
| 源内冲突处置 | 显式 Finding 槽位同条件异值要求成对 `conflict_kept_separate + contradicts` | 已保留冲突 REVIEW rc=0；不同条件不算冲突 |
| 查询真实性 | compare/path/neighborhood/alias 或 verify_relation 四模式自动执行和 write-back；审计拒绝空壳及畸形结果 | 结构证据不等于模型阅读行为的密码学证明 |
| 可复核导出 | JSON + GraphML 节点/边/锚点/证据 JSON | 不补造 PDF 页、图像或附件数据 |

## 最小命令

```bash
python3 -B scripts/kg_engine.py ingest --input-dir /input --out /app/work/corpus_index.json
python3 -B scripts/kg_engine.py query --kg /app/output/result.json --auto --out /app/work/query_results.json --write-back
python3 -B scripts/kg_engine.py audit --corpus /app/work/corpus_index.json --kg /app/output/result.json --case /input/case.json --out-graphml /app/output/knowledge_graph.graphml --out-json /app/output/knowledge_graph.json --report /app/work/audit_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

`result.json` 可直接包含根级 `papers/alignment_decisions/queries` 与 `knowledge_graph.entities/relations`；也支持 V4 的 `nodes/edges` 及常见别名根对象。默认路径不要求 `kg_draft.json` 或 `query_specs.json`。

## 依赖、限制与复用

运行仅需 Python 3.10+ 标准库，不执行用户代码或静默联网安装。共享候选是确定性词面召回，不是 NER；实体同一性、关系方向、条件可比性、冲突与因果归属仍须阅读证据后裁定。JATS-only 输入不得推断 PDF 页码，缺失图像、附件或实验值不得补造。

复用时直接维护 `/app/output/result.json`，保留原 `case_id`、契约具名字段与诚实状态，不把同篇多格式当成跨篇证据。增量更新应保留既有 ID、逐条追加证据并记录 `change_records`，再重跑查询、审计、导出和契约终检。rc=0 只说明确定性检查未发现阻断问题，不代表科学语义或正式评测结果。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python3 -B scripts/kg_engine.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测只覆盖引擎和契约器的确定性逻辑，不是正式案例答案、预生成提交物或平台分数证据。
