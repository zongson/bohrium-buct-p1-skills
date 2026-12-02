# Concise KG Ontology & Cross-Paper Alignment Rules

## 1. Entity Types
- `researcher`: Authors, cited investigators, research groups (keep provenance of whether author of current paper or cited).
- `material`: Chemical compounds, catalysts, biological samples, cell lines, datasets, corpora.
- `method`: Algorithms, models, assays, experimental protocols, analytical instruments.
- `task`: Scientific problems, clinical endpoints, prediction/synthesis objectives.
- `metric`: Quantitative evaluation measures (e.g., RMSE, AUC, yield %, p-value, IC50).
- `finding`: Concrete empirical conclusions, quantitative outcomes, or mechanistic claims (always scoped to paper & condition).

## 2. Controlled Relation Types (Directed)
- `uses` / `applied_to`: Method or material applied to a task or sample.
- `evaluates_on`: Method evaluated on a dataset/benchmark/cohort.
- `measured_by`: Performance or property quantified by a metric (store numerical value + unit + condition).
- `compares_with` / `outperforms` / `underperforms`: Comparative result (require explicit baseline, metric, and condition).
- `supports` / `contradicts`: Epistemic relation between findings or between current paper and cited literature.
- `causes` / `correlates_with`: Distinguish causal experimental manipulation from observational correlation.
- `derived_from` / `variant_of`: Model/material lineage across papers.

## 3. Attribution & Evidence Strength
- `attribution`:
  - `author_claim`: Direct experiment, analysis, or conclusion by the paper's own authors.
  - `cited_work`: Claim attributed to a cited reference in introduction/related work/discussion.
- `evidence_strength`:
  - `direct_experimental`: Directly measured or proved in the paper's own results.
  - `observational`: Reported association without controlled causal intervention.
  - `cited_secondary`: Reported only via citation to another publication.
  - `speculative`: Hypothesis, future work, or hedged speculation ("may", "might", "could suggest").

## 4. Cross-Paper Merge vs. Non-Merge Matrix
| Scenario | Action | Required Record |
|---|---|---|
| Exact same concept/method/chemical entity across Paper 1 & Paper 2 (e.g., `BERT` / `Bidirectional Encoder Representations from Transformers`) | **MERGE** conceptual node | `merge_rationale` + mentions from both distinct `source_id`s |
| Same generic method/material name used with different samples, datasets, parameters, or physical batches | **DO NOT MERGE** experimental instances or findings | Keep conceptual link optional, but keep condition-scoped results separate + add `non_merges` entry |
| Acronym collision (same abbreviation, different expansions across papers) | **DO NOT MERGE** | Separate nodes + `non_merges` conflict entry |
| Same paper appearing in multiple files (`material.json` + `primary-material.json` + `.xml`) | **SINGLE SOURCE** (not cross-paper) | Deduplicate under one `source_id`; never claim cross-paper corroboration |
| Contradictory numerical or directional findings across papers | **PRESERVE BOTH** | Link via `contradicts` edge with each paper's exact conditions and quotes |
