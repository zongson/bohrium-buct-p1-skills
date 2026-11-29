# Glossary Schema, Protected Tokens & QA Rules (`reading-academic-translator` v3.0)

## 1. Locked Glossary Schema (`glossary_locked.json`)

```json
{
  "schema_version": "reading-academic-translator/glossary-v3",
  "source_lang": "en",
  "target_lang": "zh",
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

## 2. Collision-Free Protected Token Patterns

| Token Prefix | Target Pattern | Protection & Verification Rule |
|---|---|---|
| `[[CODE_k]]` | `` ```...``` ``, `` `...` `` | Preserve inline/fenced code spans byte-for-byte; loss triggers `ERROR: code_loss`. |
| `[[MATH_k]]` | `$$...$$`, `$...$`, `\[...\]`, `\(...\)` | Preserve LaTeX formulas verbatim; loss/alteration triggers `ERROR: math_placeholder_loss`. |
| `[[URL_k]]` | `https?://...`, `doi:10....` | Preserve URLs and DOIs verbatim; loss triggers `ERROR: url_loss`. |
| `[[CITE_k]]` | `[1]`, `[2-5]`, `[1, 3, 7]`, `(Smith et al., 2023)` | Keep exact author surnames, years, and bracketed reference numbers; loss triggers `ERROR: citation_mismatch`. |
| `[[REF_k]]` | `Fig. 2a`, `Figure S1`, `Table 3`, `Eq. (4)`, `Section 2.1` | Preserve exact numbering (`2a`, `S1`, `3`, `4`); localize label only (`图 2a`, `表 3`, `式 (4)`). |
| `[[NUM_k]]` | `12.5 ± 0.3 mA cm^-2`, `p < 0.001`, `5 mg`, `25 °C`, `12.4%` | Verified via `fractions.Fraction`: exact unit match passes; exact SI equivalence across units (`5 mg <-> 0.005 g`, `25 °C <-> 298.15 K`) emits `WARN: unit_conversion_review`; magnitude error (`5 mg -> 50 mg`) emits `ERROR: numeric_mismatch`. |

## 3. Exact SI Unit Families & Cross-Group Swap Policy

- **Supported Exact Rational SI Families**: Mass (`pg/ng/μg/mg/g/kg`), Volume (`nL/μL/mL/L`), Length (`nm/μm/mm/cm/m/km`), Time (`μs/ms/s/min/h`), Voltage (`μV/mV/V/kV`), Current (`μA/mA/A`), Power (`μW/mW/W/kW`), Pressure (`Pa/kPa/MPa/GPa`), Energy (`J/kJ/MJ`), Amount (`nmol/μmol/mmol/mol`), Concentration (`nM/μM/mM/M`), Temperature (`°C ↔ K` via exact `+273.15 = 5463/20`), and Percentage (`%`).
- **Cross-Group Numeric Swap (`cross_group_number_swap`)**: Pairs canonical group identifiers (`Group A/B`, `Sample 1/2`, `Control/Treated` ↔ `A组/B组`, `样品1/2`, `对照组/实验组`) with their clause-local quantities; swapped values across groups trigger hard `ERROR`.
- **`verify --strict` Exit Codes**: `0` (clean), `1` (hard errors), `2` (zero hard errors but warnings / `unit_conversion_review` items remain).

## 4. Negation, Hedging & Logical Connective Equivalence Table

| Risk Category | Source Cues | Valid Chinese Fidelity | Forbidden Drift |
|---|---|---|---|
| **Negation** | `not`, `no`, `neither`, `fails to`, `without`, `lack of`, `did not` | 必须保留否定极性（“未显著提升”“缺乏”“并未”） | 漏译否定词导致结论反转（`negation_polarity_drift`） |
| **Hedging / Modality** | `may`, `might`, `could`, `suggests`, `indicates`, `potentially` | “可能”“提示”“初步表明” | 擅自升级为“证明”“证实”“必然”（`hedge_inflation`） |
| **Causality vs Correlation** | `correlates with`, `associated with` vs `causes`, `induces` | 严格区分“相关/关联”与“导致/引起” | 将相关性改写为因果断言 |
| **Concession / Condition** | `although`, `whereas`, `unless`, `provided that`, `only if` | 完整保留让步/前提限定条件 | 删去前提条件使结论泛化 |

## 5. Bilingual Output Schema (`result.json` core keys)

- `case_id`, `status`, `glossary` (locked entries with `lock: true`), `aligned_paragraphs[]` (`para_id`, `section`, `page`, `source_text`, `translated_text`, `active_terms`, `rationale`, `flags`), `qa_summary` (`bijection_ok`, `glossary_consistency_rate`, `numeric_fidelity_rate`, `citation_fidelity_rate`, `error_count`, `warning_count`), `unit_conversion_review[]`, `human_review_checklist[]`, `sources[]`, `uncertainty[]`, `change_records[]`.
