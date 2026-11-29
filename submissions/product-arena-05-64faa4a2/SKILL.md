---
name: writing-methods-experiments
description: "Draft, align, and reproducibly audit academic Methods and Experiments sections (写作09｜方法与实验章节写作) from scattered code, YAML/JSON/TOML/INI/Shell configs, experiment logs, CSV tables, and notes. Deterministically extracts file:line-anchored parameters separating origin_stage (planned configs vs observed run logs), uses exact fractions.Fraction SI unit normalization to treat dimensional equivalents (6 s == 6000 ms, 0.001 == 1e-3) as equivalent_units_no_conflict while flagging real numeric conflicts and planned-vs-observed drift, audits all 6 reproducibility pillars (problem_and_method, dataset_and_splits, baselines_and_fair_budget, hyperparameters_and_seeds, metrics_and_statistics, compute_and_environment), detects ungrounded prose numbers and train/val/test leakage red flags, generates a structured [MISSING: author_confirm] clarification queue, and validates /app/output/result.json via verify_contract.py. Activate for Methods/Experiments authoring or Harbor Writing-09 cases."
---

# Writing-09: 方法与实验章节写作与溯源审计 (`writing-methods-experiments` V3)

## 1. 适用范围与核心目标 / Purpose & Trigger Scope

- **何时触发 (Activate when)**：用户或 Harbor 案例要求基于代码、配置文件、实验日志、数据说明或原始笔记，撰写、补全、对齐或核查学术论文的“方法与实验（Methods & Experiments）”章节、参数溯源表、复现清单或局限性讨论。
- **何时不触发 (Do NOT activate when)**：仅需引言/相关工作综述或纯语法润色且不涉及实验材料要素抽取与参数对齐的任务。

### 四大核心工程支柱 / Four Evaluation Pillars
融合 `SakanaAI/AI-Scientist`（基于真实日志/脚本的反幻觉写作与双阶段精修）与 `going-doer/Paper2Code`（单源配置锚定、显式 `Anything UNCLEAR` 缺口追踪与可复现性偏差分级）：

1. **写得全（Six Mandatory Reproducibility Pillars）**：强制覆盖并由脚本逐项校验六大支柱：
   - `problem_and_method`（问题定义与有序可执行步骤：Input -> Operation -> Output -> Stop Condition）
   - `dataset_and_splits`（数据集名称/版本/规模、预处理、训练/验证/测试划分比例与随机方式）
   - `baselines_and_fair_budget`（基线名称与版本、同算力/同预算公平对照说明）
   - `hyperparameters_and_seeds`（计划 vs 实测溯源参数表、随机种子与重复次数）
   - `metrics_and_statistics`（评价指标、均值/标准差、置信区间或统计显著性检验）
   - `compute_and_environment`（硬件/软件版本、复现命令及面向具体失效边界的局限性，禁用空泛套话）
2. **写得准（Planned vs Observed Separation & Exact SI Fraction Equivalence）**：
   - 抽取阶段严格区分 `origin_stage: "planned"`（YAML/JSON/TOML/INI/CFG/Python 默认值/Shell 脚本）与 `origin_stage: "observed"`（`.log`/运行输出/指标 JSON/结果 CSV），绝不把计划超参与实际运行日志值暗中混为一谈。
   - 使用精确有理数 `fractions.Fraction` 执行 SI 单位换算（时间/质量/体积/长度/电压/功率/压强/频率/内存/浓度）：将 `6 s == 6000 ms`、`0.001 == 1e-3` 准确归类为 `equivalent_units_no_conflict`（零误报），同时立即标红真实数值冲突（如 `1e-4` vs `3e-4`、`6 s` vs `12 s` 或 `planned_vs_observed_drift`）。
3. **做得着（Executable Reproducibility & Leakage Guard）**：
   - 自动扫描草稿中的**无出处数值**（`ungrounded_prose_numbers[]`）与**数据泄漏红旗**（`leakage_warnings[]`，如在测试集调参/早停、划分前全量归一化、训练未与评测隔离）。
4. **说得住（Anti-Fabrication Gap-Query Protocol）**：
   - 绝不为段落流畅编造缺失的随机种子、GPU 型号、数据集版本或实验指标。所有缺失必填项在正文与表格中统一标注 `[MISSING: author_confirm]`，并由脚本自动汇总为结构化的 `author_clarification_questions[]` 交作者确认。

---

## 2. Harbor 契约优先工作流 / Contract-First Runtime Rules

