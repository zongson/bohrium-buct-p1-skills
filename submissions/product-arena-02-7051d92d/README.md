# Writing-02: Academic Language Polisher (`writing-academic-polisher` v4.0)

Zero-dependency academic language polishing Skill with lexical-Jaccard clause-migration disambiguation, direct text/Markdown/LaTeX/JSON auditing, 4-register transformation playbook (`journal` / `grant` / `abstract` / `rebuttal`), invariant conservation, scientific whitelist exemptions, and Harbor contract verification (`product-arena-02-7051d92d`).

## V4 Key Upgrades

- **Smart Clause-Migration Disambiguation (`polish_auditor.py`)**: Uses content-word Jaccard overlap (excluding hedges, negations, and stopwords) to align original and revised clauses before flagging `clause_hedge_migration` or `clause_negation_migration`:
  - Legitimate syntactic fronting/reordering (e.g., `"Although Catalyst X may reduce side-products, conversion stayed stable."` → `"Conversion remained stable, although Catalyst X may reduce side-products."`) aligns clauses cleanly and **passes with 0 errors** (`reordered_clauses_preserved`).
  - Genuine cross-clause hedge/negation swaps on aligned clauses (e.g., `Method A may improve yield; Method B did not change` → `Method A improves yield; Method B may not change`) fire a hard **`ERROR`** (exit code `1`).
  - Ambiguous clause splits/merges (clause count changed) emit a **`REVIEW_REQUIRED`** warning (exit code `2` under `--strict`) instead of a false-positive `ERROR`.
- **Direct Input Support**: `audit` accepts plain text, Markdown, LaTeX, OR `result.json` directly (automatically extracting revised text and `revision_table` / edit ledger from JSON).
- **4-Register Transformation Playbook**: Built-in editing guidance and deterministic checks for `journal`, `grant`, `abstract`, and `rebuttal` (CLI also accepts `response` as an alias).
- **Invariants, Scientific Whitelist & EN+ZH AI Cliché Guard**:
  - 100% conservation of numbers, signs, paired units (`350 °C` vs `350 K`), citations, cross-refs, LaTeX math, negation polarity, and locked/banned glossary terms.
  - Built-in whitelist exemptions for `绝对误差`, `绝对温度`, `统计显著性`, `p < 0.05`, `statistical significance`, `absolute error`.
  - Always outputs `"meaning_check": "NEEDS-LLM"`; `--strict` exits `0` (clean), `1` (hard errors), `2` (warnings).

## Directory Layout

```text
product-arena-02-7051d92d/
├── SKILL.md                                    # Agent entry point (3-step direct SOP + 4-register playbook)
├── README.md                                   # Architecture, usage & verification overview
├── scripts/
│   ├── polish_auditor.py                       # Zero-dependency tokenizer & V4 smart clause-aware auditor
│   └── verify_contract.py                      # Recursive output_contract & case_id verifier
├── references/
│   ├── field_checklist.md                      # Boundary-trap checklist (fronting vs swap, whitelist, --strict)
│   └── polishing_rubric_and_hedging.md         # 8 edit categories, 6-rung certainty ladder & genre matrix
└── examples/
    └── minimal_example.md                      # Synthetic walkthrough (示例 — 非正式评测答案)
```

## Dependencies & Self-Tests

- **Runtime**: Python 3.10+ standard library only (zero third-party packages).
- **Standalone verification**:
  ```bash
  python3 -B scripts/polish_auditor.py --self-test
  python3 -B scripts/verify_contract.py --self-test
  ```

## Quick CLI Reference

```bash
# 1. (Optional) Tokenize manuscript with syntax protection & acronym extraction
python3 -B scripts/polish_auditor.py tokenize --input /input/manuscript.md --out /app/work/tokenized.json

# 2. Run strict direct-on-JSON (or direct-on-Markdown) audit
python3 -B scripts/polish_auditor.py audit \
  --original /input/manuscript.md \
  --revised /app/output/result.json \
  --glossary /app/work/glossary.json \
  --register journal \
  --strict \
  --case /input/case.json \
  --report /app/work/audit_report.json

# 3. Verify final /app/output/result.json against /input/case.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Scope & Limitations

- Deterministic lexical/structural verification cannot certify subtle domain semantics on its own (`meaning_check` is explicitly `"NEEDS-LLM"`).
- Ambiguous source sentences and conflicting glossaries are escalated via `human_confirm: true` and `uncertainty` rather than silently guessed.
