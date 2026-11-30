---
name: writing-methods-experiments
description: "Draft, align, and reproducibly audit academic Methods and Experiments sections (写作09｜方法与实验章节写作) from arbitrary /input engineering projects containing code, YAML/JSON/TOML/INI/Shell, logs, CSV/TSV and notes. Adapt editable output paths to the actual case output_contract; directly audit the final .md/.tex plus result.json in one command without a private intermediate facts JSON. Preserve exact fractions.Fraction SI equivalence and file:line provenance, distinguish planned/observed evidence and real same-scope numeric drift from multi-run variations, check Markdown table/prose consistency and ungrounded experimental numbers, surface six reproducibility pillars/leakage/missing fields as rc=0 review warnings, and recursively verify hard Harbor contract constraints. Activate for Methods/Experiments authoring or Harbor Writing-09 cases."
---

# Writing-09 V5：方法与实验章节写作与溯源审计

## 1. 触发、产物与不可突破的边界

当任务要求从代码、配置、日志、数据说明或实验笔记撰写、补全、对齐或核查 Methods/Experiments、参数溯源表、复现清单或局限边界时触发。纯引言综述或不涉及实验材料的语法润色不触发。

先读真实 `/input/case.json`、`/input/task.md`（或题目指定位置）及材料，再按参考模板写作。正式产物必须包括：
- `output_contract`/`task.md` 指定的**可编辑终稿**；未指定时用 `/app/output/methods_and_experiments.md`；
- `/app/output/result.json`，保留精确 `case_id`、全部原始契约字段、主产物、来源、运行状态、不确定性、修改记录与追问；缺失材料对应 `partial` 或 `unverifiable`，不得写成无依据的 `completed`；
- 若原题要求 Office、幻灯片或图形，还应由 Agent 生成真实可编辑文件和 PDF/PNG 预览。本脚本只审计 `.md/.tex` 与 JSON，不伪造这些预览。

严禁补造软件状态、随机种子、硬件、划分、指标、引用或统计量。缺失值写 `[MISSING: author_confirm]`，空白表格单元格保持缺失，绝不能变成 `0`。不得静默选择冲突值，不得把多 seed、多 run、sweep 或不同折的取值压成一个“唯一真值”。

## 2. 保留并组合的 V3/V4 强项

1. **完整**：六类内容为 `problem_and_method`、`dataset_and_splits`、`baselines_and_fair_budget`、`hyperparameters_and_seeds`、`metrics_and_statistics`、`compute_and_environment`。正文使用四表模板：可执行步骤、计划/实测参数、基线公平对照、复现与失效边界。
2. **准确**：读取 `.py/.yaml/.yml/.json/.toml/.ini/.cfg/.sh/.bash/.log/.out/.txt/.md/.csv/.tsv`；每条事实保留 `file:line` 与 `origin_stage=planned|observed`。精确 `Fraction` 将 `6 s == 6000 ms`、`0.001 == 1e-3` 归为 `equivalent_units_no_conflict`；真实同作用域数值差异保留 `NUMERIC_CONFLICT`。
3. **可对齐**：保留 V4 的 Markdown 表文双向核查、良性章节/图表/列表/引用/年份/结构计数豁免和无出处实验数检查。多 run 等显式多设置差异进入 `variations[]`，不冒充冲突，也不丢失原值与来源。
4. **可复核**：缺失字段、未决冲突形成 `author_clarification_questions[]`；测试集调参、划分前全量预处理、条件串台等进入 `leakage_warnings[]`。启发式永远不会被伪装成事实或科学证明。

## 3. 低摩擦执行：终稿完成后一条命令

### Step A：按真实契约保存诚实终稿

阅读 `references/field_checklist.md` 和 `references/methods_checklist_and_templates.md`。保存首版终稿与 `result.json` checkpoint 后再精修。若希望先看公开事实账本，可选运行：

```bash
python3 -B /skills/weekly-skill/scripts/methods_extractor_auditor.py extract \
  --input-dir /input \
  --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md
```

`extract` 是可选的公开审计产物，不是跨命令私有协议；不需要它也能执行下一步。

