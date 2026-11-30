# Academic Language Polishing Rubric, Hedging Scale & Style Matrix

This reference defines the exact taxonomies, epistemic boundaries, genre conventions, and output schemas used by `writing-academic-polisher` and enforced deterministically by `scripts/polish_auditor.py`.

---

## 1. Edit-Type Taxonomy (`edit_type`)

Every modified sentence in the sentence-level revision table MUST assign one or more canonical tags from this closed 8-value taxonomy (comma-separated if a sentence has multiple distinct fixes, or `none` if unchanged):

| `edit_type` | Scope | Concrete Examples (Before → After) |
| --- | --- | --- |
| `grammar` | Hard grammatical errors: subject-verb agreement, tense/aspect consistency, articles (`a/an/the`), prepositions, singular/plural, countable/uncountable nouns, pronoun agreement, Chinese particle misuse (`的/地/得`) | `The results shows` → `The results show`; `a significant improvements` → `a significant improvement`; `快速的收敛` → `快速地收敛` |
| `syntax` | Structural sentence clarity: dangling/misplaced modifiers, run-on sentences, comma splices, broken parallel structure, over-nested long sentences split without altering meaning | `Using XRD, the crystal phase was identified.` → `The crystal phase was identified using XRD.` |
| `collocation` | Domain-idiomatic verb-noun, adjective-noun, and preposition pairings (NEVER blindly replace valid plain verbs like `use` → `employ` or `show` → `demonstrate`) | `make an experiment` → `conduct an experiment`; `big error` → `large error`; `进行提高精度` → `提高精度` |
| `terminology` | Glossary alignment, canonical term enforcement, acronym first-use expansion, capitalization, hyphenation, and cross-section consistency | `self attention` / `Self-Attention` → `self-attention`; `神经网络` / `神经元网络` → unified `神经网络` |
| `register` | Academic tone and venue/genre appropriateness: removing colloquialisms, contractions, promotional/AI-cliché hype, inappropriate first/second person, or overly casual transitions | `a lot of` → `numerous` / `many`; `really great` → `marked` (only if supported); `大家知道` → `已有研究表明` (only if citing prior work; otherwise remove throat-clearing) |
| `conciseness` | Eliminating wordiness, redundant nominalization, throat-clearing lead-ins, and pleonasms while keeping every factual detail intact | `In order to better investigate` → `To investigate`; `It is worth noting that the yield increased` → `The yield increased`; `进行了系统的实验研究分析` → `开展了实验分析` |
| `chinglish_fix` | Resolving Chinese-to-English literal translation artifacts ("translationese"), awkward topic-comment structures, missing dummy subjects, and misplaced information focus | `With the development of society, ...` → remove filler and lead with technical problem; `There are many factors affect the rate` → `Multiple factors affect the rate` |
| `punctuation` | Academic punctuation and typographic hygiene: serial comma consistency, en-dash for numeric ranges (`10–20 °C`), spacing around units/parentheses, full-width vs half-width punctuation in Chinese prose | `10-20°C` → `10–20 °C`; mixed Chinese `,` / `()` in Chinese prose → `，` / `（）` |

> **Anti-Pattern Guard**: Do **NOT** blindly substitute `use` → `employ`, `show` → `demonstrate`, or `make` → `develop`. Plain academic verbs (`use`, `show`, `find`) are natural, human-written academic English; forcing inflated synonyms injects AI-tone tells and can shift epistemic strength.

---

## 2. Symmetric Epistemic Hedging & Modality Scale

Polishing MUST obey **symmetric stance fidelity**: NEVER silently strengthen a claim (`overstatement`) AND NEVER silently weaken a claim (`understatement`). Stay on the **exact same rung** of the certainty ladder unless the input task explicitly asks to calibrate over-claiming against provided evidence (in which case flag `human_confirm: true` and explain the evidence basis).

### 2.1 Six-Rung Bilingual Certainty Ladder

