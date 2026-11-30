# Six-Pillar Rubric, 4 Deliverable Table Templates & Failure-Mode Reference Catalog (`writing-methods-experiments` V5)

## 1. Six Mandatory Reproducibility Pillars (Aligned with `audit`)

| # | Pillar Key (`audit_report.json`) | Required Content | Anti-Fabrication & Guardrail Rule |
|---|---|---|---|
| 1 | `problem_and_method` | Problem formulation + Executable Method Pipeline Table (`Input -> Operation -> Output -> Stop/Branch Condition`) | Never collapse multi-step algorithms into one vague sentence |
| 2 | `dataset_and_splits` | Dataset name, exact version, sample counts, preprocessing, train/val/test split ratio & randomization | Never assume standard splits if unstated; never fit scalers before splitting |
| 3 | `baselines_and_fair_budget` | Fair-Budget Baseline Comparison Table with matched compute/budget/tuning fairness verdicts | Explicitly flag unequal tuning budgets or external numbers copied from papers |
| 4 | `hyperparameters_and_seeds` | Planned vs Observed Parameter Provenance Table with canonical SI & `file:line`, random seeds & repeat count | Surface `planned_vs_observed_drift`, reconcile table vs prose; mark missing seeds `[MISSING: author_confirm]` |
| 5 | `metrics_and_statistics` | Primary & secondary evaluation metrics, Mean±SD or CI, statistical significance tests | Never invent confidence intervals or unreported decimal metrics |
| 6 | `compute_and_environment` | Reproducibility Manifest Table + Failure-Mode Boundary Table (hardware/software/CLI + concrete operating bounds) | Mark missing hardware/versions `[MISSING: author_confirm]`; ban generic *"future work"* boilerplate |

---

## 2. Four High-Gain Structured Deliverable Tables

### Table A: Executable Method Pipeline Table
| Step | Input | Operation | Output | Stop/Branch Condition |
|---|---|---|---|---|
| 1 | Raw corpus (`D_raw`) | Fit scaler/tokenizer strictly on `D_train`; apply to `D_val`, `D_test` | Normalized splits `(X_tr, X_va, X_te)` | Abort if any sample ID overlaps across splits |
| 2 | `(X_tr, y_tr)`, `config.yaml` | Train encoder with AdamW (`lr=3e-4`, `bs=64`) | Checkpoint `theta_t` | Stop at `epochs=50` or patience `[MISSING: author_confirm]` on `D_val` |
| 3 | Best `theta*`, `X_te` | Single locked inference pass on held-out `D_test` | Final metrics + predictions | Terminate; never feed `D_test` metrics back to Step 2 |

### Table B: Planned vs Observed Parameter Provenance Table
| Parameter | Planned | Observed | Canonical SI | Scope | Source (`file:line`) | Status |
|---|---|---|---|---|---|---|
| `learning_rate` | `1e-4` | `3e-4` | `3/10000` | Training | `config.yaml:3`, `logs/run_01.log:1` | `CONFLICT (planned_vs_observed_drift)` |
| `timeout` | `6 s` | `6000 ms` | `6 s` | Evaluation | `config.yaml:1`, `logs/run_01.log:1` | `EQUIVALENT_UNITS` |
| `batch_size` | `64` | `64` | `64` | Training | `config.yaml:5`, `logs/run_01.log:1` | `OK` |
| `random_seed` | `[MISSING: author_confirm]` | `[MISSING: author_confirm]` | `-` | All runs | `author_confirm` | `MISSING` |

### Table C: Fair-Budget Baseline Comparison Table
| Baseline | Version | Compute/Tuning Budget | Split | Metric (Mean±SD) | Fairness Verdict | Source |
|---|---|---|---|---|---|---|
| Proposed Method | `v1.0` | `50 epochs`, `bs=64` | Validation | `91.2% ± [MISSING: author_confirm]` | Reference | `logs/run_01.log:1` |
| Baseline-A | `[MISSING: author_confirm]` | Matched (`50 epochs`, same split) | Validation | `[MISSING: author_confirm]` | Fair (pending version & seed confirm) | `author_confirm` |

