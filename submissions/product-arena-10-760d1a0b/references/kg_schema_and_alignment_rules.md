# Literature Knowledge Graph Schema, Alignment Matrix & Provenance Rules

This reference defines the ontology, cross-paper entity alignment decision rules, JATS provenance contract, and incremental update semantics for `reading-literature-kg` (`product-arena-10-760d1a0b`).

---

## 1. Entity Ontology (`nodes[]`)

Every node MUST represent a concrete scientific object explicitly grounded in the input corpus (never invented from background knowledge or section headings alone).

| `entity_type` | Scope / Definition | Paper-Scoped vs. Canonical Guidance |
|---|---|---|
| `Researcher` | Named authors or cited investigators explicitly mentioned in text/metadata | Canonicalize only when full name + affiliation/paper context confirm identity; keep ambiguous surnames separate. |
| `Material` | Chemical compounds, catalysts, biological specimens, drugs, alloys, physical samples | **Concept vs. Sample Split**: Shared generic name (e.g., `TiO2`, `Control Cohort`) may link to a canonical concept only with explicit justification; distinct physical batches/samples/preparations MUST remain paper-scoped (`Material_P1`, `Material_P2`) or carry explicit `do_not_merge` records. |
| `Method` | Algorithms, protocols, synthesis routes, experimental assays, analytical techniques | Same generic name (e.g., `DFT`, `PCR`, `Transformer`) across two papers does NOT imply identical hyperparameters, basis sets, or implementation instances. |
| `Task` | Scientific problem, benchmark, clinical endpoint, synthesis/prediction objective | Can align across papers when definitions match; keep distinct scopes/subtasks separate. |
| `Metric` | Quantitative evaluation measure or physical observable (e.g., `F1`, `AUC`, `Faradaic efficiency`, `IC50`) | Distinguish metric definition (`Metric`) from a paper's specific measured value (`Finding`). |
| `Finding` | Specific empirical result, numerical measurement, or author claim scoped to a paper and condition | **NEVER merge** findings from two different papers into a single claim node. Connect cross-paper findings via `supports`, `contradicts`, or `compares` edges. |
| `Condition` | Experimental parameters, temperature, pH, dataset split, cohort inclusion criteria, sample size, baseline setup | Almost always paper-scoped; explicitly attached to `Finding` or `Method` via `under_condition`. |
| `Dataset` | Named corpus, benchmark split, clinical cohort, or observational dataset | Same base dataset name with different versions/splits/filtering MUST be flagged and kept distinct or explicitly noted. |

### Required Node Fields
```json
{
  "id": "ent_001",
  "name": "Canonical or paper-scoped entity name (third-person, no pronouns)",
  "entity_type": "Method",
  "scope": "paper_scoped | cross_paper_concept",
  "paper_ids": ["primary"],
  "aliases": ["exact surface forms seen in text"],
  "description": "Concise factual description strictly grounded in the cited quotes.",
  "attribution": "author_work | cited_prior_work | mixed",
  "evidence": [
    {
      "source_id": "primary",
      "paragraph_id": "p-004",
      "locator_type": "jats_paragraph_id",
      "section": "Methods",
      "quote": "exact verbatim short quote from paragraph p-004"
    }
  ]
}
```

---

## 2. Directed Relation Ontology (`edges[]`)

Unlike undirected co-occurrence graphs (e.g., stock LightRAG), scientific claims are **strictly directed and condition-scoped**. Self-loops (`source == target`) are forbidden.

| `relation_type` | Direction (`source -> target`) | Evidence Requirement & Guardrail |
|---|---|---|
| `uses` | `Method/Paper/Researcher -> Material/Method/Dataset` | Must be explicitly stated as used in the study (not merely mentioned in Related Work). |
| `evaluates_on` | `Method -> Task/Dataset` | Direct experimental evaluation reported in the paper. |
| `measured_by` | `Task/Method/Finding -> Metric` | Explicit metric used to quantify performance or physical property. |
| `reports` | `Method/Material/Researcher -> Finding` | Binds a concrete empirical result to the method/material that produced it. |
| `under_condition` | `Finding/Method -> Condition` | Captures experimental setup, sample size, temperature, dosage, or dataset split required for the claim to hold. |
| `compares` | `Method/Material/Finding -> Method/Material/Finding` | Explicit comparative evaluation or side-by-side discussion; record whether comparison is intra-paper or cross-paper. |
| `outperforms` | `Method/Material -> Method/Material` | **Strict Guard**: ONLY allowed when the paper explicitly reports superior performance on a specified `Metric` under a stated `Condition`. NEVER infer cross-paper `outperforms` by comparing unaligned numbers from two different papers under different conditions! |
| `supports` | `Finding -> Finding` | Cross-paper or intra-paper corroboration where conditions are compatible; state compatibility caveats explicitly. |
| `contradicts` | `Finding -> Finding` | Explicit conflict in direction, magnitude, or conclusion (either within one paper or across two papers); never silently resolve or average away conflicts. |
| `cites_as_prior_work` | `Method/Finding/Researcher -> Method/Finding/Researcher` | Clearly separates literature-review / background statements from the authors' own experimental results. |

