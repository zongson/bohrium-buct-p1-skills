---
name: writing-methods-experiments
description: "Draft and audit reproducible Methods and Experiments chapters (Writing-09) from code, configs, logs, CSV, and notes. Keeps the low-friction extract -> direct final draft -> audit workflow without a mandatory intermediate authoring schema. extract records file:line provenance and separates planned from observed values; exact Fraction normalization handles SI/IEC and decimal/percent equivalence while exposing real drift. audit checks six reproducibility pillars, Markdown table/prose/facts alignment, ungrounded numbers, train/validation/test leakage (including passive word order with negation guards), missing-parameter clarification questions, and Harbor result.json fields. Use for reproducible experimental writing, parameter alignment, baseline fairness, and limitation boundaries."
---

# Writing-09｜方法与实验章节写作（V5）

## 1. 触发范围与不可让步规则
- **触发**：根据代码、YAML/JSON/TOML/INI、Shell、日志、CSV 或笔记，撰写、补全、对齐、审查 Methods & Experiments、参数表、基线对照、复现清单。
- **不触发**：仅写引言/综述，或与实验材料无关的纯语言润色。
- **事实红线**：不得为行文顺畅补造种子、硬件、版本、划分、指标或统计量；缺失项统一写 `[MISSING: author_confirm]`，并进入 `author_clarification_questions[]`。
- **冲突红线**：计划配置不等于实际运行；冲突必须披露来源和适用范围，不得静默择一。

## 2. 保留 V4 的六支柱与四张交付表
终稿覆盖六支柱：`problem_and_method`、`dataset_and_splits`、`baselines_and_fair_budget`、`hyperparameters_and_seeds`、`metrics_and_statistics`、`compute_and_environment`。
按任务体裁自然嵌入四组高信息密度表，不增加强制私有 JSON 草稿：
1. **Executable Method Pipeline**：`Step | Input | Operation | Output | Stop/Branch Condition`。
2. **Planned vs Observed Parameter Provenance**：`Parameter | Planned | Observed | Canonical SI | Scope | Source (file:line) | Status`。
3. **Fair-Budget Baseline Comparison**：`Baseline | Version | Compute/Tuning Budget | Split | Metric (Mean±SD) | Fairness Verdict | Source`。
4. **Reproducibility + Failure Boundary**：Manifest 用 `Item | Value | Source | Status`；失效边界用 `Failure Scenario | Trigger Condition | Observed/Expected Impact | Scope Boundary`。

## 3. 三阶段低摩擦 Harbor 流程
### Step 1：`extract` 建立事实账本
先读取 `/input/case.json`、`task.md` 和全部真实材料，记录原始 `case_id`、`output_contract`、目标文件名与格式，再运行：
```bash
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py extract \
  --input-dir /input \
  --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md
```
- `parameters`：逐条保留 `origin_stage: planned|observed`、`file:line`、原始值和精确规范值。
- `equivalent_units_no_conflict`：精确 `Fraction` 判断 `6 s == 6000 ms`、`0.001 == 1e-3`、`0.125 == 12.5%`、`1 GiB == 1024 MiB`。
- `conflicts`：重点处理 `planned_vs_observed_drift`、`cross_config_conflict`、真实量纲/数值冲突；等价单位不阻塞。

### Step 2：基于账本直接写终稿，不做二次搬运
按契约直接写正式稿件；未指定路径时默认 `/app/output/methods_and_experiments.md`，并尽早保存 `/app/output/result.json` checkpoint。
- 六支柱与四表直接落在最终稿件/契约字段中；`extracted_facts.json` 只是脚本生成的事实账本，不要求模型另写中间 Schema。
- Training、Validation、Test 分开描述；预处理器只在训练集拟合，测试集不参与调参、选模或早停。
- 正文数值、表格数值和事实账本在精确单位等价意义下对齐；若同时写 planned/observed，必须明确各自角色。
- 基线写明版本、数据划分、调参/算力预算和统计方式；局限性写具体触发条件与失效边界，不写空泛“未来改进”。

### Step 3：`audit` 直审终稿
```bash
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --facts /app/work/extracted_facts.json \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json
```
若契约指定其他稿件路径/格式，只替换 `--draft` 为实际文件，不改变流程。

逐项处理报告：
- `pillar_coverage`：缺失支柱补全；材料不足时显式标记，而不是编造。
- `unaddressed_conflicts`：披露 planned/observed 或跨配置差异及来源。
- `table_vs_prose_conflicts`：修正正文与表格的真实不一致；精确等价单位不会误报。
- `ungrounded_prose_numbers`：删除无来源实验数字或补回真实来源；章节、图表、步骤、引用、年份和结构计数有豁免。
- `leakage_warnings`：检查测试集调参/选模、划分前全量预处理、测试样本混入训练；支持被动倒序表达，明确的否定防护句不误报。
- `author_clarification_questions`：同步到稿件附录和 `result.json`，让每个缺失参数可追踪到行号和追问。

### 独立契约终检（不改变三阶段主链路）
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```
确保 `passed: true`、退出码为 0；若仅要求 JSON 交付，仍直接在最终 `result.json` 字段中撰写，审计可读相应文本草稿。

## 4. 结果与状态的最小内容
- `case_id` 保持原值与原 JSON 类型，契约要求的字段一个不少。
- 主稿件路径和实际格式与 `task.md`/`output_contract` 一致。
- `sources` 指向实际读取的材料；参数表另保留精确 `file:line`。
- `uncertainty` 分开记录材料缺失、跨源冲突、不可读取和需作者确认项。
- `status` 只能在证据支持时设为 `completed`；存在实质缺口则用 `partial`。
- 修改记录说明修复了哪些表文冲突、漂移披露或泄漏表述，不填写虚构评分。
- 最终重读正式稿，确认审计后修订没有引入新的无来源数字。

## 5. 异常、限制与随附资源
- **计划/日志漂移**：例如 planned `lr=1e-4`、observed `lr=3e-4`，正文说明最终采用值的依据，同时保留两者与 `file:line`，并发起作者确认。
- **材料严重缺失**：使用 `status: partial`；无法核验时 `unverifiable`，区分材料缺失、冲突和权限/读取失败。
- **自动检查边界**：正则和精确数值对账不能替代语义复核；脚本不会判断实验设计是否科学，也不会联网验证软件或论文元数据。
- 起草前按需阅读 `references/field_checklist.md`、`references/methods_checklist_and_templates.md`。
- `scripts/methods_extractor_auditor.py`、`scripts/verify_contract.py` 仅用 Python 3 标准库，支持 `--help` 与 `--self-test`，无第三方依赖。
- `examples/minimal_example.md` 是合成流程示例，**不是正式测试答案**；`README.md` 提供独立使用与自测说明。
