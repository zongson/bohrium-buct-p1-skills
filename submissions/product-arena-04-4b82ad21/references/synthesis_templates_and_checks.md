# Three-Table Backbone, Direct-on-Output Aliases & 2-Tier Audit Spec (`writing-intro-related-work` v5.0)

## 1. The Three-Table Evidence Backbone (High-Gain Structure)

Every Introduction & Related Work deliverable should anchor its narrative in three crisp, mutually traceable tables. V5 `build-matrix` writes these column-structured tables directly to `corpus_matrix.md` (or `--out-md`); its `TODO` cells are work prompts, not prepared answers, and must be resolved from the supplied sources before final auditing.

### Table 1: Multi-Dimensional Related Work Comparison Matrix
| Theme / Method Route | Representative Works | Problem / Core Assumption | Data / Evaluation | Strength / Trade-off | Concrete Limitation | Evidence Source |
|---|---|---|---|---|---|---|
| e.g., Classical Force Fields | `[@chen2022]` | Fixed atomic point charges | >1,000-atom interface benchmark | O(N) scaling; omits electronic response | Omits interfacial electronic polarization under applied potential | `refs.bib` |
| e.g., Direct Ab Initio DFT | `[@wang2023]` | Explicit Kohn-Sham electron density | Small reference cells | High electronic fidelity; prohibitive scaling | O(N^3) scaling restricts cells to <200 atoms | `refs.bib` |
| e.g., Equivariant MLIPs | `[@zhao2024]` | Short-range local environments | Fixed-potential benchmark | Near-DFT accuracy at linear cost | Benchmarks omit explicit constant-potential control | `notes.md` |

### Table 2: Evidence-Derived Research Gap Table
| Gap ID | Cited Limitation Evidence | Evidence Citations | Derived Gap (Author Synthesis) | Applicability Boundary | Why Unresolved / Verification |
|---|---|---|---|---|---|
| GAP1 | Classical models omit polarization; direct DFT has prohibitive scaling; MLIP benchmarks omit constant-potential control | `[@chen2022; @wang2023; @zhao2024]` | Within this cited corpus, joint polarization fidelity and large-scale constant-potential evaluation remain unaddressed | Aqueous metal-electrolyte interfaces at 300 K under 0–1.5 V SHE | Verify that no cited work already evaluates the combined setting; do not generalize to all prior work |

### Table 3: 1-to-1 Contribution-to-Manuscript Anchor Matrix
| Contribution ID | Actual Method / Result Claim (Author Work Only) | Manuscript Section / Method Anchor | Figure / Table / Experiment Anchor | Scope Boundary | Verification |
|---|---|---|---|---|---|
| C1 | Formulate a charge-equilibrated equivariant potential for electrified slabs | Section 3.1, Eq. (4) | Table 1, Fig. 2, Exp. 2 | Validated on non-reactive Pt(111)/water double-layer capacitance; reactive electron transfer is out of scope | Confirm each claim against the cited author anchor; no external result transfer |

---

## 2. Four-Move CARS Narrative Flow (Synced with the 3 Tables)

1. **Move 1 — Technical Framing**: Open directly with the domain bottleneck and quantitative constraints (avoid generic clichés like *"With the rapid development..."* / *"随着……快速发展"*).
2. **Move 2 — Comparative Related Work**: Organize prose by the axes in **Table 1** (2–4 axes; sub-split any bucket >5 papers along an orthogonal dimension). Synthesize trade-offs within every paragraph (*"Whereas paradigm A ..., paradigm B ..."*).
3. **Move 3 — Deductive Research Gap**: Derive each gap in **Table 2** from ≥1 cited limitation/conflict in `citation_registry`, separating cited facts from author synthesis and stating explicit applicability boundaries.
4. **Move 4 — Verifiable Contributions**: List 3–4 crisp bullets mirroring **Table 3**, each bound 1-to-1 to concrete anchors in author materials (`Section`, `Eq.`, `Table`, `Fig.`, `Exp`) plus an explicit `Scope Boundary`.

---

## 3. Direct-on-Output Key Aliases (`result.json` or Optional `evidence_traceability.json`)

`intro_rw_auditor.py audit` reads traceability tables directly from `--result /app/output/result.json` (at top-level OR nested under `traceability` / `evidence_traceability`), or from `--traceability` when provided:

| Concept | Accepted List/Field Aliases |
|---|---|
| Related Work Groups | `taxonomy_groups`, `related_work_matrix`, `comparison_matrix`, `themes`, `taxonomy`, `related_work_themes` |
| Group Citations | `citations`, `representative_works`, `works`, `papers`, `sources`, `refs` |
| Research Gaps | `gap_to_evidence`, `research_gaps`, `gaps`, `identified_gaps`, `gap_matrix`, `gap_table` |
| Gap Supporting Citations | `limitation_citations`, `evidence_citations`, `supporting_citations`, `cited_limitations`, `derived_from`, `citations`, `sources`, `refs` |
| Contributions | `contributions`, `contribution_matrix`, `contribution_to_evidence`, `contribution_anchors`, `core_contributions`, `contribution_table` |
| Contribution Anchors | `author_evidence_anchors`, `manuscript_anchors`, `anchors`, `evidence_anchors`, `manuscript_evidence`, `sections`, `manuscript_anchor` (list or comma/semicolon string) |
| Explicit Boundary | `boundary`, `scope_boundary`, `applicability_scope`, `applicability_boundary`, `scope_limit`, `limitations_boundary` |

---

## 4. Strict 2-Tier Audit Rules (`HARD_ERROR` vs `ADVISORY_WARN`)

- **`HARD_ERROR` (blocks clean pass, exit code `1`, writes `.review.md` only & deletes stale `--final-out`)**:
  - **Gate 3**: Any `[n]`, `\cite{...}`, `[@key]`, or `(Author, Year)` / `Author (Year)` not registered in `corpus_matrix.json`.
  - **Gate 4**: Empty gap list, gap with 0 verified citations, or gap citing unregistered source(s).
  - **Gate 5**: Empty contribution list or contribution missing concrete non-placeholder manuscript anchors.
  - **Gate 6**: Unfinished markers (`TODO`, `TBD`, `XXX`, `FIXME`, `[insert`, `待补充`, `待完善`, `[引用待补]`).
  - **Gate 7**: Harbor `output_contract` or `case_id` mismatch.
- **`ADVISORY_WARN` (reported prominently for refinement; NEVER blocks pass or deletes `--final-out`, exit code `0`)**:
  - **Gate 1**: EN/ZH cliché opener hint.
  - **Gate 2**: ≥3 consecutive chronological/paper-led sentences hint.
  - **Gate 4/5**: Missing explicit `boundary` wording hint; overclaim phrasing hint (`no prior work exists`, `universally outperforms`, etc.).
  - **Gate 6**: Fewer than 2 taxonomy groups, or bucket >5 papers sub-split suggestion.