### Required Edge Fields
```json
{
  "id": "rel_001",
  "source": "ent_001",
  "target": "ent_002",
  "relation_type": "uses",
  "direction": "directed",
  "condition": "Explicit condition string or 'not_reported_in_source'",
  "attribution": "author_claim | cited_prior_work | cross_paper_synthesis",
  "evidence_strength": "direct_experimental | direct_textual | cited_secondary | cross_paper_aligned",
  "weight": 1.0,
  "description": "Concise explanation of the relation grounded strictly in evidence.",
  "evidence": [
    {
      "source_id": "primary",
      "paragraph_id": "p-004",
      "locator_type": "jats_paragraph_id",
      "quote": "exact verbatim short quote"
    }
  ]
}
```
> **Weight Invariant** (adopted from LightRAG `utils_graph.py:validate_relation_weight`): `weight` MUST be a finite positive number `>= len(unique (source_id, paragraph_id) evidence anchors)`.

---

## 3. Cross-Paper Alignment & Anti-False-Merge Decision Matrix

Every cross-paper alignment candidate MUST be recorded in `alignment_decisions[]` with one of four statuses: `merged`, `do_not_merge`, `conflict_kept_separate`, or `same_paper_duplicate_format`.

| Case Pattern | Decision | Required Rationale & Handling |
|---|---|---|
| Exact same well-defined standardized concept/metric/algorithm family across two independent papers (e.g., `Area Under the ROC Curve` and `AUROC` defined identically) | `merged` (as `cross_paper_concept`) | Cite both papers' `(source_id, paragraph_id, quote)` defining the concept; preserve all paper-specific aliases and keep paper-specific instances/results as separate child/finding nodes. |
| Same generic method/material term across papers, but different physical samples, preparations, model instances, parameters, or cohorts (e.g., `Control group`, `Catalyst A`, `ResNet-50`, `Polymer membrane`, `Patient cohort`) | `do_not_merge` | **MANDATORY**: Same generic term does NOT imply same physical specimen, model checkpoint, dataset split, or experimental condition. Keep distinct nodes (e.g., `Catalyst A (primary)` vs `Catalyst A (secondary)`) and record why merging is invalid. |
| Acronym homonym or domain-shift collision (e.g., `DFT` = Density Functional Theory vs Discrete Fourier Transform; `MS` = Mass Spectrometry vs Multiple Sclerosis) | `conflict_kept_separate` | Keep separate nodes with disambiguated names; document exact contextual evidence from each paper. |
| Two papers report incompatible numerical values or opposite directions for a nominally related phenomenon | `conflict_kept_separate` + `contradicts` edge | Keep both `Finding` nodes with their respective `Condition` nodes; add a `contradicts` (or `compares`) edge explicitly noting condition differences or unresolved conflict. NEVER collapse into one averaged/merged claim. |
| Same paper supplied in multiple file formats (e.g., `secondary-material.json` and `secondary-publisher.xml`, or `material.json` index repeating `primary-material.json`) | `same_paper_duplicate_format` | **NOT cross-paper evidence!** Deduplicate by manifest DOI/hash/source_id; use `secondary-publisher.xml` strictly to verify linearized formulas/subscripts/superscripts in `secondary-material.json`. |

---

## 4. Dual-Paper Provenance & JATS Anchoring Rules (`输入修订`)

1. **Metadata Isolation**:
   - Inspect `corpus-manifest.json` first. Map every `source_id` to its own `doi`, `title`, `authors`, `license`, and `source_hash`.
   - Root-level `doi`, `title`, `authors` in `case.json` or `material.json` belong **ONLY to the primary paper**. NEVER copy them onto the secondary paper!
2. **JATS Paragraph ID Anchoring (Zero Fabricated Page Numbers)**:
   - When the corpus provides JATS `paragraph_id` locators (and no real PDF page stream), every evidence record MUST use `"locator_type": "jats_paragraph_id"` and the exact `paragraph_id` from the JSON/XML input.
   - **FORBIDDEN**: Never emit `"page": 1`, `"Page 1"`, `"第1页"`, or `"locator_type": "pdf_page"` for JATS-only packages.
3. **Linearized Formulas & Missing Modalities**:
   - Inline formulas, subscripts, and superscripts in JSON paragraphs may be linearized; cross-check `secondary-publisher.xml` (JATS `<tex-math>`, `<sub>`, `<sup>`, `<inline-formula>`) whenever a formula or unit looks ambiguous.
   - No figure pixel data, supplementary files, or raw clinical/experimental tables are provided unless explicitly present in `/input`; **NEVER infer or fabricate numbers** from referenced figures or unavailable supplements—mark them as `not_reported_in_provided_text` in `uncertainty`.

---

## 5. Incremental Update Protocol (`merge-update`)

When a new paper (e.g., Paper 2 or Paper 3) is added to an existing graph:
1. **Immutable IDs**: Existing canonical node IDs (`ent_001`, ...) and edge IDs (`rel_001`, ...) MUST remain unchanged.
2. **Append-Only Provenance**: Merging a verified alias appends the new paper's `evidence[]` and `aliases[]` without deleting or truncating prior paper provenance.
3. **Explicit Change Log**: Every update emits structured entries in `change_records[]` with `action` in `{"node_added", "node_merged", "node_kept_separate_conflict", "edge_added", "edge_evidence_appended", "conflict_edge_added"}`, target IDs, and justification.
