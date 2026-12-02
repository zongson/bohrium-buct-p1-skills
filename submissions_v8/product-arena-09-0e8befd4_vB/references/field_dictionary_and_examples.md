# Nanopublication Field Dictionary, Atomicity Rubric & Illustrative Examples

> **Note**: All examples below are **illustrative schematic patterns only** (not formal test case answers).

## 1. Field Dictionary
| Field | Required | Description |
|---|---|---|
| `id` | Yes | Stable unique assertion identifier (e.g., `np_01`). |
| `assertion_text` | Yes | Single, independently falsifiable scientific proposition with conditions preserved. |
| `subject` | Yes | Primary entity, intervention, method, or variable acting as the triple subject. |
| `predicate` | Yes | Controlled relation label (mapped via `ontology_curies.json`). |
| `predicate_curie` | Yes | Verified standard CURIE (`RO:*`, `SIO:*`, `cito:*`). |
| `object` | Yes | Target entity, phenotype, metric, or outcome. |
| `conditions` | Yes | Experimental scope: concentration, temperature, cohort size, dataset split, control baseline. |
| `evidence_quote` | Yes | Minimal sufficient verbatim quote copied from `/input/` supporting this exact claim. |
| `evidence_location` | Yes | Exact anchor in `/input/` (section, paragraph ID, table/figure, or verified page). |
| `evidence_type` | Yes | `direct_evidence` \| `computational` \| `indirect_inference` \| `cited_secondary`. |
| `evidence_curie` | Yes | Verified `ECO:*` CURIE matching `evidence_type`. |
| `confidence_rationale` | Yes | Concrete justification (sample size, statistical significance, replication, or limitation). |
| `provenance` | Yes | `{paper_id, doi, title, authors, year, source_file}`. |

## 2. Compound-to-Atomic Decomposition Rubric
- **Bad (Compound)**: *"Drug A reduced tumor volume by 45% in mice and inhibited VEGF expression, whereas Drug B showed no effect and caused weight loss."*
- **Good (4 Atomic Nanopublications)**:
  1. `Drug A` — `negatively_regulates (RO:0002212)` — `tumor volume` (Condition: 45% reduction in mouse xenograft model).
  2. `Drug A` — `negatively_regulates (RO:0002212)` — `VEGF expression` (Condition: same mouse xenograft cohort).
  3. `Drug B` — `related_to (SIO:000001)` — `tumor volume` (Condition: no statistically significant effect in mouse xenograft model; null finding).
  4. `Drug B` — `causally_related_to (RO:0002410)` — `body weight loss` (Condition: treated mouse cohort).

## 3. Illustrative Examples Across Evidence Archetypes (Schematic Only)
1. **Direct Experimental (`ECO:0000269`)**: Catalyst M achieves 94.2% Faradaic efficiency for CO production at -0.8 V vs RHE (`SIO:000216`).
2. **Computational (`ECO:0007673`)**: DFT calculations indicate a 0.32 eV lower activation barrier on surface (111) compared to (100) (`SIO:000216`).
3. **Observational / Association (`SIO:001403`)**: Serum biomarker Z levels correlate positively with disease severity score (r = 0.64, p < 0.001, n = 120).
4. **Negative / Null Finding (`SIO:000001`)**: No significant difference in 30-day mortality was observed between Treatment Arm A and placebo (HR 0.98, 95% CI 0.81–1.18).
5. **Cited Secondary (`ECO:0000313`)**: Prior work reported that Enzyme E requires Mg2+ cofactor (`RO:0002502`) — tagged `cited_secondary` so it is never confused with the current paper's own experimental proof.
