---
name: writing-citation-manager
description: "Dual-entry academic reference & citation manager (Writing-04): Path A audits and renumbers single-file Markdown numeric bibliographies (`audit-md` / `reorder-md`) with strict non-citation masking for fenced code, inline code, HTML comments, Markdown links, and LaTeX math; Path B parses external BibTeX/RIS/EndNote/CSL-JSON libraries (`parse`), runs explainable bilingual & preprint-vs-journal deduplication plus static authenticity auditing (`dedup`), formats GB/T 7714-2015 / APA 7th / Clean BibTeX (`format`), and synchronizes masked LaTeX/Markdown citations (`renumber-and-audit`). Activate for citation placement, reference renumbering, bibliography deduplication, GB/T 7714/APA conversion, metadata verification, or Harbor Writing-04 cases."
---

# Writing-04｜学术参考文献与引用管理 (`writing-citation-manager`)

## 1. 适用场景与核心能力 (Purpose & Four-Pillar Scope)

**触发条件 (Activate when)**：用户或 Harbor 案例需要检查/插入正文引用、重排单文件 Markdown 数字书目编号、合并去重外部文献库（`.bib`/`.ris`/`.enw`/`.json`）、转换参考文献格式（GB/T 7714-2015、APA 7th、Clean BibTeX）、核验文献元数据真实性或核对“正文论断—所引文献”语义一致性。
**非触发条件 (Do NOT activate when)**：仅需英文润色或语篇改写（不涉及引用管理）、或从零起草整篇引言与相关工作。

本 Skill 融合 `bibtex-tidy`、`zotero-better-bibtex`、`refchecker`、`OneCite` 与 `bib-check` 的工程实践，围绕**挂得对、编得顺、收得净、对得上**四大核心问题构建**双入口确定性引擎**：

1. **挂得对 (Claim-Level Citation Anchoring)**：将每条引用精确锚定到需要来源支撑的具体论断句或分句（支持单引 `[1]`、多引 `[1, 2]`、连续压缩 `[1-3]` 及著者-出版年），严禁笼统堆砌在段落末尾或图表注边缘。
2. **编得顺 (Dual-Entry Bi-Directional Sync + Non-Citation Masking)**：
   - **入口 A（单文件 Markdown 数字书目）**：`audit-md` + `reorder-md` 自动屏蔽跨段代码围栏（`` ``` `` 与 `~~~`）、行内代码（`` `...` ``）、HTML 注释（`<!--...-->`）、Markdown 链接及链接定义（`[1](url)` / `[1]: url`）、行内与行间 LaTeX 数学公式（`$...$` / `$$...$$`），确保 `arr[1]`、`$x[2]$` 绝不被误改，同时按首次出现顺序同步重排正文（含图表注）与文末参考文献列表，并压缩连续 3 条及以上编号（`[1, 2, 3]` -> `[1-3]`）。
   - **入口 B（外部 BibTeX / RIS / EndNote / CSL-JSON 文献库）**：`parse` -> `dedup` -> `format` -> `renumber-and-audit`，同样启用非引文屏蔽，支持 LaTeX `\cite{...}` 与 Markdown `[@key]` 混排同步，自动穿透合并别名表 `alias_map`。
3. **收得净 (Explainable Deduplication & Anti-False-Merge)**：基于规范化 DOI、arXiv ID（含 `10.48550/arxiv.<id>`）与加权标题/作者/年份/刊物得分执行去重；优先保留同行评审期刊/会议元数据并保留 `arxiv_id`；同时输出 `merge_decisions[]` 与 `non_merge_near_matches[]`，显式保护同作者多部分报告（如 Part I / Part II）不被误合并。
4. **对得上 (Bilingual Formatting, Static Audit & Semantic Claim Check)**：支持 **GB/T 7714-2015**（自动区分中文 `等` 与英文 `et al`，`[J]/[C]/[M]/[D]/[EB/OL]` 文献类型标识）、**APA 7th** 与 **Clean BibTeX**；离线静态审计检出 `BAD_DOI_FORMAT`、`BAD_YEAR`、`MISSING_REQUIRED_FIELDS`、`DUPLICATE_KEY`，并对缺乏西方 DOI 的合规中文 CNKI 文献给予 `INFO` 保护而非误判为编造。

---

## 2. Harbor 契约优先工作流 (Contract-First Runtime Discipline)

1. **先读真实契约与输入**：读取 `/input/case.json`、`task.md` 及 `/input/` 下全部真实稿件与文献库文件，记录 `case_id` 与 `output_contract` 的精确字段名、类型和约束；绝不依据文件名或标签臆测内容，绝不编造缺失的文献条目、DOI、作者或页码。
2. **先核对边界现场清单**：开始改稿前阅读 [references/field_checklist.md](references/field_checklist.md) 与 [references/citation_styles_and_rules.md](references/citation_styles_and_rules.md)。
3. **路径与早存档纪律（64 次请求 / 900s / 16,384 tokens）**：
   - 中间解析、去重表与审计日志写入 `/app/work/`。
   - 最终可编辑成品与结构化报告写入 `/app/output/`（包括 `/app/output/result.json` 与修改后的稿件/书目文件）。
   - 跑完首轮确定性脚本后尽早向 `/app/output/result.json` 写入诚实检查点，再完成语义核对、最终重排与契约校验。

---

## 3. 双入口标准执行流程 (Dual-Entry Execution SOP)

根据 `/input/` 中的实际材料选择 **入口 A**、**入口 B** 或二者组合：

### 入口 A：单文件 Markdown 数字书目审计与重排 (Path A: Single-File Markdown)

当输入是一份自带正文 `[n]` 编号和文末 `## References` / `## 参考文献` 列表的 Markdown 稿件时：