| Rung | Epistemic Level | English Verbs / Markers | Chinese Verbs / Markers | Evidence Boundary |
| --- | --- | --- | --- | --- |
| **L6 (Strongest)** | Proof / Determination | `prove`, `establish`, `confirm`, `determine`, `cause`, `drive`, `always`, `universally`, `in all cases` | `证明`, `证实`, `确认`, `决定`, `导致`（强因果）, `必然`, `始终`, `完全` | Controlled intervention, mathematical proof, or exact deterministic law |
| **L5** | Direct Demonstration | `demonstrate`, `reveal`, `identify`, `verify`, `validate`, `outperform` | `揭示`, `验证`, `发现`, `识别出`, `优于` | Controlled experiment, ablation, or replicated multi-method evidence |
| **L4** | Observational Indication | `show`, `indicate`, `suggest`, `observe`, `reflect`, `imply` | `表明`, `显示`, `提示`, `反映`, `说明` | Statistically significant or direct observational result |
| **L3** | Compatibility / Association | `support`, `be consistent with`, `align with`, `correlate with`, `be associated with`, `be linked to`, `contribute to` | `支持`, `与……一致`, `相关`, `关联`, `有助于` | Correlational finding or agreement with prior literature |
| **L2** | Hedged Possibility | `may`, `might`, `could`, `appear to`, `seem to`, `tend to`, `likely`, `presumably`, `partially` | `可能`, `或许`, `也许`, `似乎`, `倾向于`, `大致`, `在一定程度上`, `有望` | Marginal, preliminary, or mechanism-inferred statement |
| **L1 (Weakest)** | Speculative Hypothesis | `hint at`, `point toward`, `hypothesize`, `speculate`, `plausibly` | `暗示`, `推测`, `假设`, `初步推断` | Exploratory hypothesis requiring further testing |

### 2.2 Forbidden Epistemic Transformations

1. **Upward Creep (`overstatement`)**:
   - `suggests` (L4) → `proves` / `demonstrates` (L6/L5) ❌
   - `is associated with` (L3) → `causes` / `drives` (L6) ❌
   - `may reduce` (L2) → `reduces` (L4/L5) ❌
   - `可能表明` (L2) → `充分证明` (L6) ❌
   - `在测试集上表现优异` → `在所有场景下均最优` ❌
2. **Five Silent-Weakening Traps (`understatement`)**:
   - Inserting hedges absent in the original (`we find` → `we tentatively suggest`).
   - Turning an explicit author finding into an agentless possibility (`X reduces error by 12%` → `X may potentially reduce error`).
   - Narrowing scope without basis (`across the five datasets` → `in a few limited cases`).
   - Replacing a concrete quantitative or mechanistic statement with vague praise (`reduces latency by 18 ms` → `improves efficiency`).
   - Injecting unrequested concessions (`Although limited, our method...`).
3. **Causal vs. Correlational Flips (`causal_shift`)**:
   - NEVER swap observational/correlational predicates (`associated with`, `correlated with`, `linked to`, `相关`, `伴随`) with causal predicates (`caused by`, `drives`, `induces`, `determines`, `导致`, `引起`, `决定`), or vice versa.
4. **Negation & Quantifier Scope Flips (`negation_shift`)**:
   - NEVER drop, invert, or shift negation (`not`, `never`, `no`, `without`, `rarely`, `few` vs `a few`, `not only...but also`, `不`, `未`, `无`, `非`, `并非`, `几乎不`) or quantifiers (`all`, `most`, `some`, `only`, `at least`, `less than`).
5. **Lexical Exemptions (Do Not False-Positive)**:
   - Chinese technical compounds containing `绝对` (`绝对误差`, `绝对值`, `绝对温度`, `绝对湿度`, `绝对压力`, `绝对坐标`) are scientific nouns, NOT over-claims.
   - Statistical `significant` / `显著` paired with an explicit test statistic (`p < 0.05`, `p = 0.002`) is a statistical term, NOT a promotional adjective.

