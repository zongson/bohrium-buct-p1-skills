# 边界现场核对卡 — Reading-10（v3.0 防错与语义裁定清单）

- **典型陷阱 1 — 局部字段假缺失**：`case.json` 或 `task.md` 只要求抽取 `["result", "limitation"]`，却套用全量模板报出一堆未要求字段的假缺失错误。
  - **脚本防线（`notes_engine.py audit-notes`）**：支持 `--requested-fields` 与自动读取 `case.json` 中的 `requested_fields`，动态裁剪校验范围，仅检查任务要求槽位。
- **典型陷阱 2 — 数字位序颠倒与跨章节矛盾**：正文 `41 samples` / `loss 2.35` 被笔误写为 `14 samples` / `loss 2.53`，或 Abstract 宣称 `92.4%` 而 Table/Results 实测 `89.1%` 却被静默掩盖。
  - **脚本防线（`notes_engine.py`）**：`outline` 为每段写入精确 Unicode 字符区间 `[char_start, char_end)` 与 12 位 `sha256` 前缀；`audit-notes` 直接阻断数字位序颠倒（`ERROR: possible_digit_transposition`）并检出跨章节数值冲突（`cross_section_conflicts`）。
- **典型陷阱 3 — 作者发现与引用背景混写 / 条件被合并丢失**：把引言中的 `[12]` 前人结论写成本文贡献，或去重时将 `T=503 K` 与 `T=553 K` 两条不同条件的知识卡强行压扁。
  - **脚本防线（`notes_engine.py dedup-knowledge` & `audit-notes`）**：按 `(canonical_term_cluster, normalized_conditions)` 分桶去重以保留不同实验条件，并对缺失 `anchors`、`provenance_role`（`author_work` | `cited_prior_work` | `inferred`）、`preconditions` 或疑似他引误标为作者工作发出预警。
- **Agent 必须语义裁定与终审**：
  1. 确认所有核心结论的前提条件（温度、样本量、对照组、数据集划分）准确忠实于原文；未报告项标为 `reporting_status: "not_reported"` 且不补造数字。
  2. 最终写入 `/app/output/result.json` 后，务必运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json` 确认 `passed: true`。
