# Citation Style Specs, Auto-Routing, Claim Ledger & Deduplication Matrix (`writing-citation-manager` v5.0)

## 1. Auto-Routing Decision Table (`inspect --input-dir /input`)

`inspect` scans up to 2 nested subdirectory levels and classifies files into `case_contract`, `task_spec`, `markdown_manuscript`, `latex_manuscript`, `text_manuscript`, `bibtex_library`, `ris_library`, `endnote_library`, `json_library`, and `claims_file`, while counting `numeric_[n]`, `latex_cite`, `pandoc_@key`, and `author_year` inline citations and checking for a trailing References section:

| Detected Inputs | `recommended_workflow` | Standard Pipeline |
|---|---|---|
| Markdown/text manuscript only (no external library) | `path_a_md` | `audit-md` → semantic edits → `reorder-md` → `audit-claims` → `verify_contract.py` |
| External library file(s) only (`.bib`/`.ris`/`.enw`/`.json`) | `path_b_external_lib` | `parse` → `dedup` → `format` → `verify_contract.py` |
| Markdown/text manuscript + external library file(s) | `hybrid_md_and_lib` | `parse` → `dedup` → `format` → `renumber-and-audit` (+ `audit-md` if numeric refs exist) → `audit-claims` → `verify_contract.py` |
| LaTeX `.tex` manuscript + external library file(s) | `latex_with_bib` | `parse` → `dedup` → `format` → `renumber-and-audit` → `audit-claims` → `verify_contract.py` |

## 2. Non-Citation Masking Priority Order (Path A & Path B)

Before scanning any Markdown text for `[n]`, `[1,2]`, `[1-3]`, `\cite{...}`, or `[@key]`, `citation_manager.py` masks regions in strict priority order and restores them verbatim after rewriting:

1. Fenced code blocks: `` ```...``` `` and `~~~...~~~`
2. HTML comments: `<!--...-->`
3. Display math: `$$...$$` and `\[...\]`
4. Inline code: `` `...` `` (matching delimiter length)
5. Inline math: `$...$` and `\(...\)`
6. Markdown reference-style link definitions: `[1]: https://...`
7. Markdown full/collapsed reference-style links: `[protocol][1]`, `[1][protocol]`, `[label][]`
8. Markdown inline links & images: `[1](https://...)`, `![caption](path)`

For `.tex` input, `renumber-and-audit` additionally masks unescaped `%` comments, `verbatim`/`Verbatim`/`lstlisting`/`minted` environments and `\verb`/`\verb*`; these constructs are opt-in by file type so a percentage in Markdown prose is not discarded. `inspect` includes per-manuscript and aggregate `masked_regions_summary` / `preflight.protected_region_counts`.

## 3. GB/T 7714—2015 Specification (`--style gbt7714`)

| Entry Type | Type Code | Pattern |
|---|---|---|
| Journal Article (`article`) | `[J]` | `Authors. Title[J]. Journal, Year, Volume(Issue): Pages. DOI.` |
| Conference Paper (`inproceedings`) | `[C]` | `Authors. Title[C]//[Address: ]Proceedings, Year: Pages. DOI.` |
| Monograph / Book (`book`) | `[M]` | `Authors. Title[M]. [Address: ]Publisher, Year[: Pages].` |
| Thesis / Dissertation (`phdthesis`/`mastersthesis`) | `[D]` | `Author. Title[D]. [Address: ]Institution, Year.` |
| Report / Standard / Patent | `[R]` / `[S]` / `[P]` | `Authors. Title[Code]. [Address: ]Source, Year.` |
| Online / Preprint (`misc`/`online`/`electronic`/`webpage`) | `[EB/OL]` | `Authors. Title[EB/OL]. (Year)[AccessDate]. URL.` (`[AccessDate]` emitted when `urldate`/`accessed`/`cite_date` is provided) |

**Bilingual & Punctuation Rules**:
- Up to 3 authors listed; >3 authors truncate after the 3rd with `, 等` (Chinese/CJK record) or `, et al` (English record).
- English authors: `SURNAME INITIALS` without periods (`SMITH J A, PICARD J L`); Chinese authors retain full characters (`张三, 李四, 王五, 等`).
- Volume/issue/pages punctuation: `Year, Volume(Issue): Pages.` (or `Year, Volume: Pages.` / `Year(Issue): Pages.` when only one is present).
- Consecutive numeric citations of length ≥ 3 compress to ranges (`[1, 2, 3]` -> `[1-3]`; length 2 stays `[1, 2]`).

## 4. APA 7th Specification (`--style apa7`)

