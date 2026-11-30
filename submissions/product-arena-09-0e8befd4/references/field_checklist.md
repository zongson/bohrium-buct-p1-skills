# 边界现场核对卡 — Reading-14（v5.0 防错与语义裁定清单）

- **典型陷阱 1 — 提取者与论文作者混淆**：把论文原作者误填为 Nanopublication 的提取者（`curator` / `pav:createdBy`），或在 `:provenance` 与 `:pubinfo` 之间串写字段。
  - **脚本防线（`ERROR` / 隔离）**：顶层 `curator`（或 `created_by`）仅写入 `:pubinfo`（`pav:createdBy`），论文作者与 DOI 仅写入 `:provenance`（`dct:creator`、`prov:wasDerivedFrom`、`dct:source`）；角色混淆即报 `curator_author_conflation` 或 `provenance_pubinfo_role_leak`。
- **典型陷阱 2 — PDF 断行连字符 / 希腊字母 / 上下标导致合法引文误拒，或单条坏引文拖垮整批导出**：原文含 `photo-\ncatalyst`、`α-Fe₂O₃`、`cm⁻²`，引文写成 `photocatalyst`、`alpha-Fe2O3`、`cm^-2`；或混入 1 条无中生有的引文。
  - **脚本防线（V5 容错接地 + 局部隔离）**：`nanopub_toolkit.py export` 自动修复断行连字符并归一化 Unicode 破折号/引号、希腊字母、上下标及空白，辅以 `>= 80%` 归一化词项重合兜底——合法引文**绝不误杀**；真正编造的引文（`< 80%`）隔离至 `rejected_claims[]`，其余有效断言稳定编译为合法四命名图 TriG 与 JSON-LD（`status: "partial"`）。
- **典型陷阱 3 — 复合句告警误杀有效导出 vs 非受控谓词 / TriG 前缀遗漏**：
  - **脚本防线（2-Tier Severity）**：复合句（`compound_assertion_warning`）与可选 `conditions` 缺失仅发 **`WARNING`**（不阻断导出，提示尽量拆成原子单句）；自由文本非受控谓词（`uncontrolled_predicate`）与 TriG 语法/前缀错误发 **`ERROR`**。`export`（别名 `build`）自动串联 `audit-trig` 核验四图非空、花括号配对与 `@prefix` 完备。
- **典型陷阱 4 — 多步草稿倒腾耗尽轮次**：先写 `draft.json`、跑 `validate`、再跑 `export`、再跑 `audit-trig`、再改写 `result.json`。
  - **脚本防线（V5 直读 `result.json`）**：`export` 直接读取 `/app/output/result.json`（兼容 `nanopublications` / `claims` / `assertions` 键）与 `--source /input`，一步完成校验、隔离、TriG/JSON-LD 编译与 `audit-trig`。
- **典型陷阱 5 — 高词面重合但数字被改 / JSON-LD 只有嵌套对象而无命名图**：
  - **脚本防线（V5）**：模糊接地回退额外执行数字令牌守恒；JSON-LD 1.1 与 TriG 均按 `Head`/`assertion`/`provenance`/`pubinfo` 四图生成并审计图 ID、Head 链接、角色隔离及 `xsd:dateTime`。记录级错误继续局部隔离，全局契约或序列化硬错返回 rc=1。
- **Agent 必须完成的语义裁定与终审**：
  1. 字面接地通过 ≠ 逻辑蕴含——人工复核主宾方向、极性（`positive` / `negative` / `neutral` / `no_effect`）、`evidence_type`（一手证据 vs 推断 vs 引述背景）与限定条件 `conditions`。
  2. 交付前务必运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json` 确认 `passed: true`。
