# Reusable Literature KG Query Templates

Always execute at least **3 distinct queries** over the constructed graph and include both supporting evidence (`source_id`, `location`, `quote`) and explicit `undetermined_or_unanswerable` bounds.

## Template Q1: Cross-Paper Concept Bridge Query
- **Question pattern**: Which methods, materials, or tasks appear across both Paper 1 and Paper 2, and where do their experimental conditions diverge?
- **Graph operation**: Select nodes with `len(distinct_source_ids) >= 2`, expand 1-hop incident edges grouped by `source_id`, and cross-reference `non_merges` to confirm whether experimental results remain unmerged.
- **Undetermined boundary**: Explicitly note whether cross-paper direct comparability is unestablished due to differing datasets, protocols, or unreported hyperparameters.

## Template Q2: Evidence-Filtered Method-to-Metric Chain (Multi-Hop)
- **Question pattern**: For a given task or method, what quantitative metrics are reported via `direct_experimental` `author_claim` edges (excluding `cited_work` and `speculative` edges)?
- **Graph operation**: Traverse `method -> applied_to -> task` and `method -> measured_by -> metric` filtered by `attribution == "author_claim"` and `evidence_strength == "direct_experimental"`.
- **Undetermined boundary**: List metrics or baselines mentioned in cited background but not directly measured in the paper's own experiments.

## Template Q3: Conflict, Limitation & Negative-Evidence Query
- **Question pattern**: What claims conflict across or within papers, or what causal/comparative relations cannot be determined from the provided texts?
- **Graph operation**: Retrieve all `contradicts` edges, `non_merges` entries, and candidate pairs lacking direct connecting edges (`no_direct_evidence`).
- **Undetermined boundary**: Explicitly state what missing data (e.g., raw supplementary tables, unprovided figures, unreported sample sizes) prevents resolution.
