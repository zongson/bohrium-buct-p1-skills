---
name: writing-methods-experiments
description: "Draft, align, and reproducibly audit academic Methods and Experiments sections (写作09｜方法与实验章节写作) from scattered code, YAML/JSON/TOML/INI/Shell configs, experiment logs, CSV tables, and notes. Adapts deliverable filename/format to /input/case.json output_contract, deterministically extracts file:line-anchored parameters separating origin_stage (planned configs vs observed run logs), uses exact fractions.Fraction SI unit normalization to treat dimensional equivalents (6 s == 6000 ms, 0.001 == 1e-3) as equivalent_units_no_conflict while flagging planned-vs-observed drift, runs bidirectional Markdown table-vs-prose numeric reconciliation (table_vs_prose_conflicts[]) and zero-false-positive ungrounded-number auditing across all 6 reproducibility pillars, enforces 4 structured deliverable tables (Executable Method Pipeline, Planned vs Observed Parameter Provenance, Fair-Budget Baseline Comparison, Reproducibility Manifest & Failure-Mode Boundary), guards against train/val/test leakage, generates a [MISSING: author_confirm] clarification queue, and validates /app/output/result.json via verify_contract.py. Activate for Methods/Experiments authoring or Harbor Writing-09 cases."
---

# Writing-09: 方法与实验章节写作与溯源审计 (`writing-methods-experiments` V4)

## 1. 适用范围与核心目标 / Purpose & Trigger Scope

- **何时触发 (Activate when)**：用户或 Harbor 案例要求基于代码、配置文件、实验日志、数据说明或原始笔记，撰写、补全、对齐或核查学术论文的“方法与实验（Methods & Experiments）”章节、参数溯源表、基线公平对照表、复现清单或失效边界分析。
- **何时不触发 (Do NOT activate when)**：仅需引言/相关工作综述或纯语法润色且不涉及实验材料要素抽取与参数对齐的任务。

### 四大核心工程支柱 / Four Evaluation Pillars
融合 `SakanaAI/AI-Scientist`（基于真实日志/脚本的反幻觉写作与双阶段精修）与 `going-doer/Paper2Code`（单源配置锚定、显式 `Anything UNCLEAR` 缺口追踪与可复现偏差分级）：

1. **写得全（Six Mandatory Reproducibility Pillars + Four Deliverable Tables）**：强制覆盖并由脚本逐项校验六大支柱：
   - `problem_and_method`（问题定义与有序可执行流程表：`Step | Input | Operation | Output | Stop/Branch Condition`）
   - `dataset_and_splits`（数据集名称/版本/规模、预处理、训练/验证/测试划分比例与随机方式）
   - `baselines_and_fair_budget`（基线版本与同预算公平对照表：`Baseline | Version | Compute/Tuning Budget | Split | Metric (Mean±SD) | Fairness Verdict | Source`）
   - `hyperparameters_and_seeds`（计划 vs 实测溯源参数表、随机种子与重复次数）
   - `metrics_and_statistics`（评价指标、均值±标准差、置信区间或统计显著性检验）
   - `compute_and_environment`（硬件/软件版本、复现清单表与具体失效边界表，禁用空泛套话）
2. **写得准（Planned vs Observed Separation, Exact SI Fraction Equivalence & Table-vs-Prose Reconciliation）**：
   - 抽取阶段严格区分 `origin_stage: "planned"`（YAML/JSON/TOML/INI/CFG/Python 默认值/Shell 脚本）与 `origin_stage: "observed"`（`.log`/运行输出/指标 JSON/结果 CSV），绝不将计划超参与实际运行日志值暗中混为一谈。
   - 使用精确有理数 `fractions.Fraction` 执行 SI 单位换算：将 `6 s == 6000 ms`、`0.001 == 1e-3` 归类为 `equivalent_units_no_conflict`（零误报），同时立即标红 `planned_vs_observed_drift` 与真实数值冲突。
   - **双向表文一致性核查（`table_vs_prose_conflicts[]`）**：`audit` 解析草稿中的 Markdown 表格并双向比对正文参数表述与 `extracted_facts.json`，在 SI 精确等价空间下精准拦截“表格写 64、正文写 128”的内部自相矛盾，且不把 `6 s` 与 `6000 ms` 误报为冲突。
