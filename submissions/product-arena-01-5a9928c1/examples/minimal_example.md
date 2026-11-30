# Minimal Invocation Example — Reading-03 (`reading-academic-translator` v5.0)

> **示例 — 非正式评测答案（Synthetic Example — NOT an Official Evaluation Answer）**：以下为最小合成样例，仅展示 V5 三步直达 CLI 接口（一步 `segment --out-glossary` → 直接翻译交付 → 直审 `verify --target` + `verify_contract.py`），不冒充正式评测答案。

## 1. V5 3-Step Direct CLI Pipeline (Exact Parity with `SKILL.md`)

```bash
# Step 1: segmentation + collision-free placeholders + glossary + source-only preflight report
python3 -B /skills/weekly-skill/scripts/translation_pipeline.py segment \
  --input /input/source.md \
  --out /app/work/segments.json \
  --out-glossary /app/work/glossary_template.json \
  --quality-report /app/work/preflight_report.json

# Step 2: Lock terminology (/app/output/glossary_locked.json) and translate directly into
#         /app/output/bilingual_translation.md and /app/output/result.json

# Step 3a: Direct-on-output verification on /app/output/result.json (or bilingual MD table)
#          (Add --strict to exit 2 on remaining REVIEW_WARN items)
python3 -B /skills/weekly-skill/scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --target /app/output/result.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json

# Step 3b: Harbor output_contract & case_id verification
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 2. Illustrative Bilingual Output (`/app/output/result.json` — 示例 — 非正式评测答案)

```json
{
  "case_id": "demo-reading03-v5",
  "status": "completed",
  "glossary": [
    {"source": "high-entropy oxides", "aliases": ["HEOs"], "target": "高熵氧化物", "lock": true, "first_anchor": "P002"},
    {"source": "TiO2", "aliases": [], "target": "TiO2", "lock": true, "preserve_verbatim": true, "first_anchor": "P002"}
  ],
  "bilingual_pairs": [
    {
      "para_id": "P001",
      "section": "Abstract",
      "page": 1,
      "source": "# Abstract",
      "target": "摘要"
    },
    {
      "para_id": "P002",
      "section": "Abstract",
      "page": 1,
      "source": "Although high-entropy oxides (HEOs) on TiO2 may improve durability at 5 mg, Group A reached 12.4% while Group B showed 8.1%, and they did not lower overpotential at 10 mA cm^-2 (Fig. 1a) [1, 2].",
      "target": "尽管负载于 TiO2 上的高熵氧化物（HEOs）在 5 mg 条件下可能提升耐久性，A组达到 12.4% 而B组为 8.1%，但它们在 10 mA cm^-2 下并未降低过电位（图 1a）[1, 2]。",
      "rationale": "锁定术语 '高熵氧化物' 与化学式 'TiO2'；保留原单位 5 mg、A/B 组数值对应、否定极性（并未降低）与谨慎语气（可能）。"
    }
  ],
  "qa_summary": {
    "bijection_ok": true,
    "hard_error_count": 0,
    "review_warn_count": 0,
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
