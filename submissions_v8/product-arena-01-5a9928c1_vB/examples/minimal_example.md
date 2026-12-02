# 最小调用示例（合成示意，非正式案例）

> 以下为合成最小输入与示意输出，用于说明掩码提取、还原与校验接口，不代表正式评测案例。

## 1. 示例输入（`/input/sample.md`）

```markdown
Solid-state electrolyte (SSE) does not fail at 120.5 °C (Smith, 2020).

Fig. 1 shows SSE retains 98% [1] with $R^2=0.9$.
```

## 2. 调用命令

```bash
python3 -B /skills/weekly-skill/scripts/trans_engine.py extract --input /input --out /app/work/source_pack.json
# Agent 基于 masked_text 翻译（保留 ⟦CITE_1⟧、⟦REF_1⟧、⟦FORM_1⟧）并写入 /app/output/result.json
python3 -B /skills/weekly-skill/scripts/trans_engine.py verify --pack /app/work/source_pack.json --result /app/output/result.json --restore --render-md /app/output/bilingual_translation.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 还原后的示意输出（`/app/output/result.json` 节选）

```json
{
  "case_id": "demo-engine-01",
  "status": "completed",
  "glossary": [
    {"source_term": "Solid-state electrolyte (SSE)", "target_term": "固态电解质（SSE）", "first_locator": "sample.md-para1"}
  ],
  "segments": [
    {
      "seg_id": "S001",
      "source_locator": "sample.md-para1",
      "source_text": "Solid-state electrolyte (SSE) does not fail at 120.5 °C (Smith, 2020).",
      "target_text": "固态电解质（SSE）在 120.5 °C 下不会失效(Smith, 2020)。",
      "translation_basis": "通过 ⟦CITE_1⟧ 掩码锁定引用并确定性还原，严守 does not 否定极性。"
    },
    {
      "seg_id": "S002",
      "source_locator": "sample.md-para2",
      "source_text": "Fig. 1 shows SSE retains 98% [1] with $R^2=0.9$.",
      "target_text": "Fig. 1 显示固态电解质保持 98% [1]，其中 $R^2=0.9$。",
      "translation_basis": "通过 ⟦REF_1⟧/⟦CITE_1⟧/⟦FORM_1⟧ 掩码保障图表号、引用与公式零漂移。"
    }
  ],
  "uncertainty": [],
  "sources": ["sample.md"]
}
```
