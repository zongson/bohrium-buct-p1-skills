# 最小调用示例（合成示意，非正式评测答案）

以下仅演示真实接口，不代表固定官方案例、正式结果或 Harness 得分。

## 一条核心命令

Agent 先按实际 `case.json` 写完可编辑终稿和 `result.json`，再运行：

```bash
python3 -B /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --input-dir /input \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json \
  --out-table /app/work/param_table.md
```

不需要先创建 `extracted_facts.json`。若实际契约指定 `methods.tex` 或其他路径，传入实际终稿而非默认示例路径。

## 可选公开账本和独立契约命令

```bash
python3 -B /skills/weekly-skill/scripts/methods_extractor_auditor.py extract \
  --input-dir /input --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 合成参数表示意

| Parameter | Planned | Observed | Canonical SI | Scope | Source (`file:line`) | Status |
|---|---|---|---|---|---|---|
| `timeout` | `6 s` | `6000 ms` | `6 s` | Evaluation | `config.yaml:1`, `logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `learning_rate` | `1e-4` | `3e-4` | `3/10000` | run_01 | `config.yaml:3`, `logs/run_01.log:1` | `CONFLICT` |
| `batch_size` | `64` | `64, 128` | `64,128` | run_01/run_02 | `sweep.csv:2-3` | `VARIATION` |
| `random_seed` | `[MISSING: author_confirm]` | `[MISSING: author_confirm]` | `-` | All runs | `author_confirm` | `MISSING` |

这些值只用于说明输出结构，不得复制到真实答案。

## 启发式警告的示意返回

仅缺可复现内容而无硬错误时，结构类似：

```json
{
  "passed": true,
  "rc": 0,
  "status": "ok",
  "hard_errors": [],
  "pillar_coverage": {"problem_and_method": true, "dataset_and_splits": false},
  "warnings": ["HEURISTIC missing_pillar: dataset_and_splits; author review required (not a hard failure)."]
}
```

真实冲突、无出处实验数或契约错误会产生相应 `hard_errors[].code` 与 rc=1；脚本自检不等同于官方 Agent/DeepSeek Harness。
