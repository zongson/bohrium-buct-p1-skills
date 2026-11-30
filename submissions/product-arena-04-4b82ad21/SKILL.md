---
name: writing-intro-related-work
description: "Draft and audit evidence-grounded Introduction and Related Work sections (Writing-08). build-matrix ingests .bib/.json/.jsonl/.csv/.md into a citation registry and directly writes a column-structured Markdown comparison table, evidence-to-gap skeleton, and contribution-anchor skeleton without chronological listing. audit reads result.json directly and blocks only hard errors: unregistered citations, orphan gaps, unanchored contributions, placeholders, or contract mismatches; style and organization hints remain non-blocking. Use for introduction drafting, thematic related-work synthesis, research-gap derivation, contribution alignment, and citation-grounding checks."
---

# Writing-08｜引言与相关工作写作（V5）

## 1. 触发与边界
- **触发**：基于真实作者底稿与文献池，起草、重构或核查 Introduction、Related Work、Research Gap、Contributions。
- **不触发**：仅润色语句、仅转换书目格式，或要求脱离材料补造论文、DOI、方法、实验结果。
- **原则**：文献事实、作者综合判断和本文贡献分开表述；所有引用来自已核实输入，所有贡献锚定作者材料。

## 2. 一步生成三表证据骨架
`build-matrix` 同时生成 JSON 注册表和 **Markdown 工作草表**，无需 Agent 再手工创建私有中间格式：
1. **多维相关工作对比**：`Theme / Method Route | Representative Works | Problem / Core Assumption | Data / Evaluation | Strength / Trade-off | Concrete Limitation | Evidence Source`。
   按问题或方法路线分组，同段比较假设、数据、优势与局限；**不设置年份列，不按年份逐篇罗列**。
2. **证据推导 Gap**：`Gap ID | Cited Limitation Evidence | Evidence Citations | Derived Gap (Author Synthesis) | Applicability Boundary | Why Unresolved / Verification`。
   只把注册文献中已有局限放入证据列；Gap 必须由这些证据推出，并限定任务、数据与运行条件。
3. **贡献一一锚定**：`Contribution ID | Actual Method / Result Claim | Manuscript Section / Method Anchor | Figure / Table / Experiment Anchor | Scope Boundary | Verification`。
   脚本仅从作者稿件收集章节、`label`、题注等候选锚点，不预写贡献或伪造结果。

Markdown 中的 `TODO` 是显式待核实位，不是答案；填入真实内容后必须全部移除，遗留时审计会阻断正式稿。

## 3. Harbor 三命令低摩擦流程
### Step 1：读取契约并构建注册表 + 三表草稿
先完整读取 `/input/case.json`、`task.md`、作者底稿和全部文献，保留原始 `case_id` 与 `output_contract`，再运行：
```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input \
  --out /app/work/corpus_matrix.json
```
默认同时写出 `/app/work/corpus_matrix.md`；需要自定义路径时，在上述命令末尾追加 `--out-md /app/work/synthesis_skeleton.md`。
检查 `citation_registry`、`taxonomy_skeleton`、`metadata_warnings`、`author_anchor_candidates`；单桶超过 5 篇时沿正交问题/数据轴细分。

### Step 2：围绕三表直接写终稿并早存 checkpoint
将核实后的三表内容转成连贯正文，按 CARS 顺序组织“具体技术约束 → 路线比较 → 证据推导空白 → 可验证贡献”。
- 工作稿：`/app/work/draft.md`；正式结果尽早写入 `/app/output/result.json`。
- `result.json` 原样保留 `case_id` 和全部契约字段，并包含 `related_work_matrix`、`research_gaps`（或 `gap_to_evidence`）、`contribution_matrix`（或 `contributions`）。
- 可直接在 `result.json` 中保留追溯表；仅任务要求时另写 `evidence_traceability.json`，不要重复搬运。
- 引文落在其支撑的具体分句后；仅支撑半句时拆句。缺失内容写入 `uncertainty`，不得用流畅措辞掩盖。

### Step 3：直接审计输出并安全写盘
```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json
```
`--traceability /app/output/evidence_traceability.json` 仅在独立追溯文件确实存在且需要时追加。

### 独立契约终检
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```
确保 `passed: true`、退出码为 0。

## 4. 两级审计：硬错阻塞，文体不阻塞
- **HARD_ERROR（rc=1）**：未注册/编造引文；无 Gap、Gap 无已注册证据或引用未注册来源；无贡献或贡献缺少具体正文锚点；`TODO/TBD/XXX/FIXME/[insert/待补充/待完善/[引用待补]`；`case_id` 或 `output_contract` 错误。
- **ADVISORY_WARN（rc=0）**：套话开头、连续按年/逐篇摘要节奏、比较轴不足、单桶过大、未显式写边界、过强断言。这些只提示精修，绝不阻断或删除有效终稿。
- **安全 `--final-out`**：硬错为 0 时无论是否有文体提示都写正式稿；硬错大于 0 时写 `.review.md` 并移除陈旧正式稿，防止误交付。

## 5. 完成前最小语义复核
- 背景段是否落到真实技术约束，而非仅有领域重要性。
- 每个相关工作段落是否比较同一路线的取舍，而非连续作者/年份摘要。
- 每条 Gap 是否能沿证据列回到注册文献，且适用边界没有超出证据。
- 每条贡献是否只对应作者真实方法、图表或实验，未把他人结果写成本文结果。
- `sources`、`uncertainty`、修改/缺口记录是否与实际执行一致。
- 材料不足时是否诚实交付 `partial`，而不是为追求 `completed` 补造内容。

## 6. 异常处理与资源
- **文献池为空/原文不可读**：不调用记忆补引用；标记 `[CITATION_NEEDED]`，如实使用 `status: partial` 或 `unverifiable` 并说明缺口。
- **贡献结果未提供**：只陈述材料支持的方法与设计，限定“尚待实验验证”，不得预写提升数字。
- **引用元数据冲突**：保留冲突来源并请求作者确认，不静默任选 DOI、年份或题名。
- 起草前按需查阅 `references/field_checklist.md` 与 `references/synthesis_templates_and_checks.md`。
- `scripts/intro_rw_auditor.py` 与 `scripts/verify_contract.py` 均为 Python 3 标准库实现，支持 `--help`、`--self-test`，无联网或第三方依赖。
- `examples/minimal_example.md` 是合成调用示例，**不是正式测试答案**；`README.md` 给出独立使用和自测说明。
