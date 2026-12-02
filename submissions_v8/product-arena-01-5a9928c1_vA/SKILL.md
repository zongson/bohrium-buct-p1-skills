---
name: literature-translation-streamline
description: "Verifiable bilingual scientific literature translation with column-aware segmentation, automatic term mining, anchor/polarity audit, and one-shot bilingual Markdown rendering. 科研文献可核验双语翻译技能（极简双核版）：跨栏分段、自动术语挖掘、锚点与极性审计、一键双语渲染。"
---

# 科研文献可核验双语翻译（Streamline 双核版）

将真实科研文献译为**术语稳、段落全、关系准、可核验**的双语成品。严禁大意改写、漏段跳译或预制答案。

## 触发与边界

- **触发**：文献翻译、双语段落对照、长文分段续译或译文质量核验。
- **事实底线**：先读 `/input/case.json`、`task.md` 与 `/input/` 真实原文；不凭标题或领域标签臆测内容。
- **路径约定**：中间文件放 `/app/work`，最终成品放 `/app/output/result.json` 与 `/app/output/bilingual_translation.md`。

## 三步直连工作流

### 1. 跨栏分段 + 锚点提取 + 自动术语挖掘

```bash
python3 -B /skills/weekly-skill/scripts/trans_toolkit.py prepare --input /input --out /app/work/segments.json
```

读取 `/app/work/segments.json`：
- `segments`：含 `seg_id`、`source_locator`、`continues_from_prev`、`text`、`anchors`（数字单位、引用、图表号、公式、否定/限定词）。
- `term_candidates`：自动挖掘的高频多词术语与 `Full Term (ABBR)` 候选。
- 翻译前先基于 `term_candidates` 与原文锁定唯一术语表（`source_term` → `target_term` → `first_locator`），并对照 `output_contract` 与 `references/translation_checklist.md`。

### 2. 逐段双语翻译直写 `result.json`

按 `segments.json` 顺序逐段翻译（覆盖标题、摘要、正文、图注、表头、公式说明与引用），直接写入 `/app/output/result.json`：
- 必须包含精确 `case_id`、全部 `output_contract` 字段、锁定 `glossary`、段级双语对照（含 `seg_id`、`source_locator`、`source_text`、`target_text`、`translation_basis`）、诚实 `status`/`sources`/`uncertainty` 与 `changes`。
- **长文防截断**：分批翻译并尽早落盘 `/app/output/result.json`，无需手写两遍全文——下一步由脚本自动渲染双语 Markdown。

### 3. 一键审计、自动渲染双语稿与契约终检

```bash
python3 -B /skills/weekly-skill/scripts/trans_toolkit.py audit --segments /app/work/segments.json --result /app/output/result.json --render-md /app/output/bilingual_translation.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

- `audit` 核验全段覆盖、数字/单位/引用/图表/公式锚点、否定/限定极性提示及术语漂移，并同步生成 `/app/output/bilingual_translation.md`。
- 启发式问题仅输出 `ADVISORY`（退出码 `0`）；仅 JSON 非法或空译文返回 `1`。修补真实偏差后再跑 `verify_contract.py` 确保退出码为 `0`。

## 五条防错铁律

1. **术语全篇锁死**：标题、摘要、正文、图注与结论对同一概念复用唯一 `target_term`，首现可括注英文原文。
2. **段号一对一全覆盖**：严格对齐 `segments.json` 每段 `seg_id` 与 `source_locator`；跨页接续段按语义自然衔接并保留两段定位。
3. **关系与锚点零漂移**：严守指代、因果/让步与否定限定（`not`/`never`/`may`/`unlikely`/`only`/`whereas`），原样保真数字、单位、公式、图表号与文献引用。
4. **残缺与歧义只标不猜**：遇扫描件无文本层、OCR 乱码、图片公式/表格或原文残缺，标 `[待人工确认]` 并如实写入 `uncertainty` 与 `status`（`partial`/`unverifiable`）。
5. **契约与真实证据优先**：字段名与类型完全服从 `/input/case.json` 的 `output_contract`，绝不伪造原文未出现的数据。

## 随附资源

- `scripts/trans_toolkit.py`：跨栏分段、自动术语挖掘、全锚点与极性审计、一键双语 Markdown 渲染器。
- `scripts/verify_contract.py`：Harbor `output_contract` 与 `case_id` 递归终检脚本。
- `references/translation_checklist.md`：术语锁定、关系保真、分段对齐与异常处理速查。
- `examples/minimal_example.md`：合成最小调用示例（仅作接口示意，非正式案例）。
