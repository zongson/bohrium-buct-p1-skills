---
name: writing-citation-manager
description: "V4 auto-routed dual-entry academic reference & citation manager (Writing-04). Starts with 1-command `inspect --input-dir /input` auto-routing across Path A single-file Markdown numeric bibliographies (`audit-md` / `reorder-md` with non-citation masking for code/math/comments/links), Path B external BibTeX/RIS/EndNote/CSL-JSON libraries (`parse` / `dedup` / `format` for GB/T 7714-2015, APA 7th, Clean BibTeX / `renumber-and-audit`), hybrid MD+lib, and LaTeX+Bib workflows, plus structured Claim-to-Reference ledger verification (`audit-claims`) and Harbor `verify_contract.py` gating. Activate for citation placement, reference renumbering, deduplication, GB/T 7714/APA conversion, claim-to-citation alignment, metadata verification, or Harbor Writing-04 cases."
---

# Writing-04｜学术参考文献与引用管理 (`writing-citation-manager` v4.0)

## 1. 适用场景与四大工程目标 (Purpose & Four-Pillar Scope)

**触发条件 (Activate when)**：用户或 Harbor 案例需要检查/插入正文引用、重排单文件 Markdown 数字书目编号、合并去重外部文献库（`.bib`/`.ris`/`.enw`/`.json`）、转换参考文献格式（GB/T 7714-2015、APA 7th、Clean BibTeX）、核验文献元数据真实性或核对“正文论断—所引文献”语义一致性。
**非触发条件 (Do NOT activate when)**：仅需英文润色或语篇改写（不涉及引用管理），或从零起草整篇引言与相关工作。

本 Skill 以 **Step 1 自动路由（`inspect`）+ 双入口确定性引擎 + 论断支撑账本校验（`audit-claims`）** 闭环解决学术引用四大痛点：

1. **挂得对 (Claim-Level Anchoring & `audit-claims`)**：每条引用精确锚定到支撑该论断的具体句子或分句（单引 `[1]`、多引 `[1, 2]`、连续压缩 `[1-3]`、著者-出版年），并通过 `audit-claims` 对结构化“论断—文献支撑表”（`claim_id`, `claim_text`, `cited_keys`, `verdict`, `evidence_basis`）做确定性核验，阻断指向不存在键/编号的引用，清晰标注 `mismatched` 与 `citation_needed`。
2. **编得顺 (1-Command Auto-Routing + Non-Citation Masking)**：
   - **自动路由 (`inspect --input-dir /input`)**：递归扫描 2 层目录，自动识别 `.md`/`.tex`/`.bib`/`.ris`/`.enw`/`.json`/`.txt` 类型、检测行内引用格式（`numeric_[n]`、`latex_cite`、`pandoc_@key`、`author_year`）与文末 `## References` / `## 参考文献`，直接输出 `recommended_workflow`（`path_a_md` | `path_b_external_lib` | `hybrid_md_and_lib` | `latex_with_bib`）及可直接执行的命令清单。
   - **非引文严格屏蔽**：`audit-md`、`reorder-md` 与 `renumber-and-audit` 均屏蔽跨段代码围栏（`` ``` `` / `~~~`）、行内代码（`` `...` ``）、HTML 注释（`<!--...-->`）、Markdown 链接/定义（`[1](url)` / `[1]: url`）及 LaTeX 数学公式（`$...$` / `$$...$$`），确保 `arr[1]`、`$x[2]$` 零误伤，同时同步重排正文与文末列表并压缩连续 ≥3 条编号（`[1, 2, 3]` -> `[1-3]`）。
3. **收得净 (Explainable Deduplication & Anti-False-Merge)**：基于规范化 DOI、arXiv ID（含 `10.48550/arxiv.<id>`）与加权多信号得分去重，优先保留同行评审期刊/会议元数据并保留 `arxiv_id`；输出 `merge_decisions[]`、`non_merge_near_matches[]` 与 `alias_map`，显式防止同作者多部分报告（Part I / Part II）被误合并。
4. **对得上 (Polished GB/T 7714-2015, APA 7th, Clean BibTeX & CJK-Safe Audit)**：
   - **GB/T 7714-2015**：精准支持 `[EB/OL]` + `[引用日期]` + URL、英文作者全大写姓+首字母（`SMITH J A`）与中文姓名（`张三, 李四`）自动区分、`等` / `et al` 分流、以及 `年份, 卷(期): 页码` 规范标点。
   - **APA 7th**：2–20 位作者末位加 `, & `、>20 位作者前 19 位接 `, ... 末位作者`、`https://doi.org/<doi>`、斜体刊名 `*Journal*` 与 `*Volume*(Issue)`、智能句首大写保留（保护 `{CO$_2$}`、缩写词、驼峰专名与冒号后副标题）。
   - **离线静态审计**：检出 `BAD_DOI_FORMAT`、`BAD_YEAR`、`MISSING_REQUIRED_FIELDS`、`DUPLICATE_KEY`，对无西方 DOI 的合规中文 CNKI 文献给予 `CJK_NO_WESTERN_DOI`（`INFO`）保护而非误判为编造。

