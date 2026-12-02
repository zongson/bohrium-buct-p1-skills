---
name: literature-summary-structured-notes
description: "从论文生成章节对齐笔记、论文卡片、归并术语知识点与原文锚点。适用于文献总结、结构化笔记、论文卡片与证据核验。Generate section-aligned literature summaries, paper cards, normalized knowledge items, and source anchors."
---

# 文献总结与结构化笔记

将论文转为**对得上、留得住、找得回、用得上**的可复核笔记，忠实原文章节与证据边界。

## 三步直连工作流

### 1. 提取骨架与核对契约
读 `/input/case.json`（`case_id`、`output_contract`），跑骨架工具提取原文章节序、数值、图表与条件线索（排除 `case.json`/`task.md`）：

```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py outline --input /input --out /app/work/outline.json
```

看 `/app/work/outline.json` 的 `sections` 与 `parse_warnings`；遇扫描件、加密或超长文警告按 `references/field_checklist.md` 处理。

### 2. 直接产出结果与可读笔记
依 `/app/work/outline.json`、原文与 `output_contract` 直接写产物（无中间层）：

- **`/app/output/result.json`**（齐全覆盖 `output_contract` 与 `case_id`）：
  - 论文卡片：研究问题、数据/材料、方法前提、发现（数值+基线）、结论局限。
  - 章节笔记：按原文 `sec_id` 与标题顺序记目的、论断、数值/图表与承接。
  - 知识点：原子条目，归并缩写同义词（首现`全称 (ABBR)`），逐条带锚点。
  - 状态边界：明示 `status`、`not_reported`/`uncertain`/冲突与人工接管位。
- **`/app/output/structured_notes.md`**：干净可读 Markdown 笔记，与 `result.json` 一致。

### 3. 复核与契约终检
跑 `audit` 查覆盖/数值/锚点（仅空/坏/缺失报非零，其余 `ADVISORY`），再跑 `verify_contract.py`：

```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py audit --outline /app/work/outline.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

按 `audit` 提示补强漏节、数值或锚点后重跑。

## 五条致命防错铁律

1. **对得上｜禁套通用模板**
   沿用 `outline.json` 原文章节序与承接逻辑，绝不硬套模板。
2. **留得住｜结论必绑条件**
   发现须附精确数值、单位、基线及成立前提与局限。
3. **找得回｜锚点与诚实留白**
   关键条目必给定位（节/页/段/图表/短引）；未报告标 `not_reported`/`uncertain`，禁编造。
4. **用得上｜术语归并与边界**
   统一术语缩写、消除重复矛盾，区分机审与人审（见 `references/field_checklist.md`）。
5. **契约先行｜保底早落盘**
   先保证 `/app/output/result.json` 合法且覆盖 `case_id` 与 `output_contract`，受限材料先存部分结果。

## 配套资源

- `scripts/notes_helper.py`：零硬依赖 `outline` 与 `audit`。
- `scripts/verify_contract.py`：校验 `result.json` 与 `output_contract`。
- `references/field_checklist.md`：字段、锚点、机审/人审与异常处置。
- `examples/minimal_example.md`：合成最小示例（非正式答案）。
