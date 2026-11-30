# 最小调用示例（合成，非正式评测答案）

假设 `/input` 含有 `case.json`、一个登记 `chen2022` 的 `.bib`，以及一条带方法假设和局限记录的 `.csv`。

## 三条命令

```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py prepare \
  --input-dir /input --case /input/case.json \
  --result /app/output/result.json \
  --comparison-out /app/work/literature_comparison_draft.md

# Agent 阅读真实记录和草表，直接编辑 result.json 后：

python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --input-dir /input --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 示意草表单元

| Theme/route | Registered work | Core assumption (indexed) | Strength (indexed) | Concrete limitation (indexed) | Dataset/evaluation (indexed) | Source locator |
|---|---|---|---|---|---|---|
| Classical route | `[@chen2022]` Synthetic title | Fixed charges | Linear-cost relaxation | Charge transfer is not represented | Supplied set | `refs.bib#citekey=chen2022` |

以上文字只演示字段如何对应输入，不是跑步生成的数据或正式答案。

## 示意 Agent 编辑片段

```json
{
  "case_id": "<从 case.json 精确复制>",
  "status": "partial",
  "introduction_and_related_work": "Fixed-charge relaxation and explicit response modeling answer different assumptions (Chen, 2022).",
  "related_work_matrix": [{"theme": "Charge representation", "citations": ["chen2022"]}],
  "gap_to_evidence": [],
  "contributions": [],
  "uncertainty": ["Only one record is present; no general research gap or contribution anchor is inferable."]
}
```

即使这里 Gap/贡献为空，审计也只给结构建议。若把 `chen2022` 改成未注册的 `ghost2099`，则产生未注册引用硬错误；若有旧 `--final-out`，其内容仍保留，危险新稿仅在 `.review.md` 中供修复。
