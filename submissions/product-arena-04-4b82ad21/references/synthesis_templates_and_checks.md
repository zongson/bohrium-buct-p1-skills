# 文献证据三表与核对规则

## 1. 从实证据到正文

`prepare` 生成的对比草表是工作底稿，不是自动完成的学术综述。每一行仅含索引记录中可读字段及定位：

| Theme/route | Registered work | Core assumption (indexed) | Strength (indexed) | Concrete limitation (indexed) | Dataset/evaluation (indexed) | Source locator |
|---|---|---|---|---|---|---|

- 破折号 = 记录未提供字段；不是“该方法没有优势/局限”。
- 对正文中的转述回到 `source_locator` 对应的原文件/原文核对，区分原文事实和作者综合。
- 比较轴通常取问题设定、方法假设、数据/评价；不要按年份排列流水账。
- 同组超过 5 篇时按真实正交轴拆分；材料不够时不为了形式强行分组。

## 2. `result.json` 推荐骨架

```json
{
  "case_id": "<copy exact case_id>",
  "status": "partial",
  "sources": ["registered-key"],
  "uncertainty": ["State only real missing/conflicting evidence."],
  "change_records": [{"action": "draft", "description": "Describe actual edits."}],
  "introduction_and_related_work": "# Introduction\n\nWrite sourced prose here.",
  "related_work_matrix": [
    {
      "group_id": "RW1",
      "theme": "An actual method/problem axis",
      "citations": ["registered-key"],
      "core_assumption": "Indexed wording",
      "strength": "Indexed wording",
      "limitation": "Indexed wording",
      "dataset": "Indexed wording",
      "source_locator": "relative/file.bib#citekey=registered-key"
    }
  ],
  "gap_to_evidence": [
    {
      "gap_id": "GAP1",
      "statement": "A bounded synthesis supported by the cited limitations.",
      "limitation_citations": ["registered-key"],
      "basis_type": "shared_limitation_or_conflict",
      "boundary": "Actual applicability boundary; omit unavailable claims."
    }
  ],
  "contributions": [
    {
      "contrib_id": "C1",
      "statement": "Only what the author manuscript demonstrates.",
      "addresses_gap": "GAP1",
      "author_evidence_anchors": ["An actually supplied Section/Table/Fig/Experiment anchor"],
      "boundary": "Actual demonstrated scope"
    }
  ]
}
```

这段是接口模板，不是正式案例答案。真实运行时若缺少 Gap 依据或贡献锚点，可保留空数组并在 `uncertainty` 中说明，不要照抄模板锚点。

## 3. 写作自查

1. **背景**：首个论断是否具体到研究对象、方法约束和真实瓶颈，而非“近年来广受关注”？
2. **相关工作**：同一比较轴下是否准确比较假设、结论、适用条件和局限，而非逐篇摘要？
3. **空白**：每条是否能从所引局限/冲突推出？“未覆盖”是否限定在已审材料范围？
4. **贡献**：每条是否能在作者稿件找到真实 Section/Eq./Fig./Table/Exp？有没有把设计意图写成实验结论？
5. **引用**：引用是否贴近被支撑的分句？英文、中文、带撇号、全角括号是否都已在注册表？元数据仍须对照原文。
6. **契约与诚实**：原字段是否齐全，`case_id` 是否原样，缺口和人工确认项是否明确？

## 4. 自动门禁边界

硬失败只覆盖未注册引用、明确占位及契约/必要输入读写问题。Gap 为空、贡献无锚、boundary 缺失、分类过少或文体问题只提供建议并返回 rc0；通过不代表语义正确。

审计从 `--input-dir` 重新索引，而非信任可编辑 `result.json` 中的 sources 作为白名单。最终文件写采用临时文件原子替换；硬错误分支不写正式文件，既有文件逐字节保留。
