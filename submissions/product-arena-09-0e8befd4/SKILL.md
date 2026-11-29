---
name: reading-nanopublication
description: "Decompose scientific papers into atomic, falsifiable Nanopublications with strict Curator vs Paper-Author isolation (pubinfo pav:createdBy vs provenance prov:wasDerivedFrom/dct:creator), fault-tolerant partial-isolation export (isolating ungrounded claims into rejected_claims[] while cleanly compiling valid claims), controlled ontology predicates (ro:, biolink:, cito:, sio:, schema:), compound-sentence atomicity auditing, and deterministic 4-named-graph RDF TriG + JSON-LD compilation with syntax/prefix auditing. Activate for Nanopublication authoring, atomic claim extraction, RDF/TriG scientific assertions, or Harbor Reading-14 cases."
---

# Reading-14：科研断言与 Nanopublication 构建 (`reading-nanopublication` v3.0)

## 1. 适用边界与工程目标 (Scope & Four-Pillar Goals)

**何时触发**：任务要求将论文段落拆解为原子化、可证伪的科研断言，绑定最小充分原文证据与完整文献溯源链，并导出机器可读的四命名图 RDF TriG / JSON-LD / JSON（Harbor Reading-14 案例）。
**何时不触发**：仅需通篇结构化阅读笔记（用 `reading-structured-notes`）或多论文实体关系图谱遍历。

融合 `Nanopublication/nanopub-py`、`retospect/precis-mcp` 与 `fractastical/delphi` 的核心设计，本 Skill 提供零外部依赖的确定性流水线：
1. **拆得细 (Compound-Sentence Atomicity & Controlled Ontology Predicates)**：将复合句与多结论段落拆成独立可判真假的原子命题，强制采用受控谓词词表或本体 CURIE（`ro:`、`biolink:`、`cito:`、`sio:`、`schema:`），保留极性（`positive` | `negative` | `neutral` | `no_effect`）与实验限定条件 `conditions`，自动检出未拆分的复合从句（如 `and ... whereas ...`、分号、多谓语并列）。
2. **对得上 (Minimum Sufficient Evidence & Partial-Isolation Guard)**：每条断言绑定最小充分原文字面引文、精确位置 `locator` 及显式 `evidence_type`（核心三层 `direct_evidence` | `inferred_from_data` | `cited_background` 及细分实验子类）。`validate` / `export` 采用**错引局部隔离机制**：单条引文未通过字面接地核验或谓词校验时，自动隔离至 `rejected_claims[]` 并附精确原因，**绝不导致整批 TriG/JSON-LD 构建崩溃**。
3. **追得回 (Strict Curator vs Paper-Author Isolation)**：严格遵循四命名图拓扑（`:Head`、`:assertion`、`:provenance`、`:pubinfo`）。顶层 `curator`（或 `created_by`）**仅写入 `:pubinfo`（`pav:createdBy`）**，与 `:provenance` 中的论文作者（`dct:creator`）和来源 DOI/文献标识（`prov:wasDerivedFrom` / `dct:source`）严格隔离；若误将论文作者复制为 `curator` 或在两图之间串写字段，校验器立即报 `ERROR`。
4. **读得懂 (TriG Syntax/Prefix Audit & Multi-Format Export)**：`export` 确定性编译标准四命名图 **TriG** 与 **JSON-LD 1.1**，并自动运行 `audit-trig` 验证花括号配对、四图非空、所有 CURIE 均有 `@prefix` 声明及 URI/字面量转义合法（若环境含 `rdflib` 则追加解析回环）。

---

## 2. 契约优先与 Harbor 运行规范 (Contract-First Runtime Discipline)

1. **先读真实契约与原文**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）及 `/input/` 下全部真实材料，核对 `case_id`、`output_contract` 与文献元数据；缺失 DOI/作者/年份时诚实填写 `"not_reported"`，绝不编造。
2. **工作区与交付路径**：
   - 中间草稿、校验报告与隔离清单存放在 `/app/work/`。
   - 最终产物输出至 `/app/output/`：
     - `/app/output/result.json`：必须包含精确 `case_id`、全部 `output_contract` 必需字段，以及诚实的 `status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty`、`change_records`。
     - `/app/output/nanopubs.trig`：标准四命名图 W3C RDF TriG 文件。
     - `/app/output/nanopubs.jsonld`：JSON-LD 1.1 序列化文件。
     - `/app/output/nanopubs.json`：通过审计的纯净 Nanopublication 记录数组。
