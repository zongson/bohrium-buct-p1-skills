# 边界现场核对卡 — Reading-10（v4.0 两级审计与语义裁定清单）

- **典型陷阱 1 — `output_contract` 键名不一致导致重复改写或误阻断**：`case.json` 使用 `sections`/`fields`/`findings` 等自定义字段，若套用僵化模板并先写专有草稿再翻译成 `result.json`，既浪费轮次又容易丢细节。
  - **V4 脚本防线（`notes_engine.py audit-notes`）**：直接读取 `/app/output/result.json` 或 `/app/output/structured_notes.md`，自适应识别 `section_summaries`/`sections`/`summary`、`paper_card`/`card`/`fields`、`knowledge_units`/`atomic_knowledge`/`findings` 及任意嵌套锚点，绝不因键名不同误报硬错；支持 `--requested-fields` 与自动读取 `case.json` 动态裁剪。
- **典型陷阱 2 — 疑似数字位序颠倒误杀合理改写，或放过伪造锚点/引文**：正文 `41 samples` 与笔记 `14 days` 可能是合理改写，但也可能是 `41` 笔误成 `14`；而不存在的 `anchor_id` 或 `<35%` 重合度的伪造引文则是确凿硬错。
  - **V4 两级分流防线**：
    - **`HARD_ERROR`（退出码 `1`）**：仅阻断不存在的 `anchor_id`、伪造引文（词元重合 `<35%`，支持中英文细粒度分词）以及 `case_id` / `output_contract` 契约违规。
    - **`CRITICAL_REVIEW`（退出码 `0`）**：高亮提示 `possible_digit_transposition`（如 `41` vs `14`、`2.35` vs `2.53`）、未在 `uncertainty` 中披露的 `cross_section_conflicts`（如 Abstract `92.4%` vs Table `89.1%`）与疑似他引误标，供 Agent 精准人工复核而不强行阻断导出。
- **典型陷阱 3 — 作者发现与引用背景混写 / 条件被合并丢失**：把引言中的 `[12]` 前人结论写成本文贡献，或去重时将 `T=503 K` 与 `T=553 K` 两条不同条件的知识卡强行压扁。
  - **V4 脚本防线**：保留 `provenance_role`（`author_work` | `cited_prior_work` | `inferred`）与前提条件；仅当原子卡片 > 10 条时按需调用可选 `dedup-knowledge`，按 `(canonical_term_cluster, normalized_conditions)` 分桶去重保留不同实验条件。
- **Agent 必须语义裁定与终审**：
  1. 逐条审阅 `audit-notes` 报告中的 `critical_review`（数字位序、跨节数值矛盾、他引角色），核对原文确认无笔误且矛盾双值已写入 `uncertainty`；未报告项诚实标 `not_reported`。
  2. 最终运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json` 确认 `passed: true`。