---

## 3. Genre & Register Style Matrix (EN & ZH)

Select genre from `/input/case.json` or `task.md`. If unspecified, default to **Neutral Journal Paper** and note the assumption in `uncertainty`.

| Genre / Document Type | Target Audience & Tone | Voice & Tense Conventions | Key Polishing Focus |
| --- | --- | --- | --- |
| **Journal Paper (期刊论文)** | Domain peer reviewers; concise, objective, high information density | EN: Past tense for own Methods/Results; Present for established facts, figures (`Fig. 2 shows`), and conclusions. Active voice (`We measured...`) or clean passive both acceptable. ZH: 客观严谨，避免口语化与第一人称滥用（优先无主句或“本研究/本文”）。 | Eliminate wordiness, Chinglish, and AI clichés; strict numeric/citation fidelity; preserve IMRaD logic. |
| **Thesis / Dissertation (学位论文)** | Thesis committee; formal, systematic, thorough transitions | ZH: 遵循国内高校学位论文规范，“本文/本章”规范指代；首次出现英文缩写采用 `中文名称（英文全称，缩写）`；全角中文标点。EN: Formal chapter signposting allowed, consistent terminology across chapters. | Cross-chapter terminology & acronym unity; clear logical connectors without mechanical repetition; eliminate colloquialisms. |
| **Grant Proposal (基金申请书)** | Panel reviewers (broader discipline); persuasive yet verifiable, problem-driven | EN/ZH: Future/present tense for proposed aims (`We will...` / `本项目拟...`); clear distinction between **completed preliminary results** (past/present) and **proposed work** (future/prospective). | Strengthen readability and technical clarity WITHOUT fabricating feasibility claims or inflating preliminary evidence into proven outcomes. |
| **Peer-Review Rebuttal (审稿回复信)** | Editor & reviewers; respectful, evidence-anchored, non-defensive | EN: Polite, direct, concrete (`We thank the reviewer for...`, `We have revised Section 3.2 (p. 6, lines 14–18)...`). ZH: 礼貌克制、逐条对应修改位置与页码，不卑不亢。 | Remove emotional/defensive phrasing; ensure every claimed revision matches actual manuscript text; never invent edits not present in source. |
| **Abstract (中/英文摘要)** | Broad readers & indexing services; ultra-compact, self-contained | EN: Compact IMRaD arc; avoid undefined acronyms and citations unless journal permits. ZH: 目的—方法—结果—结论四要素紧凑，去冗余套话（删去“本文对……进行了深入研究”等空壳句）。 | Strict word-budget discipline if specified; zero dropped quantitative metrics; exact epistemic hedging on main conclusion. |

---

## 4. Protected Tokens & Terminology Governance

### 4.0 V5 Pre-Audit Lock Manifest

Run `polish_auditor.py pre-audit --input <original> [--glossary <glossary.json>] --out <pre_audit.json>` before editing. Reuse its `sentences[].sent_id` in the revision ledger and treat every item under `anchors` (`hedges`, `strong_claims`, `scope_markers`, `negations`, `numeric_units`, `formulas`, `citations`, `cross_references`, `code_urls`) as a conservation candidate. `locked_terms` expands explicit `locked`, `entries[]`, and `banned` rules with exact sentence occurrences; zero-occurrence rules remain visible for later editing. Negation `scope_window` is clause-like and heuristic (`HEURISTIC_NEEDS-LLM`), never a semantic pass/fail decision. The command is `ADVISORY_ONLY`, returns rc=0 after a successful read/write, and does not generate polished text.

