# Minimal Invocation Example — Writing-08 (`writing-intro-related-work`)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为最小合成样例，展示跨格式文献矩阵构建、`gap_to_evidence` 与 `boundary` 追溯结构、7 门审计及 Fail-Closed `--final-out` 写盘保护流程，不冒充正式评测答案。

## 1. Invocation Pipeline

```bash
# Step 1: Build verified citation registry & taxonomy skeleton
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input --out /app/work/corpus_matrix.json

# Step 2: Run 7-Gate audit with Fail-Closed final write guard
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --traceability /app/output/evidence_traceability.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

# Step 3: Verify Harbor output_contract independently
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 2. Illustrative Traceability Excerpt (`/app/output/evidence_traceability.json` — 示例)

```json
{
  "taxonomy_groups": [
    {
      "group_id": "G1",
      "axis": "Method Paradigm",
      "label": "Classical Force-Field Screening",
      "citations": ["chen2022"],
      "shared_limitation": "Lacks explicit electronic polarization fidelity."
    },
    {
      "group_id": "G2",
      "axis": "Method Paradigm",
      "label": "Ab Initio DFT Modeling",
      "citations": ["wang2023"],
      "shared_limitation": "Prohibitive O(N^3) scaling beyond 200 atoms."
    }
  ],
  "gap_to_evidence": [
    {
      "gap_id": "GAP1",
      "statement": "Neither classical force fields nor direct DFT jointly achieve sub-meV polarization fidelity and >500-atom double-layer scaling.",
      "limitation_citations": ["chen2022", "wang2023"],
      "basis_type": "shared_limitation",
      "boundary": "Applies to aqueous metal-electrolyte interfaces at 300 K under 0-1.5 V SHE."
    }
  ],
  "contributions": [
    {
      "contrib_id": "C1",
      "statement": "We introduce a charge-equilibrated equivariant potential validated on 600-atom electrochemical interfaces.",
      "addresses_gap": "GAP1",
      "author_evidence_anchors": ["Section 3.1", "Table 1", "Fig. 2"],
      "boundary": "Validated on non-reactive double-layer capacitances; reactive proton-coupled electron transfer is outside current scope."
    }
  ]
}
```

## 3. Illustrative Fail-Closed Behavior (示例)

- **When any of the 7 gates fails**: `/app/output/intro_and_related_work.md` is **not** written (and any stale copy is deleted); diagnostic output is written only to `/app/output/intro_and_related_work.md.review.md`, exit code `1`.
- **When all 7 gates pass (`error_count == 0`)**: Clean prose is written to `/app/output/intro_and_related_work.md`, any stale `.review.md` is removed, exit code `0`.
