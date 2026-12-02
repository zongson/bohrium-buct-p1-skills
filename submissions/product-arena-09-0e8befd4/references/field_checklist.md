# Nanopublication 字段速查

## 1. 原子断言（`#assertion`）
- `claim_id`：短标识（`C1`、`C2`），每条仅一个可独立判真的事实。
- `subject` / `predicate` / `object`：必填三元组；拆分并列与因果复合句。
- `polarity`：`positive` / `negative` / `neutral` / `uncertain`。
- `conditions`：温度、剂量、样本、对照等；未提填 `not_reported`。
- `statement`：原子自然语言陈述；可选 `confidence` 说明依据。

## 2. 受控谓词简表
- 因果变化：`increases`、`decreases`、`causes`、`inhibits`、`activates`、`treats`、`prevents`
- 关联比较：`associated_with`、`correlates_with`、`outperforms`、`supports`、`contradicts`
- 属性机制：`has_property`、`measured_as`、`requires`、`binds_to`、`located_in`

## 3. `#provenance` vs `#pubinfo`
- **`#provenance`（原论文来源与证据）**：
  - `paper_id` / `doi` / `title` / `authors`（仅论文作者）/ `year`（缺失标 `not_reported`）。
  - `evidence_quote`：最小充分原文片段；`evidence_location`：页/节/段/图。
  - `evidence_type`：`direct_evidence` | `inferred_from_data` | `cited_background`。
- **`#pubinfo`（策展信息）**：
  - `curator`：抽取者标识（**禁混入 `authors`**）；`created_at`：ISO 时间或 `not_reported`。

## 4. 异常处置
- **字段缺失**：年份/DOI/作者/页码缺失填 `not_reported` 并写进不确定性。
- **无文本层 PDF / 材料缺失**：诚实标注受限状态，不补造数据。
- **证据冲突**：保留各自原子断言与极性，标明冲突位置。
- **单条隔离**：缺三元组或引文的条目移入 `rejected_claims`，不阻断有效导出。
