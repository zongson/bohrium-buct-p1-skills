---
name: methods-and-experiments-writing
description: "Evidence-grounded Methods and Experiments writer from code, configs, logs, and data notes; extracts file:line provenance, aligns splits/baselines, flags conflicts/gaps. 方法与实验写作核查。"
---

# 方法与实验章节写作

整理代码、配置、日志与数据说明为可编辑章节：**写得全、写得准、做得着、说得住**。

## 三步工作流

### 1. 读契约抽事实
- 读 `/input/case.json`（`case_id`、`output_contract`、语种/格式）及原始材料。
- 在 `/app/work` 抽取带 `file:line` 的参数、版本、种子、划分、指标与冲突：

```bash
python3 -B /skills/weekly-skill/scripts/methods_helper.py extract-facts --input /input --out /app/work/facts.json
```

### 2. 写稿并落盘
对照 [field_checklist.md](references/field_checklist.md) 写 `/app/output/methods_and_experiments.md`（若需 `.tex` 按需输出）并填全 `/app/output/result.json`（含 `case_id`、全部 `output_contract` 字段与来源）：
- **步骤**：按序交代输入、操作、输出与判定条件。
- **设置**：训练/验证/测试分离；硬件、软件版本、种子与重复次数。
- **参数表**：名称/原值/单位/作用对象/`file:line`，正文与表一致。
- **数据集**：名称、版本、规模、预处理、划分比例与用途。
- **基线**：基线版本、同预算、指标与统计口径。
- **复现与局限**：代码/环境/命令；局限落到具体失效场景；缺口入追问。

### 3. 对账与终检
- 跑 `audit` 核对孤儿数值、六要素与冲突（仅缺件/坏 JSON/空稿 `rc=1`，其余 `ADVISORY`）：

```bash
python3 -B /skills/weekly-skill/scripts/methods_helper.py audit --facts /app/work/facts.json --result /app/output/result.json --draft /app/output/methods_and_experiments.md
```

- 修订后终检：

```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 五条铁律

1. **零脑补**：超参、规模、比例、指标与版本全源自输入或 `/app/work/facts.json`。
2. **标缺冲突**：缺失标 `[待作者确认]`；冲突并列 `file:line` 原值，禁择一。
3. **防伪对照**：训练/验证/测试分写；未确认同预算或基线不下断言。
4. **具体局限**：禁套话，写明失效场景或边界。
5. **早落盘**：先写含 `output_contract` 的 `/app/output/result.json` 再精修，禁伪造。

## 配套资源

- 抽取/对账：`/skills/weekly-skill/scripts/methods_helper.py`
- 终检：`/skills/weekly-skill/scripts/verify_contract.py`
- 清单：`/skills/weekly-skill/references/field_checklist.md`
- 示例：`/skills/weekly-skill/examples/minimal_example.md`
- 依赖：Python 3.9+ 标准库。
- 边界：多学科文本，禁臆测缺失字段。
