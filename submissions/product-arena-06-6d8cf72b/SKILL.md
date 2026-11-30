---
name: reading-structured-notes
description: "Transform scientific papers (Markdown/TXT/JSON/JATS XML/PDF) into section-aligned summaries, cross-paper comparable Paper Cards, atomic knowledge units, and verbatim-anchored searchable Markdown/YAML + JSON notes. V5 features a friction-free 3-step direct-to-output workflow: deterministic char-span + SHA-256 outline indexing, direct drafting into output_contract-compliant result.json & structured_notes.md, and schema-adaptive direct auditing with 2-tier severity separation (HARD_ERROR vs CRITICAL_REVIEW/ADVISORY) plus Harbor verify_contract.py gating. Activate for literature summarization, paper cards, structured reading notes, or Harbor Reading-10 cases."
---

# Reading-10：文献总结与结构化笔记 (`reading-structured-notes` v5.0)

## 1. 适用边界与工程目标 (Scope & V5 Direct Architecture)

**何时触发**：任务要求将论文转化为章节对齐的结构化笔记、跨论文可比的 Paper Card、可检索的原子知识点清单，或完成 Harbor Reading-10 案例。
**何时不触发**：仅需全文逐段双语翻译，或仅需输出 RDF/TriG 形式化 Nanopublication（请改用对应 Skill）。

V5 针对长论文与多变 `output_contract` 的工程优化核心：**零冗余中转 + 自适应直审 + 两级严重度分流**：
1. **对得上 (Section-Skeleton Fidelity)**：`notes_engine.py outline` 支持 Markdown / TXT / JSON（平铺列表、`paragraphs`、`blocks`、嵌套 `sections -> paragraphs`）/ JATS XML / PDF，保留原文真实章节号与论证承接，为每段分配确定性 `section_id`、`para_id`、精确 Unicode 字符区间 `[char_start, char_end)` 及 12 位 `sha256` 前缀。
2. **直达交付 (Zero Schema Friction)**：直接依据 `/input/case.json` 的 `output_contract` 起草 `/app/output/result.json` 与 `/app/output/structured_notes.md`，**不再强制重写中间专有草稿 JSON**；仅当原子知识卡超过 10 条且存在同义/缩写重复时，才按需运行可选 `dedup-knowledge`。
3. **两级严宽分流 + 可核查审计账 (Zero False-Positive Blocking)**：`audit-notes` 直接审计终稿；V5 报告新增 `requested_field_audit[]`、`evidence_checks[]`、`condition_reviews[]`、`provenance_reviews[]` 与 `conflict_disclosures[]`，每项给出字段路径、`anchor_id`、原文短引/值及处置状态：
   - **`HARD_ERROR`（退出码 `1`）**：仅拦截确凿机械硬错——不存在的 `anchor_id`、原文完全不存在的伪造引文（非空 `quote` 词元重合度 `<35%`）、`case_id` 或 `output_contract` 契约不合规。
   - **`CRITICAL_REVIEW` / `ADVISORY`（退出码 `0`）**：高亮提示供 Agent 语义复核而不错误阻断——疑似数字位序颠倒（如 `41` vs `14`、`2.35` vs `2.53`）、未在 `uncertainty` 中披露的跨章节数值矛盾（如 Abstract `92.4%` vs Table `89.1%`）、疑似他引误标为 `author_work`、以及可选字段建议。
4. **留得住与诚实原则 (Preconditions & Epistemic Honesty)**：显式保留结论成立的前提条件（温度、样本量、数据集划分、对照组），区分 `provenance_role`（`author_work` | `cited_prior_work` | `inferred`）与 `reporting_status`（`reported` | `partially_reported` | `not_reported` | `not_applicable` | `inferred`）；未报告项诚实标注 `not_reported`，绝不补造。

---

## 2. 契约优先与 Harbor 运行规范 (Contract-First Runtime Discipline)

1. **先读真实契约与原文**：优先读取 `/input/case.json`、`task.md`（或 `/input/task.md`）以及 `/input/` 下全部真实文件，确认 `case_id`、`output_contract` 与可选的 `requested_fields`；绝不凭文件名或领域标签臆测内容。
2. **交付路径与预算纪律（64 请求 / 900 秒）**：
   - `/app/output/anchors.json`：Step 1 一次性生成的全量章节与段落锚点索引。
   - `/app/output/result.json`：严格符合 `case.json` 的 `case_id` 与 `output_contract`（附诚实的 `status`、`sources`、`uncertainty`、`change_records`）。
   - `/app/output/structured_notes.md`：带 YAML frontmatter 的可检索结构化笔记。
   - 中间审计报告等可选辅助文件写入 `/app/work/`。

---

## 3. 极简三步直达流水线 (V5 3-Step Direct SOP)

