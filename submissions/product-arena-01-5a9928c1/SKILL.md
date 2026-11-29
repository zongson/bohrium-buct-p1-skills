---
name: reading-academic-translator
description: "Translate scientific papers and academic literature into verifiable, paragraph-aligned bilingual outputs with schema-adaptive segmentation (Markdown/TXT/JSON/JATS XML/PDF), collision-free placeholder protection (MATH/CODE/URL/CITE/REF/NUM), locked glossary enforcement across sections, exact Fraction SI unit equivalence vs hard-mismatch verification, cross-group numeric swap detection, negation/hedging audit, strict exit-code gating (--strict), and Harbor output_contract verification. Activate for 文献翻译, academic paper translation, bilingual alignment, terminology locking, or Harbor Reading-03 cases."
---

# Reading-03｜科研文献翻译 (`reading-academic-translator` v3.0)

## 1. 定位与触发边界 / Purpose & Scope

- **何时触发 / Activate when**：需要将科研论文、摘要、章节、图表题注或结构化文献翻译为可逐段回溯、术语严格一致、数值/公式/引用零失真的双语结果。
- **何时不触发 / Do NOT activate when**：用户仅要求做概括性摘要/自由改写（非忠实翻译），或仅做单语润色。

### 四大核心工程目标 / Four Engineering Pillars
1. **术语稳（Glossary-Locked Consistency）**：先抽词、再锁表（`lock: true`），支持合并输入自带术语表（最高优先级）；逐批仅注入当前批次命中词条；译后全篇确定性核查标题/摘要/正文/图注一致性。
2. **段落全（1-to-1 Bijection）**：支持 Markdown / 纯文本 / JSON（`paragraphs`/`blocks`/`sections`/数组）/ JATS XML / PDF 自适应切段，赋予固定 `para_id`（`P001`..`Pnnn`）与字符偏移（`char_start`/`char_end`），严禁合并、拆分、漏段或错位。
3. **关系准（Exact SI, Swaps & Modality）**：无碰撞占位保护公式（`[[MATH_k]]`）、代码（`[[CODE_k]]`）、URL/DOI（`[[URL_k]]`）、引文（`[[CITE_k]]`）、图表号（`[[REF_k]]`）与数值单位（`[[NUM_k]]`）；使用 `fractions.Fraction` 精确区分 SI 等价换算（`5 mg ↔ 0.005 g` → `unit_conversion_review` 警告）与真实数值错误（`5 mg → 50 mg` → `ERROR`）；拦截同段跨组数值调换（如 `Group A 12.4% / Group B 8.1%` 错译为 `A组 8.1% / B组 12.4%`）以及否定极性丢失与模态词膨胀。
4. **可核验（Auditability & Honesty）**：交付段落级双语对齐、多义术语译法依据、`human_review_checklist` 与诚实 `uncertainty`；严禁编造缺失或不可读内容。

---

## 2. 契约优先与预算纪律 / Contract-First & Budget Discipline

> **Harbor 运行约束**：64 次模型请求 / 900 秒 / 每次回复 16,384 tokens；严禁依据标签猜测文献内容，严禁在无原文证据处补造译文。

1. **先读真实输入与契约**：读取 `/input/case.json`、`task.md`（或 `/input/task.md`）并列出 `/input/` 全部真实文件，明确源语言、目标语言、自带术语要求及 `output_contract` 全部必填字段与类型。
2. **目录分工**：
   - 中间切片、候选术语表、译文草稿与 QA 报告 → `/app/work/`
   - 最终交付物 → `/app/output/result.json`（含 `case_id`、全部 `output_contract` 字段、`status`、`sources`、`uncertainty`、`change_records`）、`/app/output/bilingual_aligned.md`、`/app/output/glossary_locked.json`。
3. **批次打包与早落盘**：每批翻译 **5–8 个语义连贯段落（约 1,200–2,000 词）**，携带前 1 段滑动上下文与当前批次命中的锁定术语子集；在完成约 50% 进度时先写入一版诚实 `/app/output/result.json` 检查点，预留尾部预算给 `verify --strict` 定向修复与契约验收。

---

## 3. 标准执行流水线 / End-to-End SOP

> 详细术语表 Schema、占位符规则与边界核对要点见 `references/glossary_and_qa_rules.md` 与 `references/field_checklist.md`。

### Step 1：自适应切段与无碰撞占位保护 (`segment`)
```bash
python3 /skills/weekly-skill/scripts/translation_pipeline.py segment \
  --input /input/<source_file> \
  --out /app/work/segments.json
```
自动识别 `.md`/`.txt`/`.json`/`.xml`/`.nxml`/`.pdf`，输出带 `para_id`、`page`、`section`、`block_type`、`char_start`/`char_end`、`continuation_hint` 及 `protected_tokens` 的标准切片。若 `warnings` 提示 PDF 无文字层或 `(cid:N)` 乱码，须如实记录至 `uncertainty`。

