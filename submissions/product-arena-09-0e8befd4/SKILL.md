---
name: reading-nanopublication
description: "V5 zero-dependency Reading-14 Nanopublication workflow: read the real contract/paper, write atomic claims directly to result.json, then export valid claims to four-named-graph TriG and JSON-LD 1.1 while isolating invalid records. Enforces curator/paper-author separation, evidence type/location and numeric-safe grounding, with automatic TriG/JSON-LD audits."
---

# Reading-14｜原子断言与 Nanopublication（v5.0）

## 适用范围
- 用于把真实论文结论拆成独立可判真假的断言，绑定最小充分原文证据、位置和来源，并导出 TriG / JSON-LD。
- 不替代通篇笔记或跨论文知识图谱；没有原文证据时不补造断言、DOI、作者、年份、页码或实验条件。
- 仅依赖 Python 3 标准库；PDF 提取器与 `rdflib` 仅自动探测、可选使用，不是安装前提。

## 四条硬边界
1. **原子化**：一条记录只表达一个主语—谓词—宾语关系；并列、因果链、多句结论拆开。复合句式仅告警，最终由 Agent 语义裁定并拆分。
2. **条件保留**：`conditions` 必须保留物种、剂量、温度、pH、数据集、样本量、对照和适用范围；确实未报告用 `["unspecified_in_source"]`。
3. **证据分型**：一手结果用 `direct_evidence`/`direct_experimental`，跨段或数据推论用 `inferred_from_data`，前人文献转述用 `cited_background`，不得把转述伪装成本文实验。
4. **角色隔离**：提取者 `curator` 只进入 `pubinfo` 的 `pav:createdBy`；论文作者和来源只进入 `provenance` 的 `dct:creator` / `prov:wasDerivedFrom` / `dct:source`。

## 极简工作流：读取 → 直写 → 导出

### 1. 读取真实输入与契约
- 读取 `/input/case.json`、`/input/task.md` 和 `/input/` 中实际材料，原样记录 `case_id`、类型及全部 `output_contract` 字段。
- 速查 `references/field_checklist.md` 与 `references/nanopub_schema_and_vocab.md`；扫描件无文本层或证据不可读时标为部分完成/无法判断。
- 不为适配工具新增强制中间格式；直接准备正式 `/app/output/result.json`，并尽早保存诚实检查点。

### 2. 直接写入原子断言
- 顶层包含 `case_id`、`curator`、`nanopublications`（也兼容 `claims`/`assertions`）、`status`、`sources`、`uncertainty`、`change_records`。
- `curator` 推荐使用独立标识 `urn:agent:reading-nanopublication-skill`，不得默认填论文作者。
- 每条记录的 `assertion` 包含：`statement`、`subject`、`predicate`、`object`、`polarity`、`conditions`。
- `predicate` 使用参考表短键或 `ro:`/`biolink:`/`cito:`/`sio:`/`schema:` CURIE；保持主宾方向与否定极性。
- `polarity` 为 `positive | negative | neutral | no_effect`；`no_effect` 不静默改写为正向效果。
- `conditions` 可用字符串、标量数组或映射；映射按键稳定展开，避免导出时丢失条件。
- 每条记录的 `evidence` 包含：`evidence_type`、最小充分原文字面 `quote`、具体 `locator`。
- `locator` 至少给出真实的页码、章节、段落、表格、图或来源锚点；`not_reported` 不能冒充可复核位置。
- 每条记录的 `provenance` 包含 `doi`/`paper_id`/`source_title` 至少一项，以及 `authors`、`year`；未知值用 `not_reported`。
- 字面接地不等于逻辑蕴含：仍需核对引文是否支持该主语、方向、数值、条件与证据类型。

### 3. 一键校验、局部隔离与双格式导出
```bash
python3 -B /skills/weekly-skill/scripts/nanopub_toolkit.py export \
  --input /app/output/result.json \
  --source /input \
  --case /input/case.json \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json
```
- `build` 是 `export` 的完全同参别名；`--source` 也可指向单个 TXT/MD/JSON/JATS XML/PDF 文件。
- 接地先处理断行连字符、希腊字母、上下标、破折号和空白；模糊回退另做数字令牌守恒，防止只改数值仍通过。
- 每条无效记录写入 `rejected_claims[]`；其他有效记录仍生成 TriG/JSON-LD，避免一条错引拖垮整批。
- 每个 Nanopublication 严格输出四个非空且互异的命名图：`Head` → `assertion` → `provenance` → `pubinfo`。
- JSON-LD 1.1 使用各图 `@id` + `@graph`，与 TriG 的图名、Head 链接和角色边界一致。
- 导出自动审计花括号、字符串/IRI、前缀、图顺序与锚点、`xsd:dateTime`、JSON-LD 图结构及角色泄漏。
- 若存在被拒记录，修复后重跑；确无证据则保留隔离，在正式 `result.json` 写 `status: "partial"` 和具体 `uncertainty`。
- 有效记录可导出且仅存在记录级隔离时返回 `0`；零有效记录、全局契约缺失或序列化审计失败返回 `1`。

### 4. 独立契约终检
```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```
- 仅当 `passed: true` 且退出码为 `0` 时完成；警告和不确定项必须披露，不得为“过审”删去真实限定条件。

## 严重度与异常处理
- **硬错（rc=1）**：核心字段缺失、非法谓词/极性/证据类型、伪造或数字漂移引文、无具体位置、角色混淆、无有效记录、语法或契约错误。
- **启发式警告（默认 rc=0）**：疑似复合句、缺条件、重复语义哈希、极性冲突提示、过短证据；这些项仍需 Agent 复核。
- `validate` 可在不编译时直接检查同一 JSON；`audit-trig --trig <file>` 可独立复核已有 TriG，均不改变输入。
- 多来源冲突分别保留断言与定位；缺图、缺补充材料、原文不可访问时说明人工接管点，不推测缺失事实。

## 交付与资源
- 必交：`/app/output/result.json`、`nanopubs.trig`、`nanopubs.jsonld`、`nanopubs.json`；拒绝清单和报告默认留在 `/app/work/`。
- `scripts/nanopub_toolkit.py`：`export`/`build`/`validate`/`audit-trig`/`--self-test`。
- `scripts/verify_contract.py`：递归契约与 `case_id` 校验，支持 `--self-test`。
- `references/` 提供字段字典、谓词表与边界卡；`examples/minimal_example.md` 是合成接口示例，非正式答案。
- 本地自测：`python3 -B scripts/nanopub_toolkit.py --self-test` 和 `python3 -B scripts/verify_contract.py --self-test`。
- 所有 CLI 均可通过 `--help` 核对参数；示例中的路径必须替换为当前案例的真实文件。
- `README.md` 给出独立安装/运行说明、目录结构与维护边界。
- 限制：脚本不能替代语义蕴含判断，也不能保证无文本扫描件的证据恢复；可选解析器不可用时会明确保留边界。
