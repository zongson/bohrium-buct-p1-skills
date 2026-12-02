---
name: literature-deep-evidence-notes
description: Deep argument-skeleton and evidence-atom literature note engine producing section-aligned summaries, comparative paper cards, claim-condition-evidence triples, and verified anchors under Harbor contracts.
---

# 文献总结与结构化笔记 — 深度论证骨架与证据原子引擎（Deep Evidence Notes）

针对科研论文构建**深度、可比、可检索、可独立复核**的结构化笔记：先通过确定性引擎抽取**章节骨架 + 定量证据原子 + 成立前提/局限句 + 术语缩写表 + 图表索引**，再直连契约合成高质量论文卡片与知识条目。

## 适用边界

- **适用**：任意学科科研论文（PDF/XML/Markdown/JSON/TXT，含双栏、长文、非中文或部分受限文档）的深度结构化笔记、论文卡片、知识点归并与来源核验。
- **不适用**：脱离原文材料的主观编造或无来源断言。

## 三步直连工作流

### 1. 确定性证据原子与章节骨架索引

读取 `/input/case.json`（锁定 `case_id`、`output_contract`）与 `/input/task.md`，执行证据索引器：

```bash
python3 -B /skills/weekly-skill/scripts/paper_indexer.py \
  --input /input --out-dir /app/work/paper_index
```

- 自动处理双栏 PDF 阅读顺序、连字符断词与页眉页脚去噪。
- 产出 `/app/work/paper_index/paper_index.json`（含 `sections`、`glossary_candidates`、`evidence_atoms`、`boundary_cues`、`figure_table_map`、`parse_warnings`）与 `/app/work/paper_index/anchored_text.md`（每段附精确锚点 `[Sxx p.N ¶M]`）。

### 2. 合成多维结构化笔记（直连交付物，零中间层）

结合 `paper_index.json`、`anchored_text.md` 与 `references/note_schema_guide.md`，直接写入：

- **`/app/output/result.json`**（100% 匹配 `case_id` 与 `output_contract`）：
  1. **横向可比论文卡片**：研究问题、数据/样本条件、方法与核心假设、定量主发现（含数值+单位+对照基线）、结论与显式局限。
  2. **原序章节论证笔记**：严格按 `sections` 顺序记录每节目的、核心论断、支撑证据（数值/图表）及 `follows_from` / `leads_to` 论证承接。
  3. **去重归并知识点（Claim–Condition–Evidence）**：将概念、变量、方法、发现拆成可检索原子条目，统一 `glossary_candidates` 缩写（首现 `全称 (ABBR)`）与同义词，**每条结论必绑成立条件与精确 `[Sxx p.N ¶M]` 锚点**。
  4. **可复核边界**：明确区分 `machine_verifiable`（数值/锚点/章节/图表编号）与 `human_review_required`（外部效度/隐含假设/方法公平性）；原文未报告或冲突项如实标 `not_reported`/`uncertain`。
- **`/app/output/structured_notes.md`**：可检索、可直接用于写作与多篇横向对比的 Markdown 笔记（与 `result.json` 零矛盾）。

### 3. 锚点与证据复核 + 官方契约终检

```bash
python3 -B /skills/weekly-skill/scripts/note_auditor.py \
  --index /app/work/paper_index/paper_index.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`note_auditor.py` 仅 JSON 缺失/非法/为空返回非零，其余均为 `ADVISORY`（退出码 `0`）；以 `verify_contract.py` 通过为终检完成。

## 五条核心铁律

1. **论证骨架忠实原文**：严禁套用通用摘要模板覆盖论文原有章节结构与承接逻辑。
2. **结论必绑前提与基线**：不得输出脱离样本、温度/超参条件、对照基线或局限边界的孤立结论。
3. **锚点零幻觉**：每条关键论断与证据原子必须附来自 `anchored_text.md` 的真实 `[Sxx p.N ¶M]` 或 `Fig./Table` 定位。
4. **术语归并与诚实留白**：合并同义词与缩写变体，未报告字段写 `not_reported`/`uncertain`，受限文档注明人工接管位。
5. **预算内早落盘**：在单轮 16,384 tokens 内尽早写入合法 `/app/output/result.json`，再按 `note_auditor.py` 补齐细节。

## 配套资源

- `scripts/paper_indexer.py`：双栏感知章节骨架、证据原子、前提局限与术语缩写索引器。
- `scripts/note_auditor.py`：锚点存在性、章节/数值覆盖与机/人审边界复核器（`ADVISORY` 防卡死）。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/note_schema_guide.md`：多维笔记字段字典、Claim–Condition–Evidence 规范与异常处置。
- `examples/minimal_example.md`：合成最小调用示例（仅作示意，非正式答案）。
