# 文献翻译速查清单（T1 参考）

## 1. 术语锁定规则
- **先建表后翻译**：基于 `segments.json` 中的 `term_candidates` 与全文核心概念确定 `source_term → target_term`。
- **首现括注**：专业术语或缩写在正文首次出现时可采用 `中文译名（Full Term, ABBR）`，后文统一复用 `中文译名` 或 `ABBR`。
- **全域一致**：标题、摘要、正文、图表题注、表头与结论中同一概念绝不混用近义译名。

## 2. 段落对齐与跨页接续
- 逐段保留 `seg_id`（`S001`, `S002`, ...）与 `source_locator`（如 `paper.pdf#p2-para3`）。
- 若 `continues_from_prev: true`，翻译时保持语义连贯，但仍在结构化结果中保留对应段号与定位，不私自删除段号。

## 3. 关系与锚点保真清单
- **否定与限定**：严守 `not`/`no`/`never`/`unlikely`/`may`/`might`/`only`/`partially`/`significant`，绝不弱化否定或拔高推测为定论。
- **逻辑连接**：准确区分因果（`because`/`therefore`/`leads to`）、让步转折（`although`/`however`/`whereas`/`despite`）与条件（`if`/`unless`/`provided that`）。
- **硬锚点**：数字、百分号、单位、`p` 值、置信区间、公式（`$...$`）、图表号（`Fig. 1`/`Table 2`）与参考文献编号（`[1]`、`(Smith et al., 2020)`）逐字保真。

## 4. 异常处理与状态分级
- `completed`：全文完成翻译且无不可解析缺口。
- `partial`：部分页面/图片公式/扫描表格无法提取文本，已标 `[待人工确认]` 并在 `uncertainty` 列出定位。
- `unverifiable`：输入缺失、纯扫描件无文本层或严重乱码，诚实说明原因并列出可人工接管位置。
