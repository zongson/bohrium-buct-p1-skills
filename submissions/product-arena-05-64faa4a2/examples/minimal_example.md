# Minimal Invocation Example — Writing-09 (`writing-methods-experiments` V5)

> **示例 — 非正式评测答案（Synthetic Example Only）**：以下为最小合成样例，仅演示 `planned` vs `observed` 抽取、精确 `Fraction` SI 单位等价判定、Markdown 表文双向核查、六支柱/无出处数值审计与契约校验流程，不代表任何正式评测案例或答案。

## 1. Exact CLI Invocation Pipeline (与脚本 100% 一致)

```bash
# 1. 多格式参数抽取（区分 planned vs observed + 精确 SI 换算）
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py extract \
  --input-dir /input \
  --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md

# 2. 六支柱、表文双向一致、零误报无出处数值、数据泄漏与追问队列审计
#    (若 output_contract 指定了其他文件名/格式，将 --draft 指向实际交付稿件路径)
python3 /skills/weekly-skill/scripts/methods_extractor_auditor.py audit \
  --facts /app/work/extracted_facts.json \
  --draft /app/output/methods_and_experiments.md \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json

# 3. Harbor 输出契约校验
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 2. Illustrative Provenance Parameter Table (示例输出 — 非正式评测答案)

| Parameter | Planned | Observed | Canonical SI | Scope | Source (`file:line`) | Status |
|---|---|---|---|---|---|---|
| `timeout` | `6 s` | `6000 ms` | `6 s` | Evaluation | `config.yaml:1, logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `weight_decay` | `0.001` | `1e-3` | `1/1000` | Training | `config.yaml:2, logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `dropout` | `0.125` | `12.5%` | `1/8` | Training | `config.yaml:6, logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `memory` | `1 GiB` | `1024 MiB` | `1073741824 B` | Runtime | `config.yaml:7, logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `learning_rate` | `1e-4` | `3e-4` | `3/10000` | Training | `config.yaml:3, logs/run_01.log:1` | `CONFLICT (planned_vs_observed_drift)` |
| `batch_size` | `64` | `64` | `64` | Training | `config.yaml:5, logs/run_01.log:1` | `OK` |
| `random_seed` | `[MISSING: author_confirm]` | `[MISSING: author_confirm]` | `-` | All runs | `author_confirm` | `MISSING` |

## 3. Illustrative Audit JSON Snippet (含表文双向核查)

```json
{
  "passed": true,
  "error_count": 0,
  "warning_count": 0,
  "pillar_coverage": {
    "problem_and_method": true,
    "dataset_and_splits": true,
    "baselines_and_fair_budget": true,
    "hyperparameters_and_seeds": true,
    "metrics_and_statistics": true,
    "compute_and_environment": true
  },
  "table_vs_prose_conflicts": [],
  "ungrounded_prose_numbers": [],
  "leakage_warnings": []
}
```
