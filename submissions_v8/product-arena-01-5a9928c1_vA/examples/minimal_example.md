# 最小调用示例（合成示意，非正式案例）

> 以下为合成最小输入与示意输出，仅用于说明接口与完整流程，不代表正式评测案例。

## 1. 示例输入（`/input/sample.md`）

```markdown
Solid-state electrolyte (SSE) may not degrade at 120.5 °C (Smith et al., 2020).

Fig. 1 shows that SSE retains 98% capacity [1] with $R^2 = 0.99$.
```

## 2. 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/trans_toolkit.py prepare --input /input --out /app/work/segments.json
# Agent 依据 segments.json 完成逐段翻译并写入 /app/output/result.json
python3 -B /skills/weekly-skill/scripts/trans_toolkit.py audit --segments /app/work/segments.json --result /app/output/result.json --render-md /app/output/bilingual_translation.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（`/app/output/result.json` 节选）

```json
{
  "case_id": "demo-translation-01",
  "status": "completed",
  "glossary": [
    {"source_term": "Solid-state electrolyte (SSE)", "target_term": "固态电解质（SSE）", "first_locator": "sample.md-para1"}
  ],
  "segments": [
    {
      "seg_id": "S001",
      "source_locator": "sample.md-para1",
      "source_text": "Solid-state electrolyte (SSE) may not degrade at 120.5 °C (Smith et al., 2020).",
      "target_text": "固态电解质（SSE）在 120.5 °C 下可能不会发生降解（Smith et al., 2020）。",
      "translation_basis": "保留 may not 否定限定语气、数值单位 120.5 °C 及作者年份引用。"
    },
    {
      "seg_id": "S002",
      "source_locator": "sample.md-para2",
      "source_text": "Fig. 1 shows that SSE retains 98% capacity [1] with $R^2 = 0.99$.",
      "target_text": "图 1 显示固态电解质保持了 98% 的容量 [1]，其中 $R^2 = 0.99$。",
      "translation_basis": "复用锁定术语，保真图表编号、百分比、引用标记 [1] 及公式。"
    }
  ],
  "uncertainty": [],
  "sources": ["sample.md"]
}
```
