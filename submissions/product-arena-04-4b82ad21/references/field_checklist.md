# 交付前现场核对卡

- [ ] 已读 `case.json`、原任务、实际作者材料和文献；没有从文件标签猜研究内容。
- [ ] `prepare` 的对比草表确有文献逐行、字段转写和 `source_file#citekey` 定位；空字段未被脑补。
- [ ] 直接编辑的是 `/app/output/result.json`，正文位于 `introduction_and_related_work`。
- [ ] 背景、分组比较、证据推导 Gap、贡献锚点之间能相互追溯；缺材料用 `uncertainty` 而非伪造内容。
- [ ] 审计只把客观错误当阻断项；所有文体/结构建议已由 Agent 语义复核，rc0 不等于自动照抄建议。
- [ ] 引用与文献注册表逐个匹配，尤其检查 `O'Brien (2023)`、`张伟等（2024）`、`(Author, Year)`、`[@key]`、`\cite{key}` 和数字形式。
- [ ] `TODO/TBD/XXX/FIXME/[insert/待补充` 等明确占位已清理；正常科研词汇没有被当作未完成占位。
- [ ] 硬错误后确认旧终稿未被删，修复的是 `result.json` 后重审，而不是直接提交 `.review.md`。
- [ ] 独立执行 `verify_contract.py`，检查 `passed: true`；人工查看其高级 schema 复核提示。
- [ ] `status/sources/uncertainty/change_records` 反映真实完成范围，没有声称未执行的检索、完整 Agent 对照或榜单成绩。
