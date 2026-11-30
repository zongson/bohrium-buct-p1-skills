# Writing-09 V5：方法与实验审计边界核对卡

## 必须保留的 V3/V4 强项

1. `timeout: 6 s` 与 `timeout=6000 ms`：精确 SI 等价，进入 `equivalent_units_no_conflict[]`；`0.001` 与 `1e-3` 同理。
2. `lr: 1e-4`（计划）与同一实际执行 `lr=3e-4`（日志）：真实 `planned_vs_observed_drift`，保留双方 `file:line`，不得静默择一。
3. 参数表 `batch_size=64`、正文 `batch size of 128`：真实表文数值矛盾；`Section 3.1`、`Table 2`、`Fig. 1`、列表编号、引用与年份不得误判为实验数。
4. 无输入出处的 `60 s`、`99.7%`：`UNGROUNDED_NUMBER`，即使语气流畅也必须删除或补真实来源。
5. 测试集调参、划分前全量归一化：进入 `leakage_warnings[]`，由 Agent 语义核查，不冒充自动证明。

## 新增多设置与缺失边界

- 多 run/seed/trial/fold/sweep/结果宽表的合法差异进入 `variations[]`，逐条保持原值和来源；不得聚合成无依据的唯一值，也不得一律称为 drift。
- 同一计划与多个不同实测值不可直接判成一个全局冲突；须按 run_scope 辨别。同一计划对全部实测一致漂移时才报 planned-vs-observed drift。
- CSV/TSV 空字段不抽取、不补零。缺失硬件/种子/版本/重复次数统一写 `[MISSING: author_confirm]`，并进入结构化追问。
- “观测”路径标签不是事实本身；最终仍须打开源代码与日志核对。动态配置覆盖、复杂别名和隐式环境可能超出静态解析范围。

## rc 与修复顺序

- `rc=1` 只用于 `NUMERIC_CONFLICT`、`UNGROUNDED_NUMBER`、`CONTRACT_ERROR`。修复终稿或澄清原始冲突后重跑直达审计。
- 缺支柱、泄漏红旗、套话、缺失字段和 `$ref` 人工复核均 `rc=0`，但仍必须在交付前处理，不能把 rc0 当作质量通过。
- 路径、编码、用法和写文件错误为 `INPUT_ERROR rc=2`，不要伪装成实验数值冲突。
- `audit --input-dir /input --draft <实际终稿> --case /input/case.json --result /app/output/result.json` 一步完成；只有需要独立公开账本或单独复核时才增加命令。
