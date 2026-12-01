# 最小调用示例（Minimal Example）

> **说明**：以下为**合成示例**，仅展示接口流程，**非**正式测评案例或答案。

## 1. 合成输入（`/input/sample.md`）

```markdown
Electrolytes may not fail at 120.5 °C (Smith, 2020).

Fig. 1 shows electrolytes kept 98% [1] ($R^2=0.99$).
```

## 2. 三步命令

```bash
python -B scripts/trans_helper.py segment --input /input --out /app/work/segments.json
# 锁术语逐段翻译，写 /app/output/result.json 与 bilingual_translation.md
python -B scripts/trans_helper.py audit --segments /app/work/segments.json --result /app/output/result.json
python -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（`/app/output/result.json`）

```json
{
  "case_id": "demo-001", "status": "completed",
  "glossary": [{"source_term": "electrolytes", "target_term": "电解质", "first_locator": "sample.md#para1"}],
  "segments": [
    {"seg_id": "S001", "source_locator": "sample.md#para1",
     "source_text": "Electrolytes may not fail at 120.5 °C (Smith, 2020).",
     "target_text": "120.5 °C 下电解质可能不失效（Smith, 2020）。",
     "rationale": "保真 may not、120.5 °C 与引用。"},
    {"seg_id": "S002", "source_locator": "sample.md#para2",
     "source_text": "Fig. 1 shows electrolytes kept 98% [1] ($R^2=0.99$).",
     "target_text": "图 1 显示电解质保持 98% [1]（$R^2=0.99$）。",
     "rationale": "复用术语，保真图号、百分比、[1] 与公式。"}
  ],
  "sources": ["sample.md#para1", "sample.md#para2"], "uncertainty": []
}
```
