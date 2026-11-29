# 边界现场核对卡 — Writing-04（非引文屏蔽与双入口同步）

- **典型陷阱（虚构示意）**：Markdown 稿件的代码围栏（`` ``` `` / `~~~` 内的 `arr[1]`）、行内代码（`` `matrix[3]` ``）、HTML 注释（`<!-- [2] -->`）、Markdown 链接（`[1](url)` 与 `[1]: url`）或 LaTeX 数学公式（`$x[2]$`、`$$A[1]$$`）被误当作文献引用重排，导致代码或公式被破坏。
- **脚本自动处理（`scripts/citation_manager.py` + `scripts/verify_contract.py`）**：
  1. **双入口全覆盖**：
     - **Path A（单文件 Markdown 数字书目）**：`audit-md`（检出乱序、悬空、未引、重号、断号、重复条目、非法区间）+ `reorder-md`（按首次出现同步重排正文与文末列表，自动将连续 3 条及以上压缩为 `[1-3]`，输出 `old_to_new` 与 `change_records`，默认保留未引条目防静默丢数据，可选 `--drop-uncited`）。
     - **Path B（外部 BibTeX/RIS/EndNote/CSL-JSON 库）**：`parse`（嵌套大括号 `{CO$_2$}` 状态机）→ `dedup`（多信号加权去重，记录 `merge_decisions` 与 `non_merge_near_matches`，保护 Part I/Part II 与中文 CNKI 文献）→ `format`（`gbt7714` / `apa7` / `bibtex`）→ `renumber-and-audit`（同样启用非引文屏蔽，支持 `\cite{...}` 与 `[@key]`）。
  2. **终审契约核验**：交付前运行 `verify_contract.py /input/case.json /app/output/result.json` 确保 `case_id` 与全部 `output_contract` 字段零缺失。
- **Agent 必须语义裁定**：
  1. 确认每处引用精确落在支撑该论断的句子/分句，而非笼统堆在段尾。
  2. 核对正文论断的数值、结论与所引文献实际内容一致；无出处支撑的论断标记 `[CITATION_NEEDED]` 并记录至 `uncertainty`，绝不编造文献或 DOI。
