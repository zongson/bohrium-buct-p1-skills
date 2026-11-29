---
name: reading-structured-notes
description: "Transform scientific papers (Markdown/TXT/JSON/JATS XML/PDF) into section-aligned summaries, cross-paper comparable Paper Cards, condition-preserving deduplicated atomic knowledge units, and verbatim-anchored searchable Markdown/YAML + JSON notes. Supports deterministic char-span + SHA-256 anchoring, dynamic requested_fields scoping, digit-transposition & cross-section numeric conflict detection, author-work vs cited-work isolation, and Harbor output_contract verification. Activate for literature summarization, paper cards, structured reading notes, or Harbor Reading-10 cases."
---

# Reading-10：文献总结与结构化笔记 (`reading-structured-notes` v3.0)

## 1. 适用边界与工程目标 (Scope & Four-Pillar Goals)

**何时触发**：任务要求将论文转化为章节对齐的结构化笔记、跨论文可比的 Paper Card、可检索的原子知识点清单，或完成 Harbor Reading-10 案例。
**何时不触发**：仅需全文逐段双语翻译，或仅需输出 RDF/TriG 形式化 Nanopublication（请改用对应 Skill）。

综合 `Future-House/paper-qa` (PaperQA2)、`kaixindelele/ChatPaper` 与 `K-Dense-AI/claude-scientific-writer` 的工程实践，本 Skill 围绕四大核心柱构建零外部依赖的确定性流水线：
1. **对得上 (Section-Skeleton Fidelity)**：`notes_engine.py outline` 支持 Markdown/TXT/JSON（平铺列表、`paragraphs`、`blocks`、嵌套 `sections -> paragraphs`）/JATS XML/PDF，保留原文真实章节号、标题与论证承接，并为每段分配确定性 `section_id`、`para_id`、精确 Unicode 字符区间 `[char_start, char_end)` 及 12 位 `sha256` 前缀。
2. **留得住 (Preconditions, Role & Epistemic Honesty)**：显式保留结论成立的前提条件（温度、样本量、数据集划分、对照组），区分 `provenance_role`（`author_work` | `cited_prior_work` | `inferred`）与 `reporting_status`（`reported` | `partially_reported` | `not_reported` | `not_applicable` | `inferred`）；未报告项诚实标注 `not_reported`，绝不补造。
3. **找得回 (Digit-Fidelity & Cross-Section Audit)**：`audit-notes` 执行动态 `requested_fields` 裁剪（自动读取 `case.json` 或 CLI 参数，避免未要求字段的假缺失告警）、字面引文接地核验、数字位序颠倒检测（如 `41` vs `14`、`2.35` vs `2.53` 触发 `ERROR: possible_digit_transposition`）以及跨章节数值矛盾检测（如 Abstract 与 Results/Table 数值不一致）。
4. **用得上 (Condition-Preserving Dedup & Reusable Export)**：`dedup-knowledge` 归并缩写/同义词（如 `Large Language Model` <-> `LLM`），同时**按实验条件分桶保留**不同条件下的独立知识卡片，最终输出可检索 `structured_notes.md` 与契约合规的 `result.json`。

---

## 2. 契约优先与 Harbor 运行规范 (Contract-First Runtime Discipline)

1. **先读真实契约与原文**：优先读取 `/input/case.json`、`task.md`（或 `/input/task.md`）以及 `/input/` 下全部真实材料，核对 `case_id`、`output_contract` 与可选的 `requested_fields`；绝不凭文件名或领域标签臆测内容。
2. **工作区与交付路径**：
   - 中间索引、草稿与审计报告写入 `/app/work/`。
   - 最终交付写入 `/app/output/`：
     - `/app/output/result.json`：必须包含精确 `case_id`、全部 `output_contract` 必需字段，以及诚实的 `status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty`、`change_records`。
     - `/app/output/anchors.json`：确定性章节与段落锚点索引。
     - `/app/output/structured_notes.md`：带 YAML frontmatter 的可检索结构化笔记。
3. **64 请求 / 900 秒预算纪律**：先用 1 条命令建全量锚点索引，再尽早向 `/app/output/result.json` 写出诚实初版 checkpoint，随后执行去重、内容审计与契约核验并定向修复。

---

## 3. 端到端执行 SOP (Exact CLI Workflow)