执行前可按需查阅 `references/field_checklist.md`（两级审计与边界核对卡）与 `references/note_schema_and_dictionary.md`（锚点规范与字段字典）。

### Step 1：一条命令构建章节与段落锚点索引 (`outline`)
```bash
python3 -B /skills/weekly-skill/scripts/notes_engine.py outline \
  --input /input/<paper_file> \
  --out /app/output/anchors.json
```
检查 `low_text_warning` 与 `input_format`。若为扫描件/加密 PDF 导致文本密度极低，如实写入 `uncertainty` 并将 `status` 标为 `partial` 或 `unverifiable`。

### Step 2：直接起草最终交付文件（零中间草稿改写）
依据 `/input/case.json` 的 `output_contract` 与 `/app/output/anchors.json`，**直接编写** `/app/output/result.json` 与 `/app/output/structured_notes.md`：
- **章节对齐摘要**：遵循论文原始章节顺序与论证承接；为关键陈述绑定真实 `anchor_id`、短字面引文 `quote` 与 `provenance_role`（`author_work` | `cited_prior_work` | `inferred`）。
- **Paper Card / 结构化字段**：若 `case.json` 或 `task.md` 仅要求局部 `requested_fields`，精确聚焦要求字段；未报告项如实标 `not_reported`，不臆造数字。
- **原子知识点与前提条件**：保留条件限定（温度、压力、样本量、对照组）。*仅当原子知识卡片超过 10 条且存在缩写/同义重复时*，可按需运行保条件去重：
  ```bash
  python3 -B /skills/weekly-skill/scripts/notes_engine.py dedup-knowledge \
    --notes /app/output/result.json \
    --out /app/output/result.json
  ```

### Step 3：直接审计交付文件 + Harbor 契约终检 (`audit-notes` + `verify_contract.py`)
直接对 `/app/output/result.json`（或 `/app/output/structured_notes.md`）运行自适应审计（若希望由 JSON 自动同步渲染 Markdown，可附带 `--out-md /app/output/structured_notes.md`）：
```bash
python3 -B /skills/weekly-skill/scripts/notes_engine.py audit-notes \
  --anchors /app/output/anchors.json \
  --notes /app/output/result.json \
  --case /input/case.json \
  --report /app/work/audit_report.json
```
（若任务仅要求局部子集且未写入 `case.json`，可加 `--requested-fields result,limitation`。）
- 若存在任何 `HARD_ERROR`（退出码 `1`：不存在的 `anchor_id`、伪造引文 `<35%` 重合、或契约缺失）：**必须修复后重跑**。
- 若存在 `CRITICAL_REVIEW`（退出码 `0`）：按结构化台账逐项核对。条件提示须把源条件保留到 `preconditions` 或诚实标 `not_reported`；角色提示只基于当前短引/最相近句，合法“本文结果+他引对比”不误判；跨节冲突必须在 `uncertainty`/`contradictions` 同时披露**两个值和两个 anchor_id**，严禁静默二选一。

最后运行确定性 Harbor 契约门禁：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认返回 `passed: true` 且 `error_count: 0` 后结束交付。

---

## 4. 边界与异常处理 (Edge Cases)

- **自定义 `output_contract` 键名**：直接遵从 `case.json` 的真实字段名编写 `result.json`；V5 `audit-notes` 自动适配 `sections`/`summary`/`card`/`fields`/`findings` 等任意结构，绝不因键名差异误报硬错。
- **跨章节数值矛盾**：例如 Abstract 写 `92.4%` 而 Table/Results 写 `89.1%` 时，必须同时保留两处 `anchor_id` 与原值并写入 `uncertainty`（及可选 `contradictions[]`），严禁静默二选一。
- **作者工作 vs 引用前人工作**：以当前 `quote` 或与陈述最相近的原句判定；引用标记（如 `[12]`、`et al.`）对应的转述必须标 `cited_prior_work`，但同段另一句的作者实验结果仍可合法标 `author_work`。

---

## 5. 随附资源 (Bundled Resources)

- `scripts/notes_engine.py`：零依赖 V5 引擎（`outline` / 可选 `dedup-knowledge` / 直接自适应 `audit-notes` / `--self-test`）。
- `scripts/verify_contract.py`：递归 Harbor `output_contract` 与 `case_id` 精确类型/值校验器（`--self-test`）。
- `references/field_checklist.md`：V5 两级审计与边界现场核对卡。
- `references/note_schema_and_dictionary.md`：锚点格式、自适应字段字典与 Markdown 模板规范。
- `examples/minimal_example.md`：V5 三步直达调用与输出示意（**示例 — 非正式评测答案**）。
- `README.md`：V5 架构升级说明、开源设计对照与独立复现指南。
