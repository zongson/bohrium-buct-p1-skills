---
name: reading-nanopublication
description: "Decompose scientific papers into atomic, falsifiable Nanopublications (v4.0) via an ultra-clean 3-step direct workflow: read contract & paper, author atomic claims directly into /app/output/result.json with strict Curator vs Paper-Author isolation (pubinfo pav:createdBy vs provenance prov:wasDerivedFrom/dct:creator), and run 1-command `export` (validates with hyphen/Greek/linearized-math resilient quote grounding, isolates bad claims into rejected_claims[], compiles 4-named-graph RDF TriG + JSON-LD 1.1, and runs automatic audit-trig) + Harbor verify_contract.py. Activate for Nanopublication authoring, atomic claim extraction, RDF/TriG scientific assertions, or Harbor Reading-14 cases."
---

# Reading-14：科研断言与 Nanopublication 构建 (`reading-nanopublication` v4.0)

## 1. 适用边界与四项核心防线 (Scope & Four-Pillar Goals)

- **何时触发**：将论文段落拆解为原子化、可证伪的科研断言，绑定最小充分原文证据与完整文献溯源链，并导出机器可读的四命名图 RDF TriG / JSON-LD / JSON（Harbor Reading-14 案例）。
- **何时不触发**：通篇结构化阅读笔记（用 `reading-structured-notes`）或多论文实体关系图谱遍历（用 `reading-literature-kg`）。

融合 `Nanopublication/nanopub-py`、`retospect/precis-mcp` 与 `fractastical/delphi` 的核心设计，V4 零依赖流水线聚焦四条红线：
1. **拆得细（2-Tier Severity & Controlled Ontology Predicates）**：将复合句与多结论段落拆成独立可判真假的原子命题，强制采用受控谓词词表或本体 CURIE（`ro:`、`biolink:`、`cito:`、`sio:`、`schema:`），保留极性（`positive` | `negative` | `neutral` | `no_effect`）与实验限定条件 `conditions`。复合从句（`compound_assertion_warning`）与可选字段缺失仅发 **`WARNING`**（绝不崩溃导出）；非法谓词、提取者/作者混淆、伪造引文或 TriG 语法损坏发 **`ERROR`** 并隔离。
2. **对得上（Resilient Quote Grounding & Partial-Isolation Guard）**：每条断言绑定最小充分原文字面引文、精确 `locator` 及显式 `evidence_type`（`direct_evidence` | `inferred_from_data` | `cited_background` 及细分实验子类）。V4 自动修复 PDF/JATS 断行连字符（`photo-\ncatalyst` → `photocatalyst`），归一化 Unicode 破折号/引号、希腊字母（`α↔alpha`, `β↔beta`, `μ↔mu`）、上下标（`CO₂↔CO2`, `cm⁻²↔cm^-2`）与空白，并支持 `>= 80%` 归一化词项重合兜底——**绝不误杀合法引文**；真正编造的引文（`< 80%`）则被干净隔离至 `rejected_claims[]`，**绝不拖垮有效断言的 TriG/JSON-LD 导出**。
3. **追得回（Strict Curator vs Paper-Author Isolation）**：严格遵守四命名图拓扑（`:Head`、`:assertion`、`:provenance`、`:pubinfo`）。顶层 `curator`（或 `created_by`）**仅写入 `:pubinfo`（`pav:createdBy`）**，与 `:provenance` 中的论文作者（`dct:creator`）和来源 DOI/文献标识（`prov:wasDerivedFrom` / `dct:source`）严格隔离；角色混淆立即触发 `curator_author_conflation` / `provenance_pubinfo_role_leak`。
4. **读得懂（1-Command Direct-on-Output `export` + Auto `audit-trig`）**：`export`（别名 `build`）支持**直接读取 `/app/output/result.json`**（兼容 `nanopublications` / `claims` / `assertions` 键），一条命令完成校验、坏引文局部隔离、四命名图 **TriG** 与 **JSON-LD 1.1** 编译以及内置 `audit-trig` 语法/前缀/花括号全检。

---

## 2. 极简三步直出工作流 (Ultra-Clean 3-Step Direct Workflow — 64 req / 900s)

