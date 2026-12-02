# 最小调用示例（合成）

> 声明：合成示例，仅示接口流程，**非正式案例/答案**。

## 1. 合成输入（`/input/materials/`）
- `config.yaml`: `lr:0.001`(L1), `batch_size:32`(L2), `seed:42`(L3)
- `train.py`: `# Python 3.11 PyTorch 2.2`(L1), `lr=0.0005`(L2)
- `run.log`: `DemoChem v1.2 80/10/10 N=1200`(L1), `F1=0.842, 3 runs`(L2)
- 缺口：无 GPU、预处理与预算。

## 2. 命令
```bash
python3 -B /skills/weekly-skill/scripts/methods_helper.py extract-facts --input /input --out /app/work/facts.json
# 写 /app/output/methods_and_experiments.md 与 /app/output/result.json
python3 -B /skills/weekly-skill/scripts/methods_helper.py audit --facts /app/work/facts.json --result /app/output/result.json --draft /app/output/methods_and_experiments.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（示例）
- **设置**：Python 3.11/PyTorch 2.2 `[train.py:1]`，`seed=42` `[config.yaml:3]`，`3` 次 `[run.log:2]`，GPU `[待作者确认]`。
- **参数**：`batch_size=32` `[config.yaml:2]`；`lr` 冲突（`0.001` vs `0.0005`，`[待作者确认]`）。
- **数据/对照**：DemoChem v1.2(`N=1200`, `80/10/10`)`[run.log:1]`，`F1=0.842` `[run.log:2]`，预算 `[待作者确认]`。
- **局限**：静态划分，时间外推或不平衡下方差大。

**追问**：
- `[冲突] lr`: `config.yaml:1` vs `train.py:2`，确认值。
- `[缺失] 硬件`: 补 GPU、预处理与预算。

**`audit` 示意**：
```json
{"status":"OK",
 "six":{"steps":true,"setup":true,"params":true,"dataset":true,"baselines":true,"repro":true},
 "orphans":[],
 "conflicts":1,
 "confirm":true,
 "advisories":[]}
```
