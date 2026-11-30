# Glossary Schema, Protected Tokens & V5 QA Rules (`reading-academic-translator` v5.0)

## 1. Locked Glossary Schema (`glossary_locked.json` or embedded `result.json["glossary"]`)

Generated directly in Step 1 via `segment --out-glossary /app/work/glossary_template.json` (or standalone `glossary-init`):

```json
{
  "schema_version": "reading-academic-translator/glossary-v4",
  "entries": [
    {
      "source": "metal-organic framework",
      "aliases": ["MOF", "MOFs", "metal-organic frameworks"],
      "target": "金属有机框架",
      "lock": true,
      "preserve_verbatim": false,
      "priority": "case_provided|extracted|extracted_chemical",
      "first_anchor": "P001",
      "sections_seen": ["Title", "Abstract", "Introduction"],
      "count": 5
    },
    {
      "source": "TiO2",
      "aliases": [],
      "target": "TiO2",
      "lock": true,
      "preserve_verbatim": true,
      "priority": "extracted_chemical",
      "first_anchor": "P002",
      "sections_seen": ["Abstract"],
      "count": 3
    }
  ]
}
```

## 2. Direct-on-Output Adaptive Target Inputs (`verify --target <path>`)

`verify --target` (backward-compatible alias `--translated`) automatically accepts:
- **`/app/output/result.json`**: Auto-detects bilingual pair arrays under `aligned_paragraphs`, `bilingual_pairs`, `translations`, `paragraphs`, `segments`, `pairs`, `translated_paragraphs`, `items`, `blocks` (or root list) with `para_id`/`id`/`segment_id` and `translated_text`/`target`/`target_text`/`translation`/`zh`/`en`. If `--glossary` is omitted, auto-reads embedded `result.json["glossary"]` when targets are populated.
- **Bilingual Markdown table / side-by-side `.md`**: Parses pipe tables (`| para_id | Source | 译文 |`) and `P001`-tagged side-by-side blocks.
- **Plain-text / single-language Markdown**: Sequential 1-to-1 paragraph alignment against `segments.json`.

### V5 One-Command Preflight (`segment --quality-report <path>`)

The report is generated from `segments.json` plus the same merged glossary, with no extra intermediate draft. Its `protected_anchors`, `numeric_anchors`, `cross_group_baseline`, `negation_hedge_anchors`, and `locked_terms` are source-only lock inputs. `review_warnings` are always `ADVISORY_WARN` (including unset extracted translations, extraction damage, and continuation context); only `verify` can return a translation `HARD_ERROR`.

## 3. Collision-Free Protected Token Patterns & 2-Tier Severity

| Token Prefix | Target Pattern | Verification Rule & Severity |
|---|---|---|
| `[[CODE_k]]` | `` ```...``` ``, `` `...` `` | Preserve byte-for-byte; loss → `HARD_ERROR: code_loss` (rc=1). |
| `[[MATH_k]]` | `$$...$$`, `$...$`, `\[...\]`, `\(...\)` | Preserve LaTeX verbatim; loss/alteration → `HARD_ERROR: math_placeholder_loss` (rc=1). |
| `[[URL_k]]` | `https?://...`, `doi:10....` | Preserve verbatim; loss → `HARD_ERROR: url_loss` (rc=1). |
| `[[CITE_k]]` | `[1]`, `[2-5]`, `[1, 3, 7]`, `(Smith et al., 2023)` | Keep exact author surnames, years, and citation numbers; loss → `HARD_ERROR: citation_mismatch` (rc=1). |
| `[[REF_k]]` | `Fig. 2a`, `Figure S1`, `Table 3`, `Eq. (4)`, `Section 2.1` | Preserve exact numbering (`2a`, `S1`, `3`, `4`); missing number → `REVIEW_WARN: ref_number_missing`. |
| `[[NUM_k]]` | `12.5 ± 0.3 mA cm^-2`, `p < 0.001`, `5 mg`, `25 °C`, `12.4%` | Verified via `fractions.Fraction`: exact unit match passes; exact SI equivalence (`5 mg <-> 0.005 g`, `25 °C <-> 298.15 K`) → `REVIEW_WARN: unit_conversion_review` (rc=0 default, rc=2 `--strict`); true mismatch (`5 mg -> 50 mg`) → `HARD_ERROR: numeric_mismatch` (rc=1). |

## 4. Exact SI Families, Cross-Group Swap & Exit-Code Policy

- **Supported Exact Rational SI Families**: Mass (`pg/ng/μg/mg/g/kg`), Volume (`nL/μL/mL/L`), Length (`nm/μm/mm/cm/m/km`), Time (`μs/ms/s/min/h`), Voltage (`μV/mV/V/kV`), Current (`μA/mA/A`), Power (`μW/mW/W/kW`), Pressure (`Pa/kPa/MPa/GPa`), Energy (`J/kJ/MJ`), Amount (`nmol/μmol/mmol/mol`), Concentration (`nM/μM/mM/M`), Temperature (`°C ↔ K` via exact `+273.15 = 5463/20`), and Percentage (`%`).
- **Consumptive Quantity Matching (V5 bug fix)**: Exact matches consume target occurrences before SI-equivalent matches; cardinality is preserved even for repeated values. A missing second occurrence is `HARD_ERROR`, while a consumed exact SI conversion remains `REVIEW_WARN`.
- **Cross-Group Numeric Swap (`cross_group_number_swap`)**: Pairs canonical group identifiers (`Group A/B`, `Sample 1/2`, `Control/Treated` ↔ `A组/B组`, `样品1/2`, `对照组/实验组`) with clause-local quantities; swapped values trigger `HARD_ERROR` (rc=1).
- **Exit Codes**:
  - `0`: Zero `HARD_ERROR` (and zero `REVIEW_WARN` if `--strict` is set).
  - `1`: One or more `HARD_ERROR` (paragraph bijection, empty/untranslated prose, numeric mismatch, cross-group swap, placeholder loss, locked glossary drift).
  - `2`: Zero `HARD_ERROR` but `REVIEW_WARN` items remain under `--strict`.

## 5. Negation, Hedging & Logical Connective Equivalence Table

| Risk Category | Source Cues | Valid Chinese Fidelity | Forbidden Drift (`REVIEW_WARN`) |
|---|---|---|---|
| **Negation** | `not`, `no`, `neither`, `fails to`, `without`, `lack of`, `did not` | 保留否定极性（“未显著提升”“缺乏”“并未”） | 漏译否定词导致结论反转（`negation_polarity_drift`） |
| **Hedging / Modality** | `may`, `might`, `could`, `suggests`, `indicates`, `potentially` | “可能”“提示”“初步表明” | 升级为“证明”“证实”“必然”（`hedge_inflation`） |
| **Causality vs Correlation** | `correlates with`, `associated with` vs `causes`, `induces` | 严格区分“相关/关联”与“导致/引起” | 将相关性改写为因果断言 |
| **Concession / Condition** | `although`, `whereas`, `unless`, `provided that`, `only if` | 完整保留让步/前提限定条件 | 删去前提条件使结论泛化 |