3. **做得着（Zero-False-Positive Grounding & Leakage Guard）**：
   - 自动扫描草稿中的**无出处实验数值**（`ungrounded_prose_numbers[]`，内置对 `Section 3.1`、`Table 2`、`Fig. 1`、`Step 3`、`3.2.1`、列表编号 `1.`/`2)`、引用 `[1-3]`、年份 `1990–2030` 及 `6 pillars`/`3 splits`/`2 stages` 等良性结构计数的零误报豁免）与**数据泄漏红旗**（`leakage_warnings[]`）。
4. **说得住（Anti-Fabrication Gap-Query Protocol）**：
   - 绝不为段落流畅编造缺失的随机种子、GPU 型号、数据集版本或实验指标。所有缺失必填项统一标注 `[MISSING: author_confirm]`，并由脚本自动汇总为结构化 `author_clarification_questions[]` 交作者确认。

---

## 2. Harbor 契约优先工作流 / Contract-First Runtime Rules

1. **先读真实契约与材料**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）以及 `/input/` 下全部 `.py`/`.yaml`/`.yml`/`.json`/`.toml`/`.ini`/`.cfg`/`.sh`/`.log`/`.txt`/`.csv`/`.md` 文件；绝不凭错误标签补造数据。
2. **自适应输出路径与格式（Adaptive Output Path & Format）**：
   - 严格遵循 `/input/case.json` 中 `output_contract` 与 `task.md` 指定的最终文件名、路径与格式（例如指定 `.md`、`.tex`、特定子文件名，或将章节内容/表格直接写入 `/app/output/result.json` 的对应结构化字段）。
   - **仅当任务与 `output_contract` 未指定稿件文件名时**，默认输出可编辑主稿至 `/app/output/methods_and_experiments.md`；无论格式如何，均须同步交付符合契约的 `/app/output/result.json`。
3. **读核对卡与四表模板**：起草前阅读 `references/field_checklist.md` 与 `references/methods_checklist_and_templates.md`（含 4 张高分结构化表格模板与 4 组失效前后对照样例）。
4. **工作区与预算纪律（64 次模型请求 / 900 秒 / 16,384 tokens）**：
   - 中间产物（`extracted_facts.json`、`param_table.md`、`audit_report.json`）存入 `/app/work/`；最终交付物存入 `/app/output/`。
   - 第 1 步先运行 `extract` 建立全量 `file:line` 事实账本；完成首版草稿后立即保存一次诚实的 `/app/output/result.json` checkpoint，再运行 `audit` 与 `verify_contract.py` 做精准修订。

---

## 3. 端到端执行 SOP / End-to-End Execution Pipeline

> 以下所有命令与 `scripts/methods_extractor_auditor.py` 及 `scripts/verify_contract.py` 的真实 CLI 参数 100% 一致。

### Step 1: 多格式事实抽取、计划/实测分离与 SI 冲突检测 (`extract`)
```bash
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py extract \
  --input-dir /input \
  --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md
```
检查输出中的三张核心清单：
- `parameters`：每条参数带 `origin_stage`（`planned` | `observed`）、`source`（`file:line`）及精确 SI 规范值。
- `equivalent_units_no_conflict`：同量纲等价单位（如 `6 s` 与 `6000 ms`），写作时统一单位并注明原记录，勿误判为冲突。
- `conflicts`：真实冲突（尤其是 `planned_vs_observed_drift` 与 `cross_config_conflict`），须在正文与参数表显式说明并以实测日志或作者确认为准，不可静默择一。