### Table D: Reproducibility Manifest & Failure-Mode Boundary Table
**Reproducibility Manifest**
| Item | Value | Source | Status |
|---|---|---|---|
| Entry Command | `python train.py --config config.yaml` | `run.sh:4` | Grounded |
| Hardware (GPU/CPU/RAM) | `[MISSING: author_confirm]` | `author_confirm` | `MISSING` |
| Software Stack | `[MISSING: author_confirm]` | `author_confirm` | `MISSING` |
| Random Seeds / Repeats | `[MISSING: author_confirm]` | `author_confirm` | `MISSING` |

**Failure-Mode Boundary Table**
| Failure Scenario | Trigger Condition | Observed/Expected Impact | Scope Boundary |
|---|---|---|---|
| Config-vs-Runtime Drift | CLI override (`lr=3e-4`) supersedes `config.yaml` (`1e-4`) | Re-running `config.yaml` alone reproduces wrong trajectory | Validated only at observed `lr=3e-4`; author confirmation required |
| Timeout Truncation | Inference latency exceeds `6 s` (`6000 ms`) | Request aborted before full decoding | Applies to input lengths tested in `logs/run_01.log` only |

---

## 3. Failure-Mode Before/After Reference Catalog (Baseline vs. Skill V5)

| # | Failure Mode | Baseline Draft (Before — Flawed) | Skill V5 Output (After — Auditable & Grounded) | Automated Catch Mechanism |
|---|---|---|---|---|
| 1 | **Planned/Observed Drift Hidden** | *"We train with learning rate `1e-4` per `config.yaml`."* (Silently ignores `lr=3e-4` in `logs/run_01.log:1`.) | Reports observed `lr=3e-4` (`logs/run_01.log:1`), explicitly discloses drift from planned `1e-4` (`config.yaml:3`) in Table B, and opens blocking `Q1` in `author_clarification_questions[]`. | `extract`: `origin_stage` separation -> `planned_vs_observed_drift` |
| 2 | **False Conflict on SI Equivalence** | Naive diff flags `timeout: 6 s` vs `timeout=6000 ms` as a contradiction, causing unnecessary edits or confusion. | Exact `fractions.Fraction` normalizes both to `6 s` (`equivalent_units_no_conflict`), unifies prose to `6 s` while noting logged `6000 ms` with zero false alarms. | `extract` & `audit`: exact `Fraction` SI equivalence |
| 3 | **Prose-vs-Table Self-Contradiction** | Table lists `batch_size = 64`, while Section 3.2 prose accidentally says *"using a batch size of 128"*. | Bidirectional parser catches `table_vs_prose_conflicts[]` on `batch_size` (`table=['64']` vs `prose='128'`, anchored to `facts=['64']`) and repairs prose to `64`. | `audit`: `table_vs_prose_conflicts[]` |
| 4 | **Test-Set Data Leakage** | *"Hyperparameters and early stopping were tuned on the test set; normalization was computed on the full dataset before splitting."* | Flags `test_set_tuning_leakage` & `presplit_preprocessing_leakage` in `leakage_warnings[]`; restructures Step 1–3 pipeline to enforce train-only fitting and held-out test isolation (or discloses protocol violation honestly if present in source code). | `audit`: `leakage_warnings[]` |
| 5 | **V5 Exact Decimal/Percent & IEC Aliases** | Naive string comparison treats planned `dropout=0.125` / observed `dropout=12.5%` or `1 GiB` / `1024 MiB` as drift. | Exact rational equivalence components merge only genuinely equal values; true third-value drift remains a conflict. | `extract`: `equivalent_units_no_conflict[]` + adversarial self-test |
| 6 | **V5 Leakage Word Order & Polarity** | Misses *“The test set was used to select the best checkpoint”*, or falsely flags *“Hyperparameters were not tuned on the test set”*. | Detects passive reverse-order selection/tuning while suppressing explicit negated prevention statements; semantic review still decides unusual phrasing. | `audit`: `leakage_warnings[]` + adversarial self-test |

---

## 4. Author Clarification Question Schema (`author_clarification_questions[]`)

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
