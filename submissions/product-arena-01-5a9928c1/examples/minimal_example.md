# Minimal Invocation Example — Reading-03 (`reading-academic-translator` v3.0)

> **示例 — 非正式评测答案（Synthetic Example — NOT an Official Evaluation Answer）**：以下为最小合成样例，仅展示 V3 接口、术语锁定、精确 SI 单位校验与双语对齐结构，不冒充正式评测答案。

## 1. V3 Invocation Pipeline

```bash
# Step 1: Schema-adaptive segmentation (MD / TXT / JSON / JATS XML / PDF) + placeholder protection
python3 /skills/weekly-skill/scripts/translation_pipeline.py segment \
  --input /input/source.md \
  --out /app/work/segments.json

# Step 2: Extract domain terms, acronyms & chemical formulas with lock=true
python3 /skills/weekly-skill/scripts/translation_pipeline.py glossary-init \
  --segments /app/work/segments.json \
  --out /app/work/glossary_candidates.json

# Step 3: Post-translation audit with strict gating (exit 0=clean, 1=error, 2=warnings under --strict)
python3 /skills/weekly-skill/scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --translated /app/work/translated.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json \
  --strict

# Step 4: Harbor output_contract & case_id verification
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 2. Illustrative Bilingual Output (`/app/output/result.json` — 示例 — 非正式评测答案)

```json
{
  "case_id": "demo-reading03-v3",
  "status": "completed",
  "glossary": [
    {"source": "high-entropy oxides", "aliases": ["HEOs"], "target": "高熵氧化物", "lock": true, "first_anchor": "P002"},
    {"source": "TiO2", "aliases": [], "target": "TiO2", "lock": true, "preserve_verbatim": true, "first_anchor": "P002"}
  ],
  "aligned_paragraphs": [
    {
      "para_id": "P001",
      "section": "Abstract",
      "page": 1,
      "source_text": "# Abstract",
      "translated_text": "摘要"
    },
    {
      "para_id": "P002",
      "section": "Abstract",
      "page": 1,
      "source_text": "Although high-entropy oxides (HEOs) on TiO2 may improve durability at 5 mg, Group A reached 12.4% while Group B showed 8.1%, and they did not lower overpotential at 10 mA cm^-2 (Fig. 1a) [1, 2].",
      "translated_text": "尽管负载于 TiO2 上的高熵氧化物（HEOs）在 5 mg 条件下可能提升耐久性，A组达到 12.4% 而B组为 8.1%，但它们在 10 mA cm^-2 下并未降低过电位（图 1a）[1, 2]。",
      "rationale": "锁定术语 '高熵氧化物' 与化学式 'TiO2'；保留原单位 5 mg、A/B 组数值对应、否定极性（并未降低）与谨慎语气（可能）。"
    }
  ],
  "qa_summary": {
    "bijection_ok": true,
    "error_count": 0,
    "warning_count": 0,
    "glossary_consistency_rate": 1.0,
    "numeric_fidelity_rate": 1.0,
    "citation_fidelity_rate": 1.0
  },
  "unit_conversion_review": [],
  "human_review_checklist": [],
  "sources": [{"file": "source.md", "paragraphs": 2}],
  "uncertainty": [],
  "change_records": []
}
```