### Step B：直接审实际终稿和 result.json（核心，一条）

```bash
python3 -B /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --input-dir /input \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json \
  --out-table /app/work/param_table.md
```

- `--input-dir` 可为任意材料根目录；事实在内存中抽取，无隐藏中间 JSON。
- `--draft` 必须是实际可编辑终稿，`.md/.tex` 均可；若契约指定其他路径，替换为实际路径。
- `--case` 与 `--result` 同给时，在同一条命令内递归验契约；无需再跑第三步。
- `--report`、`--out-table` 都是可选公开结果，可省略。旧 `--facts` 仅为兼容已有公开账本，与 `--input-dir` 二选一。
- 若原题仅要求 JSON 字段，Agent 仍需先用一个可编辑 `.md/.tex` 工作稿承载同一最终文本供审计，再把完全相同内容同步到契约字段；检查映射而非让工作稿变成另一份答案。

### 可选独立契约复核（第三核心命令，仅需要时）

```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 4. 返回码、错误语义与审计判读

| 情况 | 报告语义 | rc |
|---|---|---:|
| 仅缺支柱、泄漏红旗、套话、缺失字段、人工复核 `$ref` | `warnings[]` / `author_clarification_questions[]`，`hard_errors=[]` | **0** |
| 同作用域真实数值矛盾、表文数值矛盾 | `NUMERIC_CONFLICT`，含值、行号与来源 | **1** |
| 终稿实验数无输入证据 | `UNGROUNDED_NUMBER`，含原文与行号 | **1** |
| 已支持的 `case_id`、类型、必填、枚举、范围、长度、模式、数组或组合契约失败 | `CONTRACT_ERROR` | **1** |
| 参数用法、路径、读取/编码、输出写入等操作失败 | `INPUT_ERROR`，不是伪造的数值/科学错误 | **2** |

`status="HARD_ERROR"` 仅附于上述硬错误。`passed=false` 在硬错误实验中有意对应 rc=1；**rc=0 只表示未发现可确定性硬错误，不表示章节质量高、科学无误或正式 Harness 通过**。

逐项处理：
- `hard_errors[]`：不得仅改报告；回到真实输入与终稿核对。若输入本身冲突，保留全部值、说明边界并交作者确认。
- `equivalent_units_no_conflict[]`：可统一单位，同时保留原始写法和出处。
- `variations[]`：按 run/seed/trial/fold 分开展示；是多设置信号，不是零冲突的证明。
- `pillar_coverage=false`、`leakage_warnings[]` 与套话：由 Agent 进行语义修复；缺事实时标缺失而非补值。
- `author_clarification_questions[]`：同步到终稿与 `result.json`，每条要求具体字段、值、单位和来源。

## 5. 递归契约范围与科学限制

契约器确定性检查对象/数组/字符串/布尔/整数/数值/null、嵌套 `required/properties/items/enum`、`pattern`、数值范围、字符串长度、数组长度、`oneOf/anyOf/allOf` 和 `additionalProperties:false`。无法解析的 `$ref`、无效正则或自由文本约定进入 `review/warnings`；它是人工复核项，不能被宣称为已验证。完整外部引用、语义字段映射和非 JSON Schema 自然语言约束仍需 Agent 对照原题。

数值抽取是保守的文本工程审计，不执行用户代码、不推断动态配置合并语义，也不理解任意 LaTeX/自由文法。复杂别名、嵌套数组、复合单位或源码计算所得参数可能需要人工补证。任何自检都是本地确定性测试，不是官方 Agent/DeepSeek Harness。

## 6. 随附资源

- `scripts/methods_extractor_auditor.py`：直接抽取/审计 CLI（`extract`/`audit`/`--self-test`），零第三方依赖。
- `scripts/verify_contract.py`：递归契约器（`--self-test`）。
- `references/field_checklist.md`：冲突、variation、缺失和 rc 边界核对卡。
- `references/methods_checklist_and_templates.md`：六支柱、四表与追问模板；模板数值只是合成示例。
- `examples/minimal_example.md`：最小合成调用示意，非正式答案。
- `README.md`：接口、依赖、限制和自检。
