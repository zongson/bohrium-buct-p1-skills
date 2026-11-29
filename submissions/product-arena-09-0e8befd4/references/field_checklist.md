# 边界现场核对卡 — Reading-14（v3.0 防错与语义裁定清单）

- **典型陷阱 1 — 提取者与论文作者混淆**：把论文原作者误填为 Nanopublication 的提取者（`curator` / `pav:createdBy`），或在 `:provenance` 与 `:pubinfo` 之间串写来源/提取者字段。
  - **脚本防线（`nanopub_toolkit.py`）**：顶层 `curator`（或 `created_by`）仅写入 `:pubinfo`（`pav:createdBy`），论文作者与 DOI 仅写入 `:provenance`（`dct:creator`、`prov:wasDerivedFrom`、`dct:source`）；一旦检测到 `curator` 与论文作者重名或字段串图，直接报 `ERROR: curator_author_conflation` / `provenance_pubinfo_role_leak`。
- **典型陷阱 2 — 单条错引拖垮整批导出**：某 1 条断言的引文未在原文找到或谓词不合法，导致整个 TriG / JSON-LD 文件构建中断。
  - **脚本防线（`nanopub_toolkit.py validate` & `export`）**：启用容错局部隔离机制，将未通过原文字面接地或受控谓词校验的断言隔离至 `rejected_claims[]` 并附精确原因，其余有效断言仍完整输出为合法四命名图 TriG 与 JSON-LD（`status: "partial"`）。
- **典型陷阱 3 — 复合句伪拆解与自由文本谓词 / TriG 前缀遗漏**：把 `"X increases A and decreases B whereas Z inhibits C"` 塞进一条断言，或使用非受控谓词、手写 TriG 漏写 `@prefix` / 花括号不配对。
  - **脚本防线（`nanopub_toolkit.py`）**：自动检出复合连词/多谓语/分号并提示拆分；强制受控词表映射至 `ro:` / `biolink:` / `cito:` / `sio:` / `schema:` 本体谓词；`export` 与 `audit-trig` 自动校验四图非空、花括号配对及全部 CURIE 前缀声明完备。
- **Agent 必须语义裁定与终审**：
  1. 原文字面引号匹配不能替代逻辑蕴含——人工复核每条断言的主宾方向、极性（正/负/无显著效应）、`evidence_type`（一手证据 vs 推断 vs 引述背景）与限定条件 `conditions`。
  2. 最终写入 `/app/output/result.json` 后，务必运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json` 确认 `passed: true`。