### Step 1：读取契约、原文与防错核对卡
1. 读取 `/input/case.json`（锁定精确 `case_id` 与全部 `output_contract` 字段）、`/input/task.md` 及 `/input/` 下全部真实论文材料；缺失 DOI/作者/年份时诚实填写 `"not_reported"`，绝不编造。
2. 速览 [field_checklist.md](references/field_checklist.md) 与 [nanopub_schema_and_vocab.md](references/nanopub_schema_and_vocab.md)。

### Step 2：直接拆解原子断言并落盘 `/app/output/result.json`
直接按 `/input/case.json` 的 `output_contract` 将原子断言写入 `/app/output/result.json`（或在需要草稿时写 `/app/work/claims.json`）：
- 顶层包含精确 `case_id`、`curator`（如 `"urn:agent:reading-nanopublication-skill"`，**严禁填写论文原作者**）、`nanopublications`（或契约要求的 `claims`/`assertions` 数组）、诚实 `status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty` 与 `change_records`。
- 每条记录必须包含：
  - `assertion`：`statement`（原子单句）、`subject`、`predicate`（受控词表或 `ro:`/`biolink:`/`cito:`/`sio:`/`schema:` CURIE）、`object`、`polarity`、`conditions`。
  - `evidence`：`evidence_type`（正文一手结果标 `direct_evidence`/`direct_experimental`；跨段推断标 `inferred_from_data`；前人文献引述标 `cited_background`）、`quote`（最小充分原文字面引文）、`locator`。
  - `provenance`：`doi`/`paper_id`/`source_title`、`authors`（论文作者，严禁写入 `pubinfo`）、`year`。

### Step 3：1 命令编译验证 + 契约终检 (`export` & `verify_contract.py`)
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
  /input/case.json \
  /app/output/result.json
```
- `export`（也支持指定单文件 `--source /input/<paper_file>` 或别名子命令 `build`）自动串联：全量校验 → 坏引文局部隔离至 `/app/work/rejected_claims.json` → 导出 `/app/output/nanopubs.trig`、`/app/output/nanopubs.jsonld`、`/app/output/nanopubs.json` → 自动运行 `audit-trig`（核验花括号配对、4 非空命名图、`undeclared_prefixes: []` 及可选 `rdflib` 解析）。
- 若 `rejected_claims[]` 非空：优先修正引文切片/受控谓词/角色混淆后重跑 `export`；若个别断言确无原文支撑，保持诚实隔离并在 `/app/output/result.json` 中将 `status` 标为 `"partial"`、在 `uncertainty` 中披露被拒原因。
- （可选）若只需先做校验不编译，可运行 `validate`；若需单独复核 `.trig`，可运行 `audit-trig`。最终务必确保 `export` 与 `verify_contract.py` 均退出码 `0`。

---

## 3. 交付物与边界异常 (Deliverables & Edge Cases)

- **必交产物**：`/app/output/result.json`、`/app/output/nanopubs.trig`、`/app/output/nanopubs.jsonld`、`/app/output/nanopubs.json`。
- **字面匹配 ≠ 逻辑蕴含**：引文通过接地后，仍须语义复核主宾方向、极性（避免双重否定）与限定条件 `conditions` 未被静默删减。
- **缺失图表像素 / 补充材料 / 文内冲突**：绝不编造数字，诚实记入 `uncertainty`；摘要与表格数值冲突时分别建独立断言并列定位。

## 4. 随附资源 (Bundled Resources)

- `scripts/nanopub_toolkit.py`：零依赖 V4 校验器、1 命令容错局部隔离编译器与 TriG 审计器（`export` / `build` / `validate` / `audit-trig` / `--self-test`）。
- `scripts/verify_contract.py`：递归 Harbor `output_contract` 与 `case_id` 精确校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（提取者隔离、断行/希腊字母容错接地、2-Tier 严重度与契约终审）。
- `references/nanopub_schema_and_vocab.md`：四命名图规范、受控本体谓词表与质量准则。
- `examples/minimal_example.md`：V4 三步直出最小示例与四图预览（**示例 — 非正式评测答案**）。
