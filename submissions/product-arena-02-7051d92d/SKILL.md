---
name: writing-academic-polisher
description: "Polish and proofread academic manuscripts (English & Chinese; plain text, Markdown, or LaTeX) under minimal-edit discipline, clause-level hedge & negation migration protection, exact conservation of numbers/units/math/citations/locked glossary terms, scientific whitelist exemptions, AI-cliché & register-aware auditing (journal|grant|abstract|response), sentence-level edit ledgers, and Harbor output_contract verification. Trigger for academic language polishing, grammar/Chinglish fixing, or Writing-02 tasks."
---

# Writing-02: 学术语言润色 (`writing-academic-polisher`)

## 1. 触发边界与核心四原则 / Scope & Four Engineering Pillars

- **触发条件 / Activate**: 英文/中文学术稿件（纯文本、Markdown、LaTeX）的语言润色、语法句法修正、去中式英语、跨章节术语与缩写统一、目标文体/语域适配（期刊论文、基金申请书、中英文摘要、审稿回复信）或 Harbor Writing-02 案例。
- **不触发 / Do NOT Activate**: 纯概念问答（未要求改写）、全文双语翻译、凭空补造实验数据或结论。

融合 `binary-husky/gpt_academic`（LaTeX/Markdown 语法保护与双产物交付）与 `bahayonghang/academic-writing-skills`（`[Script]`/`[LLM]` 认知分离、对称立场忠实、术语治理与去 AI 套话）的工程纪律，严守四条红线：
1. **改得对（True Error Elimination）**：直接修复主谓一致、时态语态、冠词介词、搭配、标点与中式英语，不用模糊改写掩盖错误。
2. **说得像（Register & Terminology Unity）**：贴合目标语域（`journal` / `grant` / `abstract` / `response`），锁定全篇术语表与缩写首次展开规则，清除 AI 宣传套话（`delve`, `tapestry`, `realm`, `groundbreaking`, `game-changer`, `paramount`, `testament`, `unlock`, `ever-evolving`, `毋庸置疑`, `前所未有`, `里程碑式`, `具有深远意义`）。
3. **没改坏（Clause-Level Stance & Invariant Conservation）**：
   - 严防**分句级限定词/否定词迁移**（如前句删 `may`、后句补 `may`）、静默加强结论或静默削弱结论。
   - 100% 守恒数值、正负号、单位（如 `350 °C` 不可变 `350 K`）、引用（`[1]`, `\cite{}`, `(Author, Year)`）、图表指向（`Fig. 2`, `图 2`）、LaTeX 公式（`$...$`）与锁定术语；尊重科学豁免白名单（`绝对误差`, `绝对温度`, `显著性`, `p < 0.05`, `statistical significance`, `absolute error`）。
4. **讲得清（Verifiable Edit Ledger）**：必须同时交付**完整可编辑润色稿**与**逐句修订台账**（`sent_id`, `original`, `revised`, `category`, `rationale`, `meaning_preserved`, `human_confirm`）。

---

## 2. 契约优先工作流 / Contract-First Execution SOP (64 req / 900s)

> **核心纪律**：先读 `/input/case.json` 的 `case_id` 与 `output_contract` 及 `task.md`，直接按契约字段组织交付物；Pass 1 完成后即写 `/app/output/result.json` 检查点，再用 `--strict` 门禁回扫并定点修复。

### Step 0: 读取输入契约与核对卡 / Read Contract & Checklist
1. 读取 `/input/case.json`（锁定 `case_id`、`output_contract`、目标文体与术语表）和 `/input/task.md`。
2. 速览 [field_checklist.md](references/field_checklist.md) 与 [polishing_rubric_and_hedging.md](references/polishing_rubric_and_hedging.md)。

