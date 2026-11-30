# 边界现场核对卡 — Reading-01 V5（覆盖率、续表/公式索引与几何/缺字风险）

- **典型失分陷阱（虚构示意）**：
  1. 复杂排版/三线表去重/页眉页脚过滤静默丢弃了页底脚注（`* Corresponding author...`、`1 ...`、`† ...`）、边栏图注（`Fig. 2.` / `表 1`）、公式行 `(1)` 或正文续行，导致后续抽取缺关键条件或数值。
  2. 某页左右仅有少量短行（稀疏双栏，如投稿日期与 DOI），误拆双栏顺序，或把表内文本重复混入正文。
  3. 某页同时含原生文字与扫描插表/字体乱码，或跨页续表被误拆。
- **脚本自动防线（`pdf_parser_toolkit.py` v5.0）**：
  1. **逐页原生文本覆盖率对账（Coverage Reconciliation）**：每页将 `parsed_blocks + tables + marginalia` 的非空白字符及逐行内容与原始原生文本比对；凡 `coverage_ratio < 0.88`，自动记入 `low_coverage_pages[]`、列出精确 `missing_lines[]`，并默认追加 `block_type: "recovered_fallback"`（`needs_review: true` + 精确 `page`/`bbox`），确保零静默丢字。
  2. **安全页眉/页脚过滤**：顶部/底部边缘行凡含**脚注标记（`1`, `*`, `†`, `注：`, `Corresponding author`）、图表题注（`Fig.`, `Table`, `图`, `表`）、公式编号 `(1)` 或正文续行**一律强制保留在正文中，只隔离真正复现页眉页脚与独立页码。
  3. **稀疏双栏守卫 + 开放三线表恢复 + 非重叠 OCR**：要求左右栏均 ≥ 2 行、足够垂直跨度与重叠及清晰中缝才分栏；依次启用 `find_tables` → `booktabs_vector` → `whitespace_alignment` 并原子去重表内块；定向非重叠 OCR 覆盖保留 `garbled_provenance`。
  4. **V5 一步布局报告**：`parse` 自动写 `layout_quality_report.md`，覆盖每页恢复前覆盖率、相邻页续表候选配对、公式页码索引，以及真实后端 bbox 溢出/极端字号/PUA-CID-U+FFFD 风险。所有几何项均为 `ADVISORY_WARN`，默认 rc=0；扫描页不伪记 0% 覆盖率，无精确后端时明确 `unavailable`。
- **Agent 必须定向视觉裁定（仅针对标红页）**：
  ```bash
  python3 -B /skills/weekly-skill/scripts/pdf_parser_toolkit.py render \
    --input /input/<target.pdf> --pages <low_cov_or_suspect_pages> --dpi 180 --out-dir /app/work/pages
  ```
  核对 `low_coverage_pages` 中的 `recovered_fallback` 块、合并单元格空位、负号、上下标、希腊字母及 `continues_prev: true` 跨页续表行边界；客观看不清处标注 `[UNREADABLE: pN bbox=...]` 并如实写入 `uncertainty`，最后跑完 `validate_output.py`（`--structure` 可选）与 `verify_contract.py`。
