# Reading-14: Scientific Nanopublication Builder (`reading-nanopublication` v5.0)

> **Harbor Skill Submission (`product-arena-09-0e8befd4`)** — Zero-dependency atomic claim validator, strict curator/author provenance isolator, hyphen/Greek-resilient quote grounder, 1-command fault-tolerant 4-named-graph RDF TriG & JSON-LD compiler, and TriG syntax/prefix auditor.

## 1. Overview & V5 Upgrades

| Inspiration Source | Engineering Pattern Adopted & Upgraded in v5.0 |
|---|---|
| **`Nanopublication/nanopub-py`** | Canonical 4-named-graph topology (`Head`, `assertion`, `provenance` anchored on `:assertion`, `pubinfo` anchored on base NP URI), `hycl:Statement` claim modeling, and SHA-256 content-addressed Trusty-style hashes (`RA...`) — zero external runtime dependencies. |
| **`retospect/precis-mcp`** | Strict provenance attribution hygiene (separating curator/agent `pav:createdBy` in `:pubinfo` from paper authors `dct:creator` and DOI `prov:wasDerivedFrom` in `:provenance`) and minimum-sufficient evidence quote grounding. |
| **`fractastical/delphi`** | Controlled ontology predicate mapping (`ro:`, `biolink:`, `cito:`, `sio:`, `schema:`), 2-tier severity auditing, and fault-tolerant per-claim isolation (`rejected_claims[]`). |

## 2. Core v5.0 Capabilities

1. **Direct-on-Output 1-Command `export` (alias `build`)**: Reads claims directly from `/app/output/result.json` (or `/app/work/claims.json`) under `nanopublications`, `claims`, `assertions`, or nested `result`/`data`, and chains validation + fault-tolerant partial-isolation (`rejected_claims[]`) + 4-named-graph **TriG** generation + **JSON-LD 1.1** generation + automatic **`audit-trig`** syntax/prefix verification in ONE invocation.
2. **Whitespace / Hyphenation / Linearized-Math Resilient Quote Grounding**: Automatically repairs PDF/JATS line-end hyphenation (`photo-\ncatalyst` → `photocatalyst`), normalizes Unicode dashes/quotes, Greek letters (`α↔alpha`, `β↔beta`, `μ↔mu`), subscripts/superscripts (`CO₂↔CO2`, `cm⁻²↔cm^-2`), and whitespace, with a `>= 80%` normalized token overlap fallback. Valid JATS/PDF quotes are never wrongly rejected, while fabricated quotes (`< 80%`) are cleanly isolated into `rejected_claims[]`. Also supports `--source` pointing to either a single file or the `/input` directory (handling `.json`, `.xml`, `.md`, `.txt`, `.pdf`).
3. **2-Tier Severity Model**:
   - **`WARNING` (never crashes export)**: `compound_assertion_warning`, missing optional `conditions`, duplicate semantic hash, polarity contradiction notice.
   - **`ERROR` / Isolated into `rejected_claims[]`**: `curator_author_conflation`, `provenance_pubinfo_role_leak`, `uncontrolled_predicate`, `evidence_quote_grounding_failed`, missing core fields, or broken TriG syntax/prefixes.
4. **Strict Curator vs Paper-Author Isolation**: Top-level `curator` / `created_by` goes exclusively into `:pubinfo` (`pav:createdBy`), strictly isolated from paper authors (`dct:creator`) and source DOI/ID (`prov:wasDerivedFrom` / `dct:source`) in `:provenance`.
5. **Harbor Contract Gate (`verify_contract.py`)**: Recursively validates `/app/output/result.json` against `/input/case.json`'s `output_contract` and exact `case_id` value/type.
6. **V5 numeric grounding + dual named-graph audits**: Fuzzy quote fallback now requires numeric-token conservation; structured condition mappings are preserved. JSON-LD is emitted as real `Head`/`assertion`/`provenance`/`pubinfo` named graphs (`@id` + `@graph`) and audited together with TriG for graph anchors, distinctness, `xsd:dateTime` and role leakage. Item-level failures still permit valid exports; global contract/serialization failures return rc=1.

## 3. Directory Structure

```text
product-arena-09-0e8befd4/
├── SKILL.md                                  # Harbor Agent SOP (V5 ultra-clean 3-step direct workflow)
├── README.md                                 # v5.0 architecture, upgrades & usage guide
├── scripts/
│   ├── nanopub_toolkit.py                    # V5 1-command export/build + validate + audit-trig engine
│   └── verify_contract.py                    # Recursive Harbor output_contract verifier
├── references/
│   ├── field_checklist.md                    # High-signal edge-case checklist
│   └── nanopub_schema_and_vocab.md           # 4-graph spec, ontology vocab & 2-tier severity rubric
└── examples/
    └── minimal_example.md                    # Synthetic V5 walkthrough (示例 — 非正式评测答案)
```

## 4. Quickstart & Independent Verification

Requires Python 3.10+ standard library only (zero external pip installs; optional `rdflib` / PDF extractors auto-detected when available).

```bash
# Run built-in adversarial unit self-tests (zero bytecode pollution)
python3 -B scripts/nanopub_toolkit.py --self-test
python3 -B scripts/verify_contract.py --self-test

# 1-command validate + partial-isolation + TriG & JSON-LD export + audit-trig directly on result.json
python3 -B scripts/nanopub_toolkit.py export \
  --input /app/output/result.json \
  --source /input \
  --case /input/case.json \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json

# Final Harbor contract gate
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 5. Metadata

- **Skill Name**: `reading-nanopublication`
- **Challenge ID**: `product-arena-09-0e8befd4` (阅读14｜Nanopublication)
- **Version**: `5.0.0`
- **Runtime Dependencies**: Python 3 standard library (`json`, `re`, `hashlib`, `base64`, `datetime`, `argparse`, `pathlib`)
- **Compatibility**: Offline / pinned Harbor DeepSeek Harness containers
