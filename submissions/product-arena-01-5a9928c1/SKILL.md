---
name: reading-academic-translator
description: "Translate scientific literature into verifiable paragraph-aligned bilingual outputs through a V5 3-step workflow: one segment command for schema-adaptive placeholders, glossary locks and a source risk/quality report; direct output_contract-compliant drafting; direct verify with consumptive Fraction numeric matching, cross-group swap detection, SI-equivalence REVIEW_WARN and Harbor contract gating. Activate for 文献翻译, academic translation, bilingual alignment, terminology locking, or Harbor Reading-03."
---

# Reading-03｜科研文献翻译 (`reading-academic-translator` v5.0)

## 1. 定位与 V5 直达架构 / Purpose & V5 Direct Architecture

- **何时触发 / Activate when**：需要将科研论文、摘要、章节、图表题注、表格或结构化文献翻译为可逐段回溯、术语全篇一致、数值/公式/引用零失真的双语结果。
- **何时不触发 / Do NOT activate when**：用户仅要求概括性摘要/自由改写（非忠实翻译），或仅做单语润色。

### V5 四大工程支柱（省轮次 + 零中转 + 零误杀）
1. **一步就绪（1-Command Prep + Preflight）**：`segment --out-glossary ... --quality-report ...` 同时完成多格式自适应切段（MD / TXT / JSON / JATS XML / PDF）、六类无碰撞占位保护（`MATH`/`CODE`/`URL`/`CITE`/`REF`/`NUM`）、初始锁词（`--existing-glossary` 优先）及源文质量报告；报告集中列出段落/页码覆盖、保护项、数值、同段组基线、否定/限定与待锁术语，全部仅 `ADVISORY_WARN`，不阻塞翻译。
2. **直达交付（Direct-to-Output Translation）**：直接分批翻译并写出符合 `/input/case.json` `output_contract` 的 `/app/output/bilingual_translation.md` 与 `/app/output/result.json`（覆盖标题、摘要、正文、图表题注、表格与结论），不再强制先写中间 `/app/work/translated.json` 再二次搬运。
3. **直审分流（Direct-on-Output Adaptive Verify）**：`verify --target` 直接接受 `/app/output/result.json`（自动识别 `aligned_paragraphs`/`bilingual_pairs`/`translations`/`paragraphs`/`segments` 及 `source`/`target`/`zh`/`en`/`translation` 键，并自动读取内嵌锁定术语表）、双语 Markdown 表格/对照稿或纯文本译文，精确区分：
   - **`HARD_ERROR`（退出码 `1`）**：缺/重/多段、空译或大段未译抄写、真实数值错误（`5 mg → 50 mg`）、同段跨组数值调换（`Group A 12.4% / Group B 8.1%` 错译为 `A组 8.1% / B组 12.4%`）、LaTeX/引文/URL/代码丢失、以及跨章节锁定术语漂移。
   - **`REVIEW_WARN`（默认退出码 `0`，仅 `--strict` 时退出码 `2`）**：`fractions.Fraction` 精确 SI 单位等价换算（`5 mg ↔ 0.005 g`、`25 °C ↔ 298.15 K` → `unit_conversion_review`）与否定极性/谨慎模态语义提示，供 Agent 核查而不误阻断。
4. **可核验与诚实边界**：保留多义术语译法依据、完整 `human_review_checklist` 与诚实 `uncertainty`；扫描乱码/缺失处标注 `[UNTRANSLATABLE: <reason> @ <para_id>]`，绝不编造译文。

---

## 2. 契约优先与预算纪律 / Contract-First & Budget Discipline

> **Harbor 运行约束**：64 次模型请求 / 900 秒 / 每次回复 16,384 tokens；严禁依据标签猜测文献内容，严禁在无原文证据处补造译文。

1. **先读真实输入与契约**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）并列出 `/input/` 全部真实文件，确认源/目标语言、自带术语要求及 `output_contract` 全部必填字段与类型。
2. **目录与交付路径**：
   - `/app/work/segments.json`、`/app/work/glossary_template.json`、`/app/work/preflight_report.json`、`/app/work/qa_report.json`：切段索引、初始术语、源文风险/质量报告与终稿核验报告。
   - `/app/output/result.json`：精确匹配 `case_id` 与 `output_contract`（附 `status`、`sources`、`uncertainty`、`change_records`）。
   - `/app/output/bilingual_translation.md`：逐段双语对照定稿（含标题、摘要、正文、图表题注与结论）。
   - `/app/output/glossary_locked.json`（若任务需要独立词表文件，或在 `result.json` 中内嵌 `glossary`）。

---

## 3. 极简三步直达流水线 / V5 3-Step Direct SOP

