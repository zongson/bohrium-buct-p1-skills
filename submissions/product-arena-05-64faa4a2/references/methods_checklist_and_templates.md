# Six-Pillar Rubric, Provenance Parameter Table & Clarification Schema (`writing-methods-experiments` V3)

## 1. Six Mandatory Reproducibility Pillars (Aligned with `audit`)

| # | Pillar Key (`audit_report.json`) | Required Content | Anti-Fabrication & Guardrail Rule |
|---|---|---|---|
| 1 | `problem_and_method` | Ordered executable steps (`Input -> Operation -> Output -> Stop Condition`), objective/loss formulation | Never collapse multi-step algorithms into one vague sentence |
| 2 | `dataset_and_splits` | Dataset name, exact version, sample counts, preprocessing, train/val/test split ratio & randomization | Never assume standard splits if unstated; never fit scalers before splitting |
| 3 | `baselines_and_fair_budget` | Baseline names & versions, matched compute/budget/tuning fairness disclosure | Explicitly flag unequal tuning budgets or external numbers copied from papers |
| 4 | `hyperparameters_and_seeds` | `Planned` vs `Observed` parameter table with units & `file:line` provenance, random seeds & repeat count | Surface `planned_vs_observed_drift` & `cross_config_conflict`; mark missing seeds `[MISSING: author_confirm]` |
| 5 | `metrics_and_statistics` | Primary & secondary evaluation metrics, mean/std or CI, statistical significance tests | Never invent confidence intervals or unreported decimal metrics |
| 6 | `compute_and_environment` | Hardware (GPU/CPU/RAM), software/library versions, reproduction CLI commands, concrete failure-mode limitations | Mark missing hardware/versions `[MISSING: author_confirm]`; ban generic *"future work"* boilerplate |

## 2. Provenance Parameter Table Template (`Planned` vs `Observed`)

| Parameter | Planned (`config`/`code`) | Observed (`log`/`metrics`) | Unit / Canonical SI | Scope | Source (`file:line`) | Status |
|---|---|---|---|---|---|---|
| `learning_rate` | `1e-4` | `3e-4` | - | Training | `config.yaml:3`, `logs/run_01.log:1` | `CONFLICT (planned_vs_observed_drift)` |
| `timeout` | `6 s` | `6000 ms` | `6 s` | Evaluation | `config.yaml:1`, `logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `random_seed` | `[MISSING: author_confirm]` | `[MISSING: author_confirm]` | - | All runs | `author_confirm` | `MISSING` |

## 3. Author Clarification Question Schema (`author_clarification_questions[]`)

```json
{
  "question_id": "Q1",
  "severity": "blocking",
  "field": "random_seed",
  "line": 24,
  "reason": "Marked [MISSING: author_confirm] in draft because value was absent from provided artifacts.",
  "source_context": "random_seed: [MISSING: author_confirm]",
  "question": "Please confirm the exact value, unit, and source provenance for 'random_seed' (line 24)."
}
```
