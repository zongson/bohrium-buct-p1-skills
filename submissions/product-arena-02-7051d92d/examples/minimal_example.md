# Minimal Synthetic Example — Writing-02 (`示例 — 非正式评测答案`)

> **DISCLAIMER / 声明**: This document is a **synthetic minimal example (`示例 — 非正式评测答案`)** illustrating the V5 3-step direct-on-input workflow, smart clause-fronting vs. migration auditing, mandatory 7-column sentence-level edit ledger, and Harbor `result.json` contract for `writing-academic-polisher`. It does **NOT** correspond to any formal evaluation case or real paper.

---

## 1. Synthetic Input Excerpt (`/app/work/sample_orig.md`)

**Task**: Polish an English Results excerpt for a peer-reviewed journal paper (`--register journal`, minimal-edit mode). Provided glossary locks `catalytic conversion` (bans `catalytic transformation`) and expands `XRD` (`X-ray diffraction`) at first use.

```markdown
## 3. Results

In order to better evaluate the catalyst performance, we make a lot of experiments at 350 °C and 2.5 MPa [1, 2].
Although surface coking may reduce activity, catalytic transformation stayed stable at 84.3% (p < 0.05) in Fig. 2; however, selectivity did not change across 50 h.
XRD analysis confirm no phase change occurred, and the catalytic conversion remained stable.
```

---

## 2. Step 1: One-Command Source Pre-Audit & Lock Manifest

```bash
python3 -B scripts/polish_auditor.py pre-audit \
  --input /app/work/sample_orig.md \
  --glossary /app/work/glossary.json \
  --out /app/work/pre_audit.json
```
The source-only JSON supplies `S001`–`S003`, hedges and heuristic negation scopes, numeric anchors (`350 °C`, `2.5 MPa`, `84.3%`, `50 h`), formulas/citations/references (`[1, 2]`, `Fig. 2`), acronym candidates (`XRD`), and explicit locked/banned glossary occurrences. It is `ADVISORY_ONLY` and does not produce polished text.

---

## 3. Step 2: Polished Manuscript & Mandatory Sentence-Level Edit Ledger

### Complete Editable Polished Manuscript (`/app/output/polished_manuscript.md`)
```markdown
## 3. Results

To evaluate catalyst performance, we conducted multiple experiments at 350 °C and 2.5 MPa [1, 2].
Catalytic conversion remained stable at 84.3% (p < 0.05) in Fig. 2, although surface coking may reduce activity; however, selectivity did not change over 50 h.
X-ray diffraction (XRD) analysis confirmed that no phase change occurred, and catalytic conversion remained stable.
```

*(Note on `S002`: Fronting the main clause while keeping `although surface coking may reduce activity` intact is legitimate syntactic reordering. V5's lexical-Jaccard clause aligner recognizes the aligned partners preserve `may` and `did not` with zero false-positive errors.)*

### Mandatory 7-Column Edit Ledger (`/app/output/revision_table.md`)

| `Sent ID` | `Original` | `Revised` | `Edit Category` | `Meaning/Hedge/Num Preserved` | `Rationale` | `Human Confirm` |
|---|---|---|---|---|---|---|
| `S001` | In order to better evaluate the catalyst performance, we make a lot of experiments at 350 °C and 2.5 MPa [1, 2]. | To evaluate catalyst performance, we conducted multiple experiments at 350 °C and 2.5 MPa [1, 2]. | `conciseness, collocation, grammar, register` | `true` | Removed throat-clearing ("In order to better"), corrected collocation/tense ("make" → "conducted"), replaced informal quantifier ("a lot of" → "multiple"). | `false` |
| `S002` | Although surface coking may reduce activity, catalytic transformation stayed stable at 84.3% (p < 0.05) in Fig. 2; however, selectivity did not change across 50 h. | Catalytic conversion remained stable at 84.3% (p < 0.05) in Fig. 2, although surface coking may reduce activity; however, selectivity did not change over 50 h. | `syntax, terminology, collocation` | `true` | Fronted primary quantitative finding while keeping subordinate hedge ("may reduce") and negation ("did not change") bound to their original clauses; unified glossary term ("catalytic transformation" → "catalytic conversion"); fixed preposition ("across 50 h" → "over 50 h"). | `false` |
| `S003` | XRD analysis confirm no phase change occurred, and the catalytic conversion remained stable. | X-ray diffraction (XRD) analysis confirmed that no phase change occurred, and catalytic conversion remained stable. | `terminology, grammar` | `true` | Expanded first-use acronym ("X-ray diffraction (XRD)") and corrected verb tense ("confirm" → "confirmed"). | `true` |

---

## 4. Step 3: Direct-on-JSON Tiered Audit & Harbor Contract Gate

`polish_auditor.py audit` can audit `/app/output/result.json` directly (extracting `polished_text` and `revision_table` automatically):

```bash
python3 -B scripts/polish_auditor.py audit \
  --original /app/work/sample_orig.md \
  --revised /app/output/result.json \
  --glossary /app/work/glossary.json \
  --register journal \
  --case /tmp/demo_input/case.json \
  --report /app/work/audit_report.json

python3 -B scripts/verify_contract.py /tmp/demo_input/case.json /app/output/result.json
```
Exit code `0` confirms: `error_count == 0`, `warning_count == 0`, `strict_passed == true`, `reordered_clauses_preserved == 2`, and `"meaning_check": "NEEDS-LLM"`.

Standalone self-tests:
```bash
python3 -B scripts/polish_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