#### Step A1：带非引文屏蔽的静态审计
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py audit-md \
  --manuscript /input/manuscript.md \
  --report /app/work/md_audit_before.json
```
自动检出：首次出现乱序（`out_of_order`）、悬空引用（`dangling_citations`）、未引参考文献（`uncited_references`）、重复编号（`duplicate_ref_numbers`）、断号（`numbering_gaps`）、文末重复文献条目（`duplicate_reference_entries`）及非法范围（`invalid_spans`），并输出 `masked_regions_summary` 证明代码/公式/注释/链接均已隔离。

#### Step A2：语义核对与论断级补引 / 纠偏（Agent 裁定）
- 逐条核对悬空引用与未引条目：若文末缺失条目且输入材料无该文献，不得凭空捏造，在正文与 `uncertainty` 中显式标记 `[CITATION_NEEDED: <说明>]`。
- 检查每一处引用位置是否贴合对应论断分句，核对正文结论与所引文献是否一致；对于已发现的文末重复文献，合并并记录修改依据。

#### Step A3：确定性双向重排与连续区间压缩
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py reorder-md \
  --manuscript /app/work/manuscript_edited.md \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/md_reorder_report.json
```
> 若案例明确要求清理未引用条目，可追加 `--drop-uncited`；否则脚本默认保留未引条目于文末并显式记录在 `uncited_references` 中，杜绝静默丢数据。

脚本输出 `old_to_new` 完整映射表、`change_records[]`、`masked_regions_summary` 及 `post_reorder_audit` 复核结果。

---

### 入口 B：外部 BibTeX / RIS / EndNote / CSL-JSON 文献库管线 (Path B: External Libraries)

当输入包含 `.bib`、`.ris`、`.enw`、`.json` 等外部文献库文件时：

#### Step B1：状态机解析与字段规范化
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py parse \
  --inputs /input/refs.bib /input/extra.ris \
  --out /app/work/canonical_refs.json
```
使用大括号深度追踪状态机解析 BibTeX（无损保留 `{CO$_2$}`、`@string` 宏与 `#` 拼接），同步支持 RIS、EndNote/CNKI 标签文本及 CSL-JSON。

#### Step B2：可解释去重与静态真实性审计
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py dedup \
  --input /app/work/canonical_refs.json \
  --out /app/work/deduped_refs.json
```
输出去重后的规范文献库、`merge_decisions[]`、`non_merge_near_matches[]`、`alias_map` 与 `static_issues[]`（`BAD_DOI_FORMAT`、`BAD_YEAR`、`MISSING_REQUIRED_FIELDS`、`DUPLICATE_KEY`、`SUSPICIOUS_METADATA` 及中文 CNKI 文献无西方 DOI 的 `CJK_NO_WESTERN_DOI` 信息提示）。

#### Step B3：按目标规范格式化参考文献
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py format \
  --input /app/work/deduped_refs.json \
  --style gbt7714 \
  --out /app/output/references_formatted.md
```
`--style` 支持 `gbt7714`（GB/T 7714-2015）、`apa7`（APA 第 7 版）与 `bibtex`（规范化 Clean BibTeX）。

#### Step B4：带非引文屏蔽的正文引用同步与审计
```bash
python3 /skills/weekly-skill/scripts/citation_manager.py renumber-and-audit \
  --manuscript /app/work/manuscript_edited.md \
  --refs /app/work/deduped_refs.json \
  --style gbt7714 \
  --case /input/case.json \
  --result /app/output/result.json \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/audit_report.json
```
同步处理 LaTeX `\cite{...}` 与 Pandoc `[@key]`，自动解析 `alias_map` 合并别名、压缩 `[1-3]`、保护代码/公式/链接原样不变，并可同步校核 `case.json` 与 `result.json`。

---

### 终审门禁：Harbor `output_contract` 递归校验（必做）

写完 `/app/output/result.json` 后，**必须**调用内置契约校验器确认 `case_id` 类型/值精确一致且全部必填字段与枚举合法：

```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确保返回退出码 `0`（`"passed": true`）。若存在任何无法核验的条目、字段缺失或材料不足，如实写入 `uncertainty` 并将 `status` 设为 `"partial"` 或 `"unverifiable"`。

---

## 4. 异常处理与边界规则 (Error Handling & Guardrails)

- **缺失条目或悬空引用**：严禁靠记忆补写论文标题或伪造 DOI；保留原始标记并在 `uncertainty` 与 `change_records` 中说明。
- **中文 CNKI 文献无西方 DOI**：不视为虚假文献，保留原始期刊/卷期页并标注需人工在 CNKI/万方二次核验。
- **同名同作者多篇报告（Part I / Part II）**：`dedup` 自动拦截合并并写入 `non_merge_near_matches[]`，严禁人为强行合并。
- **代码/公式/链接含方括号**：全程由 `mask_non_citation_regions` 保护；交付前核对 `masked_regions_summary` 确认零误伤。

---

## 5. 内置资源清单 (Bundled Resources)

- `scripts/citation_manager.py`：零外部依赖 V3 双入口核心引擎（`audit-md`、`reorder-md`、`parse`、`dedup`、`format`、`renumber-and-audit`、`--self-test`）。
- `scripts/verify_contract.py`：零依赖递归 Harbor `output_contract` 与 `case_id` 校验器（`--self-test`）。
- `references/field_checklist.md`：现场边界核对卡（假引文陷阱与 Agent 语义裁定职责）。
- `references/citation_styles_and_rules.md`：GB/T 7714-2015 / APA 7th / Clean BibTeX 格式细则与去重判定矩阵。
- `examples/minimal_example.md`：双入口最小调用示例（**示例 — 非正式评测答案**）。
- `README.md`：独立使用文档、架构说明与本地自测指南。
