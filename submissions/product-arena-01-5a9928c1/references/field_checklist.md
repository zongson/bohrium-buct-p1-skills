# 文献翻译速查清单（Field Checklist）

## 1. 术语表（术语稳）
- **先建表**：抽取高频领域术语，记录：
  - `source_term`（原文）
  - `target_term`（唯一译名）
  - `first_locator`（首次定位）
- **全篇锁定**：标题、摘要、正文、图注、表头与结论复用同一 `target_term`，首现可括注原文。
- **专名符号**：拉丁名、基因/蛋白、化学式与算法名按惯例保留或括注。

## 2. 段落对齐（段落全 & 可核验）
- **一一对应**：继承 `segments.json` 的 `seg_id` 与 `source_locator`，不漏不合。
- **段级字段**：
  - `seg_id` / `source_locator`
  - `source_text` / `target_text`
  - `rationale`（译法依据）
- **全要素**：覆盖图注、表头、脚注、公式说明与引用；顶层服从 `output_contract` 与 `case_id`。

## 3. 关系与锚点（关系准）
- **否定限定**：保真 `not`/`no`/`unlikely`/`may`/`might`/`suggests`/`significant`。
- **逻辑指代**：准确传递因果、让步与代词指代。
- **不可变锚点**：数字、单位、p 值、公式、图表号（`Fig. 1`→`图 1`）与引用（`[1]`、`(Smith et al., 2020)`）不得篡改。

## 4. 残缺与扫描件
- **无文本层/乱码**：禁猜译，标 `[待人工确认]`。
- **图片公式/表格**：记页码与编号，写入 `uncertainty`，设 `status` 为 `partial`/`unverifiable`。
