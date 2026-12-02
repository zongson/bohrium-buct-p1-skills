---
name: literature-structured-notes-precision
description: Build section-aligned literature summaries, comparative paper cards, canonicalized knowledge items, and verifiable paragraph-level source anchors under Harbor contracts.
---

# 文献总结与结构化笔记 — 精准锚定精锐版（Anchored Precision Notes）

将真实科研论文转化为**对得上、留得住、找得回、用得上**的可复核结构化笔记，严格忠实原文章节骨架、结论成立前提与证据边界。

## 三步直连工作流

### 1. 版面感知骨架与锚点索引

读取 `/input/case.json`（锁定 `case_id` 与 `output_contract`）及 `/input/task.md`，运行索引工具提取原文章节序、段落锚点 `[Sxx p.N ¶M]`、定量指标、图表引用、术语缩写与条件线索：

```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py outline \
  --input /input --out /app/work/outline.json --indexed-md /app/work/indexed_paper.md
```

- 自动处理双栏 PDF 阅读顺序与页眉页脚去噪，兼容 PDF/XML/MD/JSON/TXT。
- 先查 `/app/work/outline.json` 的 `sections`、`abbreviations` 与 `parse_warnings`，再按 `/app/work/indexed_paper.md` 精读并直接引用精确锚点 `[Sxx p.N ¶M]`。

### 2. 直连契约产出双交付物（零中间层）

依据 `/app/work/outline.json`、`/app/work/indexed_paper.md` 与 `output_contract` 直接生成：

- **`/app/output/result.json`**（100% 覆盖 `output_contract` 与 `case_id`）：
  1. **论文卡片（Paper Card）**：研究问题、数据/样本/材料、方法与成立前提、核心定量发现（数值+单位+基线+统计显著性）、结论与局限。
  2. **章节对齐笔记（Section Notes）**：严格沿用 `outline.json` 原文章节序（`sec_id` + 原标题），提炼目的、关键论断、数据/图表支撑与章节间逻辑承接。
  3. **归并知识点（Knowledge Items）**：拆为可检索原子条目（概念/变量/方法/结论），统一缩写与同义词（首现 `全称 (ABBR)`），消除重复矛盾，逐条附精确锚点。
  4. **可核验边界与状态**：明示 `status`、哪些字段可机审（数值/锚点/标题）与哪些须人审（方法外推/隐含局限），未报告或冲突项标 `not_reported`/`uncertain`。
- **`/app/output/structured_notes.md`**：结构清晰、可检索可横向对比的 Markdown 笔记，与 `result.json` 事实严格一致。

### 3. 轻量复核与官方契约终检

```bash
python3 -B /skills/weekly-skill/scripts/notes_helper.py audit \
  --outline /app/work/outline.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`audit` 仅在 JSON 缺失/非法/为空时返回非零，其余均为 `ADVISORY`（退出码 `0`）；按提示补全漏节、漏数或漏锚点，以 `verify_contract.py` 通过为终检完成。

## 五条防错铁律

1. **对得上｜严禁套模板**：完全跟随论文自身章节序与论证链，不强塞通用八股结构。
2. **留得住｜结论必绑条件**：每条主要发现必附精确数值、基线、实验条件与适用边界。
3. **找得回｜精确锚点与诚实留白**：关键论断必给 `[Sxx p.N ¶M]` 或图表定位；原文未报告标 `not_reported`/`uncertain`，绝不脑补。
4. **用得上｜术语统一与机/人审分离**：统一缩写别名，清晰区分机器可核验项与人工复核项（见 `references/field_checklist.md`）。
5. **契约先行｜预算内早落盘**：在 16,384 tokens 单轮预算内先落盘合法首版 `/app/output/result.json`，再增量完善。

## 配套资源

- `scripts/notes_helper.py`：双栏感知 `outline` 索引器与 `audit` 复核器。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/field_checklist.md`：字段字典、锚点格式、机/人审划分与异常处置。
- `examples/minimal_example.md`：合成最小示例（明确标明为示例，非正式答案）。
