# Minimal Invocation Example — Reading-10 (`示例 — 非正式评测答案`)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为完全虚构的最小合成样例，仅用于演示 V5 三步直达 CLI 接口（`outline` → 直接交付 → 直审 `audit-notes` + `verify_contract.py`）、精确字符偏移锚点、`provenance_role` 隔离及两级审计分流，绝非正式评测题目或预制答案。

## 1. V5 3-Step Direct CLI Pipeline (Exact Parity with `SKILL.md`)

```bash
# Step 1: Build schema-adaptive outline with [char_start, char_end) & 12-char SHA-256
python3 -B /skills/weekly-skill/scripts/notes_engine.py outline \
  --input /input/demo_paper.md \
  --out /app/output/anchors.json

# Step 2: Directly author /app/output/result.json (matching case.json output_contract)
#         and /app/output/structured_notes.md (optional dedup-knowledge only if >10 cards)

# Step 3a: Direct-on-output adaptive audit (supports result.json OR structured_notes.md)
#          (Pass --requested-fields only when task requests a subset not already in case.json)
python3 -B /skills/weekly-skill/scripts/notes_engine.py audit-notes \
  --anchors /app/output/anchors.json \
  --notes /app/output/result.json \
  --case /input/case.json \
  --requested-fields result,limitation \
  --out-md /app/output/structured_notes.md \
  --report /app/work/audit_report.json

# Step 3b: Final Harbor output_contract & case_id verification
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 2. Illustrative Output (`/app/output/result.json` — 示例 — 非正式评测答案)

```json
{
  "case_id": "demo-reading10-co2",
  "status": "completed",
  "paper_card": {
    "quantitative_findings": {
      "value": "72.4% methanol selectivity across 41 catalyst runs at 503 K and 5 MPa (vs 54.1% bare Cu/ZnO).",
      "reporting_status": "reported",
      "provenance_role": "author_work",
      "anchors": ["P1-S3-Para1"],
      "quote": "72.4% methanol selectivity across 41 catalyst runs at 503 K and 5 MPa"
    },
    "limitations_and_failure_modes": {
      "value": "Catalyst sintering degrades selectivity above 553 K.",
      "reporting_status": "reported",
      "provenance_role": "author_work",
      "anchors": ["P1-S3-Para2"],
      "quote": "Catalyst sintering degrades selectivity above 553 K."
    }
  },
  "section_summaries": [
    {
      "section_id": "S3",
      "verbatim_title": "3. Catalytic Performance",
      "canonical_role": "result",
      "purpose": "Compare methanol selectivity and thermal stability against bare Cu/ZnO.",
      "key_points": [
        {
          "statement": "Achieved 72.4% methanol selectivity across 41 runs at 503 K, 5 MPa.",
          "provenance_role": "author_work",
          "anchor_id": "P1-S3-Para1",
          "quote": "72.4% methanol selectivity across 41 catalyst runs at 503 K and 5 MPa"
        },
        {
          "statement": "Prior work [8] reported 54.1% selectivity for bare Cu/ZnO under similar pressure.",
          "provenance_role": "cited_prior_work",
          "anchor_id": "P1-S3-Para1",
          "quote": "Prior work [8] reported 54.1% selectivity for bare Cu/ZnO"
        }
      ],
      "transition_to_next": "Leads into Section 4 mechanistic characterization."
    }
  ],
  "knowledge_units": [
    {
      "canonical_term": "Cu/ZnO/Al2O3 catalyst",
      "aliases": ["CZA"],
      "category": "material",
      "statement": "Delivers 72.4% methanol selectivity across 41 runs.",
      "preconditions": "60:30:10 wt%, 503 K, 5 MPa",
      "provenance_role": "author_work",
      "anchors": ["P1-S3-Para1"],
      "quote": "72.4% methanol selectivity across 41 catalyst runs at 503 K and 5 MPa"
    },
    {
      "canonical_term": "Cu/ZnO/Al2O3 catalyst",
      "aliases": ["CZA"],
      "category": "material",
      "statement": "Suffers thermal sintering and selectivity loss.",
      "preconditions": "T > 553 K",
      "provenance_role": "author_work",
      "anchors": ["P1-S3-Para2"],
      "quote": "Catalyst sintering degrades selectivity above 553 K."
    }
  ],
  "sources": [{"file": "demo_paper.md", "anchors_file": "anchors.json"}],
  "uncertainty": [
    "Replicate standard deviation for selectivity was not_reported in the excerpt.",
    {"metric": "selectivity", "values": ["72.4%", "54.1%"], "anchor_ids": ["P1-S3-Para1", "P1-S3-Para1"], "note": "Different material/context; illustrative only, not a cross-section conflict."}
  ],
  "change_records": [
    {"pass": 1, "action": "Indexed outline with exact [char_start, char_end) and 12-char SHA-256 prefixes."},
    {"pass": 2, "action": "Passed direct audit-notes on result.json (0 HARD_ERROR, 0 unresolved CRITICAL_REVIEW) and verify_contract.py."}
  ]
}
```