> 详细术语表 Schema、保护占位符与两级 QA 规则见 `references/glossary_and_qa_rules.md` 与 `references/field_checklist.md`。

### Step 1：一条命令完成切段、锁词与源文预检 (`segment --out-glossary --quality-report`)
```bash
python3 -B /skills/weekly-skill/scripts/translation_pipeline.py segment \
  --input /input/<source_file> \
  --out /app/work/segments.json \
  --out-glossary /app/work/glossary_template.json \
  --quality-report /app/work/preflight_report.json
```
（若案例自带术语表，在同一命令追加 `--existing-glossary /input/<case_glossary.json>` 以 `case_provided` 最高优先级合并；独立的 `glossary-init` 子命令仅作兼容。）
检查 `warnings` 与报告中的 `protected_anchors`、`numeric_anchors`、`cross_group_baseline`、`negation_hedge_anchors`；扫描 PDF 无文字层或 `(cid:N)` 时先降级标记。审定核心术语与化学式（如 `TiO2` 置 `preserve_verbatim: true`），定稿 `/app/output/glossary_locked.json`（每条 `"lock": true`）。

### Step 2：携带锁词与上下文直接翻译至交付文件
按 **5–8 个语义连贯段落/批** 携带前 1 段滑动上下文与当前批次命中锁词，**直接产出** `/app/output/bilingual_translation.md` 与 `/app/output/result.json`（长文在约 50% 进度时先落盘首版 checkpoint）：
1. **全覆盖与 1-to-1 `para_id` 对齐**：完整覆盖标题、摘要、章节正文、图注/表注、表格与结论；不合并、不拆段、不跳段；跨页/跨栏续接（`continuation_hint: true`）在上下文中连贯理解但仍按原 `para_id` 独立输出。
2. **零失真保护项**：公式、代码、URL/DOI、引用标记（`[1, 2]`、`(Smith et al., 2023)`）原样保留；数值与 SI 单位默认保持原单位与有效数字；严禁互换不同实验组（Group A / Group B）的数值。
3. **术语与语气全篇一致**：首次出现可写 `中文译名（English Full Name, ABBR）`，后续按锁定词表统一执行；严守否定极性（`did not significantly improve` ≠ `显著改善`）与谨慎模态（`may suggest` ≠ `必然证明`）。

### Step 3：直审交付文件 + Harbor 契约终检 (`verify --target` + `verify_contract.py`)
直接对 `/app/output/result.json`（或 `/app/output/bilingual_translation.md`）运行确定性核验：
```bash
python3 -B /skills/weekly-skill/scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --target /app/output/result.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json
```
（需要严格门禁拦截全部待审警告时追加 `--strict`。）
- **退出码 `1`（`HARD_ERROR`）**：缺/重段、空译/未译抄写、真实数值错误、跨组数值调换、公式/引文/URL/代码丢失、锁定术语漂移 → **必须修复后重跑**。
- **退出码 `0`（默认）或 `2`（`--strict` 存在 `REVIEW_WARN`）**：逐条核查 `unit_conversion_review`（精确 SI 等价换算）与否定/模态语义提示，确认无误或定向润色后记入 `change_records`。

最后运行 Harbor 契约终检：
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```
确认 `passed: true` 且 `error_count: 0` 后结束交付。

---

## 4. 异常处理与边界策略 / Edge-Case Handling

- **扫描件/无文字层/CID 乱码**：在 `segment` 阶段捕获 `warnings`；若无可靠文字层，置 `status: "partial"` 或 `"unverifiable"`，在受损处标注 `[UNTRANSLATABLE: <reason> @ <para_id>]` 并写入 `uncertainty`。
- **既有冲突术语表**：案例指定术语永远覆盖自动抽词，冲突裁定记入 `change_records`。
- **纯公式/代码/URL 段落**：`verify` 自动豁免纯非自然语言保护块，不会产生"未译抄写"误报。

---

## 5. 附带资源索引 / Bundled Resources

- `scripts/translation_pipeline.py`：V5 引擎（一步 `segment --out-glossary --quality-report` / 兼容 `glossary-init` / 直审 `verify --target [--strict]` / 逐次消耗数值匹配 / `--self-test`）。
- `scripts/verify_contract.py`：递归校验 `case_id` 及 `output_contract` 全字段规范（`--self-test`）。
- `references/glossary_and_qa_rules.md`：锁定术语表 Schema、自适应输入格式、六类占位符与两级 QA 规则。
- `references/field_checklist.md`：单位等价换算、跨组数值调换与两级严重度核对卡。
- `examples/minimal_example.md`：V5 三步直达调用示意（**示例 — 非正式评测答案**）。