### Step 2: 基于事实账本起草方法与实验章节（内嵌 4 张结构化交付表）
对照 `references/methods_checklist_and_templates.md` 撰写最终稿件（按 `output_contract` 自适应文件名/格式，未指定时为 `/app/output/methods_and_experiments.md`），完整覆盖 6 大支柱并内嵌以下 4 张高信息密度表格（缺材料单元格填 `[MISSING: author_confirm]`）：
1. **Executable Method Pipeline Table**：`Step | Input | Operation | Output | Stop/Branch Condition`
2. **Planned vs Observed Parameter Provenance Table**：`Parameter | Planned | Observed | Canonical SI | Scope | Source (file:line) | Status`
3. **Fair-Budget Baseline Comparison Table**：`Baseline | Version | Compute/Tuning Budget | Split | Metric (Mean±SD) | Fairness Verdict | Source`
4. **Reproducibility Manifest & Failure-Mode Boundary Table**：
   - Manifest：`Item | Value | Source | Status`
   - Failure-Mode Boundary：`Failure Scenario | Trigger Condition | Observed/Expected Impact | Scope Boundary`

写作铁律：
- 严格区分 Training / Validation / Test 流程，明确杜绝测试集调参或划分前全量归一化等泄漏。
- 确保正文提及的每个参数数值与 4 张表格及 `extracted_facts.json` 在精确 SI 等价意义下完全一致。
- 局限性必须落到具体触发条件与适用边界，禁止“未来工作将进一步改进”式套话。

### Step 3: 确定性六支柱、表文双向核查、无出处数值与泄漏审计 (`audit`)
```bash
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --facts /app/work/extracted_facts.json \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json
```
*(若 `output_contract` 指定了其他稿件路径如 `/app/output/methods.tex`，将 `--draft` 替换为实际稿件路径。)*

核查 `audit_report.json`：
- 若 `pillar_coverage` 有 `false`，补全缺失支柱（缺材料处用 `[MISSING: author_confirm]` 占位而非编造）。
- **逐条消除 `table_vs_prose_conflicts[]`**：对齐表格与正文中的冲突数值，参照 `facts_values` 锚定真实来源。
- 逐条核查 `ungrounded_prose_numbers[]`（已豁免章节/图表编号、年份、引用与结构计数）：若确属补造数字，立即删除或回溯真实来源。
- 逐条核查 `leakage_warnings[]` 与 `unaddressed_conflicts[]`，并将 `author_clarification_questions[]` 同步整合进稿件附录与 `/app/output/result.json`。

### Step 4: Harbor 输出契约递归验收 (`verify_contract.py`)
最终交付前必须运行并确保通过：
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 4. 异常与边界处理 / Edge-Case Handling

- **配置与日志冲突（`planned_vs_observed_drift`）**：如 `config.yaml` 写 `lr: 1e-4` 而 `run_01.log` 记录 `lr=3e-4` —— 正文以实际运行的 `observed` 值（`3e-4`）并显式披露与配置文件的偏差，同时在参数表标记 `CONFLICT (planned_vs_observed_drift)` 并加入 `author_clarification_questions[]`。
- **材料严重缺失或仅含片段**：诚实设置 `status: "partial"`（或材料完全无法支撑时 `"unverifiable"`），列出全部 `[MISSING: author_confirm]` 项与阻塞性追问，绝不脑补硬件/种子/划分比例。
- **仅要求 JSON 结构化交付**：若 `output_contract` 仅要求在 `/app/output/result.json` 中输出特定字段，可先将完整草稿写入 `/app/work/draft_methods.md` 运行 `audit`，再同步填充至 `/app/output/result.json` 并通过 `verify_contract.py`。

---

## 5. 随附资源 / Bundled Resources

- `scripts/methods_extractor_auditor.py`：零依赖 Python 3 多格式抽取器（`planned`/`observed` 分离 + 精确 `Fraction` SI 换算）与六支柱/表文双向对齐/无出处数值/泄漏审计器（`extract` / `audit` / `--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（计划/实测分离、SI 精确等价、表文对齐与反编造规则）。
- `references/methods_checklist_and_templates.md`：六支柱核查表、4 张高分交付表格模板、4 组失效前后对照样例与作者追问 Schema。
- `examples/minimal_example.md`：合成最小调用示例（**示例 — 非正式评测答案**）。
- `README.md`：架构说明、依赖与自检指南。
