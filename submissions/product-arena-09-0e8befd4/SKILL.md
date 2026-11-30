---
name: reading-nanopublication
description: "Build auditable scientific Nanopublications directly from /app/output/result.json in three steps. V5 separates atomic assertions/conditions/evidence types, controlled RO/Biolink/CiTO/SIO/Schema predicates, pubinfo curator from provenance paper authors, and valid claims from per-claim rejected_claims. Export/build performs passage-local quote grounding (line-break hyphen, Greek, linearized math normalization) and deterministic four-named-graph role/syntax audits for both TriG and JSON-LD. Compound statements warn without blocking rc0; real structure, role and evidence/source failures isolate locally, while global failure/no valid claims returns rc1. Use for Nanopublication authoring, scientific claim extraction, RDF/TriG/JSON-LD export, or Harbor Reading-14."
---

# Reading-14：原子断言与 Nanopublication（V5）

## 1. 触发与边界

用于把真实论文结论拆成可独立判真的断言，绑定最小充分证据及位置，输出可解析的四命名图 TriG、真正四命名图 JSON-LD 1.1 和干净 JSON。仅需通篇笔记、扫描件无任何可核验文本层或纯多跳知识图谱遍历时不强行生成断言；无法核验的内容明确写入 `uncertainty`，不能编造。

核心约束：
- `assertion.statement` 为原子单句；`subject/predicate/object/polarity/conditions` 分开保存。并列/因果/对比复合句触发拆分提示但不是序列化失败。
- 谓词必须来自随附短词表或 `ro:` / `biolink:` / `cito:` / `sio:` / `schema:` CURIE。`evidence_type` 用 `direct_evidence`、`inferred_from_data`、`cited_background` 或受控细分类型。
- `curator` 只进入 `#pubinfo` 的 `pav:createdBy`；论文作者、DOI/来源和证据只进入 `#provenance` 的 `dct:creator`、`prov:wasDerivedFrom`、`dct:source` 和证据字段。字符串 `"false"` 不是作者自策展豁免；只有 JSON 布尔 `true` 且事实确属作者自策展才能豁免。
- 每条一个 `Head → assertion → provenance → pubinfo` 四图组，图非空、同基址、IRI 两两不同；JSON-LD 同样用 `@id + @graph` 表达四图，不能用单节点对象代替四图。
- 单条引文/结构/角色错误只进 `rejected_claims[]`，保留其余有效导出。批量仍有有效项且全局与双格式审计通过时 `export/build` **rc=0、status=partial**；无有效项、全局契约/来源错误或导出审计失败 **rc=1**。

## 2. 直接三步工作流（不先写草稿再多轮倒腾）

### Step 1：读真实契约和来源

读取 `/input/case.json`、`/input/task.md`（或约定位置）及全部真实材料，核对 `case_id`、`output_contract`、原文作者/年份/DOI 和证据位置。参阅 `references/field_checklist.md` 与 `references/nanopub_schema_and_vocab.md`。缺失值写 `not_reported`，不从领域标签或标题臆造数据。

### Step 2：直接保存 `/app/output/result.json`

包含原始契约全部字段，以及 `case_id`、独立 `curator`、`nanopublications`（也支持 `claims`/`assertions`）、诚实 `status`、`sources`、`uncertainty`、`change_records`。每条记录包含：

```json
{
  "id": "np_001",
  "assertion": {
    "statement": "示例材料X在条件C下降低指标Y。",
    "subject": "材料X",
    "predicate": "decreases",
    "object": "指标Y",
    "polarity": "positive",
    "conditions": ["条件C"]
  },
  "evidence": {
    "evidence_type": "direct_evidence",
    "quote": "与原文连续一致的最小充分引文",
    "locator": {"page": 1, "section": "Results", "paragraph": 2}
  },
  "provenance": {
    "paper_id": "真实输入标识",
    "source_title": "真实论文题名或not_reported",
    "authors": ["论文作者而非curator"],
    "year": "not_reported"
  }
}
```

先保存诚实部分结果；即使没有 DOI，也可用实际 `paper_id`/文件标识和标题回溯。`created_at` 可置顶层或 `pubinfo`，必须带时区；缺失时导出写 `creationTimeStatus=not_reported`，不伪造当前时间。

### Step 3：一条 export/build 完成隔离导出与双审计，然后契约终检

```bash
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py export \
  --input /app/output/result.json \
  --source /input \
  --case /input/case.json \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`build` 是 `export` 的完全等价别名。步骤 3 第一条命令内部已执行 TriG 与 JSON-LD 审计，不必增加流水线步骤。需要独立复核时可运行 `audit-trig --trig ... --report ...`，或查看报告内 `jsonld_audit`；这不改变三步主链。

若有 `rejected_claims`，读取精确原因，只修理对应条目；确无证据者保留隔离，把 `result.json.status` 改为 `partial` 并在 `uncertainty` 披露。最终 `export/build` 和 `verify_contract.py` 均须 rc=0 才能作为完整成功交付。复合句 `compound_assertion_warning` 仍需 Agent 拆分，不能因为 rc=0 就宣称已原子化。

## 3. 防线与实际边界

1. **证据片段而非词袋**：先归一化跨行连字符、破折号/引号、希腊字母、上下标和空白。引文接地也接受罕用词锚定、数字和否定词保留的 >=90% 有序局部窗口；整篇词频重合不算证据。OCR 严重改变数字或否定含义时必须人工回看原文，接地通过不等于逻辑蕴含。
2. **来源污染隔离**：目录加载排除 `case.json`、`task.md`、`result.json`、`claims.json`、`nanopubs.*`、`rejected_claims.json` 和各类审计报告等生成物。显式路径不存在、没有合格材料或把已知生成物当 `--source` 输入时返回 1，绝不静默降级为不接地。
3. **确定性语法和角色审计**：检查花括号、图体末尾句点、字符串转义/控制字符、前缀声明、图数量/唯一性/同基址/顺序、必需谓词及跨图角色污染；`ttl_escape` 覆盖反斜线、引号、换行、制表、退格、换页和其余控制字符。若安装 `rdflib`，另做 TriG 解析并如实填写 `rdflib_verified`；未安装时内部审计仍执行。
4. **内容哈希与时间稳定**：哈希覆盖 statement、解析后的谓词、SPO、极性和条件。创建时间仅来自合法输入，缺失则标未报告；同输入重复导出应字节一致。

## 4. 资源与最小复核

- `scripts/nanopub_toolkit.py`：零必需第三方依赖；`export`/`build`/`validate`/`audit-trig`/`--self-test`。
- `scripts/verify_contract.py`：递归契约与 `case_id` 类型/值终检。
- `references/`：字段、本体映射、异常及人工复核清单。
- `examples/minimal_example.md`：明确标注的合成最小示例，非正式答案。
- `README.md`：用途、依赖、三步调用、限制、复用与内置自测说明。

快速自检：`python3 -B scripts/nanopub_toolkit.py --self-test`、`python3 -B scripts/verify_contract.py --self-test`、`--help`。Python 3.10+ 标准库即可；PDF 文本提取和 rdflib 回环是环境可用的可选增强，扫描版无文本层时须承认无法核验。