1. **先读真实契约与材料**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）以及 `/input/` 下全部 `.py`/`.yaml`/`.yml`/`.json`/`.toml`/`.ini`/`.cfg`/`.sh`/`.log`/`.txt`/`.csv`/`.md` 文件；绝不凭错误标签补造数据。
2. **读边界核对卡与模板**：起草前阅读 `references/field_checklist.md`（计划/实测分离与 SI 等价陷阱）与 `references/methods_checklist_and_templates.md`（六支柱与追问清单模板）。
3. **工作区与交付路径**：
   - 中间产物（`extracted_facts.json`、`param_table.md`、`audit_report.json`）存入 `/app/work/`。
   - 最终交付物存入 `/app/output/`：
     - `/app/output/methods_and_experiments.md`（或题目要求的 `.tex`）— 可编辑的完整方法与实验章节，内嵌计划/实测参数溯源表、复现清单与作者确认清单。
     - `/app/output/result.json` — 含精确 `case_id`、全部原始 `output_contract` 字段、诚实 `status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty`、`change_records` 与 `author_clarification_questions`。
4. **预算纪律（64 次模型请求 / 900 秒 / 16,384 tokens）**：
   - 第 1 步先运行 `extract` 建立全量 `file:line` 事实账本。
   - 完成首版草稿后立即保存一次诚实的 `/app/output/result.json` checkpoint，再运行 `audit` 与 `verify_contract.py` 做精准修订。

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
- `equivalent_units_no_conflict`：同量纲等价单位（如 `6 s` 与 `6000 ms`），写作时可统一单位并注明原记录，勿误判为冲突。
- `conflicts`：真实冲突（尤其是 `planned_vs_observed_drift` 与 `cross_config_conflict`），须在正文显式说明并以实测日志或作者确认为准，不可静默择一。

### Step 2: 基于事实账本起草方法与实验章节
对照 `references/methods_checklist_and_templates.md` 撰写 `/app/output/methods_and_experiments.md`：
1. 覆盖全部 6 大支柱（`problem_and_method`、`dataset_and_splits`、`baselines_and_fair_budget`、`hyperparameters_and_seeds`、`metrics_and_statistics`、`compute_and_environment`）。
2. 将多步算法拆解为有序 `输入 -> 操作 -> 输出 -> 终止条件`，避免把关键步骤压缩为一句话。
3. 严格区分训练（Training）、验证（Validation）与测试（Test）流程，明确杜绝测试集调参或划分前归一化等泄漏。
4. 嵌入 `Planned vs Observed` 溯源参数表（`Parameter | Planned | Observed | Unit | Scope | Source (file:line)`），正文所有数值与表格、日志严格对齐。
5. 对材料缺失的必填项写入 `[MISSING: author_confirm]`（建议标明字段名，如 `random_seed: [MISSING: author_confirm]`）；局限性必须落到具体失效条件与适用边界，禁止“未来工作将进一步改进”式套话。

### Step 3: 确定性六支柱、无出处数值与泄漏审计 (`audit`)
```bash
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --facts /app/work/extracted_facts.json \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json
```
核查 `audit_report.json`：
- 若 `pillar_coverage` 有 `false`，补全缺失支柱（缺材料处用 `[MISSING: author_confirm]` 占位而非编造）。
- 逐条核查 `ungrounded_prose_numbers[]`：若确属未在源码/日志出现的补造数字，立即删除或回溯真实来源。
- 逐条核查 `leakage_warnings[]` 与 `unaddressed_conflicts[]`。
- 将自动生成的 `author_clarification_questions[]` 同步整合进稿件附录与 `/app/output/result.json`。

### Step 4: Harbor 输出契约递归验收 (`verify_contract.py`)
最终交付前必须运行并确保通过：
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 4. 异常与边界处理 / Edge-Case Handling

- **配置与日志冲突（`planned_vs_observed_drift`）**：如 `config.yaml` 写 `lr: 1e-4` 而 `run_01.log` 记录 `lr=3e-4` —— 正文以实际运行的 `observed` 值（`3e-4`）并显式披露与配置文件的偏差，同时加入 `author_clarification_questions[]`。
- **材料严重缺失或仅含片段**：诚实设置 `status: "partial"`（或材料完全无法支撑时 `"unverifiable"`），列出全部 `[MISSING: author_confirm]` 项与阻塞性追问，绝不脑补硬件/种子/划分比例。

---

## 5. 随附资源 / Bundled Resources

- `scripts/methods_extractor_auditor.py`：零依赖 Python 3 多格式抽取器（`planned`/`observed` 分离 + 精确 `Fraction` SI 换算）与六支柱/无出处数值/泄漏审计器（`extract` / `audit` / `--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（计划/实测分离、SI 精确等价与反编造规则）。
- `references/methods_checklist_and_templates.md`：六支柱核查表、`Planned vs Observed` 参数表模板与作者追问 Schema。
- `examples/minimal_example.md`：合成最小调用示例（**示例 — 非正式评测答案**）。
- `README.md`：架构说明、依赖与自检指南。