3. **64 请求 / 900 秒预算纪律**：先完成首轮原子断言抽取并保存诚实初版 checkpoint 至 `/app/output/result.json`，再走 `validate -> 定向修复 -> export -> audit-trig -> verify_contract.py` 闭环。

---

## 3. 端到端执行 SOP (Exact CLI Workflow)

执行前建议查阅 `references/field_checklist.md`（边界防错清单）与 `references/nanopub_schema_and_vocab.md`（受控本体词表与四图规范）。

### Step 1：原子化拆解与草稿构建
将抽取结果写入 `/app/work/nanopubs_draft.json`，顶层包含 `case_id`、`curator`（如 `"urn:agent:reading-nanopublication-skill"`，严禁填写论文原作者）与 `nanopublications[]`：
- 每条记录必须包含 `assertion`（`statement`, `subject`, `predicate`, `object`, `polarity`, `conditions`）、`evidence`（`evidence_type`, `quote`, `locator`）与 `provenance`（`doi`/`paper_id`/`source_title`, `authors`, `year`）。
- 仅引用正文结果/表格中的一手数据标为 `direct_evidence` / `direct_experimental`；引言或讨论中的前人文献引述标为 `cited_background` / `cited_prior_work`；跨段推断标为 `inferred_from_data` / `indirect_inference`。

### Step 2：批量断言校验与提取者隔离审计 (`validate`)
```bash
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py validate \
  --input /app/work/nanopubs_draft.json \
  --source /input/<paper_file> \
  --case /input/case.json \
  --report /app/work/validation_report.json
```
核查全部 `errors`、`warnings`（如 `compound_assertion_split_recommended`）与 `rejected_claims[]`。优先修复被拒断言的引文切片、受控谓词或提取者混淆错误，并拆分复合句后复跑 `validate`。

### Step 3：容错局部隔离编译 TriG 与 JSON-LD (`export`)
```bash
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py export \
  --input /app/work/nanopubs_draft.json \
  --source /input/<paper_file> \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json
```
即使个别断言无法接地被隔离至 `/app/work/rejected_claims.json`，全部有效断言仍会稳定输出为合法四命名图 TriG 与 JSON-LD（此时 `status` 诚实报告为 `"partial"`，需在 `/app/output/result.json` 的 `uncertainty` 中说明被拒条目及原因）。

### Step 4：独立 TriG 语法与前缀完备性复核 (`audit-trig`)
```bash
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py audit-trig \
  --trig /app/output/nanopubs.trig \
  --report /app/work/trig_audit_report.json
```
确认 `passed: true`、`undeclared_prefixes: []` 且 `graph_count == 4 * nanopub_count`。

### Step 5：最终契约门禁核验 (`verify_contract.py`)
组装 `/app/output/result.json` 后运行：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认返回 `passed: true` 且 `error_count: 0` 后完成交付。

---

## 4. 边界与异常处理 (Edge Cases)

- **字面匹配 ≠ 逻辑蕴含**：脚本通过原文字面接地后，Agent 仍须语义复核主宾方向、否定极性（避免双重否定）与限定条件未被静默删减。
- **无法验证的图表像素 / 缺失补充材料**：绝不编造数字或伪造引文，诚实记录于 `uncertainty` 并将无法支撑的候选断言排除出有效集。
- **文内冲突数据**：如摘要与表格数值冲突，分别建独立 Nanopublication 或在 `uncertainty` 中显式并列两处证据定位。

---

## 5. 随附资源 (Bundled Resources)

- `scripts/nanopub_toolkit.py`：零依赖 V3 校验器、容错局部隔离编译器与 TriG 审计器（`validate` / `export` / `audit-trig` / `--self-test`）。
- `scripts/verify_contract.py`：递归 Harbor `output_contract` 与 `case_id` 精确校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（提取者隔离、错引隔离、复合句拆解与契约终审）。
- `references/nanopub_schema_and_vocab.md`：四命名图规范、受控本体谓词表（`ro:` / `biolink:` / `cito:` / `sio:` / `schema:`）与原子性准则。
- `examples/minimal_example.md`：最小调用与四图导出示意（**示例 — 非正式评测答案**）。
- `README.md`：V3 生态说明、开源架构融合与独立验证说明。
