---
name: writing-academic-polisher
description: "Polish English/Chinese academic text, Markdown, LaTeX or JSON under minimal-edit discipline. V5 adds one-command pre-audit of lockable hedges, heuristic negation scopes, numbers/units, formulas/citations and glossary terms; retains merge-aware Jaccard clause reordering, hard invariant checks, heuristic review separation, 4 registers, sentence-level edit ledger and Harbor contract verification. Trigger for academic polishing, grammar/Chinglish fixing, or Writing-02."
---

# Writing-02: 学术语言润色 (`writing-academic-polisher` v5.0)

## 1. 触发边界与四条红线 / Scope & Four Red Lines

- **何时触发 / Activate**: 英文/中文学术稿件（纯文本、Markdown、LaTeX 或 JSON 文本字段）的语言润色、语法与搭配修正、去中式英语、术语与缩写统一、目标语域改写（`journal` / `grant` / `abstract` / `rebuttal`）或 Harbor Writing-02 任务。
- **何时不触发 / Do NOT Activate**: 纯概念问答（未要求改写）、全文双语翻译、凭空补造实验数据或超出原文证据的结论。

严守四条不可妥协的红线：
1. **改得对（True Error Elimination）**：直接修复主谓一致、时态语态、冠词介词、学术搭配、标点与中式英语；原文已准确自然之处保持原样（最小编辑原则）。
2. **说得像（4-Register & Terminology Unity）**：严格贴合目标语域（见 §2 四语域转换表），锁定全篇术语表与首现缩写展开，清零新增 EN/ZH AI 宣传套话（`delve`, `tapestry`, `realm`, `groundbreaking`, `game-changer`, `paramount`, `testament`, `unlock`, `ever-evolving`, `毋庸置疑`, `前所未有`, `里程碑式`, `具有深远意义`）。
3. **没改坏（Smart Clause-Level Stance & Invariant Conservation）**：
   - 允许合法句法重排/从句前置（如 `Although X may reduce Y, Z stayed stable.` → `Z remained stable, although X may reduce Y.`），但**严禁跨分句转移限定词或否定词**（如把 `Method A may improve yield; Method B did not change` 改坏成 `Method A improves yield; Method B may not change`）。
   - 100% 原样守恒数值、正负号、单位（`350 °C` 不可变 `350 K`）、引文（`[1]`, `\cite{}`, `(Author, Year)`）、图表指向（`Fig. 2`, `图 2`）、LaTeX 公式（`$...$`）与锁定术语；尊重科学豁免白名单（`绝对误差`, `绝对温度`, `显著性`, `p < 0.05`, `statistical significance`, `absolute error`）。
4. **讲得清（Mandatory Sentence-Level Diff & Meaning-Preservation Table）**：每次交付必须同时给出**完整可编辑润色稿**与**逐句修订对照台账**（缺一不可）。

---

## 2. 四语域转换手册 / 4-Register Transformation Playbook

若 `/input/case.json` 或 `task.md` 未指明目标语域，默认 `journal` 并在 `uncertainty` 中写明假设。

| `--register` | 场景与读者 | 语态 / 时态与核心转换动作 | 严禁红线 |
|---|---|---|---|
| `journal` | 英文/中文期刊论文（同行审稿人） | EN：自身方法与结果用过去时，公理/图表（`Fig. 2 shows`）用现在时；主动/被动清晰简洁。ZH：客观克制，用“本研究/本文”或无主句替代口语第一人称。 | 禁止缩写词（`don't`）、口语量词（`a lot of`）、AI 宣传词与过度整段重写（字数变动 ≤ 35%）。 |
| `grant` | NSFC / NSF 基金申请书（大同行评审专家） | 问题导向、技术路线清晰；严格区分**已完成前期基础**（过去/现在时）与**拟开展研究计划**（`We will...` / `本项目拟...`）。 | 严禁把“拟验证目标”夸大为“已证明结果”（`register_grant_tense_inflation`）；不凭空编造可行性数据。 |
| `abstract` | 结构化中英文摘要（背景—目的—方法—结果—结论） | 高度紧凑、自包含；删去空壳句（`本文对……进行了深入研究`、`In order to better...`）；首次出现缩写即展开。 | 严禁丢失任何关键定量指标或 `p` 值；严格控字数（字数变动 ≤ 25%）；控制过多第一人称复数。 |
| `rebuttal` | 同行评审逐点回复信（编辑与审稿人；CLI 兼容 `response`） | 礼貌、直接、证据锚定（`We thank the reviewer...`, `We have revised Section 3.2 (p. 6)...`）；每条回应精准对应稿件实改位置。 | 严禁防御性或指责性措辞（`obviously`, `misunderstood`, `clearly wrong`）；严禁虚构未实际完成的修改。 |

---

## 3. 三步直达工作流 / 3-Step Direct-on-Input SOP (64 req / 900s)

> **核心纪律**：先读 `/input/case.json`（确认 `case_id`、`output_contract`、目标语域与术语表）和 `task.md`，直接基于输入文件执行；首轮润色完毕立即写入 `/app/output/result.json` 检查点，再用分级审计定点修复。硬错误才阻断，启发式审查默认 `rc=0`。

