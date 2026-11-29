# Reading-14: Scientific Nanopublication Builder (`reading-nanopublication` v3.0)

> **Harbor Skill Submission (`product-arena-09-0e8befd4`)** — Zero-dependency atomic claim validator, strict curator/author provenance isolator, fault-tolerant partial-isolation 4-named-graph RDF TriG & JSON-LD compiler, and TriG syntax/prefix auditor.

## 1. Overview & Open-Source Synthesis (v3.0)

| Inspiration Source | Engineering Pattern Adopted & Upgraded in v3.0 |
|---|---|
| **`Nanopublication/nanopub-py`** | Canonical 4-named-graph topology (`Head`, `assertion`, `provenance` anchored on `:assertion`, `pubinfo` anchored on base NP URI), deterministic TriG graph ordering, `hycl:Statement` claim modeling, and SHA-256 content-addressed Trusty-style hashes (`RA...`) — re-engineered with zero external runtime dependencies. |
| **`retospect/precis-mcp`** | Strict provenance attribution hygiene (separating curator/agent metadata in `:pubinfo` from source publication authors/DOI in `:provenance`) and verbatim minimum-sufficient evidence quote grounding. |
| **`fractastical/delphi`** | Controlled ontology predicate mapping (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`), compound-clause atomicity auditing, polarity/condition scoping, and fault-tolerant per-claim isolation (`rejected_claims[]`). |

## 2. Core v3.0 Capabilities

1. **Strict Curator vs Paper-Author Isolation**: Routes top-level `curator` / `created_by` exclusively to `:pubinfo` (`pav:createdBy`), strictly separated from paper authors (`dct:creator`) and paper source DOI/ID (`prov:wasDerivedFrom`, `dct:source`) in `:provenance`. Fires `ERROR: curator_author_conflation` or `ERROR: provenance_pubinfo_role_leak` whenever roles are mixed.
2. **Fault-Tolerant Partial-Isolation Export (`validate` + `export`)**: Evaluates every claim independently against source text and schema rules; isolates failing/ungrounded claims into `rejected_claims[]` with exact reasons while STILL compiling all valid claims cleanly into valid 4-named-graph **TriG** and **JSON-LD 1.1** (`status: "partial"`). One bad quote never crashes the whole build.
3. **Compound-Sentence Atomicity & Controlled Ontology Predicate Guard**: Flags multi-clause compound assertions (`and ... whereas ...`, semicolons, coordinated finite verbs, multi-sentence dumps) and enforces controlled ontology predicates (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`), explicit `evidence_type` (`direct_evidence` | `inferred_from_data` | `cited_background` + granular experimental sub-types), and `conditions` qualifiers.
4. **TriG Syntax & Prefix Completeness Auditor (`audit-trig`)**: Lexer-aware auditor verifying balanced `{}` braces, 4 non-empty named graphs per Nanopublication, declared `@prefix` for every CURIE used, valid IRI/literal escaping, and optional `rdflib` parse round-trip verification.
5. **Harbor Contract Gate (`verify_contract.py`)**: Recursively validates `/app/output/result.json` against `/input/case.json`'s `output_contract` and exact `case_id` value/type.

## 3. Directory Structure

```text
product-arena-09-0e8befd4/
├── SKILL.md                                  # Harbor Agent SOP & contract-first workflow
├── README.md                                 # v3.0 architecture, ecology & usage guide
├── scripts/
│   ├── nanopub_toolkit.py                    # V3 validate / export / audit-trig engine
│   └── verify_contract.py                    # Recursive Harbor output_contract verifier
├── references/
│   ├── field_checklist.md                    # High-signal edge-case checklist
│   └── nanopub_schema_and_vocab.md           # 4-graph spec, ontology vocab & atomicity rubric
└── examples/
    └── minimal_example.md                    # Synthetic walkthrough (示例 — 非正式评测答案)
```

## 4. Quickstart & Independent Verification

Requires Python 3.10+ standard library only (zero external pip installs; optional `rdflib` / PDF extractors auto-detected when available).

```bash
# Run built-in adversarial unit self-tests (zero bytecode pollution)
python3 -B scripts/nanopub_toolkit.py --self-test
python3 -B scripts/verify_contract.py --self-test

# Inspect CLI help
python3 -B scripts/nanopub_toolkit.py --help
```

## 5. Metadata

- **Skill Name**: `reading-nanopublication`
- **Challenge ID**: `product-arena-09-0e8befd4` (阅读14｜Nanopublication)
- **Version**: `3.0.0`
- **Runtime Dependencies**: Python 3 standard library (`json`, `re`, `hashlib`, `base64`, `datetime`, `argparse`, `pathlib`)
- **Compatibility**: Offline / pinned Harbor DeepSeek Harness containers