### Step 2：两阶段术语抽取与锁定 (`glossary-init`)
```bash
python3 /skills/weekly-skill/scripts/translation_pipeline.py glossary-init \
  --segments /app/work/segments.json \
  --out /app/work/glossary_candidates.json
```
若案例自带术语表，通过 `--existing-glossary` 合并（自带词条始终以 `priority: "case_provided"` 覆盖自动抽词）：
```bash
python3 /skills/weekly-skill/scripts/translation_pipeline.py glossary-init \
  --segments /app/work/segments.json \
  --existing-glossary /input/<case_glossary.json> \
  --out /app/work/glossary_candidates.json
```
审定译名（保留化学式如 `TiO2`、基因/蛋白编号与代码标记 `preserve_verbatim: true`，排除单字母变量与泛化词），写入锁定词表 `/app/output/glossary_locked.json`（每条保留 `"lock": true`）。

### Step 3：上下文感知分批翻译与早落盘
逐批翻译并严格遵守：
1. **严格 1-to-1 `para_id` 对应**：不合并、不拆段、不跳段、不改序；跨页/跨栏断句（`continuation_hint: true`）在上下文中协同理解，仍按原 `para_id` 独立输出。
2. **零失真保留保护项**：公式、代码、URL/DOI、引用标记原样保留；数值与 SI 单位默认保持原单位与有效数字（除非任务明确要求换算）；严禁互换不同实验组（如 Group A / Group B）的数值。
3. **术语全篇一致**：首次出现可采用 `中文译名（English Full Name, ABBR）`，后续按锁定词表统一执行。
4. **逻辑与语气忠实**：严格保留否定极性（`did not significantly improve` ≠ `显著改善`）、谨慎模态（`may suggest` ≠ `必然证明`）、因果与相关区分、让步与前提条件。
5. **不可译诚实标注**：遇到模糊扫描图或损坏字符时输出 `[UNTRANSLATABLE: <reason> @ <para_id>]` 并写入 `uncertainty`。

将译文保存至 `/app/work/translated.json`（含 `aligned_paragraphs[]`），并及早落盘首版 `/app/output/result.json`。

### Step 4：严格门禁核验与契约双验收 (`verify --strict` + `verify_contract.py`)
```bash
python3 /skills/weekly-skill/scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --translated /app/work/translated.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json \
  --strict
```
退出码语义：
- **`0`**：零硬错误且零未决警告（完全通过）。
- **`1`**：存在硬错误（缺/重段、空译/未译抄写、锁定术语漂移、公式/引文/URL/代码丢失、真实数值错误如 `5 mg → 50 mg`、或跨组数值调换 `cross_group_number_swap`）→ **必须修复后重跑**。
- **`2`**（`--strict` 触发）：零硬错误但存在待核查项（如精确 SI 单位换算 `unit_conversion_review`、否定极性或模态词膨胀警告）→ 逐条语义核查并修正，或在 `human_review_checklist` / `change_records` 中写明核查结论。

最后执行 Harbor 契约校验并输出最终 `/app/output/bilingual_aligned.md` 与 `/app/output/result.json`：
```bash
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

---

## 4. 异常处理与边界策略 / Edge-Case Handling

- **扫描件/无文字层/CID 乱码**：在 `segment` 阶段捕获 `warnings`；若无可靠文字层，置 `status: "partial"` 或 `"unverifiable"`，写清受影响页码/段号至 `uncertainty`，绝不猜测补译。
- **既有冲突术语表**：案例/用户指定术语永远优先于自动抽取词条，冲突处理记入 `change_records`。
- **多义词与专业缩写**：在对应段落的 `rationale` 字段简明记录译法依据，提升可核验性。

---

## 5. 附带资源索引 / Bundled Resources

- `scripts/translation_pipeline.py`：`segment` / `glossary-init` / `verify [--strict]` 与对抗 `--self-test` 全流程引擎。
- `scripts/verify_contract.py`：递归校验 `case_id` 及 `output_contract` 全字段规范（`--self-test`）。
- `references/glossary_and_qa_rules.md`：锁定术语表 Schema、保护占位符规范与否定/模态核查口径。
- `references/field_checklist.md`：单位等价换算与跨组数值调换边界现场核对卡。
- `examples/minimal_example.md`：最小合成调用示例（**示例 — 非正式评测答案**）。
