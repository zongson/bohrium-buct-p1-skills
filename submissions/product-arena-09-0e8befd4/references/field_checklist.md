# 边界现场核对卡 — Reading-14（V5 防错与语义裁定清单）

- **典型陷阱 1 — 提取者与论文作者混淆**：把论文原作者误填为 Nanopublication 的提取者（`curator` / `pav:createdBy`），或在 `:provenance` 与 `:pubinfo` 之间串写字段。
  - **脚本防线（`ERROR` / 隔离）**：顶层 `curator`（或 `created_by`）仅写入 `:pubinfo`（`pav:createdBy`），论文作者与 DOI 仅写入 `:provenance`（`dct:creator`、`prov:wasDerivedFrom`、`dct:source`）；角色混淆即报 `curator_author_conflation` 或 `provenance_pubinfo_role_leak`。
- **典型陷阱 2 — PDF 断行连字符 / 希腊字母 / 上下标导致合法引文误拒，或单条坏引文拖垮整批导出**：原文含 `photo-\ncatalyst`、`α-Fe₂O₃`、`cm⁻²`，引文写成 `photocatalyst`、`alpha-Fe2O3`、`cm^-2`；或混入 1 条无中生有的引文。
  - **脚本防线（V5 片段有序接地 + 局部隔离）**：`nanopub_toolkit.py export` 修复断行连字符并归一化 Unicode 破折号/引号、希腊字母、上下标及空白；只接受归一化连续片段，或有罕用词锚定的 >=90% **有序局部窗口**（数字/否定词不可丢）。不再用整篇 `>=80%` 词袋重合放行，重排词组合成的伪引文与生成物自接地会进入 `rejected_claims[]`。即使某条结构或引文错误，其余有效断言仍输出四命名图 TriG/JSON-LD，批量 `export` 返回 0、`status: "partial"`；单条全失败返回 1。
- **典型陷阱 3 — 复合句告警误杀有效导出 vs 非受控谓词 / TriG 前缀遗漏**：
  - **脚本防线（2-Tier Severity）**：复合句（`compound_assertion_warning`）与可选 `conditions` 缺失仅发 **`WARNING`**（不阻断导出，提示尽量拆成原子单句）；自由文本非受控谓词（`uncontrolled_predicate`）与 TriG 语法/前缀错误发 **`ERROR`**。`export`（别名 `build`）自动串联 `audit-trig` 核验四图非空、花括号配对与 `@prefix` 完备。
- **典型陷阱 4 — 多步草稿倒腾耗尽轮次**：先写 `draft.json`、跑 `validate`、再跑 `export`、再跑 `audit-trig`、再改写 `result.json`。
  - **脚本防线（V5 直读 `result.json`）**：`export` 直接读取 `/app/output/result.json`（兼容 `nanopublications` / `claims` / `assertions` 等键）与 `--source /input`，一步完成校验、隔离、TriG/JSON-LD 编译与双格式审计；目录加载排除 `result.json`、`nanopubs.json`、`rejected_claims.json`、报告和其他已知生成物，缺源/显式生成物输入返回 1，不静默关闭接地。
- **Agent 必须完成的语义裁定与终审**：
  1. 字面接地通过 ≠ 逻辑蕴含——人工复核主宾方向、极性（`positive` / `negative` / `neutral` / `no_effect`）、`evidence_type`（一手证据 vs 推断 vs 引述背景）与限定条件 `conditions`。
  2. 交付前务必运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json` 确认 `passed: true`。
