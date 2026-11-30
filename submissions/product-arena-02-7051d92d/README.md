# Writing-02: Academic Language Polisher (`writing-academic-polisher` v5.0)

Zero-dependency academic language polishing Skill with a one-command source `pre-audit` lock manifest, merge-aware lexical-Jaccard clause-reordering protection, direct text/Markdown/LaTeX/JSON auditing, 4-register guidance, invariant conservation, scientific whitelist exemptions, and Harbor contract verification (`product-arena-02-7051d92d`).

## V5 Key Upgrades

- **One-Command `pre-audit`**: Reads only the original manuscript and optional case glossary; emits deterministic `S001...` sentence IDs and lockable anchors for hedges/strong claims, quantifiers/conditions/causal-comparison scope, heuristic negation windows, every visible number/unit, math, citations, references, code/URLs, and explicit locked/banned terms. It is `ADVISORY_ONLY`, emits no polished answer, and always keeps semantic scope `NEEDS-LLM`.
- **Smart Clause-Migration Disambiguation (`polish_auditor.py`)**: Uses content-word Jaccard overlap (excluding hedges, negations, and stopwords) to align original and revised clauses before flagging `clause_hedge_migration` or `clause_negation_migration`:
  - Legitimate syntactic fronting/reordering (e.g., `"Although Catalyst X may reduce side-products, conversion stayed stable."` → `"Conversion remained stable, although Catalyst X may reduce side-products."`) aligns clauses cleanly and **passes with 0 errors** (`reordered_clauses_preserved`).
  - V5 also aggregates high-overlap secondary links for legal condition postposing/merges (`merged_clauses_preserved`), so a surviving `may` is not falsely treated as migrated; low-overlap structural changes remain nonblocking review items.
  - Genuine cross-clause hedge/negation swaps on aligned clauses (e.g., `Method A may improve yield; Method B did not change` → `Method A improves yield; Method B may not change`) fire a hard **`ERROR`** (exit code `1`).
  - Ambiguous clause splits/merges (clause count changed) emit a **`REVIEW_REQUIRED`** warning (exit code `2` under `--strict`) instead of a false-positive `ERROR`.
- **Direct Input Support**: `audit` accepts plain text, Markdown, LaTeX, OR `result.json` directly (automatically extracting revised text and `revision_table` / edit ledger from JSON).
- **4-Register Transformation Playbook**: Built-in editing guidance and deterministic checks for `journal`, `grant`, `abstract`, and `rebuttal` (CLI also accepts `response` as an alias).
- **Invariants, Scientific Whitelist & EN+ZH AI Cliché Guard**:
  - 100% conservation of numbers, signs, paired units (`350 °C` vs `350 K`), citations, cross-refs, LaTeX math, negation polarity, and locked/banned glossary terms.
  - Built-in whitelist exemptions for `绝对误差`, `绝对温度`, `统计显著性`, `p < 0.05`, `statistical significance`, `absolute error`.
  - Always outputs `"meaning_check": "NEEDS-LLM"`; default audit exits `0` with heuristic warnings and `1` only for hard errors; optional `--strict` returns `2` when warnings remain.

## Directory Layout

```text
product-arena-02-7051d92d/
├── SKILL.md                                    # Agent entry point (3-step direct SOP + 4-register playbook)
├── README.md                                   # Architecture, usage & verification overview
├── scripts/
│   ├── polish_auditor.py                       # pre-audit + tokenizer + merge-aware clause auditor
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
# 1. Pre-audit source anchors before editing (omit --glossary if none was provided)
python3 -B scripts/polish_auditor.py pre-audit \
  --input /input/manuscript.md \
  --glossary /app/work/glossary.json \
  --out /app/work/pre_audit.json

# 2. Audit direct-on-JSON (or direct-on-Markdown); warnings are nonblocking by default
python3 -B scripts/polish_auditor.py audit \
  --original /input/manuscript.md \
  --revised /app/output/result.json \
  --glossary /app/work/glossary.json \
  --register journal \
  --case /input/case.json \
  --report /app/work/audit_report.json

# 3. Verify final /app/output/result.json against /input/case.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Scope & Limitations

- Deterministic lexical/structural verification cannot certify subtle domain semantics on its own (`meaning_check` is explicitly `"NEEDS-LLM"`). Pre-audit negation windows are transparent heuristics, not parser-grade scope proofs.
- `pre-audit` subsumes normal tokenization in the 3-step workflow; standalone `tokenize` remains for backward compatibility.
- Ambiguous source sentences and conflicting glossaries are escalated via `human_confirm: true` and `uncertainty` rather than silently guessed.
