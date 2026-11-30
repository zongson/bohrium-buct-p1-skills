# Reading-01 V5：IR 与确定性规则

## 核心字段

`document_structure.json` 的 `schema_version` 为 `reading-pdf-parser/v5-red`，包含：

- `backend_used/backends/page_count/run_status/uncertainty`：实际选择、探测能力、页数和诚实状态。
- `blocks[]`：`block_id/page/bbox/reading_order/column/text/source/type/garble_flags`；回补块另有 `block_type=recovered_fallback`、`needs_review=true`。
- `marginalia[]`：复现页眉/页脚和独立页码，不用于删除脚注。
- `tables[]`：`table_id/page/bbox/headers/rows/markdown/extraction_method/continues_prev/table_group_id`；保留单页与原行证据。
- `table_groups[]`：`cross_page/member_table_ids/pages/rows_with_provenance`；每个数据行指回 `source_table_id/page/source_row`。
- `sections/equations`，以及 `quality_anomalies.{formula,font,geometry}`。
- `page_coverage[]`：每页恰好一项。`coverage_ratio` 是表格和边缘事项处理后初始值，`final_coverage_ratio` 包含回补；无文字层的两个值均为 `null`，状态 `no_or_sparse_native_text`，不得伪造为 1。
- `low_coverage_pages[]`：初始不足的 `missing_lines`、原页码/bbox 和回补数。
- `quality_summary`：OCR attempted/applied、表内去重行数、重复超额行数、`visual_review_performed=false`。
- `quality_report`：自动 Markdown 报告的真实路径。

## 阈值与边界

1. **双栏**：中央候选中缝位于 `[0.32,0.68]×页宽`，缝宽至少 `max(12pt,0.018×页宽)`；每栏至少 2 行、垂直跨度至少 `max(28pt,0.04×页高)`，垂直重叠至少 `max(12pt,0.015×页高)`。总区块 ≤6 且总文本 <240 字时按稀疏元数据处理。几何宽行、短居中顶部标题以及受保护的底部宽行充当水平分带。
2. **边缘事项**：独立页码可在顶/底约 11% 区域隔离；复现普通页眉页脚必须位于更紧的顶部 5.5%/底部 5.5% 区域，且在 ≥2 页并 ≥40% 页面重复，防止把页内标题当页眉。`Fig/Table/图/表`、公式编号、脚注标记、以小写开头的续行及长句优先保护。
3. **表格**：优先 fitz/pdfplumber 原生表，横线 booktabs 至少 2 条同跨度横线，同一区域最多按三线表解析。纯空白回退要求 ≥3 列且正文纯数值单元格比例 ≥45%，防止把双栏正文 ID 当数字表。表内原生行按中心点去重。
4. **跨页链接**：仅连续页、列数相同、上页表底 >65% 页高且本页表顶 <25% 页高才设置 `continues_prev=true`。这是保守候选链接，不证明科学上一定同表；复核不通过必须保留分组但写不确定性。
5. **覆盖**：原生非空白字符 <40 只标稀疏/无文字，不算百分比。其余页将块、表格单元格、边缘事项与原始视觉行进行字符和 shingle 覆盖核对，默认阈值 0.88。缺失行 `needs_review` 回补后按页重排并保持 `reading_order=1..N`。
6. **异常**：公式仅做编号和 LaTeX 定界符平衡检查；字体检测 PUA/`(cid:N)`/U+FFFD；几何检测非法或越界 bbox 与 <4pt 字体。未检出不等于证明原文无误。
7. **降级**：按 fitz、pdfplumber、pypdf、pdftotext 逐一尝试并记录异常。后三者复杂表格/几何能力受限；pdftoppm 只渲染，tesseract 只在其真实执行后填 OCR 成功。命令不会联网安装。

`validate_output.py --self-test`、`verify_contract.py --self-test` 是零外部依赖；`pdf_parser_toolkit.py --self-test` 覆盖合成几何函数。三者只验证内置确定性逻辑，不能替代真实 PDF 的版式对照、完整 Agent 运行或人工视觉与语义复核。
