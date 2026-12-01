---
name: literature-translation
description: "Verifiable bilingual scientific literature translation with terminology lock, paragraph-level alignment, anchor preservation, and audit. 科研文献可核验双语翻译技能，聚焦术语锁定、逐段对照、锚点保真与质量核验。"
---

# 科研文献可核验双语翻译

将真实科研文献译为**术语稳、段落全、关系准、可核验**的双语成品，适配单轮容器预算，严禁大意改写或预制答案。

## 触发与边界

- 收到文献翻译、双语对照、长文分段续译或译文核验任务时启用。
- 先读 `/input/case.json`、`task.md` 与 `/input/` 真实原文，仅以原文为事实依据。
- 中间文件写入 `/app/work`，最终成品写入 `/app/output`（`result.json` 与 `bilingual_translation.md`）。

## 三步直连工作流

### 1. 分段提取锚点并锁术语表

```bash
python3 -B /skills/weekly-skill/scripts/trans_helper.py segment --input /input --out /app/work/segments.json
```

读 `/app/work/segments.json`（含 `seg_id`、`source_locator`、`text`、`anchors`、`warnings`），翻译前锁定领域术语表（`source_term` → `target_term` → `first_locator`），并核对 `references/field_checklist.md` 与 `output_contract`。

### 2. 逐段双语翻译直出成品

按 `segments.json` 顺序逐段翻译（含标题、摘要、正文、图注、表头、公式说明与引用），直接写入：
- `/app/output/result.json`：含 `case_id`、`output_contract` 全部字段、术语表、段级双语对照与定位、诚实 `status`/`sources`/`uncertainty` 与 `changes`。
- `/app/output/bilingual_translation.md`：按段号与定位排版的可读双语对照稿及术语表。

长文分批续译并尽早落盘 `/app/output/result.json`，避免触达 16384-token 上限。

### 3. 审计与契约终检

```bash
python3 -B /skills/weekly-skill/scripts/trans_helper.py audit --segments /app/work/segments.json --result /app/output/result.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

`audit` 仅在 JSON 非法或空译文时返回 1，其余差异输出 `ADVISORY`（返回 0）；修补漏段、锚点遗漏或术语漂移后再过 `verify_contract.py`。

## 防错铁律

1. **术语锁死**：标题、摘要、正文、图注与结论对同一概念复用唯一 `target_term`，首现可括注原文。
2. **段号全覆盖**：一对一覆盖 `segments.json` 全段与 `source_locator`，不漏段、不合段、不重翻。
3. **关系锚点保真**：严守指代、因果/让步与否定限定（`not`/`may`/`unlikely`/`significant`），原样保真数字、单位、公式、图表号及引用（`[1]`、`(Smith et al., 2020)`）。
4. **残缺歧义挂起**：无文本层、OCR 乱码、图片公式/表格或歧义标 `[待人工确认]`，写入 `uncertainty` 与 `status`（`partial`/`unverifiable`），绝不猜译。
5. **契约优先**：结构与字段服从 `output_contract` 与 `case_id`，绝不交空译文。

## 随附资源

- `scripts/trans_helper.py`：零依赖分段、锚点提取与译文审计微工具。
- `scripts/verify_contract.py`：`result.json` 契约校验脚本。
- `references/field_checklist.md`：术语、对齐、锚点与异常速查清单。
- `examples/minimal_example.md`：合成最小双语翻译示例（非正式答案）。
