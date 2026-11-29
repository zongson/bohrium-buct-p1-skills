# Minimal Synthetic Example (`示例 — 非正式评测答案`)

> **DISCLAIMER / 声明**: This document is a **synthetic minimal example (`示例 — 非正式评测答案`)** illustrating the input/output interface, exact CLI invocation, clause-aware strict auditing, sentence-level edit ledger, and Harbor `result.json` contract for `writing-academic-polisher`. It does **NOT** correspond to any formal evaluation case or real paper.

---

## 1. Synthetic Input Excerpt (`/app/work/sample_orig.md`)

**Task**: Polish an English Results excerpt for a peer-reviewed journal paper (`--register journal`, minimal-edit mode). Provided glossary locks `catalytic conversion` (bans `catalytic transformation`) and expands `XRD` (`X-ray diffraction`) at first use.

```markdown
## 3. Results

In order to better evaluate the catalyst performance, we make a lot of experiments at 350 °C and 2.5 MPa [1, 2].
The results shows that the catalytic transformation reached 84.3% (p < 0.05), which may suggest improved stability (Fig. 2); however, selectivity did not change across 50 h.
XRD analysis confirm no phase change occurred, and the catalytic conversion remained stable.
```

---

## 2. Step 1: Syntax-Safe Tokenization

```bash
python3 -B scripts/polish_auditor.py tokenize \
  --input /app/work/sample_orig.md \
  --out /app/work/tokenized.json
```
Extracts `S001`–`S003` with protected tokens (`350 °C`, `2.5 MPa`, `[1, 2]`, `84.3%`, `Fig. 2`, `50 h`) and flags unexpanded acronym `XRD`.

---

## 3. Step 2: Complete Polished Editable Text (`/app/output/polished_manuscript.md`)

```markdown
## 3. Results

To evaluate catalyst performance, we conducted multiple experiments at 350 °C and 2.5 MPa [1, 2].
The results show that catalytic conversion reached 84.3% (p < 0.05), which may suggest improved stability (Fig. 2); however, selectivity did not change over 50 h.
X-ray diffraction (XRD) analysis confirmed that no phase change occurred, and catalytic conversion remained stable.
```

Notice:
- **改得对**: Fixed `make a lot of experiments` → `conducted multiple experiments`, `results shows` → `results show`, `XRD analysis confirm` → `X-ray diffraction (XRD) analysis confirmed`, `across 50 h` → `over 50 h`.
- **说得像**: Trimmed throat-clearing (`In order to better`), unified `catalytic transformation` → `catalytic conversion`, expanded `XRD` on first use, zero AI clichés (`delve`/`tapestry`/`groundbreaking`).
- **没改坏**: Exact preservation of `350 °C`, `2.5 MPa`, `[1, 2]`, `84.3%`, `p < 0.05`, `Fig. 2`, `50 h`, clause-0 hedge `may suggest`, AND clause-1 negation `did not change` (zero cross-clause migration!).

---

## 4. Step 3: Sentence-Level Edit Ledger (`/app/work/revisions.json` & `/app/output/revision_table.md`)

| `sent_id` | `original` | `revised` | `category` | `rationale` | `meaning_preserved` | `human_confirm` |
|---|---|---|---|---|---|---|
| `S001` | In order to better evaluate the catalyst performance, we make a lot of experiments at 350 °C and 2.5 MPa [1, 2]. | To evaluate catalyst performance, we conducted multiple experiments at 350 °C and 2.5 MPa [1, 2]. | `conciseness, collocation, grammar, register` | Removed throat-clearing ("In order to better"), corrected tense/collocation ("make" → "conducted"), replaced informal quantifier ("a lot of" → "multiple"). | `true` | `false` |
| `S002` | The results shows that the catalytic transformation reached 84.3% (p < 0.05), which may suggest improved stability (Fig. 2); however, selectivity did not change across 50 h. | The results show that catalytic conversion reached 84.3% (p < 0.05), which may suggest improved stability (Fig. 2); however, selectivity did not change over 50 h. | `grammar, terminology, collocation` | Fixed agreement ("shows" → "show"), unified glossary term ("catalytic transformation" → "catalytic conversion"), refined temporal preposition ("across 50 h" → "over 50 h"); preserved clause-level hedge ("may suggest") and negation ("did not change"). | `true` | `false` |
| `S003` | XRD analysis confirm no phase change occurred, and the catalytic conversion remained stable. | X-ray diffraction (XRD) analysis confirmed that no phase change occurred, and catalytic conversion remained stable. | `terminology, grammar` | Expanded first-use acronym ("X-ray diffraction (XRD)") and corrected verb tense ("confirm" → "confirmed"). | `true` | `true` |

*(In `S003`, `human_confirm: true` so the author can revert if `XRD` was already expanded in an earlier omitted section.)*

---

## 5. Step 4: Strict Clause-Aware & Register-Aware Audit

```bash
python3 -B scripts/polish_auditor.py audit \
  --original /app/work/sample_orig.md \
  --revised /app/output/polished_manuscript.md \
  --glossary /app/work/glossary.json \
  --revisions /app/work/revisions.json \
  --register journal \
  --strict \
  --case /tmp/demo_input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json
```
Exit code `0` confirms: `error_count == 0`, `warning_count == 0`, `strict_passed == true`, and `"meaning_check": "NEEDS-LLM"`.

---

## 6. Step 5: Final Contract Verification & Standalone Self-Tests

```bash
python3 -B scripts/verify_contract.py /tmp/demo_input/case.json /app/output/result.json
python3 -B scripts/polish_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
