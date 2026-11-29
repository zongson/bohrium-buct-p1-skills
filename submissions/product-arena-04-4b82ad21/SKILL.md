---
name: writing-intro-related-work
description: "Draft and audit publication-ready academic Introduction and Related Work sections grounded strictly in provided research materials and literature corpora (Writing-08). Builds a schema-adaptive verified citation registry & taxonomy skeleton across .bib/.json/.jsonl/.csv/.md (`build-matrix`), then enforces a 7-Gate Fail-Closed automated audit (`audit --final-out`): anti-cliché opener blacklist, anti-chronological laundry-list detector, unregistered citation blocker ([n]/\\cite/[@key]/(Author, Year)), orphan-gap + explicit scope boundary blocker, 1-to-1 contribution-to-manuscript anchor + boundary check, placeholder detector, and Harbor output_contract verification. Activate for Introduction drafting, Related Work synthesis, research gap framing, contribution auditing, or Harbor Writing-08 cases."
---

# Writing-08｜引言与相关工作写作 (`writing-intro-related-work`)

## 1. 适用场景与四大工程目标 (Purpose & Four-Pillar Scope)

**触发条件 (Activate when)**：用户或 Harbor 案例要求起草、重构、扩写或审查学术论文的引言（Introduction）、相关工作（Related Work）、研究空白（Research Gap）或贡献列表（Contributions），且提供了真实研究底稿与文献池。
**非触发条件 (Do NOT activate when)**：仅需语句润色、纯参考文献格式转换，或要求脱离输入材料凭空编造引用与实验数据。

本 Skill 融合 `stanford-oval/storm` 的多维度分类大纲演进与 `claude-scientific-writer` 的 Fail-Closed 证据链核验机制，围绕**立得住、分得清、说得实、对得上**四大目标构建写作与 7 门强制审计闭环：

1. **立得住 (Anti-Cliché Technical Framing)**：开篇直指具体科学脉络、核心技术瓶颈与经验约束；硬拦截中英文套话开头（如 `"With the rapid development"`、`"In recent years, ... has attracted"`、`"plays a crucial role"`、`"has witnessed rapid"`、`"随着……的快速发展"`、`"近年来，……受到了广泛关注"`、`"在当今社会"`）。
2. **分得清 (Taxonomic Comparative Synthesis)**：围绕 2–4 个显式比较轴（问题设定、方法路线、数据集与评测协议）分组对比取舍与局限；当单一分组超过 5 篇文献时沿正交维度二次拆分（STORM `ExpandNode` 启发）；硬拦截连续 ≥3 句无归纳综合的按年/逐篇流水账（`"In 20XX, ..."` / `"Author (20XX) proposed..."` / `"20XX年，……提出"`）。
3. **说得实 (Deductive Gap + Explicit Boundary)**：每一条研究空白（`gap_to_evidence`）必须由已核实文献池中的 ≥1 篇局限/冲突来源推导得出，并显式声明适用范围边界（`boundary`），严格区分“已引事实”与“作者归纳判断”，禁止无依据断言 `"no prior work exists"`。
4. **对得上 (1-to-1 Contribution Anchoring + Zero Hallucinated Citations + Fail-Closed)**：每条贡献必须 1-to-1 绑定正文真实锚点（章节、方法模块、公式、图/表或实验编号）并附显式适用边界（`boundary`）；正文中所有 `[n]`、`\cite{k}`、`[@k]`、`(Author, Year)` 引用必须在文献注册表中逐条命中；通过 `--final-out` 启用 **Fail-Closed 写盘保护**，任何硬错误均阻止写出正式稿并自动清理陈旧正式稿。

---

## 2. Harbor 契约优先工作流 (Contract-First Runtime Discipline)

1. **先读真实契约与全部输入**：读取 `/input/case.json`、`task.md`、作者研究底稿（方法/实验/图表/笔记）以及全部文献文件（`.bib`/`.json`/`.jsonl`/`.csv`/`.md`），记录精确的 `case_id` 与 `output_contract`；绝不依据文件名或标签脑补事实。
2. **先读边界核对清单**：动笔前查阅 [references/field_checklist.md](references/field_checklist.md) 与 [references/synthesis_templates_and_checks.md](references/synthesis_templates_and_checks.md)。
3. **路径分离与早存档纪律（64 次请求 / 900s / 16,384 tokens）**：
   - 草稿中间版、文献注册表与审计报告放 `/app/work/`（例如 `/app/work/draft_v1.md`）。
   - 经 7 门审计全部通过的正式稿、可追溯表与契约结果放 `/app/output/`：
     - `/app/output/intro_and_related_work.md`（由 `audit --final-out` 验签后写出，杜绝未审旧稿残留）
     - `/app/output/evidence_traceability.json`（含 `taxonomy_groups`、`gap_to_evidence`、`contributions`，每条 Gap 与贡献均带 `boundary`）
     - `/app/output/result.json`（包含原样 `case_id`、全部 `output_contract` 字段、诚实 `status`、`sources`、`uncertainty` 与 `change_records`）

