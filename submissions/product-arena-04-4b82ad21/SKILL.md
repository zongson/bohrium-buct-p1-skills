---
name: writing-intro-related-work
description: "V4 high-gain academic Introduction and Related Work drafting & 2-tier auditing skill (Writing-08). Builds a schema-adaptive verified citation registry across .bib/.json/.jsonl/.csv/.md (`build-matrix`), structures prose around a crisp 3-table evidence backbone (Multi-Dimensional Related Work Comparison Matrix -> Evidence-Derived Research Gap Table -> 1-to-1 Contribution-to-Manuscript Anchor Matrix), and runs a strict 2-tier audit (`audit --final-out`) directly on `/app/output/result.json` (accepting flexible key aliases) separating HARD_ERROR blockers (unregistered citations, orphan gaps, unanchored contributions, TODO/TBD placeholders, contract errors) from ADVISORY_WARN stylistic hints (cliché openers, chronological rhythm, missing explicit boundary, >5-paper bucket) so clean verified deliverables are never deleted over stylistic warnings. Activate for Introduction drafting, Related Work synthesis, research gap framing, contribution anchoring, or Harbor Writing-08 cases."
---

# Writing-08｜引言与相关工作写作 (`writing-intro-related-work` v4.0)

## 1. 适用场景与核心方法论 (Purpose & Three-Table Evidence Backbone)

**触发条件 (Activate when)**：用户或 Harbor 案例要求起草、重构、扩写或审查学术论文的引言（Introduction）、相关工作（Related Work）、研究空白（Research Gap）或核心贡献（Contributions），且提供了真实研究底稿与文献池。
**非触发条件 (Do NOT activate when)**：仅需语句润色、纯参考文献格式转换，或要求脱离输入材料凭空编造引用与实验数据。

本 Skill 以 **“三表证据脊梁（3-Table Backbone）+ 2 级严控审计（HARD_ERROR vs ADVISORY_WARN）”** 实现“立得住、分得清、说得实、对得上”：

### 核心三表证据脊梁 (Mandatory 3-Table Backbone)

撰写正文时，直接围绕以下三张结构化对比/追溯表组织论点（既可作为草稿结构骨架，也可按任务要求直接嵌入交付文档并同步写入 `/app/output/result.json`）：

1. **多维相关工作对比矩阵 (Multi-Dimensional Related Work Comparison Matrix)**
   `| Theme/Axis | Representative Works | Core Assumption | Strength | Concrete Limitation |`
   按 2–4 个显式技术/问题比较轴归组，单组超过 5 篇时沿正交子轴拆分；同一段落内跨文献对比取舍，杜绝按年份逐篇流水账。
2. **证据推导研究空白表 (Evidence-Derived Research Gap Table)**
   `| Gap ID | Derived From Cited Limitations | Applicability Boundary | Why Unresolved |`
   每条 Gap 必须由白名单文献中的 ≥1 篇局限/冲突来源推导得出，显式声明适用范围边界，严格区分“所引事实”与“作者综合判断”。
3. **1-to-1 贡献—正文证据锚定表 (1-to-1 Contribution-to-Manuscript Anchor Matrix)**
   `| Contribution | Concrete Claim | Manuscript Section/Method/Table/Fig | Scope Boundary |`
   每条贡献 1-to-1 绑定作者底稿中的具体章节、方法模块、公式、图/表或实验编号，并界定适用边界，严禁夸大结论范围。

---

## 2. Harbor 契约优先工作流 (Contract-First Runtime Discipline)

1. **先读真实契约与全部输入**：读取 `/input/case.json`、`task.md`、作者研究底稿（方法/实验/图表/笔记）以及全部文献文件（`.bib`/`.json`/`.jsonl`/`.csv`/`.md`），记录精确 `case_id` 与 `output_contract`；绝不依据文件名臆测事实或凭记忆编造引用。
2. **先读边界核对清单**：动笔前查阅 [references/field_checklist.md](references/field_checklist.md) 与 [references/synthesis_templates_and_checks.md](references/synthesis_templates_and_checks.md)。
3. **精简 3 步命令与早存档纪律（64 请求 / 900s / 16,384 tokens）**：
   - 中间文献注册表、初稿与审计报告放 `/app/work/`。
   - 最终交付物放 `/app/output/`：`/app/output/intro_and_related_work.md` 与 `/app/output/result.json`（`audit` 支持直接从 `result.json` 读取 `gap_to_evidence` / `research_gaps` / `gaps`、`contributions` / `contribution_matrix`、`taxonomy_groups` / `related_work_matrix`，无需重复搬运中间 JSON！若任务另需独立追溯表，再附写 `/app/output/evidence_traceability.json`）。