执行前建议查阅 `references/field_checklist.md`（边界防错清单）与 `references/note_schema_and_dictionary.md`（字段字典）。

### Step 1：构建自适应章节与段落锚点索引 (`outline`)
```bash
python3 -B /skills/weekly-skill/scripts/notes_engine.py outline \
  --input /input/<paper_file> \
  --out /app/output/anchors.json
```
检查 `low_text_warning` 与 `input_format`。若为扫描件/加密 PDF 导致文本密度极低，诚实记录于 `uncertainty` 并将 `status` 标为 `partial` 或 `unverifiable`。

### Step 2：撰写章节笔记、Paper Card 与原子知识点
基于 `/app/output/anchors.json` 生成 `/app/work/notes_draft.json`：
- `section_summaries[]`：严格按论文原始章节顺序组织，每条 `key_points[]` 绑定 `anchor_id`、原文字面 `quote` 与 `provenance_role`（`author_work` | `cited_prior_work` | `inferred`）。
- `paper_card`：若 `case.json` / `task.md` 指定了局部 `requested_fields`，优先精确覆盖要求字段；未指定时覆盖全部核心维度（含 `reporting_status`、`provenance_role`、`anchors[]`、`quote`）。
- `knowledge_units[]`：每条原子卡片包含 `canonical_term`、`aliases[]`、`category`、`statement`、`preconditions`、`provenance_role`、`anchors[]` 与 `quote`。

### Step 3：保条件同义去重与质量预警 (`dedup-knowledge`)
```bash
python3 -B /skills/weekly-skill/scripts/notes_engine.py dedup-knowledge \
  --notes /app/work/notes_draft.json \
  --out /app/work/notes_deduped.json
```
自动合并同条件下的缩写/别名重复卡片，同时保留不同实验条件下的独立变体（`distinct_condition_variants`），并报告缺失 `anchors` / `provenance_role` / `preconditions` 的卡片。

### Step 4：接地审计、数字位序/跨节冲突核查与 Markdown 导出 (`audit-notes`)
```bash
python3 -B /skills/weekly-skill/scripts/notes_engine.py audit-notes \
  --anchors /app/output/anchors.json \
  --notes /app/work/notes_deduped.json \
  --case /input/case.json \
  --out-md /app/output/structured_notes.md \
  --report /app/work/audit_report.json
```
若任务仅要求特定子集字段且未写入 `case.json`，显式传入 `--requested-fields result,limitation`（支持逗号或空格分隔）。修复所有 `ERROR`（包括任何 `possible_digit_transposition`、未解析锚点或接地失败）及未在 `uncertainty` 中说明的 `cross_section_conflicts`，直至 `passed: true`。

### Step 5：最终契约门禁核验 (`verify_contract.py`)
将定稿写入 `/app/output/result.json` 后，运行确定性契约核验：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认返回 `passed: true` 且 `error_count: 0` 后再结束交付。

---

## 4. 边界与异常处理 (Edge Cases)

- **局部字段请求**：严格遵循 `requested_fields` 范围，不给未要求字段制造假缺失告警或虚构内容。
- **跨章节数值矛盾**：例如 Abstract 写 `92.4%` 而 Table/Results 写 `89.1%` 时，必须同时保留两处 `anchor_id` 与原值并写入 `uncertainty` 与 `contradictions[]`，严禁静默二选一。
- **作者工作 vs 引用前人工作**：凡源自引言/讨论且带引用标记（如 `[12]`、`et al.`）的结论，必须标为 `provenance_role: "cited_prior_work"`，严禁冒充本文实验发现。

---

## 5. 随附资源 (Bundled Resources)

- `scripts/notes_engine.py`：零依赖 V3 引擎（`outline` / `dedup-knowledge` / `audit-notes` / `--self-test`）。
- `scripts/verify_contract.py`：递归 Harbor `output_contract` 与 `case_id` 精确类型/值校验器（`--self-test`）。
- `references/field_checklist.md`：边界现场核对卡（局部字段、数字位序、跨节冲突、作者/他引隔离）。
- `references/note_schema_and_dictionary.md`：锚点格式、字段字典与 Markdown 模板规范。
- `examples/minimal_example.md`：最小调用与输出示意（**示例 — 非正式评测答案**）。
- `README.md`：V3 生态说明、开源架构吸收对照与独立复现指南。