---

## 3. 端到端标准执行流程 (End-to-End Execution SOP)

### Step 1：跨格式构建已核实文献注册表与分类骨架
```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input \
  --out /app/work/corpus_matrix.json
```
自动自适应解析 `/input` 下的 `.bib`（大括号深度解析）、`.json`、`.jsonl`、`.csv` 与 `.md` 文献笔记，生成权威白名单 `citation_registry`、按问题轴/方法路线初步聚类的 `taxonomy_skeleton` 以及标识符质量提示 `metadata_warnings`。

### Step 2：四步 CARS 结构化起草与证据追溯表（Pass 1）
先将初稿写至工作区 `/app/work/draft.md`，同步编写 `/app/output/evidence_traceability.json` 与 `/app/output/result.json` 初始检查点：
1. **研究背景 (Move 1)**：直切具体技术约束与实证瓶颈，每句客观论断锚定白名单引用。
2. **相关工作 (Move 2)**：按 2–4 条明确技术/问题维度分组；同一段落内跨文献比较优劣、假设条件与局限，严禁按年份逐篇罗列摘要。
3. **研究空白 (Move 3)**：在 `gap_to_evidence[]` 中逐条绑定 `limitation_citations[]`（全部取自 `citation_registry`）与明确适用边界 `boundary`。
4. **核心贡献 (Move 4)**：在 `contributions[]` 中逐条绑定作者材料真实锚点 `author_evidence_anchors[]`（如 `Section 3.1`、`Table 2`、`Fig. 3`）及适用范围边界 `boundary`，严禁夸大结论范围。

### Step 3：7 门自动审计 + Fail-Closed 正式稿写盘保护（Pass 2）
```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --traceability /app/output/evidence_traceability.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json
```
执行全部 7 道硬门禁：
1. **Gate 1 — 套话开头黑名单**：拦截中英文空转铺垫开头。
2. **Gate 2 — 流水账按年罗列检测**：拦截连续 ≥3 句按年份/逐篇罗列而无归纳对比的段落。
3. **Gate 3 — 未注册/编造引用拦截**：交叉核对 `[n]`、`\cite{...}`、`[@key]`、`(Author, Year)`，阻断一切不在 `citation_registry` 中的引用。
4. **Gate 4 — 孤立研究空白与边界检查**：每条 Gap 必须引用 ≥1 篇白名单文献且具有非空 `boundary`。
5. **Gate 5 — 贡献 1-to-1 锚定与边界检查**：每条贡献必须绑定真实正文/图表/实验锚点且具有非空 `boundary`，拦截无依据 `"no prior work exists"` 过强断言。
6. **Gate 6 — 占位符与结构完整性检测**：拦截 `TODO`、`TBD`、`XXX`、`FIXME`、`[insert`、`待补充`。
7. **Gate 7 — Harbor `output_contract` 与 `case_id` 校核**。

> **Fail-Closed 写盘保护机制**：当存在任意硬错误时，脚本仅将带诊断头的稿件写入 `/app/output/intro_and_related_work.md.review.md`，**自动删除任何陈旧的 `/app/output/intro_and_related_work.md`** 并返回退出码 `1`；唯有全部 7 门 0 硬错误时，才写入干净正式稿并返回退出码 `0`。逐项修复 `/app/work/draft.md` 与追溯表并重跑直至通过。

### Step 4：Harbor 契约独立终审（必做）
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认返回退出码 `0`（`"passed": true`）。

---

## 4. 异常处理与诚实边界 (Edge Cases & Guardrails)

- **文献池为空或覆盖稀疏**：绝不凭记忆补造论文；在 `uncertainty` 中列出 `[CITATION_NEEDED: <主题>]` 并将 `status` 诚实设为 `"partial"`。
- **作者实验结果缺失或未定稿**：仅基于材料中实际提供的方法与设计陈述贡献，在 `boundary` 与 `uncertainty` 中明确限定“尚待实验验证的范围”。
- **半句支撑引用**：若某篇文献仅支撑一个复句的前半句，应拆句分别锚定，严禁将多篇文献笼统堆砌在段尾。

---

## 5. 内置资源清单 (Bundled Resources)

- `scripts/intro_rw_auditor.py`：零依赖 V3 跨格式文献矩阵构建与 7 门 Fail-Closed 审计引擎（`build-matrix`、`audit`、`--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：现场边界核对卡（`boundary` 声明与 Fail-Closed 防旧稿残留）。
- `references/synthesis_templates_and_checks.md`：CARS 四步模板、`evidence_traceability.json` 模式（含 `gap_to_evidence` 与 `boundary`）及套话黑名单。
- `examples/minimal_example.md`：最小完整调用示例（**示例 — 非正式评测答案**）。
- `README.md`：独立使用说明、7 门规范表与本地自测指南。
