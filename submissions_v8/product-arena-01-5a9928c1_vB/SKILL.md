---
name: literature-translation-invariant-engine
description: "Invariant-masked bilingual scientific translation with deterministic formula/citation placeholder locking & restoration, token-safe chunking, cross-section glossary drift scan, and polarity verification. 科研文献不变量掩码双语翻译引擎：公式/引用确定性掩码还原、长文分块续译、跨章节术语回扫与极性校验。"
---

# 科研文献不变量掩码双语翻译引擎（Invariant Engine 版）

通过**确定性不变量掩码与还原 + 长文分块续译 + 跨章节术语与极性双通道校验**，确保公式、引用、数值、术语与逻辑关系零漂移。严禁大意改写或预制答案。

## 触发与边界

- **触发**：科研论文/专利/综述的双语翻译、长文分段续译、术语表强制执行与译文核验。
- **事实底线**：先读 `/input/case.json`、`task.md` 与 `/input/` 真实材料；绝不依据错误标签补造数据。
- **输出位置**：中间文件存 `/app/work`，最终交付存 `/app/output/result.json` 与 `/app/output/bilingual_translation.md`。

## 三步工作流（掩码提取 → 分块直译 → 还原审校）

### 1. 提取分段、构建不变量掩码与分块计划

```bash
python3 -B /skills/weekly-skill/scripts/trans_engine.py extract --input /input --out /app/work/source_pack.json
```

读取 `/app/work/source_pack.json`：
- `term_candidates`：自动抽取的缩写定义与高频领域术语；翻译前先锁定全局 `glossary`（`source_term` → `target_term` → `first_locator`）。
- `chunks`：按 token 安全上限划分的连续批次（含 `seg_ids` 与跨段接续标记）。
- `segments`：每段含 `seg_id`、`section_role`、`source_locator`、`text`、`masked_text`、`mask_map`（将公式/引用/图表号锁为 `⟦FORM_1⟧`、`⟦CITE_1⟧`、`⟦REF_1⟧`）。
- 核对 `/input/case.json` 的 `output_contract` 与 `references/engine_guide.md`。

### 2. 按批次逐段翻译并直写 `/app/output/result.json`

- 推荐基于 `masked_text` 翻译并在译文中原样保留 `⟦...⟧` 占位符（由第 3 步确定性还原，彻底杜绝公式与引用损坏）；也可直接翻译 `text` 原文。
- 直接写入 `/app/output/result.json`：含精确 `case_id`、全部 `output_contract` 字段、锁定 `glossary`、全段双语对照（含 `seg_id`、`source_locator`、`source_text`、`target_text`、`translation_basis`）、诚实 `status`/`sources`/`uncertainty` 与 `changes`。
- 长文按 `chunks` 分批落盘并增量更新 `/app/output/result.json`，避免触及单轮 16384-token 上限。

### 3. 确定性还原、跨章节审校与契约终检

```bash
python3 -B /skills/weekly-skill/scripts/trans_engine.py verify --pack /app/work/source_pack.json --result /app/output/result.json --restore --render-md /app/output/bilingual_translation.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

- `--restore` 将 `result.json` 中全部 `⟦...⟧` 占位符确定性还原为原始公式、引用与图表编号，并自动渲染 `/app/output/bilingual_translation.md`。
- 审校报告中除 JSON 非法/空译文返回 `1` 外，其余全以 `ADVISORY`（退出码 `0`）输出；修补真实漏段、未还原标记、术语漂移或极性丢失后再过 `verify_contract.py`。

## 防错铁律

1. **占位符/锚点零损坏**：使用 `masked_text` 时严禁改写或删掉 `⟦...⟧` 标记；数字、单位、公式与引用必须与原文一致。
2. **术语跨章节一致**：标题、摘要、正文、图注与结论统一执行锁定 `glossary`，首现可括注原文。
3. **逻辑与否定守恒**：严守指代对象、否定词（`not`/`never`/`without`/`unlikely`）、限定强度（`may`/`only`/`partially`）与因果/让步关系。
4. **残缺歧义透明挂起**：扫描件无文本层、图片公式/表格或模糊残缺处标 `[待人工确认]`，写入 `uncertainty` 与 `status`（`partial`/`unverifiable`）。
5. **契约优先**：最终 `/app/output/result.json` 必须通过 `verify_contract.py`（退出码 `0`）。

## 随附资源

- `scripts/trans_engine.py`：跨栏提取、不变量掩码/还原、分块规划、跨章节术语与极性校验、双语 Markdown 渲染引擎。
- `scripts/verify_contract.py`：`output_contract` 与 `case_id` 递归校验脚本。
- `references/engine_guide.md`：掩码协议、跨章节术语规则与异常分级参考。
- `examples/minimal_example.md`：合成最小掩码翻译与还原示例（非正式案例）。
