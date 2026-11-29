# Nanopublication Schema, Controlled Ontology Vocabulary & Quality Rubrics (v3.0)

This reference defines the normative data contract, controlled ontology predicate vocabulary (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`), strict curator/author isolation rules, 4-named-graph TriG invariants, and partial-isolation validation rules used by `reading-nanopublication` v3.0 and `scripts/nanopub_toolkit.py`.

---

## 1. Four-Named-Graph Nanopublication Invariants (W3C / `nanopub-py` Standard)

Every Nanopublication MUST consist of **exactly four non-empty, pairwise-distinct named graphs** emitted in canonical order (`Head` -> `assertion` -> `provenance` -> `pubinfo`):

| Graph | Graph URI Suffix | Structural Invariant | Strict Role Isolation |
|---|---|---|---|
| **1. Head** | `#Head` | Declares `<base> a np:Nanopublication` and links `np:hasAssertion`, `np:hasProvenance`, `np:hasPublicationInfo`. | Structural index only. |
| **2. Assertion** | `#assertion` | Encodes **one atomic, falsifiable claim** as `hycl:Statement` (`rdfs:label`, `sci:polarity`, `sci:conditions`) AND a structured ontology triple (`#subject <predicate_curie> #object`). | Scientific claim content only. |
| **3. Provenance** | `#provenance` | Anchored on `<base#assertion>` via `prov:wasDerivedFrom`, `dct:source`, `dct:creator` (paper authors), `sci:evidenceType`, `sci:evidenceTier`, `sci:evidenceQuote`, `sci:evidenceLocator`. | **Paper authors & source evidence ONLY** (NEVER curator/agent `pav:createdBy`). |
| **4. Publication Info** | `#pubinfo` | Anchored on `<base>` via `dct:created`, `pav:createdBy` (curator/agent identity), `npx:hasContentHash`. | **Curator / Nanopub metadata ONLY** (NEVER paper authors or paper DOI as creator). |

> **Isolation Enforcement**: If `curator` matches any name/ORCID in `provenance.authors` (without explicit `self_curated_by_author: true`), `nanopub_toolkit.py` fires `ERROR: curator_author_conflation`. If curator keys appear inside `provenance` or paper-author keys appear inside `pubinfo`, it fires `ERROR: provenance_pubinfo_role_leak`.

---

## 2. Nanopublication Bundle Schema (JSON)

### 2.1 Top-Level Bundle Fields
- `case_id` (string): Exact `case_id` from `/input/case.json`.
- `curator` (string, recommended): Curator/agent URI or identifier written exclusively to `:pubinfo` (`pav:createdBy`), e.g., `"urn:agent:reading-nanopublication-skill"` or an independent curator ORCID URI.
- `nanopublications` (array[object]): List of atomic Nanopublication objects.

### 2.2 Per-Claim Object (`nanopublications[i]`)
- `id` (or `nanopub_id`, string): Stable local ID (`np_001`, ...).
- `assertion` (object):
  - `statement` (string, required): Single, self-contained, atomic falsifiable proposition (<= 280 chars, single sentence, no unsplit compound connectors).
  - `subject` (string or `{label, type, identifier}`, required): Acting entity, intervention, catalyst, variable, or model.
  - `predicate` (string, required): Controlled key from Section 3 OR direct CURIE with prefix `ro:`, `biolink:`, `cito:`, `sio:`, or `schema:`.
  - `object` (string or `{label, type, identifier}`, required): Affected entity, outcome, metric, or comparator.
  - `polarity` (string, required): `"positive"` | `"negative"` | `"neutral"` | `"no_effect"`.
  - `conditions` (string or array[string], required): Experimental/contextual qualifiers (temperature, concentration, species, dataset, sample size `n`). Use `"unspecified_in_source"` / `["unspecified_in_source"]` only when truly absent in source.
- `evidence` (object):
  - `evidence_type` (string, required):
    - Core 3-tier: `direct_evidence` | `inferred_from_data` | `cited_background`
    - Granular aliases (auto-mapped to core tier in TriG/JSON-LD): `direct_experimental`, `observational`, `computational_simulation` (-> `direct_evidence`); `theoretical_derivation`, `indirect_inference` (-> `inferred_from_data`); `cited_prior_work` (-> `cited_background`).
  - `quote` (string, required): Verbatim minimum sufficient quote copied directly from source text (must pass grounding check when `--source` is supplied).
  - `locator` (object or string, required): Concrete source coordinates (`page`, `section`, `paragraph`, `table`/`figure`).
- `provenance` (object):
  - `doi` / `paper_id` / `source_title` / `title` / `identifiers` (at least one required; use `"not_reported"` for unavailable DOIs — never fabricate).
  - `authors` (array[string]): Paper authors from source (or `["not_reported"]`).
  - `year` (int | string): Publication year from source (or `"not_reported"`).
- `pubinfo` (object, optional): `created_at` (ISO-8601), `created_by` / `curator` (curator override, strictly distinct from paper authors).

---

## 3. Controlled Ontology Predicate Vocabulary (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`)

All short predicate keys below compile deterministically to declared ontology CURIEs in TriG & JSON-LD. Direct CURIEs using any of the 5 allowed prefixes (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`) are also accepted.

| Category | Controlled Short Key | Compiled Ontology CURIE |
|---|---|---|
| **Causal / Directional** | `increases` | `ro:RO_0002213` |
| | `decreases` | `ro:RO_0002212` |
| | `causes` | `ro:RO_0002410` |
| | `activates` | `ro:RO_0002406` |
| | `inhibits`, `suppresses` | `ro:RO_0002408` |
| | `regulates` | `ro:RO_0002211` |
| | `induces` | `ro:RO_0002506` |
| | `prevents` | `ro:RO_0002559` |
| | `catalyzes` | `ro:RO_0002327` |
| | `affects` | `ro:RO_0002566` |
| | `has_no_significant_effect_on` | `biolink:does_not_affect` |
| | `improves` | `biolink:ameliorates` |
| | `degrades` | `biolink:exacerbates` |
| | `requires_condition`, `depends_on` | `ro:RO_0002502` |
| **Molecular / Physical** | `binds_to` | `ro:RO_0002436` |
| | `interacts_with` | `ro:RO_0002434` |
| | `converts_to` | `ro:RO_0002234` |
| | `composed_of` | `ro:BFO_0000051` |
| | `located_in` | `ro:RO_0001025` |
| | `expresses` | `ro:RO_0002292` |
| **Statistical / Associative** | `correlates_with` | `sio:SIO_001403` |
| | `positively_correlates_with` | `sio:SIO_001404` |
| | `negatively_correlates_with` | `sio:SIO_001405` |
| | `associated_with` | `biolink:associated_with` |
| | `predicts` | `biolink:biomarker_for` |
| | `measures` | `sio:SIO_000215` |
| **Comparative / Discourse** | `outperforms` | `biolink:has_superior_performance_to` |
| | `underperforms` | `biolink:has_inferior_performance_to` |
| | `comparable_to` | `schema:isSimilarTo` |
| | `differs_from` | `sio:SIO_000735` |
| | `supports` | `cito:supports` |
| | `contradicts` | `cito:disagreesWith` |
| | `refutes` | `cito:refutes` |
| **Property / Clinical / General** | `has_property` | `sio:SIO_000008` |
| | `treats` | `biolink:treats` |
| | `related_to` | `biolink:related_to` |

---

## 4. Atomicity & Fault-Tolerant Partial-Isolation Rules

1. **Compound-Sentence Guard**: Statements containing semicolons (`;`), multiple sentences, contrast/additive connectors (`whereas`, `while`, `moreover`, `furthermore`, `respectively`, `however`, `同时`, `而且`, `然而`, `分别`), or coordinated finite verb clauses (`X increases A and decreases B`) trigger `compound_assertion_split_recommended` — split into separate atomic claims.
2. **Partial-Isolation Guarantee**: During `export --source <file>`, any claim failing quote grounding, controlled predicate validation, or curator/author isolation is isolated into `rejected_claims[]` with exact failure reasons while every valid claim still compiles cleanly into syntax-audited TriG & JSON-LD (`status: "partial"`).
3. **TriG Syntax & Prefix Completeness (`audit-trig`)**: Every exported `.trig` file is deterministically verified for balanced `{}` braces, 4 non-empty named graphs per Nanopublication, declared `@prefix` for every CURIE, valid IRI/literal escaping, and optional `rdflib` parse verification.