- **Authors**: 1 author `Last, F. M.`; 2–20 authors `A, B, & C` (comma before `&` even for 2 authors); >20 authors first 19 followed by `, ... LastAuthor` (no `&` after ellipsis). Hyphenated given names format as `J.-L.`.
- **Title Sentence-Case**: Automatically converts Title-Cased English titles to sentence case while preserving `{braced}` terms (e.g., `{CO$_2$}` -> `CO_2`), ALL-CAPS acronyms (`DFT`, `CNN`), alphanumeric/CamelCase tokens (`ResNet`, `PyTorch`), post-colon subtitles, and already-sentence-cased titles.
- **Venue & Links**: Italicized `*Journal*`, `*Volume*(Issue), pages` (en-dash `–`); for books, italicized `*Title*. Publisher.`; DOI formatted as `https://doi.org/<doi>` with no trailing period.

## 5. Clean BibTeX Specification (`--style bibtex`)

- Canonical `@type{citekey, ...}` blocks with braced values `{...}`, normalized `--` page ranges, lowercase normalized DOI, and retained `arxiv_id`/`eprint`/`urldate`.

## 6. Claim-to-Reference Support Ledger (`audit-claims`)

Expected JSON schema (either top-level list or dict under `claims` / `claim_support_table` / `claim_ledger` / `claim_to_reference`):

```json
{
  "claim_support_table": [
    {
      "claim_id": "CLM1",
      "claim_text": "Exact claim sentence or clause from manuscript.",
      "cited_keys": ["he2016"],
      "verdict": "supported",
      "evidence_basis": "Matches Table 2 of he2016 (error reduction from X to Y)."
    }
  ]
}
```

- **Allowed `verdict` enum**: `supported` | `partially_supported` | `mismatched` | `citation_needed`.
- **Integrity Errors (`passed: false`, exit 1)**: missing `claim_id`/`claim_text`, invalid `verdict`, nonexistent `cited_keys` (resolved across canonical keys, `alias_map`, and reordered `[n]` numbers), cited keys with no `--refs` or numeric bibliography pool, `supported`/`partially_supported` with empty `cited_keys`, or empty `evidence_basis` on `supported`/`partially_supported`/`mismatched`.
- **Surfaced Audit Flags (`warnings`, default exit 0)**: lists every `mismatched` and `citation_needed` claim clearly for manuscript revision and `uncertainty` reporting. With `--manuscript`, `anchor_status` checks exact/normalized claim location and `citation_attachment` checks whether listed citations occur in the exact claim sentence; suspected location/attachment issues are heuristic warnings, not proof of semantic failure.

## 7. Explainable Deduplication & Offline Static Audit (`dedup`)

| Signal | Threshold / Rule | Decision | Record Retained |
|---|---|---|---|
| Distinct Part / Report Number | `Part I` vs `Part II`, `（一）` vs `（二）`, or conflicting `number` | `do_not_merge` (`non_merge_near_matches[]`) | Both records kept intact |
| Conflicting DOI despite high similarity | Two normalized DOI values differ and weighted score would auto-merge | `do_not_merge` (`conflicting_doi`) | Prevents same-title/same-Part records with distinct identities being collapsed |
| Normalized DOI identical | Exact match (stripping `https://doi.org/`) | `merge` (score=1.0) | Prefer peer-reviewed journal/conference over preprint; union missing fields |
| Normalized arXiv ID identical | Exact match (`YYMM.NNNNN` / `10.48550/arxiv.*`) | `merge` (score=0.98) | Prefer peer-reviewed version if present; retain `arxiv_id` |
| Weighted `0.55*title + 0.30*author + 0.10*year + 0.05*venue` | Score `>= 0.85` (boost to `0.90` if `title>=0.95 & author>=0.70`) | `merge` | Record exact breakdown & `alias_map` |
| Moderate similarity | Score `0.45..0.84` | `do_not_merge` | Logged in `non_merge_near_matches[]` |

**Static Authenticity Codes**: `DUPLICATE_KEY` (`ERROR`), `BAD_DOI_FORMAT` (`ERROR`), `BAD_YEAR` (`ERROR`), `MISSING_REQUIRED_FIELDS` (`ERROR`/`WARN`), `SUSPICIOUS_METADATA` (`WARN`), `CJK_NO_WESTERN_DOI` (`INFO`, protects domestic CNKI records). The `dedup` CLI writes its JSON before returning rc=1 for `ERROR` findings. In Markdown audit/reorder, dangling citations, invalid spans, duplicate numbers, gaps and first-appearance disorder are hard errors; uncited entries and similarity-based duplicate candidates are warnings with default rc=0.
