# Minimal Synthetic Example — Reading-14 V5 3-Step Direct Workflow (`示例 — 非正式评测答案`)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为完全虚构的最小合成样例，仅用于展示 V5 三步直出 CLI 参数、提取者/作者严格隔离、断行/希腊字母容错引文接地、错引局部隔离导出（`rejected_claims[]`）、四命名图 TriG / JSON-LD 自动审计编译及 `verify_contract.py` 终检流程，绝非正式评测题目或预制答案。

---

## 1. Synthetic Input Excerpt (`/app/work/synthetic_source.txt`)

```text
[PAGE 1]
Title: Copper-Doped CeO2 Nanorods for Low-Temperature CO Oxidation (Synthetic Example)
Authors: Lin Wei, Mei Chen
Year: 2025
DOI: 10.9999/synthetic.2025.0001

[PAGE 3]
3. Results and Discussion
Paragraph 2: In fixed-bed reactor tests (1% CO, 20% O2 in N2, GHSV = 30,000 mL g⁻¹ h⁻¹), the photo-
catalyst 5 wt% Cu-doped CeO₂ nanorods achieved 100% CO conversion at 115 °C (T100 = 115 °C, n = 3), whereas undoped CeO₂ nanorods required 280 °C. Increasing Cu loading from 5 wt% to 10 wt% did not significantly improve T100 (117 °C vs 115 °C, p = 0.42). Prior studies reported that surface oxygen vacancies facilitate CO adsorption on ceria supports [12].
```

---

## 2. Exact V5 3-Step Direct CLI Pipeline (100% Parity with `SKILL.md`)

After reading `/input/case.json` and the source paper (Step 1), write atomic claims directly into `/app/output/result.json` (Step 2), then run Step 3:

```bash
# Step 3a: 1-command validate + resilient quote grounding + partial-isolation + 4-graph TriG & JSON-LD + automatic audit-trig
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py export \
  --input /app/output/result.json \
  --source /app/work/synthetic_source.txt \
  --case /input/case.json \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json

# Step 3b: Final Harbor output_contract & case_id verification
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
*(Optional standalone commands: `nanopub_toolkit.py validate ...`, `nanopub_toolkit.py build ...` [alias of `export`], and `nanopub_toolkit.py audit-trig --trig /app/output/nanopubs.trig`.)*

---

## 3. Illustrative Direct `/app/output/result.json` (`示例输出 — 非正式评测答案`)

```json
{
  "case_id": "synthetic-reading14-demo-v4",
  "status": "completed",
  "curator": "urn:agent:reading-nanopublication-skill",
  "nanopublications": [
    {
      "id": "np_001",
      "assertion": {
        "statement": "Under fixed-bed reactor conditions (1% CO, 20% O2 in N2, GHSV = 30,000 mL g^-1 h^-1), 5 wt% Cu-doped CeO2 nanorods outperform undoped CeO2 nanorods in CO oxidation (T100 = 115 °C vs 280 °C, n = 3).",
        "subject": {"label": "5 wt% Cu-doped CeO2 nanorods", "type": "catalyst"},
        "predicate": "outperforms",
        "object": {"label": "undoped CeO2 nanorods in CO oxidation T100", "type": "catalyst"},
        "polarity": "positive",
        "conditions": ["fixed-bed reactor", "1% CO, 20% O2 in N2", "GHSV = 30,000 mL g^-1 h^-1", "n = 3"]
      },
      "evidence": {
        "evidence_type": "direct_evidence",
        "quote": "the photocatalyst 5 wt% Cu-doped CeO2 nanorods achieved 100% CO conversion at 115 °C (T100 = 115 °C, n = 3), whereas undoped CeO2 nanorods required 280 °C.",
        "locator": {"source_file": "synthetic_source.txt", "page": 3, "section": "3. Results and Discussion", "paragraph": 2}
      },
      "provenance": {
        "source_title": "Copper-Doped CeO2 Nanorods for Low-Temperature CO Oxidation (Synthetic Example)",
        "authors": ["Lin Wei", "Mei Chen"],
        "year": 2025,
        "doi": "10.9999/synthetic.2025.0001"
      }
    },
    {
      "id": "np_002",
      "assertion": {
        "statement": "Increasing Cu loading from 5 wt% to 10 wt% on CeO2 nanorods has no statistically significant effect on CO oxidation T100 (117 °C vs 115 °C, p = 0.42).",
        "subject": "Cu loading increase from 5 wt% to 10 wt% on CeO2 nanorods",
        "predicate": "has_no_significant_effect_on",
        "object": "CO oxidation T100",
        "polarity": "no_effect",
        "conditions": ["fixed-bed reactor", "1% CO, 20% O2 in N2", "GHSV = 30,000 mL g^-1 h^-1"]
      },
      "evidence": {
        "evidence_type": "direct_evidence",
        "quote": "Increasing Cu loading from 5 wt% to 10 wt% did not significantly improve T100 (117 °C vs 115 °C, p = 0.42).",
        "locator": {"source_file": "synthetic_source.txt", "page": 3, "section": "3. Results and Discussion", "paragraph": 2}
      },
      "provenance": {
        "source_title": "Copper-Doped CeO2 Nanorods for Low-Temperature CO Oxidation (Synthetic Example)",
        "authors": ["Lin Wei", "Mei Chen"],
        "year": 2025,
        "doi": "10.9999/synthetic.2025.0001"
      }
    },
    {
      "id": "np_003",
      "assertion": {
        "statement": "Surface oxygen vacancies facilitate CO adsorption on ceria supports.",
        "subject": "surface oxygen vacancies",
        "predicate": "ro:RO_0002213",
        "object": "CO adsorption on ceria supports",
        "polarity": "positive",
        "conditions": ["ceria supports", "cited prior work [12]"]
      },
      "evidence": {
        "evidence_type": "cited_background",
        "quote": "Prior studies reported that surface oxygen vacancies facilitate CO adsorption on ceria supports [12].",
        "locator": {"source_file": "synthetic_source.txt", "page": 3, "section": "3. Results and Discussion", "paragraph": 2}
      },
      "provenance": {
        "source_title": "Copper-Doped CeO2 Nanorods for Low-Temperature CO Oxidation (Synthetic Example)",
        "authors": ["Lin Wei", "Mei Chen"],
        "year": 2025,
        "doi": "10.9999/synthetic.2025.0001"
      }
    }
  ],
  "sources": [{"file": "synthetic_source.txt", "doi": "10.9999/synthetic.2025.0001"}],
  "uncertainty": ["np_003 originates from cited prior work [12], whose original paper is not bundled."],
  "change_records": [
    {"pass": 1, "action": "Decomposed paragraph into 3 atomic claims directly in /app/output/result.json."},
    {"pass": 2, "action": "Passed 1-command export (with resilient quote grounding & TriG audit) and verify_contract.py with 0 errors."}
  ]
}
```
Notice how `np_001`'s quote cleanly matches `"the photo-\ncatalyst 5 wt% Cu-doped CeO₂ nanorods..."` automatically via V5 hyphenation & subscript normalization!

---

## 4. Compiled 4-Named-Graph RDF TriG Preview (`示例导出`)

```trig
@prefix np: <http://www.nanopub.org/nschema#> .
@prefix npx: <http://purl.org/nanopub/x/> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix pav: <http://purl.org/pav/> .
@prefix hycl: <http://purl.org/petapico/o/hycl#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ro: <http://purl.obolibrary.org/obo/> .
@prefix biolink: <https://w3id.org/biolink/vocab/> .
@prefix cito: <http://purl.org/spar/cito/> .
@prefix sio: <http://semanticscience.org/resource/> .
@prefix schema: <https://schema.org/> .
@prefix sci: <https://w3id.org/sci-nanopub/vocab/> .

