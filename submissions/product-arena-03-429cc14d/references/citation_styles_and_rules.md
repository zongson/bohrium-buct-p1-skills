# Citation Style Specs, Non-Citation Masking & Deduplication Matrix (`writing-citation-manager`)

## 1. Non-Citation Masking Priority Order (Path A & Path B)

Before scanning any Markdown text for `[n]`, `[1,2]`, `[1-3]`, `\cite{...}`, or `[@key]`, `citation_manager.py` masks regions in strict priority order and restores them verbatim after rewriting:

1. Fenced code blocks: `` ```...``` `` and `~~~...~~~`
2. HTML comments: `<!--...-->`
3. Display math: `$$...$$` and `\[...\]`
4. Inline code: `` `...` `` (matching delimiter length)
5. Inline math: `$...$` and `\(...\)`
6. Markdown reference-style link definitions: `[1]: https://...`
7. Markdown inline links & images: `[1](https://...)`, `![caption](path)`

## 2. GB/T 7714—2015 Quick Specification (`--style gbt7714`)

| Entry Type | Type Code | Pattern |
|---|---|---|
| Journal Article (`article`) | `[J]` | `Authors. Title[J]. Journal, Year, Volume(Issue): Pages. DOI.` |
| Conference Paper (`inproceedings`) | `[C]` | `Authors. Title[C]//Proceedings, Year: Pages. DOI.` |
| Monograph / Book (`book`) | `[M]` | `Authors. Title[M]. Publisher, Year.` |
| Thesis / Dissertation (`phdthesis`/`mastersthesis`) | `[D]` | `Author. Title[D]. Institution, Year.` |
| Report / Standard / Patent | `[R]` / `[S]` / `[P]` | `Authors. Title[Code]. Source, Year.` |
| Online / Preprint (`misc`) | `[EB/OL]` | `Authors. Title[EB/OL]. (Year). URL.` |

**Bilingual Rules**:
- Up to 3 authors listed; >3 authors truncate after the 3rd with `, 等` (Chinese) or `, et al` (English).
- English author names: `SURNAME INITIALS` without periods (`HE K, ZHANG X, REN S, et al.`).
- Consecutive numeric citations of length ≥ 3 compress to ranges (`[1, 2, 3]` -> `[1-3]`; length 2 stays `[1, 2]`).

## 3. APA 7th Quick Specification (`--style apa7`)

- 1 author: `Last, F. M. (Year). Title. *Journal*, *Volume*(Issue), pages. https://doi.org/...`
- 2–20 authors: `A, B, & C`; >20 authors: first 19, `...`, last author.
- En-dash `–` used for page ranges.

## 4. Clean BibTeX Specification (`--style bibtex`)

- Canonical `@type{citekey, ...}` blocks with braced values `{...}`, normalized `--` page ranges, normalized lowercase DOI, and retained `arxiv_id`/`eprint`.

## 5. Explainable Deduplication Decision Matrix (`dedup`)

| Signal | Threshold / Rule | Decision | Record Retained |
|---|---|---|---|
| Distinct Part / Report Number | `Part I` vs `Part II`, `（一）` vs `（二）`, or conflicting `number` | `do_not_merge` (logged in `non_merge_near_matches[]`) | Both records kept intact |
| Normalized DOI identical | Exact match (stripping `https://doi.org/`) | `merge` (score=1.0) | Prefer peer-reviewed journal/conference over preprint; union missing fields |
| Normalized arXiv ID identical | Exact match (`YYMM.NNNNN` / `10.48550/arxiv.*`) | `merge` (score=0.98) | Prefer peer-reviewed version if present; retain `arxiv_id` |
| Weighted score `0.55*title + 0.30*author + 0.10*year + 0.05*venue` | Score `>= 0.85` (boost to `0.90` if `title>=0.95 & author>=0.70`) | `merge` | Record exact score breakdown & `alias_map` |
| Same author + moderate title similarity | Score `0.45..0.84` | `do_not_merge` | Logged in `non_merge_near_matches[]` |

## 6. Offline Static Authenticity Audit Rules

- `DUPLICATE_KEY` (`ERROR`): Case-insensitive citekey collision.
- `BAD_DOI_FORMAT` (`ERROR`): Present DOI fails `^10\.\d{4,9}/\S+$`.
- `BAD_YEAR` (`ERROR`): Missing or outside `1500..2030`.
- `MISSING_REQUIRED_FIELDS` (`ERROR`/`WARN`): Missing `title`/`authors` (`ERROR`), or `article` missing `journal` (`WARN`).
- `CJK_NO_WESTERN_DOI` (`INFO`): Valid Chinese/CNKI papers lacking Western DOIs are never falsely flagged as fabricated.