### Step 1: 语法保护分句与缩写盘点 / Syntax-Safe Tokenization
```bash
python3 -B /skills/weekly-skill/scripts/polish_auditor.py tokenize \
  --input /input/<manuscript> \
  --out /app/work/tokenized.json
```
自动保护代码块、LaTeX 公式、`\cite{}`/`\ref{}`、URL 与图表编号，生成确定性句号（`S001`, `S002`, ...）及首现缩写清单。合并输入术语表（用户锁定术语优先级永远高于词频）至 `/app/work/glossary.json`。

### Step 2: 最小编辑逐句润色与修订台账（Pass 1）
依据 [polishing_rubric_and_hedging.md](references/polishing_rubric_and_hedging.md) 的 8 类修改标签（`grammar`, `syntax`, `collocation`, `terminology`, `register`, `conciseness`, `chinglish_fix`, `punctuation`，无改动标 `none`）与六级双语确定性阶梯执行润色：
1. 仅修正确能提升准确性、清晰度、术语一致性或目标语域之处；原句已清晰则保持原样。
2. 严守同级限定强度、因果/相关边界与分句级否定/限定归属；绝不改动任何数值、单位、引用或公式。
3. 将完整可编辑润色稿写入 `/app/output/polished_manuscript.<ext>`，将逐句修订台账写入 `/app/work/revisions.json` 及 `/app/output/revision_table.md`（每条含 `sent_id`, `original`, `revised`, `category`, `rationale`, `meaning_preserved`, `human_confirm`）；原意歧义或术语表冲突处一律标 `human_confirm: true` 并记录到 `uncertainty`。

### Step 3: 确定性分句与严格门禁审计（Pass 2）
按任务文体选择 `--register`（`journal` | `grant` | `abstract` | `response`）并运行严格审计：
```bash
python3 -B /skills/weekly-skill/scripts/polish_auditor.py audit \
  --original /input/<manuscript> \
  --revised /app/output/polished_manuscript.md \
  --glossary /app/work/glossary.json \
  --revisions /app/work/revisions.json \
  --register journal \
  --strict \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/work/audit_report.json
```
- 退出码语义（`--strict`）：`0` = 零错误且零警告；`1` = 硬错误（数值/单位/引用/公式/否定漂移、分句限定词迁移、违禁术语）；`2` = 未复核警告（AI 套话、过度重写、语域违规、修订台账缺字段）。
- **认知边界**：脚本固定输出 `"meaning_check": "NEEDS-LLM"`，绝不代替语义判断；Agent 必须亲自复核每处涉及语态、因果与限定词的改动，并修清全部错误与可消除警告。

### Step 4: Harbor 契约终检 / Contract Gate
确认 `/app/output/result.json` 包含精确 `case_id`、全部 `output_contract` 字段、诚实 `status`（`completed` | `partial` | `unverifiable` | `refused`）、`sources`、`uncertainty` 与 `change_records`，然后执行终检：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 3. 交付物与异常处理 / Deliverables & Fallbacks

- `/app/output/result.json`（全契约字段 + `case_id` + 润色稿 + 修订台账 + 术语表 + 诚实边界记录）
- `/app/output/polished_manuscript.<ext>` 与 `/app/output/revision_table.md`
- **异常边界**：目标文体未指明时默认 `journal` 并在 `uncertainty` 说明；输入含乱码、术语表内部冲突或句意歧义时绝不猜测改写，保留原意或设 `human_confirm: true`。

## 4. 随附资源 / Bundled Resources

- `scripts/polish_auditor.py`：零依赖 Python 3 语法保护分句器与分句级限定/否定迁移、数值单位守恒、科学白名单、AI 套话、语域及 `--strict` 审计器（`--self-test`）。
- `scripts/verify_contract.py`：递归校验 `/app/output/result.json` 与 `/input/case.json` 契约一致（`--self-test`）。
- `references/field_checklist.md`：分句迁移、科学白名单与 `--strict` 门禁核对卡。
- `references/polishing_rubric_and_hedging.md`：8 类修改标签、六级双语确定性阶梯、文体矩阵与修订表字段规范。
- `examples/minimal_example.md`：最小端到端调用示例（**示例 — 非正式评测答案**）。