---

## 2. Harbor 契约优先工作流 (Contract-First Runtime Discipline)

1. **先跑 `inspect` 再读契约**：第一步执行 `inspect --input-dir /input`，同时读取 `/input/case.json` 与 `task.md`，记录精确 `case_id` 和 `output_contract` 字段/类型/枚举；绝不凭记忆编造文献条目、DOI、作者或页码。
2. **先核对边界卡**：动笔改稿前阅读 [references/field_checklist.md](references/field_checklist.md) 与 [references/citation_styles_and_rules.md](references/citation_styles_and_rules.md)。
3. **路径分离与早存档（64 请求 / 900s / 16,384 tokens）**：
   - 中间解析、去重表、审计日志与论断支撑账本放 `/app/work/`。
   - 最终交付物放 `/app/output/`（`/app/output/result.json`、更新后的稿件 `/app/output/updated_manuscript.md` 及/或格式化参考文献 `/app/output/references_formatted.md`）。
   - 首轮脚本完成后尽早写入 `/app/output/result.json` 检查点，最后运行 `verify_contract.py` 终审。

---

## 3. V4 端到端标准执行流程 (Auto-Routed SOP)

### Step 1：一键目录诊断与工作流自动路由（必做起点）

```bash
python3 /skills/weekly-skill/scripts/citation_manager.py inspect \
  --input-dir /input \
  --out /app/work/inspect_report.json
```

查看输出中的 `recommended_workflow`、`detected_inline_styles`、`has_references_section` 与 `ready_to_run_commands`，按路由执行对应分支：

---

### Step 2A：路由 `path_a_md`（单文件 Markdown 数字书目）

1. **带非引文屏蔽静态审计**：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py audit-md \
  --manuscript /input/manuscript.md \
  --report /app/work/md_audit_before.json
```
检出乱序（`out_of_order`）、悬空引用（`dangling_citations`）、未引条目（`uncited_references`）、重号、断号、文末重复条目及非法区间，并核验 `masked_regions_summary`。

2. **语义改稿与论断级锚定（Agent 裁定）**：
   - 将修改稿写入 `/app/work/manuscript_edited.md`：修正引用落点（紧贴被支撑论断分句）、合并文末重复条目；缺失来源处标记 `[CITATION_NEEDED: <说明>]` 并写入 `uncertainty`，严禁编造文献。
3. **确定性双向重排与连续区间压缩**：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py reorder-md \
  --manuscript /app/work/manuscript_edited.md \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/md_reorder_report.json
```
> 仅当任务明确要求删除未引条目时追加 `--drop-uncited`；否则默认保留于文末并记录在 `uncited_references` 防静默丢数据。