### Step 1: 一步预检并锁定原意锚点 / Source-Only Pre-Audit
1. 读取 `/input/case.json` 与 `/input/task.md`，速览 [field_checklist.md](references/field_checklist.md) 与 [polishing_rubric_and_hedging.md](references/polishing_rubric_and_hedging.md)。若输入提供术语表，整理为 `/app/work/glossary.json`（支持 `{"locked": [...], "banned": {"bad": "good"}}` 或 `entries[]`）。
2. 从**原文**一步生成预检锁清单；无术语表时省略 `--glossary`：
```bash
python3 -B /skills/weekly-skill/scripts/polish_auditor.py pre-audit \
  --input /input/<manuscript> \
  --glossary /app/work/glossary.json \
  --out /app/work/pre_audit.json
```
使用报告内 `sentences` 的 `S001...` 作为台账 ID，逐项锁定 `hedges`、`strong_claims`、`scope_markers`、`negations`（含启发式 `scope_window`）、`numeric_units`、`formulas`、`citations`、`cross_references`、`code_urls` 与 `locked_terms`。预检仅 `ADVISORY_ONLY`，不评价原文质量；语义作用域始终 `NEEDS-LLM`。旧 `tokenize` 仅保留作独立兼容入口。

### Step 2: 最小编辑润色与强制修订台账 / Minimal-Edit Polish + Mandatory Edit Ledger
依据预检锁清单、§2 四语域转换手册与 [polishing_rubric_and_hedging.md](references/polishing_rubric_and_hedging.md)（8 类封闭标签：`grammar`, `syntax`, `collocation`, `terminology`, `register`, `conciseness`, `chinglish_fix`, `punctuation`，无改动标 `none`；六级双语确定性阶梯）完成润色并同时落盘：
1. **完整可编辑润色稿**：写入 `/app/output/polished_manuscript.<ext>`（及 `/app/output/result.json` 对应契约字段）。
2. **强制逐句修订与原意守恒台账**：写入 `/app/output/revision_table.md` 与 `/app/output/result.json`（JSON 数组 `revision_table`），每条必须包含全部 7 列：

| `Sent ID` | `Original` | `Revised` | `Edit Category` | `Meaning/Hedge/Num Preserved` | `Rationale` | `Human Confirm` |
|---|---|---|---|---|---|---|
| `S001` | 原句 verbatim | 润色句 verbatim | 封闭标签（如 `grammar, collocation`） | `true`（核实原意/限定强度/数值单位全守恒） | 具体学术/语言学修改依据 | `false`（歧义或术语冲突时 `true`） |

*(JSON 字段对应：`sent_id`, `original`, `revised`, `category`, `meaning_preserved`, `rationale`, `human_confirm`；原意歧义、术语冲突或边界不确定处一律设 `human_confirm: true` 并写入 `uncertainty`。)*

### Step 3: 直连审计门禁与 Harbor 契约终检 / Direct Audit & Contract Gate
`polish_auditor.py audit` 支持直接读取**纯文本 / Markdown / LaTeX / `result.json`**（传入 `result.json` 时自动提取润色正文与 `revision_table`）：
```bash
python3 -B /skills/weekly-skill/scripts/polish_auditor.py audit \
  --original /input/<manuscript> \
  --revised /app/output/result.json \
  --glossary /app/work/glossary.json \
  --register journal \
  --case /input/case.json \
  --report /app/work/audit_report.json

python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
*(若待审润色稿为独立 `.md`/`.tex`/`.txt`，也可传 `--revised /app/output/polished_manuscript.md --revisions /app/work/revisions.json --result /app/output/result.json`。)*

- 分级退出码：默认 `0` = 无硬错误（可有待审警告），`1` = 数值/单位/引文/公式/否定漂移、对齐分句限定/否定迁移、违禁术语或契约缺字段；仅显式 `--strict` 时，AI 套话、语域、过度改写、模糊拆合句或台账缺字段等启发式警告返回 `2`。合法从句前置/后置与高重叠合句先聚合核对，不因重排本身报错。
- **认知分工**：脚本始终返回 `"meaning_check": "NEEDS-LLM"`；Agent 必须亲自复核每一条 `REVIEW_REQUIRED` 与涉及因果/限定/语态的改动，并修清全部错误与可消除警告后再通过 `verify_contract.py`。

---

## 4. 交付物与随附资源 / Deliverables & Bundled Resources

- **必交产物**：`/app/output/result.json`（精确 `case_id` + 全 `output_contract` 字段 + 诚实 `status` / `sources` / `uncertainty` / `change_records`）、`/app/output/polished_manuscript.<ext>`、`/app/output/revision_table.md`。
- **随附脚本与参考**：
  - `scripts/polish_auditor.py`：零依赖 `pre-audit` 锁清单、兼容 `tokenize`、高重叠拆合句 + Jaccard 重排对齐、直接文本/JSON 审计、守恒校验、科学白名单与四语域分级门禁（`--self-test`）。
  - `scripts/verify_contract.py`：递归校验 `/app/output/result.json` 与 `/input/case.json` 契约一致（`--self-test`）。
  - `references/field_checklist.md`：分句前置 vs 真迁移、科学白名单与 `--strict` 门禁现场核对卡。
  - `references/polishing_rubric_and_hedging.md`：8 类修改标签、六级双语确定性阶梯、文体矩阵与术语规范。
  - `examples/minimal_example.md`：最小端到端示例（**示例 — 非正式评测答案**）。
