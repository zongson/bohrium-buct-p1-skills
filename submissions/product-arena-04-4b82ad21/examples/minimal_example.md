# Minimal Invocation Example — Writing-08 (`writing-intro-related-work` v4.0)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为最小合成样例，展示 3 条核心命令、三表证据脊梁、Direct-on-Output `result.json` 读取与 2 级严控审计（`HARD_ERROR` vs `ADVISORY_WARN`），不冒充正式评测答案。

## 1. Three-Command Invocation Pipeline

```bash
# Step 1: Build verified citation registry & taxonomy skeleton
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input --out /app/work/corpus_matrix.json

# Step 2: Run 2-tier audit directly on /app/output/result.json with safe --final-out guard
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

# Step 3: Verify Harbor output_contract independently
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 2. Illustrative Three-Table Backbone Excerpt (`/app/work/draft.md` — 示例)

```markdown
### Multi-Dimensional Related Work Comparison Matrix

| Theme/Axis | Representative Works | Core Assumption | Strength | Concrete Limitation |
|---|---|---|---|---|
| Classical Force Fields | [@chen2022] | Fixed partial charges | Linear O(N) scaling (>1,000 atoms) | Omits interfacial electronic polarization |
| Direct Ab Initio DFT | [@wang2023] | Explicit Kohn-Sham electrons | Sub-meV polarization fidelity | O(N^3) scaling limits slabs to <200 atoms |

### Evidence-Derived Research Gap Table

| Gap ID | Derived From Cited Limitations | Applicability Boundary | Why Unresolved |
|---|---|---|---|
| GAP1 | [@chen2022; @wang2023] | Aqueous metal-electrolyte interfaces at 300 K under 0–1.5 V SHE | No evaluated potential jointly achieves electronic polarization fidelity and >500-atom scaling |

### 1-to-1 Contribution-to-Manuscript Anchor Matrix

| Contribution | Concrete Claim | Manuscript Section/Method/Table/Fig | Scope Boundary |
|---|---|---|---|
| C1 | Charge-equilibrated equivariant potential validated on 600-atom slabs | Section 3.1, Table 1, Fig. 2 | Validated on non-reactive double-layer capacitance; reactive PCET is out of scope |
```

## 3. Illustrative Direct-on-Output Excerpt (`/app/output/result.json` — 示例)

```json
{
  "case_id": "w08-demo",
  "status": "completed",
  "sources": ["chen2022", "wang2023"],
  "related_work_matrix": [
    {"theme": "Classical Force Fields", "representative_works": ["chen2022"], "limitation": "Omits electronic polarization."},
    {"theme": "Direct Ab Initio DFT", "representative_works": ["wang2023"], "limitation": "Prohibitive O(N^3) scaling."}
  ],
  "research_gaps": [
    {
      "gap_id": "GAP1",
      "statement": "Neither classical force fields nor direct DFT jointly achieve electronic polarization fidelity and >500-atom scaling.",
      "supporting_citations": ["chen2022", "wang2023"],
      "applicability_boundary": "Aqueous metal-electrolyte interfaces at 300 K under 0-1.5 V SHE."
    }
  ],
  "contribution_matrix": [
    {
      "id": "C1",
      "statement": "Charge-equilibrated equivariant potential validated on 600-atom electrochemical interfaces.",
      "manuscript_anchors": ["Section 3.1", "Table 1", "Fig. 2"],
      "scope_boundary": "Non-reactive double-layer capacitances; reactive PCET out of scope."
    }
  ]
}
```

## 4. Illustrative 2-Tier Safe `--final-out` Behavior (示例)

- **`HARD_ERROR == 0` & `ADVISORY_WARN == 0`**: Writes clean prose to `/app/output/intro_and_related_work.md`, removes any stale `.review.md`, `final_write_action: "wrote_clean_final"`, exit code `0`.
- **`HARD_ERROR == 0` & `ADVISORY_WARN > 0`**: Still writes clean prose to `/app/output/intro_and_related_work.md` (`final_write_action: "wrote_clean_final_with_advisories"`, exit code `0`) and lists all stylistic advisories clearly in `audit_report.json` for optional polishing.
- **`HARD_ERROR > 0`** (e.g., unregistered citation, orphan gap, unanchored contribution, `TODO`, or contract error): Removes stale `/app/output/intro_and_related_work.md`, writes diagnostic `/app/output/intro_and_related_work.md.review.md` (`final_write_action: "blocked_on_hard_errors_wrote_review_only"`), exit code `1`.