---

## 3. 精简三步标准执行流程 (3-Command Execution SOP)

### Step 1：跨格式构建已核实文献注册表与分类骨架
```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input \
  --out /app/work/corpus_matrix.json
```
自适应解析 `/input` 下的 `.bib`（大括号深度解析）、`.json`、`.jsonl`、`.csv` 与 `.md` 文献笔记，生成权威白名单 `citation_registry` 与初始聚类 `taxonomy_skeleton`。

---

### Step 2：围绕三表脊梁起草正文并运行 2 级审计 + 安全写盘 (`audit`)

先写出初稿 `/app/work/draft.md`（采用 CARS 四步结构 + 上述三张对比/空白/锚定表）与 `/app/output/result.json`（含原样 `case_id`、全部 `output_contract` 字段及 `related_work_matrix` / `gap_to_evidence` / `contributions`），再执行单条审计命令：

```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json
```
> 若任务同时要求单独输出 `/app/output/evidence_traceability.json`，可追加 `--traceability /app/output/evidence_traceability.json`。

#### 严格 2 级严重度分层 (Strict 2-Tier Severity Separation)

- **`HARD_ERROR`（阻断通过，退出码 `1`，仅写 `.review.md` 并清理陈旧正式稿）**：
  - **Gate 3**：未注册/编造引用（`[n]`、`\cite{k}`、`[@k]`、`(Author, Year)` 不在 `citation_registry`）。
  - **Gate 4**：孤立研究空白（缺少 Gap 列表、某条 Gap 拥有 0 篇已核实引用或引用了未注册来源）。
  - **Gate 5**：贡献失锚（缺少贡献列表或某条贡献缺少正文具体章节/方法/表/图/实验锚点）。
  - **Gate 6**：未完成占位符（`TODO`、`TBD`、`XXX`、`FIXME`、`[insert`、`待补充`、`待完善`）。
  - **Gate 7**：Harbor `output_contract` 或 `case_id` 类型/值不匹配。
- **`ADVISORY_WARN`（高亮输出供润色精修，绝不删除已验核正式稿，退出码 `0`）**：
  - **Gate 1**：中英文套话开头提示（如 `"With the rapid development"`、`"随着……快速发展"`）。
  - **Gate 2**：连续 ≥3 句按年份/逐篇罗列节奏提示。
  - **Gate 4/5**：显式 `boundary` 范围边界措辞补充提示、过强断言（如 `"no prior work exists"`）软化提示。
  - **Gate 6**：分类维度少于 2 组或单组超过 5 篇的二次拆分建议。

> **安全 `--final-out` 机制**：当 `hard_error_count == 0` 时，脚本**必定**将干净正式稿写入 `/app/output/intro_and_related_work.md`（即使存在风格类 `ADVISORY_WARN`），并打印全部优化建议供最后一轮润色；仅当存在 `HARD_ERROR`（编造引用、孤立空白、失锚贡献、`TODO` 或契约错误）时，才阻断正式稿写盘并输出 `.review.md` 诊断文件。

---

### Step 3：Harbor 契约独立终审（必做）
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认返回退出码 `0`（`"passed": true`）。

---

## 4. 异常处理与诚实边界 (Edge Cases & Guardrails)

- **文献池为空或覆盖稀疏**：绝不凭记忆补造论文；在 `uncertainty` 中列出 `[CITATION_NEEDED: <主题>]` 并将 `status` 诚实设为 `"partial"`。
- **作者实验结果缺失或未定稿**：仅基于材料中实际提供的方法与设计陈述贡献，在 `Scope Boundary` 与 `uncertainty` 中明确限定“尚待实验验证的范围”。
- **半句支撑引用**：若某篇文献仅支撑复句前半句，拆句精确锚定，避免整段末尾堆砌引用。

---

## 5. 内置资源清单 (Bundled Resources)

- `scripts/intro_rw_auditor.py`：零依赖 V4 跨格式文献矩阵构建与 2 级严控审计引擎（`build-matrix`、`audit`、`--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：现场边界核对卡（三表证据脊梁、2 级严重度与安全写盘规则）。
- `references/synthesis_templates_and_checks.md`：三表 Markdown 模板、Direct-on-Output `result.json` 键别名表与 2 级门禁明细。
- `examples/minimal_example.md`：完整 3 命令 + 三表脊梁调用示例（**示例 — 非正式评测答案**）。
- `README.md`：独立使用说明、2 级门禁表与本地自测指南。
