# Minimal Invocation Example — Writing-04 (`writing-citation-manager` v5.0)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为最小合成样例，演示 V5 `inspect` 一键自动路由、Path A 单文件 Markdown 重排、Path B 外部 BibTeX 去重与格式化、以及 `audit-claims` 论断支撑表核验，仅用于说明接口与输出结构，不冒充正式评测答案。

---

## Step 1：一键自动路由 (`inspect`)

```bash
python3 /skills/weekly-skill/scripts/citation_manager.py inspect \
  --input-dir /input \
  --out /app/work/inspect_report.json
```

**Illustrative JSON Excerpt（示例）**：
```json
{
  "recommended_workflow": "hybrid_md_and_lib",
  "detected_inline_styles": ["pandoc_@key", "author_year"],
  "has_references_section": false,
  "ready_to_run_commands": [
    "python3 /skills/weekly-skill/scripts/citation_manager.py parse --inputs /input/refs.bib --out /app/work/canonical_refs.json",
    "python3 /skills/weekly-skill/scripts/citation_manager.py dedup --input /app/work/canonical_refs.json --out /app/work/deduped_refs.json",
    "python3 /skills/weekly-skill/scripts/citation_manager.py format --input /app/work/deduped_refs.json --style gbt7714 --out /app/output/references_formatted.md"
  ]
}
```

---

## Path A：单文件 Markdown 数字书目审计与重排 (示例)

### Synthetic Input (`/input/draft.md`)
```markdown
Surface binding governs selectivity [3, 1, 2]. Code `arr[1]` and math $x[2]$ must stay intact.

## References

[1] Author A. Binding descriptors. Chem. Sci., 2021.
[2] Author B. Kinetic scaling. J. Catal., 2022.
[3] Author C. Interface model. Nat. Catal., 2020.
```

### Invocation
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py audit-md \
  --manuscript /input/draft.md --report /app/work/md_audit.json

python3 /skills/weekly-skill/scripts/citation_manager.py reorder-md \
  --manuscript /input/draft.md \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/md_reorder.json
```

### Illustrative Output (`/app/output/updated_manuscript.md` — 示例)
```markdown
Surface binding governs selectivity [1-3]. Code `arr[1]` and math $x[2]$ must stay intact.

## References

[1] Author C. Interface model. Nat. Catal., 2020.
[2] Author A. Binding descriptors. Chem. Sci., 2021.
[3] Author B. Kinetic scaling. J. Catal., 2022.
```

---

## Path B + `audit-claims`：外部文献库去重、格式化与论断支撑表核验 (示例)

### Synthetic Input (`/input/refs.bib`)
```bibtex
@article{he2016resnet,
  author = {He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  title = {Deep Residual Learning for {CO$_2$} Recognition},
  journal = {CVPR},
  year = {2016},
  pages = {770-778},
  doi = {10.1109/CVPR.2016.90}
}
@misc{he2015resnet_arxiv,
  author = {He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  title = {Deep Residual Learning for {CO$_2$} Recognition},
  year = {2015},
  eprint = {1512.03385}
}
@online{nist2024web,
  author = {Smith, J.A. and Picard, Jean-Luc},
  title = {Thermochemical Reference Database for {DFT} Benchmarks},
  year = {2024},
  urldate = {2026-03-15},
  url = {https://data.nist.gov/thermo}
}
```

### Synthetic Claim Ledger (`/app/work/claim_support.json`)
```json
{
  "claim_support_table": [
    {
      "claim_id": "CLM1",
      "claim_text": "Residual skip connections ease optimization of very deep networks.",
      "cited_keys": ["he2015resnet_arxiv"],
      "verdict": "supported",
      "evidence_basis": "Verified in he2016resnet (merged alias he2015resnet_arxiv)."
    },
    {
      "claim_id": "CLM2",
      "claim_text": "Catalyst lifetime exceeds 10,000 h under industrial conditions.",
      "cited_keys": [],
      "verdict": "citation_needed",
      "evidence_basis": "No source in input library validates this operational lifetime figure."
    }
  ]
}
```

### Invocation Pipeline
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py parse \
  --inputs /input/refs.bib --out /app/work/canonical_refs.json

python3 /skills/weekly-skill/scripts/citation_manager.py dedup \
  --input /app/work/canonical_refs.json --out /app/work/deduped_refs.json

python3 /skills/weekly-skill/scripts/citation_manager.py format \
  --input /app/work/deduped_refs.json --style gbt7714 --out /app/output/references_formatted.md

python3 /skills/weekly-skill/scripts/citation_manager.py renumber-and-audit \
  --manuscript /input/draft_tex.md --refs /app/work/deduped_refs.json \
  --style gbt7714 --case /input/case.json --result /app/output/result.json \
  --out-manuscript /app/output/updated_manuscript.md --report /app/work/audit_report.json

python3 /skills/weekly-skill/scripts/citation_manager.py audit-claims \
  --claims /app/work/claim_support.json \
  --refs /app/work/deduped_refs.json \
  --report /app/work/claims_audit.json

python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

### Illustrative Formatted Output (`/app/output/references_formatted.md` — 示例)
```text
[1] HE K, ZHANG X, REN S, et al. Deep Residual Learning for CO_2 Recognition[J]. CVPR, 2016: 770-778. DOI: 10.1109/cvpr.2016.90.
[2] SMITH J A, PICARD J L. Thermochemical Reference Database for DFT Benchmarks[EB/OL]. (2024)[2026-03-15]. https://data.nist.gov/thermo.
```