# --- Nanopublication 1: np_001 ---
<https://w3id.org/np/RA_EXAMPLE_HASH#Head> {
  <https://w3id.org/np/RA_EXAMPLE_HASH#> a np:Nanopublication ;
    np:hasAssertion <https://w3id.org/np/RA_EXAMPLE_HASH#assertion> ;
    np:hasProvenance <https://w3id.org/np/RA_EXAMPLE_HASH#provenance> ;
    np:hasPublicationInfo <https://w3id.org/np/RA_EXAMPLE_HASH#pubinfo> .
}
<https://w3id.org/np/RA_EXAMPLE_HASH#assertion> {
  <https://w3id.org/np/RA_EXAMPLE_HASH#claim> a hycl:Statement ;
    rdfs:label "Under fixed-bed reactor conditions (1% CO, 20% O2 in N2, GHSV = 30,000 mL g^-1 h^-1), 5 wt% Cu-doped CeO2 nanorods outperform undoped CeO2 nanorods in CO oxidation (T100 = 115 °C vs 280 °C, n = 3)." ;
    sci:polarity "positive" ;
    sci:conditions "fixed-bed reactor" , "1% CO, 20% O2 in N2" , "GHSV = 30,000 mL g^-1 h^-1" , "n = 3" .
  <https://w3id.org/np/RA_EXAMPLE_HASH#subject> biolink:has_superior_performance_to <https://w3id.org/np/RA_EXAMPLE_HASH#object> ;
    rdfs:label "5 wt% Cu-doped CeO2 nanorods" .
  <https://w3id.org/np/RA_EXAMPLE_HASH#object> rdfs:label "undoped CeO2 nanorods in CO oxidation T100" .
}
<https://w3id.org/np/RA_EXAMPLE_HASH#provenance> {
  <https://w3id.org/np/RA_EXAMPLE_HASH#assertion> prov:wasDerivedFrom <https://doi.org/10.9999/synthetic.2025.0001> ;
    dct:source "Copper-Doped CeO2 Nanorods for Low-Temperature CO Oxidation (Synthetic Example)" ;
    dct:creator "Lin Wei" , "Mei Chen" ;
    sci:evidenceType "direct_evidence" ;
    sci:evidenceTier "direct_evidence" ;
    sci:evidenceQuote "the photocatalyst 5 wt% Cu-doped CeO2 nanorods achieved 100% CO conversion at 115 °C (T100 = 115 °C, n = 3), whereas undoped CeO2 nanorods required 280 °C." ;
    sci:evidenceLocator "{\"source_file\": \"synthetic_source.txt\", \"page\": 3, \"section\": \"3. Results and Discussion\", \"paragraph\": 2}" .
}
<https://w3id.org/np/RA_EXAMPLE_HASH#pubinfo> {
  <https://w3id.org/np/RA_EXAMPLE_HASH#> dct:created "2026-11-30T10:00:00Z"^^xsd:dateTime ;
    pav:createdBy <urn:agent:reading-nanopublication-skill> ;
    npx:hasContentHash "RA_EXAMPLE_HASH" .
}
```

## 5. Standalone Self-Tests
```bash
python3 -B scripts/nanopub_toolkit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