### 4.1 Three-Tier Protected Token Policy
- **Tier A (Auto-Protected — Verbatim Conservation Mandatory)**:
  - LaTeX commands & environments: `\cite*{}`, `\ref{}`, `\eqref{}`, `\autoref{}`, `\cref{}`, `\label{}`, `\url{}`, `\href{}{}`, math (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`, `equation`/`align`), `verbatim`/`lstlisting`/`minted`.
  - Markdown syntax: fenced code blocks, inline code spans, Markdown links/anchors, table pipes, footnote tags `[^1]`.
  - Citation & cross-reference tokens: `[1]`, `[1, 2]`, `[1–3]`, `(Author et al., 2022)`, `Fig. 2`, `Figure 2a`, `Table S1`, `Eq. (3)`, `图 2`, `表 1`, `式 (3)`.
  - Quantitative payloads: p-values (`p < 0.05`), percentages (`92.1%`), numbers + SI/domain units (`15 ms`, `3.2 GB`, `25 °C`, `50 mL/min`, `1.2e-5`), confidence intervals, sample sizes (`n = 48`).
  - Alphanumeric model/dataset/gene/compound IDs: `ResNet-50`, `CIFAR-100`, `GPT-4`, `TP53`, `CO2`, `H2SO4`.
- **Tier B (Candidate — Flag & Verify in Context)**:
  - Common-noun-shaped technical names (`Transformer`, `ImageNet`, `Adam`, `Bootstrap`), context-dependent weak words (`make`, `very`, `kind of`).
- **Tier C (LLM-Verified — Never Alter Without Glossary Rule)**:
  - Non-all-caps gene/protein/chemical names (`p53`, `mTOR`, `sodium dodecyl sulfate`, `2,4-D`), domain-specific statistical wording (`statistically significant at the 5% level`).

### 4.2 Terminology & Acronym Rules
1. **Explicit Glossary Wins**: If `/input/case.json` or `task.md` provides a glossary (`locked` canonical terms, `banned` variants, or `synonym_groups`), enforce it across 100% of sections.
2. **Conflict Handling**: If the input glossary itself contains contradictions (e.g., two conflicting canonical names for the same concept) or the manuscript mixes two plausible variants without a glossary, **do not silently guess** — pick the dominant/standard form consistently OR keep original where ambiguous, mark `risk_flag: "terminology_drift"`, set `human_confirm: true`, and log the conflict in `uncertainty`.
3. **Acronym First-Use Policy**:
   - English: `Full Term (ACR)` on first occurrence in main text (and separately in Abstract if standalone); `ACR` thereafter.
   - Chinese: `中文名称（英文全称，ACR）` (or `中文名称（ACR）` if manuscript convention omits English full name) on first occurrence; `ACR` thereafter without repeated full expansion.

---

## 5. Mandatory Sentence-Level Revision Table Schema

Every polishing delivery MUST include both:
1. **Complete Polished Editable Text** (preserving original document structure: headings, paragraphs, Markdown/LaTeX markup).
2. **Sentence-Level Revision Table** with exact columns / JSON keys:

| Field | Type | Requirement |
| --- | --- | --- |
| `sent_id` | string | Deterministic unit ID from `polish_auditor.py tokenize` (e.g., `S001`, `S002`) |
| `original` | string | Exact verbatim source sentence |
| `revised` | string | Exact polished sentence (verbatim copy if unchanged) |
| `edit_type` | string | One or more closed tags from §1 (`grammar`, `syntax`, `collocation`, `terminology`, `register`, `conciseness`, `chinglish_fix`, `punctuation`, or `none`) |
| `reason` | string | Specific linguistic/academic justification so a third-party reviewer can judge whether the edit is warranted |
| `risk_flag` | string | Closed set: `none`, `overstatement_risk`, `understatement_risk`, `causal_shift_risk`, `negation_scope_risk`, `terminology_drift`, `ambiguous_source`, `excessive_rewrite`, `protected_token_check` |
| `human_confirm` | boolean | `true` whenever source meaning is ambiguous, a glossary conflict exists, a domain term/symbol could be misread, or an epistemic/structural edit requires author sign-off; otherwise `false` |
