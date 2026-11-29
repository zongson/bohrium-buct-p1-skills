# 边界现场核对卡 — Reading-15（文献知识图谱构建 V3）

| 常见高危失分陷阱（虚构示意） | 脚本自动拦截（`kg_engine.py` / `verify_contract.py`） | Agent 必须完成的语义裁定 |
|---|---|---|
| **异构 JSON 入库漏段**：`primary-material.json` 采用嵌套 `sections -> paragraphs` 或 `body_paragraphs`/`chunks` 字典，朴素解析读出 0 段。 | `ingest` 递归自适应解析嵌套 JSON、JATS XML（`<p>`/`<sec>`/`<abstract>`/`<caption>`）及 `.md`/`.txt` 回退，严保每篇元数据隔离。 | 核对 `corpus_index.json` 的 `paper_count` 与 `paragraph_count` 非零；公式/上下标存疑时回查 `secondary-publisher.xml`。 |
| **Paper 1 元数据污染 Paper 2**：把 `material.json` 或 `case.json` 根级 `doi`/`title`/`authors` 抄到第二篇论文。 | `audit` 校验 `papers[]` 与 `corpus_index.json`，检出重复 DOI/标题/作者即报 `ERROR: metadata_contamination`。 | 严格按 `corpus-manifest.json` 独立绑定两篇的 `source_id`、`doi`、`title`、`authors`、`license`、`sha256`。 |
| **凭常识补造未提及节点**：原文只写 `Pt-Co`，模型顺手塞入原文未出现的背景实体（如 `Graph Attention Network`）。 | `audit` 逐节点检查 `name` 或至少一个 `alias` 必须出现在其引用段落原文中，否则报 `ERROR: unmentioned_hallucinated_node`。 | 仅抽取原文显式出现的科研实体；保留原文精确别名（`aliases`），区分 `author_claim` 与 `cited_prior_work`。 |
| **JATS 语料伪造 PDF 页码**：输入仅有 JATS `paragraph_id`，却输出 `pdf_page: 1` 或 `"Page 1"`。 | `audit` 在 JATS-only 语料上拦截任何 `pdf_page`/`page`/`locator_type: "pdf_page"` 或伪造 `page_1` ID，报 `ERROR: fabricated_pdf_page`。 | 全部证据锚点统一写 `locator_type: "jats_paragraph_id"` 与真实 `paragraph_id` 及原文短引。 |
| **同篇多格式冒充跨篇 / 强行合并不同样品**：把 `secondary-material.json` + `secondary-publisher.xml` 当两篇，或把两篇同名 `Pt-Co`（不同电解液）强行合成单节点。 | `align` 与 `audit` 识别 `duplicate_format_groups`，拦截 `same_paper_duplicate_format_claimed_as_cross_paper`，并强制多篇图谱同时含 `merge` 与 `do_not_merge` 记录。 | 仅概念/标准化指标可 `merge`；不同物理样品、模型实例、数据集或条件一律写入 `do_not_merge` 并记录 `condition_difference`。 |
| **跨篇同名简称静默折叠**：两篇都含简称 `RC`，查询 `RC` 时把不同节点混成一个结果。 | `query` 的 `alias` 模式命中 `>=2` 个未合并节点时返回 `status: "ambiguous"`、`candidate_node_ids` 与空 `edges`，强制要求用 `source_id` 或 `node_id` 消歧。 | 在 `query_specs.json` 中主动覆盖 `compare`、`path`、`verify_relation`（含 `indeterminate`）与 `alias` 歧义查询，且总计 `>= 3` 条。 |
| **`result.json` 契约缺字段**：只输出内部图谱 JSON，漏掉 `/input/case.json` 的 `output_contract` 字段或 `case_id` 类型不匹配。 | `verify_contract.py /input/case.json /app/output/result.json` 递归核对全字段与类型。 | 终盘交付前必须保证 `audit` 与 `verify_contract.py` 均退出码 `0`。 |
