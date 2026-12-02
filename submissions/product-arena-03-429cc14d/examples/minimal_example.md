# 最小调用示例（合成示例，非正式案例或答案）

> 说明：以下为虚构最小合成样例，仅演示调用流程与输出结构，严禁作正式结果。

## 1. 合成输入
- `/input/draft.md`：
  `Use \`arr[0]\` and $x_{[2]}$. Catalysis [2] beats polymer kinetics [1].`
  `## References`
  `[1] Li A. Polymer Kinetics. Chem, 2024.`
  `[2] Li A, Wang B. Deep Catalysis. Nature, 2024. https://doi.org/10.1000/demo`
- `/input/library.bib`：含 `li2024cat`（正式版）、`li2023cat`（arXiv 预印本）与 `li2024poly`（缺 DOI 的不同论文）。

## 2. 三步命令
```bash
# 1. 解析与检出重复/缺字段
python3 -B /skills/weekly-skill/scripts/cite_helper.py analyze \
  --input /input --out /app/work/cite_analysis.json

# 2. 整理落盘后校验并确定性重排编号
python3 -B /skills/weekly-skill/scripts/cite_helper.py sync-audit \
  --draft /app/output/manuscript_synced.md \
  --result /app/output/result.json \
  --renumber-out /app/work/manuscript_renumbered.md

# 3. 契约终检
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 3. 合成输出节选（示意）
```json
{
  "case_id": "synthetic-demo-001",
  "status": "completed_with_warnings",
  "renumber_map": {"2": 1, "1": 2},
  "merge_log": [{"kept": "li2024cat", "merged": ["li2023cat"], "reason": "preprint_vs_published"}],
  "protected_tokens": ["`arr[0]`", "$x_{[2]}$"],
  "uncertainties": ["li2024poly 缺少 DOI，标 MISSING:doi 待核实"]
}
```
