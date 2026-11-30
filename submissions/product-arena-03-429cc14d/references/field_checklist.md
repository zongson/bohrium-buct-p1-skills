# 边界现场核对卡 — Writing-04（自动路由、非引文屏蔽与论断支撑账本）

- **典型陷阱（虚构示意）**：
  1. `/input/` 同时存在 `.md` 稿件与 `.bib`/`.ris` 外部库，却误用单路径导致漏去重或编号不同步；
  2. Markdown 代码围栏（`` ``` `` / `~~~` 内的 `arr[1]`）、行内代码（`` `matrix[3]` ``）、HTML 注释（`<!-- [2] -->`）、Markdown 链接（`[1](url)` 与 `[1]: url`）或 LaTeX 公式（`$x[2]$`、`$$A[1]$$`）被误当作文献引用重排；
  3. 论断与所引文献实际数据/结论不符，或论断支撑表引用了已合并旧键/不存在的键；
  4. 引用式链接 `[protocol][1]` / `[1][protocol]`、LaTeX 注释或 `verbatim`/`\verb` 中的假 `\cite` 被误处理；同题名/同 Part 但 DOI 冲突的记录被高相似度误合并。
- **脚本自动处理（`scripts/citation_manager.py` + `scripts/verify_contract.py`）**：
  1. **Step 1 自动路由（`inspect --input-dir /input`）**：递归扫描 2 层目录，自动判定 `path_a_md` | `path_b_external_lib` | `hybrid_md_and_lib` | `latex_with_bib`，识别行内风格（`numeric_[n]` / `latex_cite` / `pandoc_@key` / `author_year`）并给出即跑命令。
  2. **双入口全覆盖 + 非引文严格屏蔽**：
     - **Path A**：`audit-md` + `reorder-md`（按首次出现双向重排、`[1-3]` 连续区间压缩、默认保留未引条目防静默丢数据，可选 `--drop-uncited`）。
     - **Path B**：`parse`（嵌套大括号 `{CO$_2$}` 状态机）→ `dedup`（多信号加权去重，记录 `merge_decisions` 与 `non_merge_near_matches`，保护 Part I/Part II 与中文 CNKI 文献）→ `format`（精细化 `gbt7714` 含 `[EB/OL]`/`[引用日期]`、`apa7` 含句首大写与 >20 作者省略、`bibtex`）→ `renumber-and-audit`（屏蔽代码/公式，穿透 `alias_map`）。
  3. **论断账本核验（`audit-claims`）**：核对每条 `claim_id` / `claim_text` / `cited_keys` / `verdict` / `evidence_basis`，穿透 `alias_map` 与重排后 `[n]` 编号，阻断不存在的键与无引用的 `supported` 断言，汇总所有 `mismatched` 与 `citation_needed`。
  4. **终审契约核验**：交付前运行 `verify_contract.py /input/case.json /app/output/result.json` 确保 `case_id` 与全部 `output_contract` 字段零缺失。
  5. **V5 严重度与定位提示**：未引条目、相似重复候选及 `anchor_status`/`citation_attachment` 疑似项默认告警 rc=0；无参考池却标 `supported`、非法 DOI/年份、悬空或非法引用为硬错 rc=1，产物先保留再修复。
- **Agent 必须语义裁定**：
  1. 确认每处引用精确落在支撑该论断的句子/分句，而非笼统堆在段尾；
  2. 核对正文论断的数值、条件与所引文献实际内容一致，如实填写 `verdict`（`supported` | `partially_supported` | `mismatched` | `citation_needed`）与 `evidence_basis`；无出处支撑的论断标记 `[CITATION_NEEDED]` 并记录至 `uncertainty`，绝不编造文献或 DOI。