---

### Step 2B：路由 `path_b_external_lib` / `hybrid_md_and_lib` / `latex_with_bib`（外部文献库与混排稿件）

1. **状态机解析外部文献库**（`.bib`/`.ris`/`.enw`/CSL-JSON）：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py parse \
  --inputs /input/refs.bib /input/extra.ris \
  --out /app/work/canonical_refs.json
```
2. **可解释去重与静态真实性审计**：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py dedup \
  --input /app/work/canonical_refs.json \
  --out /app/work/deduped_refs.json
```
3. **按目标规范格式化参考文献**（`gbt7714` | `apa7` | `bibtex`）：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py format \
  --input /app/work/deduped_refs.json \
  --style gbt7714 \
  --out /app/output/references_formatted.md
```
4. **（若有正文稿件）带非引文屏蔽的正文引用同步与审计**：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py renumber-and-audit \
  --manuscript /app/work/manuscript_edited.md \
  --refs /app/work/deduped_refs.json \
  --style gbt7714 \
  --case /input/case.json \
  --result /app/output/result.json \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/audit_report.json
```

---

### Step 3：结构化论断—引用支撑表与 `audit-claims` 确定性核验

针对正文中的关键科学论断，整理结构化支撑表（写入 `/app/work/claim_support.json` 并按需汇总入 `/app/output/result.json`）：
每条记录包含：`claim_id`、`claim_text`、`cited_keys`、`verdict`（`supported` | `partially_supported` | `mismatched` | `citation_needed`）与 `evidence_basis`。

执行确定性核验（按分支传入 `--refs` 或 `--manuscript`，亦可同时传入）：
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py audit-claims \
  --claims /app/work/claim_support.json \
  --refs /app/work/deduped_refs.json \
  --manuscript /app/output/updated_manuscript.md \
  --report /app/work/claims_audit.json
```
确保返回退出码 `0`（零不存在引用键、零无依据 `supported` 论断），并将所有 `mismatched` 与 `citation_needed` 项清晰汇报于正文修订说明及 `uncertainty` 中。

---

### Step 4：Harbor `output_contract` 独立终审（必做）

```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确保返回退出码 `0`（`"passed": true`）。若存在无法核验的条目、字段缺失或材料不足，如实写入 `uncertainty` 并将 `status` 设为 `"partial"` 或 `"unverifiable"`。

---

## 4. 异常处理与边界规则 (Error Handling & Guardrails)

- **缺失条目或悬空引用**：严禁凭记忆补写标题、页码或伪造 DOI；保留原始标记并记录 `[CITATION_NEEDED]` 至 `uncertainty` 与 `claim_support_table`。
- **中文 CNKI 文献无西方 DOI**：`dedup` 仅输出 `INFO`（`CJK_NO_WESTERN_DOI`），绝不误报为编造文献。
- **同作者多部分报告（Part I / Part II）**：`dedup` 自动拦截合并并写入 `non_merge_near_matches[]`，严禁强行合并。
- **代码/公式/链接方括号**：交付前核对 `masked_regions_summary`，确认代码与公式字节级完整。

---

## 5. 内置资源清单 (Bundled Resources)

- `scripts/citation_manager.py`：零依赖 V4 自动路由双入口引擎（`inspect`、`audit-md`、`reorder-md`、`parse`、`dedup`、`format`、`renumber-and-audit`、`audit-claims`、`--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：现场边界核对卡（自动路由、假引文屏蔽与论断支撑表裁定）。
- `references/citation_styles_and_rules.md`：GB/T 7714-2015 / APA 7th / Clean BibTeX 格式细则、去重矩阵与 `audit-claims` 规范。
- `examples/minimal_example.md`：含 `inspect`、`audit-claims` 与双入口的最小调用示例（**示例 — 非正式评测答案**）。
- `README.md`：独立使用文档、V4 架构总览与本地自测指南。
