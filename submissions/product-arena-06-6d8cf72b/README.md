# Reading-10: Literature Summary & Structured Research Notes (`reading-structured-notes` v3.0)

> **Harbor Skill Submission (`product-arena-06-6d8cf72b`)** — Zero-dependency deterministic outline indexing, condition-preserving atomic knowledge deduplication, digit-transposition & cross-section conflict auditing, and contract-verified structured paper notes.

## 1. Overview & Open-Source Synthesis (v3.0)

| Inspiration Source | Engineering Pattern Adopted & Upgraded in v3.0 |
|---|---|
| **`Future-House/paper-qa` (PaperQA2)** | Fine-grained chunk provenance, verbatim evidence anchoring, and strict epistemic separation between reported experimental evidence vs cited background work. |
| **`kaixindelele/ChatPaper`** | Original numeric fidelity and bilingual technical term preservation — while fixing its hardcoded English section whitelist, boundary-page slicing bug, and paragraph-flattening loss via schema-adaptive MD/TXT/JSON/JATS XML/PDF indexing. |
| **`K-Dense-AI/claude-scientific-writer`** | Zero-dependency fail-closed traceability auditing (`PYTHONDONTWRITEBYTECODE=1`), explicit `reporting_status` (`not_reported` never coerced to defaults), and conditional claim scoping. |

## 2. Core v3.0 Capabilities

1. **Schema-Adaptive Anchor Indexer (`outline`)**: Ingests Markdown, TXT, JSON (flat lists, `paragraphs`, `blocks`, nested `sections -> paragraphs`), JATS/TEI XML, and PDF (auto-fallback across `fitz`, `pdfplumber`, `pypdf`, `pdftotext`). Assigns deterministic `section_id`, `para_id`, exact Unicode char span `[char_start, char_end)`, and 12-char `sha256` prefix per paragraph.
2. **Dynamic `requested_fields` Scoping (`audit-notes`)**: Reads `--requested-fields` or auto-extracts `requested_fields` from `case.json`, validating only the requested slots without false missing-field noise.
3. **Digit-Transposition & Cross-Section Numeric Conflict Guard**: Flags transposed digits between note statements and anchored source text (e.g., `41` vs `14`, `2.35` vs `2.53` -> `ERROR: possible_digit_transposition`) and surfaces numeric contradictions across sections (e.g., Abstract vs Results/Table).
4. **Author-Work vs Cited-Work Separation & Condition-Preserving Dedup (`dedup-knowledge`)**: Enforces `provenance_role` (`author_work` | `cited_prior_work` | `inferred`) and applicable preconditions, merging synonym/acronym duplicates under matching conditions while preserving distinct experimental condition variants.
5. **Contract Verification Gate (`verify_contract.py`)**: Recursively validates `/app/output/result.json` against `/input/case.json`'s `output_contract` and exact `case_id` value/type.

## 3. Directory Structure

```text
product-arena-06-6d8cf72b/
├── SKILL.md                                  # Harbor Agent SOP & contract-first workflow
├── README.md                                 # v3.0 architecture, ecology & usage guide
├── scripts/
│   ├── notes_engine.py                       # V3 outline / dedup-knowledge / audit-notes engine
│   └── verify_contract.py                    # Recursive Harbor output_contract verifier
├── references/
│   ├── field_checklist.md                    # High-signal edge-case checklist
│   └── note_schema_and_dictionary.md         # Field dictionary, anchor spec & MD template
└── examples/
    └── minimal_example.md                    # Synthetic walkthrough (示例 — 非正式评测答案)
```

## 4. Quickstart & Independent Verification

Requires Python 3.10+ standard library only (no external pip installs needed; optional PDF extractors auto-detected when available).

```bash
# Run built-in adversarial unit self-tests (zero bytecode pollution)
python3 -B scripts/notes_engine.py --self-test
python3 -B scripts/verify_contract.py --self-test

# Inspect CLI help
python3 -B scripts/notes_engine.py --help
```

## 5. Metadata

- **Skill Name**: `reading-structured-notes`
- **Challenge ID**: `product-arena-06-6d8cf72b` (阅读10｜文献总结与结构化笔记)
- **Version**: `3.0.0`
- **Runtime Dependencies**: Python 3 standard library (`json`, `re`, `hashlib`, `xml.etree.ElementTree`, `argparse`, `pathlib`)
- **Compatibility**: Offline / pinned Harbor DeepSeek Harness containers
