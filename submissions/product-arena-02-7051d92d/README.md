# Writing-02: Academic Language Polisher (`writing-academic-polisher`)

Zero-dependency academic language polishing Skill with deterministic clause-level hedge/negation migration detection, invariant conservation, scientific whitelist exemptions, register-aware checks, and Harbor contract verification (`product-arena-02-7051d92d`).

## Architecture & Open-Source Synthesis

Synthesizes proven academic editing safeguards from `binary-husky/gpt_academic` (syntax-aware LaTeX/Markdown masking & dual complete-text + revision-table deliverables) and `bahayonghang/academic-writing-skills` (two-layer `[Script]` vs `[LLM]` epistemic separation, symmetric stance fidelity, terminology governance, and de-AI checks):

- **Syntax-Safe Tokenizer (`polish_auditor.py tokenize`)**: Masks fenced/inline code, LaTeX math, `\cite{}`/`\ref{}`, URLs, and float references before splitting into indexed sentences (`S001`, `S002`, ...) and extracting EN/ZH acronyms + protected tokens.
- **Clause-Level Hedge & Negation Migration Detector (`polish_auditor.py audit`)**: Splits original and revised prose into aligned clauses (`;`, `.`, `。`, `；`, `, whereas `, `, while `, `, but `, `, however `, `，但`, `，而`) and catches cross-clause hedge or negation shifts (`clause_hedge_migration`, `clause_negation_migration`) even when whole-paragraph marker counts remain unchanged.
- **Strict Gate (`--strict`), Scientific Whitelist & Register Audits**:
  - Enforces exact conservation of numbers, signs, paired units (`350 °C` vs `350 K`), citations, cross-refs, LaTeX math, negation polarity, and locked/banned glossary terms.
  - Detects newly introduced EN/ZH AI hype clichés (`delve`, `tapestry`, `realm`, `groundbreaking`, `game-changer`, `paramount`, `testament`, `unlock`, `ever-evolving`, `毋庸置疑`, `前所未有`, `里程碑式`, `具有深远意义`) while exempting legitimate scientific phrases (`绝对误差`, `绝对温度`, `显著性`, `p < 0.05`, `statistical significance`, `absolute error`).
  - Supports `--register journal|grant|abstract|response` (contractions, first-person overuse, grant tense inflation, defensive rebuttal tone, length-delta bounds) and sentence-level edit-ledger completeness (`--revisions`).
  - Always outputs `"meaning_check": "NEEDS-LLM"`; under `--strict`, exits `0` when clean, `1` on hard errors, and `2` on unreviewed warnings.

## Directory Layout

```text
product-arena-02-7051d92d/
├── SKILL.md                                    # Agent entry point (contract-first bilingual SOP)
├── README.md                                   # Architecture, usage & verification overview
├── scripts/
│   ├── polish_auditor.py                       # Zero-dependency tokenizer & strict clause-aware auditor
│   └── verify_contract.py                      # Recursive output_contract & case_id verifier
├── references/
│   ├── field_checklist.md                      # Boundary-trap checklist (script vs LLM responsibilities)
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
# 1. Tokenize manuscript with syntax protection & acronym extraction
python3 -B scripts/polish_auditor.py tokenize --input /input/manuscript.md --out /app/work/tokenized.json

# 2. Run strict clause-aware, register-aware, and invariant audit
python3 -B scripts/polish_auditor.py audit \
  --original /input/manuscript.md \
  --revised /app/output/polished_manuscript.md \
  --glossary /app/work/glossary.json \
  --revisions /app/work/revisions.json \
  --register journal \
  --strict \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json

# 3. Verify final /app/output/result.json against /input/case.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

## Scope & Limitations

- Deterministic lexical/structural verification cannot certify subtle domain semantics on its own (`meaning_check` is explicitly `"NEEDS-LLM"`).
- Ambiguous source sentences and conflicting glossaries are escalated via `human_confirm: true` and `uncertainty` rather than silently guessed.
