# Minimal Invocation Example — Writing-04 (`writing-citation-manager`)

> **示例说明（Synthetic Example — 非正式评测答案）**：以下为最小合成样例，分别演示 Path A（单文件 Markdown 数字书目重排）与 Path B（外部 BibTeX 文献库去重与格式化），仅用于说明接口与输出结构，不冒充正式评测答案。

---

## Path A：单文件 Markdown 数字书目审计与重排 (示例)

### 1. Synthetic Input (`/input/draft.md`)

```markdown
Surface binding governs selectivity [3, 1, 2]. Code `arr[1]` and math $x[2]$ must stay intact.

## References

[1] Author A. Binding descriptors. Chem. Sci., 2021.
[2] Author B. Kinetic scaling. J. Catal., 2022.
[3] Author C. Interface model. Nat. Catal., 2020.
```

### 2. Invocation

```bash
python3 /skills/weekly-skill/scripts/citation_manager.py audit-md \
  --manuscript /input/draft.md --report /app/work/md_audit.json

python3 /skills/weekly-skill/scripts/citation_manager.py reorder-md \
  --manuscript /input/draft.md \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/md_reorder.json
```

### 3. Illustrative Output (`/app/output/updated_manuscript.md` — 示例)

```markdown
Surface binding governs selectivity [1-3]. Code `arr[1]` and math $x[2]$ must stay intact.

## References

[1] Author C. Interface model. Nat. Catal., 2020.
[2] Author A. Binding descriptors. Chem. Sci., 2021.
[3] Author B. Kinetic scaling. J. Catal., 2022.
```

---

## Path B：外部 BibTeX 去重、格式化与正文同步 (示例)

### 1. Synthetic Input (`/input/refs.bib`)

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
```

### 2. Invocation Pipeline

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

python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

### 3. Illustrative Output (`/app/output/references_formatted.md` — 示例)

```text
[1] HE K, ZHANG X, REN S, et al. Deep Residual Learning for CO_2 Recognition[J]. CVPR, 2016: 770-778. DOI: 10.1109/CVPR.2016.90.
```
