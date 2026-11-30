# Reading-01 V5：版式复核卡

- [ ] `probe.json` 中的后端状态来自实际探测；没有 tesseract 就明确 OCR 未完成，不能将 attempted 当 applied。
- [ ] `page_coverage` 的页码恰为 `1..page_count`，扫描页是 `null/n/a`；低覆盖页逐行查看原 `text+bbox` 和回补。
- [ ] 标题/摘要位于双栏之前，左栏全部先于右栏；稀疏投稿日期、DOI、作者单位仍按视觉行，不因左右位置强行分栏。
- [ ] 页眉页脚仅在 `marginalia` 中隔离；`*`、`†`、编号脚注、图/表题注、公式编号和句子的边缘续行仍可从正文追溯。
- [ ] 开放表没有要求竖线；核对表头、负号、上下标和空单元格。严格数值空白表的规则不能作为内容正确证明。
- [ ] 跨页组核对连续页、上页表底/本页表顶、同列数；逐页 `source_table_id/source_row/page` 必须仍在。
- [ ] `layout_quality_report.md` 中 formula/font/geometry 三清单逐项看；PUA/CID/U+FFFD 不直接当正常正文。
- [ ] 仅对标红页 `render --pages ...`；PNG 产生后必须真实查看才可写视觉确认。本解析命令本身没有视觉模型。
- [ ] 按 `/input/case.json` 逐字段组装 result.json，未报告、不可判断和材料冲突分别写清；运行 `validate_output.py` 与 `verify_contract.py`。
- [ ] 不把自检或 rc=0 解释为科学语义、视觉质量或正式评测通过；所有标红疑点和未执行检查均如实披露。
