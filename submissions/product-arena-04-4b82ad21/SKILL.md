---
name: writing-intro-related-work
description: "Evidence-grounded Introduction and Related Work drafting for Writing-08. Indexes .bib/.json/.jsonl/.csv/.md, generates a source-located literature comparison draft, edits result.json directly through a 3-command flow, and audits citations/contracts/placeholders without deleting a good final. Cliché style, chronology, missing Gap/contribution structure, anchors and scope boundaries are rc0 advisories. Use for literature synthesis, research-gap derivation, contribution tracing, or Harbor introduction/related-work cases."
---

# Writing-08 V5：证据先行、直写 `result.json`、非破坏审计

## 1. 适用范围与边界

用于基于真实作者底稿和文献池撰写或核对 Introduction、Related Work、研究空白及贡献。先读取 `/input/case.json`、原任务说明和实际文献/稿件，不依据文件名或领域标签补造事实。仅做格式转换或要求脱离材料编造引用时不应生成学术结论。

起草前先核对 `references/field_checklist.md` 与 `references/synthesis_templates_and_checks.md`。能力包括：跨格式注册表、带定位的文献对比草表、CARS 四段式组织、Gap—局限证据与贡献—正文锚点建议、注册引用核对、占位符和 Harbor 契约检查。脚本能检查结构与字符串，不能替代 Agent 对原文语义、数字及引用元数据的核对；没有材料时明确写 `uncertainty`，不声称完成外部检索。

## 2. 三条命令 + 一次直接编辑

正式流程只有三条 CLI，不需要独立 `evidence_traceability.json` 或中间 `corpus_matrix.json`。Agent 在第 1、2 条命令之间直接编辑 `/app/output/result.json`；这一步是语义写作，不计为脚本命令。

### 第 1 条：建立证据底座并生成对比草表

```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py prepare \
  --input-dir /input \
  --case /input/case.json \
  --result /app/output/result.json \
  --comparison-out /app/work/literature_comparison_draft.md
```

- 读取 `.bib/.json/.jsonl/.csv/.md`，构造注册表，并向 `result.json` 合并 `case_id`、契约必需字段、来源、三表字段及诚实的不确定项。
- 真正从索引记录生成 Markdown 对比草表：每行含文献键、题名、方法路线、原文记录中的假设/优势/局限/数据集，以及 `source_file#citekey=...` 定位。
- 草表只转写已索引字段；破折号表示“该记录没有此字段”，不是科研上的零结果。不会自动把缺字段补成结论，也不会把多条局限拼接成已证实 Gap。
- 重复执行保留已有正文、Gap 和贡献；空的 `related_work_matrix` 才由证据行填充。已有非对象 JSON 或坏 JSON 会失败而不覆盖。

### Agent 直接编辑终稿 JSON

先读草表和原文，再直接写 `/app/output/result.json`，至少维护：

- `introduction_and_related_work`：可编辑 Markdown 正文；引用落在具体论断上。
- `related_work_matrix`：按问题、方法、数据/评价轴比较，而非按年罗列。使用已生成的证据行作底稿，删除无依据比较，不增加材料外事实。
- `gap_to_evidence[]`：能推出时才写；`limitation_citations[]` 使用注册键，`boundary` 声明适用范围，标明作者综合判断。
- `contributions[]`：仅在作者底稿存在时绑定 `author_evidence_anchors[]`（Section/Eq./Table/Fig/Exp），附 `boundary`；缺章节或实验就留空并写不确定性，不编锚点。
- `status/sources/uncertainty/change_records`：保持诚实、可回溯，并保留 case 原契约的其他字段。

正文采用四步：具体技术约束的背景 → 主题/路线对比 → 由所引局限推出的空白 → 与实际锚点一一对应的贡献。套话和按年流水账虽仅为运行建议，仍应在写作时主动避免。

### 第 2 条：直接审计 `result.json`，可选导出 Markdown

```bash
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit \
  --input-dir /input \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json
```

审计直接从 `--input-dir` 重建白名单，避免手工搬运矩阵 JSON；正文与三表均直接读 `result.json`。若任务不需要独立 Markdown，可省略 `--final-out`，JSON 正文仍是主产物。

`HARD_ERROR` 仅限客观错误：

1. 未注册引用：数字、LaTeX、Pandoc、英文/中文、全角/半角、叙述/括号作者年份；表格 Gap 中的未注册来源同样属于此类。
2. 明确未完成占位：`TODO/TBD/XXX/FIXME/[insert/待补充/待完善/[引用待补]`。
3. `case_id` 与 `output_contract` 的值/类型/必需字段错误，以及必需 JSON/路径无法读取等客观输入或契约读写失败。

以下为 `ADVISORY_WARN`，**退出码仍为 0**：套话、流水账节奏、缺/弱 Gap、孤立 Gap、缺贡献、贡献无锚点、缺边界、过强措辞、分类不足或单组过大。Agent 应处理这些建议，但不能为了“过门”虚构材料。

安全写盘保证：硬错误只写 `.review.md` 旁路诊断，保留任何既有 `--final-out`；空正文只提示且不写；通过时即使有建议也原子写出正文。实现中没有“硬错误时删除既有终稿”的分支。硬错误后应修复并复审，而不是把旁路审稿当终稿。

### 第 3 条：独立契约终审

```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

确认 `passed: true`。独立校验器支持递归类型、必需字段和枚举；`oneOf/anyOf/pattern/minimum` 等未完成自动判定的约束列为人工复核提示，不冒充已验证。

## 3. 异常处理

- **文献为空或覆盖不足**：不凭记忆加引用；对比草表如实为空，正文只陈述可支持内容，`status: partial`，列出缺失主题。
- **局限/实验/章节未提供**：草表对应单元为破折号，Gap/贡献留作建议或空表，不以结构门禁迫使补造。
- **引文格式混合**：合法作者年份不因为带撇号、中文或全角括号被截断；同时继续检测 `[@key]`、`\cite{key}` 和 `[n]`。
- **审计失败**：正确旧稿仍在；读取报告定位未注册引用、占位或契约问题，修复 `result.json` 后重跑第 2、3 条。
- **尚无正文**：不会创建空终稿，也不会删已有稿件；先完成实质写作再导出。

## 4. 兼容与自测

主要流程不依赖中间 JSON。为迁移 V3 工作区，仍保留 `build-matrix --input-dir ... --out ...`，以及 `audit` 的可选 `--draft/--matrix/--traceability`；它们不属于推荐三命令路径。

```bash
python3 -B /skills/weekly-skill/scripts/intro_rw_auditor.py --self-test
python3 -B /skills/weekly-skill/scripts/verify_contract.py --self-test
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py --help
python3 /skills/weekly-skill/scripts/intro_rw_auditor.py audit --help
```

零第三方 Python 依赖。内置自检只验证确定性逻辑，不代表真实材料的语义正确、完整 Agent 质量或正式评测结果。
