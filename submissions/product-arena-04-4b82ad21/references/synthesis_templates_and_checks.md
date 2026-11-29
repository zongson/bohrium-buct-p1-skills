# CARS Blueprint, Taxonomy Matrix, Boundary Schema & 7-Gate Checks (`writing-intro-related-work`)

## 1. Four-Move CARS Evidence Chain
1. **Move 1 — Technical Background (立得住)**: Open directly with the concrete scientific bottleneck, physical/computational constraints, and verified literature lineage — zero hollow clichés.
2. **Move 2 — Taxonomy-Grouped Related Work (分得清)**: Cluster prior studies along 2–4 explicit comparative axes (Problem Formulation / Method Paradigm / Dataset & Evaluation). Split any group exceeding 5 papers along an orthogonal sub-axis (STORM `ExpandNode` principle). Synthesize trade-offs and limitations within each paragraph (*"Whereas paradigm A achieves ..., it assumes ..., leaving ... unresolved"*); never emit ≥3 consecutive chronological per-paper sentences.
3. **Move 3 — Deductive Research Gap with Explicit Boundary (说得实)**: Derive every gap from ≥1 verified limitation or conflict in the corpus (`gap_to_evidence`), distinguish cited facts from author synthesis, and attach an explicit applicability `boundary`. Never claim *"no prior work exists"* without proof.
4. **Move 4 — Verifiable Contributions with Explicit Boundary (对得上)**: 3–4 crisp bullets, each mapped 1-to-1 to concrete manuscript anchors (`Section`, `Eq.`, `Table`, `Fig.`, `Exp`) from author materials AND bounded by an explicit `boundary` stating scope limits.

## 2. Traceability Schema (`evidence_traceability.json`)

```json
{
  "taxonomy_groups": [
    {
      "group_id": "G1",
      "axis": "Method Paradigm",
      "label": "Classical Force-Field Surrogates",
      "citations": ["chen2022"],
      "shared_strength": "Linear O(N) scaling across >1,000 atoms.",
      "shared_limitation": "Omits electronic polarization at charged interfaces."
    }
  ],
  "gap_to_evidence": [
    {
      "gap_id": "GAP1",
      "statement": "Existing potentials trade off O(N) scaling against explicit constant-potential electronic polarization.",
      "limitation_citations": ["chen2022", "wang2023"],
      "basis_type": "shared_limitation",
      "boundary": "Scoped to aqueous metal-electrolyte interfaces at 300 K under 0-1.5 V SHE."
    }
  ],
  "contributions": [
    {
      "contrib_id": "C1",
      "statement": "We formulate a charge-equilibrated equivariant potential validated on 600-atom slabs.",
      "addresses_gap": "GAP1",
      "author_evidence_anchors": ["Section 3.1", "Table 1", "Fig. 2"],
      "boundary": "Validated on non-reactive double-layer capacitances; reactive electron transfer is out of scope."
    }
  ]
}
```

> Note: `intro_rw_auditor.py` accepts `gap_to_evidence` (preferred) as well as legacy `research_gaps`, and enforces non-empty `boundary` on EVERY gap and EVERY contribution.

## 3. Automated 7-Gate Blacklists & Failure Rules

- **Gate 1 — Banned EN Clichés**: `"With the rapid development"`, `"In recent years, ... has attracted/gained/received"`, `"plays a crucial/pivotal/vital/important role"`, `"has witnessed rapid"`, `"has become a hot topic"`.
- **Gate 1 — Banned ZH Clichés**: `"随着……快速发展/迅猛发展/蓬勃发展"`, `"近年来，……受到了广泛关注/引起了广泛关注/成为研究热点"`, `"在当今社会"`, `"扮演着至关重要的角色"`.
- **Gate 2 — Chronological Laundry List**: ≥3 consecutive sentences beginning with `"In 20XX,"`, `"Author (20XX) proposed/introduced..."`, `"20XX年，……提出"`, or `"作者等（20XX）提出"` without comparative synthesis cues.
- **Gate 3 — Citation Registry Whitelist**: Every `[n]`, `\cite{...}`, `[@key]`, and `(Author, Year)` / `Author et al. (Year)` must resolve against `corpus_matrix.json`.
- **Gate 4 & 5 — Mandatory `boundary` & Anchors**: Hard `ERROR` on orphan gaps, missing gap `boundary`, unanchored contributions, missing contribution `boundary`, or unverified `"no prior work exists"`.
- **Gate 6 — Unfinished Markers**: Hard `ERROR` on `TODO`, `TBD`, `XXX`, `FIXME`, `[insert`, `待补充`, `待完善`.
- **Gate 7 — Contract Check + Fail-Closed**: Any hard error deletes stale `--final-out` and writes diagnostic `<final-out>.review.md` only (exit code `1`).
