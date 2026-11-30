# Reading-10: Literature Summary & Structured Research Notes (`reading-structured-notes` v5.0)

> **Harbor Skill Submission (`product-arena-06-6d8cf72b`)** — Zero-dependency deterministic outline indexing, direct-on-output adaptive auditing (JSON & Markdown) with 2-tier severity separation (`HARD_ERROR` vs `CRITICAL_REVIEW`/`ADVISORY`), optional condition-preserving deduplication, and contract-verified structured paper notes.

## 1. Overview & V5 Architecture Upgrade

| Inspiration Source | Engineering Pattern Adopted & Upgraded in v5.0 |
|---|---|
| **`Future-House/paper-qa` (PaperQA2)** | Fine-grained chunk provenance, verbatim evidence anchoring, and strict epistemic separation between reported experimental evidence vs cited background work. |
| **`kaixindelele/ChatPaper`** | Original numeric fidelity and bilingual technical term preservation — upgraded with schema-adaptive MD/TXT/JSON/JATS XML/PDF indexing (`[char_start, char_end)` + 12-char `sha256`). |
| **`K-Dense-AI/claude-scientific-writer`** | Zero-dependency traceability auditing (`python3 -B`), explicit `reporting_status` (`not_reported` never coerced), and **V5 zero-friction direct-on-output auditing** that eliminates redundant intermediate JSON rewrites and false-positive blocking. |

## 2. Core v5.0 Capabilities

1. **Schema-Adaptive Anchor Indexer (`outline`)**: Ingests Markdown, TXT, JSON (flat lists, `paragraphs`, `blocks`, nested `sections -> paragraphs`), JATS/TEI XML, and PDF (auto-fallback across `fitz`, `pdfplumber`, `pypdf`, `pdftotext`). Assigns deterministic `section_id`, `para_id`, exact Unicode char span `[char_start, char_end)`, and 12-char `sha256` prefix per paragraph.
2. **Direct-on-Output Adaptive Auditing (`audit-notes`)**: Points directly at `/app/output/result.json` (any `output_contract` key layout: `section_summaries`/`sections`/`summary`, `paper_card`/`card`/`fields`, `knowledge_units`/`atomic_knowledge`/`findings`, or custom anchored nodes) OR `/app/output/structured_notes.md` (Markdown headings, bullets, tables, inline anchors). Never fails merely because `case.json` uses different key names than a default template.
3. **2-Tier Severity Separation + V5 Auditable Evidence Ledgers (Zero False-Positive Blocking)**:
   - **`HARD_ERROR` (exit code `1`)**: Only broken/nonexistent `anchor_id`, fabricated quote completely absent from source (`<35%` token overlap on non-empty quote, with CJK-aware tokenization), or `case_id` / `output_contract` failure.
   - **`CRITICAL_REVIEW` & `ADVISORY` (exit code `0`)**: High-visibility `CRITICAL_REVIEW` alerts for `possible_digit_transposition`, condition omissions, quote-local cited-work provenance, and undisclosed `cross_section_conflicts`; `ADVISORY` notes for optional subfields. The machine-readable report includes `requested_field_audit[]`, `evidence_checks[]`, `condition_reviews[]`, `provenance_reviews[]`, and `conflict_disclosures[]`. Explicit `requested_fields` suppress optional/off-scope card checks while contract and requested evidence remain enforceable.
4. **Optional Condition-Preserving Dedup (`dedup-knowledge`)**: Recommended when atomic knowledge cards exceed 10; merges acronym/synonym duplicates under matching conditions while preserving distinct experimental condition variants.
5. **Contract Verification Gate (`verify_contract.py`)**: Recursively validates `/app/output/result.json` against `/input/case.json`'s `output_contract` and exact `case_id` value/type.

## 3. Directory Structure

```text
product-arena-06-6d8cf72b/
├── SKILL.md                                  # Harbor Agent V5 3-step direct SOP
├── README.md                                 # v5.0 architecture, ecology & usage guide
├── GITHUB_URL.txt                            # Repository tracking URL
├── scripts/
│   ├── notes_engine.py                       # V5 outline / optional dedup-knowledge / adaptive audit-notes
│   └── verify_contract.py                    # Recursive Harbor output_contract verifier
├── references/
│   ├── field_checklist.md                    # V5 2-tier severity & edge-case checklist
│   └── note_schema_and_dictionary.md         # Adaptive field dictionary, anchor spec & MD template
└── examples/
    └── minimal_example.md                    # Synthetic V5 walkthrough (示例 — 非正式评测答案)
```

## 4. Quickstart & Independent Verification

Requires Python 3.10+ standard library only (zero external pip dependencies).

```bash
# Run built-in V5 unit self-tests (zero bytecode pollution)
python3 -B scripts/notes_engine.py --self-test
python3 -B scripts/verify_contract.py --self-test

# Inspect CLI help
python3 -B scripts/notes_engine.py --help
```

## 5. Metadata

- **Skill Name**: `reading-structured-notes`
- **Challenge ID**: `product-arena-06-6d8cf72b` (阅读10｜文献总结与结构化笔记)
- **Version**: `5.0.0`
- **Runtime Dependencies**: Python 3 standard library (`json`, `re`, `hashlib`, `xml.etree.ElementTree`, `argparse`, `pathlib`)
- **Compatibility**: Offline / pinned Harbor DeepSeek Harness containers
