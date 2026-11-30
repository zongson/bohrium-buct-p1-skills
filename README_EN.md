<div align="center">

# Bohrium × BUCT Scientific Agent Skills (V5)

**Complete Open-Source Harbor Skill Suite for All 10 Challenges in Bohrium × BUCT Product Arena (Phase 1)**

[中文](README.md) · [English](README_EN.md) · [Red-Blue Playbook Repo (ZH)](https://github.com/zongson/buct-p1-red-blue-agent-playbook) · [Competition Portal](https://play.bohrium.com/station/buct/p1)

![Skills](https://img.shields.io/badge/Harbor_Skills-10_Challenges-0969da)
![Python](https://img.shields.io/badge/Python-3.9%2B_Zero--Dependency-2da44e)
![Validation](https://img.shields.io/badge/Self--Tests-21%2F21_Passing-2da44e)
![Version](https://img.shields.io/badge/Release-V5.0-8250df)

</div>

---

## Overview

This repository provides original, self-contained **Harbor Agent Skills** covering all **10 scientific reading and academic writing challenges** (5 Reading + 5 Writing) from the **Bohrium × BUCT Product Arena P1**.

Each Skill synthesizes battle-tested engineering mechanisms from leading high-star open-source projects on GitHub and has been iteratively refined to **V5** specifically for the **Harbor Runtime Contract** (64 model requests / 900s execution budget, strict `output_contract` compliance, zero fabricated facts, and verifiable provenance).

### V5 Engineering Principles

1. **Zero Mandatory External Dependencies + Runtime Capability Probing**: Every core engine runs purely on Python 3 standard library while gracefully probing optional container tools (`pymupdf`, `pdfplumber`, `pdftotext`, `pdftoppm`, `tesseract`, `xelatex`, `pdflatex`, `biber`, `fc-list`, etc.).
2. **Direct-on-Input, Low-Friction 3-Step Pipelines**: Eliminates redundant proprietary intermediate schemas—engines ingest `/input/` files adaptively and audit `/app/output/result.json` + editable final deliverables directly, preserving LLM budget for core scientific fidelity.
3. **2-Tier Severity Separation (Zero False-Positive Blocking)**: Strictly separates objective `HARD_ERROR`s (hallucinated citations/anchors, real numeric conflicts, contract failures, cross-paper metadata leaks) from `REVIEW`/`ADVISORY` signals (exact SI unit equivalences, digit-transposition review alerts, stylistic hints).
4. **End-to-End Verification & Contract Gatekeeping**: Every Skill bundles a recursive `verify_contract.py`, adversarial `--self-test` suites, a field edge-case checklist (`references/field_checklist.md`), and a clearly labeled synthetic walkthrough (`examples/minimal_example.md`).

### V5 Additions

- Reading-01 and Writing-13 add non-multimodal geometry/font risk audits, producing `layout_quality_report.md` and `pdf_layout_audit.json` respectively.
- Reading-03 adds a source risk/quality report; Writing-02 adds `pre-audit` to lock hedges, negation, numbers, formulas, and citations before editing.
- Reading-10 strengthens evidence, condition, provenance-role, and conflict-disclosure audits; Reading-15 emits cross-paper shared entity candidates without automatic merging.
- Reading-14 strengthens valid/invalid assertion isolation; Writing-04 retains its dual-entry workflow and expands false-positive and claim-support regressions.
- Writing-08 directly emits multidimensional comparison, gap, and contribution-anchor Markdown skeletons; Writing-09 adds exact unit-equivalence and leakage adversarial regressions.
- Entry instructions are more compact, objective errors remain separate from advisory review, and all 21 script self-tests pass.

---

## Standalone Red-Blue Agent Playbook (Chinese)

- Standalone repository: **[zongson/buct-p1-red-blue-agent-playbook](https://github.com/zongson/buct-p1-red-blue-agent-playbook)**
- Provides a dedicated, end-to-end Red-Blue adversarial agent playbook for bootstrapping a fresh Coding Agent on a new account with local Blue-vs-Red self-evaluation, blind scoring, and automated CLI submission.

---

## Challenge Index (10 Skills)

### Part I · Scientific Reading (5 Challenges)

| ID | Challenge | Challenge Slug | OSS Benchmarks Synthesized | Key V5 Capabilities | Quick Links |
|---|---|---|---|---|---|
| Reading-01 | Scientific PDF & Document Parsing | `product-arena-08-3027d350` | `docling` · `marker` · `MinerU` · `pymupdf4llm` | Sparse 2-column guarded XY-Cut, vector booktabs/whitespace table recovery, `--ocr-pages` non-overlapping OCR overlay, **page-level coverage reconciliation & missing-line auto-recovery**, `render` PNG inspection | [SKILL.md](submissions/product-arena-08-3027d350/SKILL.md) · [README](submissions/product-arena-08-3027d350/README.md) · [Engine](submissions/product-arena-08-3027d350/scripts/pdf_parser_toolkit.py) |
| Reading-03 | Academic Literature Translation | `product-arena-01-5a9928c1` | `PDFMathTranslate` · `BabelDOC` | 1-command `segment --out-glossary` with locked glossary & formula/citation/URL placeholders, **exact `Fraction` SI unit equivalence review**, cross-group A/B number swap detection, direct `result.json` verification | [SKILL.md](submissions/product-arena-01-5a9928c1/SKILL.md) · [README](submissions/product-arena-01-5a9928c1/README.md) · [Engine](submissions/product-arena-01-5a9928c1/scripts/translation_pipeline.py) |
| Reading-10 | Literature Summary & Structured Notes | `product-arena-06-6d8cf72b` | `PaperQA2` · `ChatPaper` · `claude-scientific-writer` | Multi-format outline indexing (`[char_start, char_end)` + SHA-256), dynamic `requested_fields` scoping, author-work vs cited-work separation, non-blocking `CRITICAL_REVIEW` alerts for transposed digits & cross-section conflicts, direct output audit | [SKILL.md](submissions/product-arena-06-6d8cf72b/SKILL.md) · [README](submissions/product-arena-06-6d8cf72b/README.md) · [Engine](submissions/product-arena-06-6d8cf72b/scripts/notes_engine.py) |
| Reading-14 | Nanopublication Construction | `product-arena-09-0e8befd4` | `nanopub-py` · `precis-mcp` · `delphi` | Strict `curator` (`:pubinfo`) vs paper-author (`:provenance`) isolation, hyphen/Greek-resilient quote grounding, **fault-tolerant partial-isolation export (`rejected_claims[]`)**, 1-command 4-named-graph TriG + JSON-LD + `audit-trig` | [SKILL.md](submissions/product-arena-09-0e8befd4/SKILL.md) · [README](submissions/product-arena-09-0e8befd4/README.md) · [Engine](submissions/product-arena-09-0e8befd4/scripts/nanopub_toolkit.py) |
| Reading-15 | Literature Knowledge Graph | `product-arena-10-760d1a0b` | `LightRAG` · `graphrag` · `PaperQA2` | Schema-adaptive multi-paper ingestion with strict per-paper DOI/author isolation & JATS `paragraph_id` fidelity, Greek/plural-aware entity-mention grounding, **1-command `query --auto --write-back` (4 real evidence-backed queries incl. `ambiguous` alias guard)**, GraphML export | [SKILL.md](submissions/product-arena-10-760d1a0b/SKILL.md) · [README](submissions/product-arena-10-760d1a0b/README.md) · [Engine](submissions/product-arena-10-760d1a0b/scripts/kg_engine.py) |

### Part II · Academic Writing (5 Challenges)

| ID | Challenge | Challenge Slug | OSS Benchmarks Synthesized | Key V5 Capabilities | Quick Links |
|---|---|---|---|---|---|
| Writing-02 | Academic Language Polishing | `product-arena-02-7051d92d` | `gpt_academic` · `academic-writing-skills` | Minimal-edit preservation, **Jaccard content-word aligned clause hedge/negation migration detection** (separating legitimate clause fronting from silent claim shifts), scientific whitelist, EN/ZH AI cliché blocker, 4-register playbook & 7-column edit ledger | [SKILL.md](submissions/product-arena-02-7051d92d/SKILL.md) · [README](submissions/product-arena-02-7051d92d/README.md) · [Engine](submissions/product-arena-02-7051d92d/scripts/polish_auditor.py) |
| Writing-04 | References & Citation Management | `product-arena-03-429cc14d` | `bibtex-tidy` · `zotero-better-bibtex` · `refchecker` · `OneCite` · `bib-check` | 1-command `inspect` auto-router, **single-file Markdown `audit-md`/`reorder-md` with code/math/comment/link masking**, explainable BibTeX/RIS/EndNote/CSL-JSON deduplication, GB/T 7714-2015 & APA 7th formatters, `audit-claims` support matrix | [SKILL.md](submissions/product-arena-03-429cc14d/SKILL.md) · [README](submissions/product-arena-03-429cc14d/README.md) · [Engine](submissions/product-arena-03-429cc14d/scripts/citation_manager.py) |
| Writing-08 | Introduction & Related Work | `product-arena-04-4b82ad21` | `STORM` · `claude-scientific-writer` | Thematic taxonomy clustering, 3-table evidence backbone (Comparison Matrix → Derived Gaps → 1-to-1 Contribution Anchors), 2-tier 7-gate audit (`HARD_ERROR` vs `ADVISORY_WARN`), safe `--final-out` write guard | [SKILL.md](submissions/product-arena-04-4b82ad21/SKILL.md) · [README](submissions/product-arena-04-4b82ad21/README.md) · [Engine](submissions/product-arena-04-4b82ad21/scripts/intro_rw_auditor.py) |
| Writing-09 | Methods & Experiments Writing | `product-arena-05-64faa4a2` | `AI-Scientist` · `Paper2Code` | Multi-format `file:line` parameter extraction separating `planned` vs `observed`, exact `Fraction` SI normalization, **bidirectional Markdown table-vs-prose numeric reconciliation**, 4 structured reproducibility tables, leakage guard & `[MISSING: author_confirm]` queue | [SKILL.md](submissions/product-arena-05-64faa4a2/SKILL.md) · [README](submissions/product-arena-05-64faa4a2/README.md) · [Engine](submissions/product-arena-05-64faa4a2/scripts/methods_extractor_auditor.py) |
| Writing-13 | LaTeX Authoring & Compilation | `product-arena-07-865de7e4` | `LaTeX-Workshop` · `tex-fmt` · `chktex` · `academic-writing-skills` | **Dual-mode (Publication Authoring Playbook + Existing Project Repair/Build)**, auto-master `.tex` discovery, recursive `\input` static audit (IEEEtran/acmart/ctexart tolerant), isolated multi-pass `.aux`/`.bbl`/`.toc` SHA-256 convergence, container CJK font replacement hints & `pdftoppm` previews | [SKILL.md](submissions/product-arena-07-865de7e4/SKILL.md) · [README](submissions/product-arena-07-865de7e4/README.md) · [Engine](submissions/product-arena-07-865de7e4/scripts/latex_build_and_audit.py) |

---

## Repository Structure

Every submission follows a uniform Harbor-compliant layout (7–9 UTF-8 text files per skill, 90–158 KB total, well below the 50-file / 2 MB limit):

```text
submissions/<challenge-id>/
├── SKILL.md                   # Agent entrypoint (YAML frontmatter + contract-first SOP + verified CLI)
├── README.md                  # Architecture, OSS benchmarks, dependencies & verification guide
├── GITHUB_URL.txt             # Public repository pointer (for the 5 Reading challenges)
├── scripts/
│   ├── <domain_engine>.py     # Zero-dependency core parser / extractor / auditor / builder (--self-test)
│   └── verify_contract.py     # Recursive Harbor output_contract & case_id verifier
├── references/
│   ├── field_checklist.md     # High-risk edge cases & script-vs-Agent review boundaries
│   └── <domain_rules>.md      # Schemas, formatting standards, templates & failure-mode catalog
└── examples/
    └── minimal_example.md     # Synthetic minimal walkthrough (explicitly labeled as example only)
```

---

## Quick Local Verification

No third-party Python dependencies are required to run any built-in self-test suite:

```bash
git clone https://github.com/zongson/bohrium-buct-p1-skills.git
cd bohrium-buct-p1-skills

# Run individual skill & contract self-tests
python3 -B submissions/product-arena-05-64faa4a2/scripts/methods_extractor_auditor.py --self-test
python3 -B submissions/product-arena-10-760d1a0b/scripts/kg_engine.py --self-test
python3 -B submissions/product-arena-05-64faa4a2/scripts/verify_contract.py --self-test
```

Run all 21 bundled Python self-tests in one command:

```bash
python3 -c "
import pathlib, subprocess, sys
scripts = sorted(pathlib.Path('submissions').glob('*/scripts/*.py'))
for s in scripts:
    r = subprocess.run([sys.executable, '-B', str(s), '--self-test'], capture_output=True, text=True)
    print(f'[{\"PASS\" if r.returncode==0 else \"FAIL\"}] {s}')
    if r.returncode != 0:
        print(r.stderr); sys.exit(1)
print(f'All {len(scripts)}/{len(scripts)} self-tests PASSED.')
"
```

---

## Notes & Attribution

- All files under `examples/minimal_example.md` are synthetic minimal illustrations demonstrating interfaces and workflows only; no hidden competition test cases or prepared answers are included.
- Engineering architectures were informed by the open-source projects credited above and re-implemented from scratch as zero-dependency Harbor Agent Skills.
