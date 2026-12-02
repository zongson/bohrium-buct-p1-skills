---
name: nanopublication-extractor
description: "将论文结论拆为原子化 Nanopublication 断言，绑定原文证据与位置，分离 #provenance 与 #pubinfo，导出四命名图 TriG/JSON-LD。Use for atomic scientific claims, provenance-grounded nanopublications, or 4-named-graph TriG/JSON-LD."
---

# Nanopublication 原子断言抽取与四命名图导出

面向真实论文（JSON/MD/TXT/XML/PDF），输出原子单句断言与四命名图（`Head`/`assertion`/`provenance`/`pubinfo`）。

## 三步直连工作流

### 1. 锁定真实来源与段落索引

先读 `/input/case.json`（确认 `case_id` 与 `output_contract`）及 `task.md`，再提取真实论文元数据与段落 ID（自动排除 `case.json`/`task.md`/`result.json`）：

```bash
python3 -B /skills/weekly-skill/scripts/nanopub_helper.py inspect --input /input --out /app/work/source_index.json
```

核对 `paper_id`、DOI、标题、作者与年份；若 PDF 无文本层或材料缺失，在状态与不确定性中诚实说明。

### 2. 直写 `/app/output/result.json`

依据真实原文（速查见 `field_checklist.md`），直接编写 `/app/output/result.json`：

- **契约完整**：保留 `case_id` 及 `/input/case.json` 的 `output_contract` 字段，诚实写状态、来源与不确定性。
- **拆得细**：在 `nanopublications`（或 `claims`/`assertions`）中拆成独立可判真的原子单句，分离 `subject`/`predicate`/`object`/`polarity`/`conditions` 与 `statement`。
- **对得上**：绑定最小充分原文片段 `evidence_quote`、位置 `evidence_location`（页/节/段/图）与 `evidence_type`（`direct_evidence`/`inferred_from_data`/`cited_background`）。
- **追得回**：分离 `#provenance` 与 `#pubinfo`，缺失元数据标 `not_reported`。

### 3. 四命名图导出与双校验

运行导出审计与契约核验（统一容器绝对路径）：

```bash
python3 -B /skills/weekly-skill/scripts/nanopub_helper.py export --result /app/output/result.json --source /input --out-dir /app/output
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

`export` 产出 `nanopubs.trig`、`nanopubs.jsonld`（四图 `@id + @graph`）与 `nanopubs.json`，完成宽松引文接地，并将缺核心字段条目隔离至 `rejected_claims`（不阻断有效导出）。

若存在被隔离条目或关键 `ADVISORY`（角色混写、引文未命中、复合句），修正 `/app/output/result.json` 后复跑上述命令。

## 五条防错铁律

1. **不整段塞入**：禁止把整段摘要或复合句塞进一条断言，必须拆成原子单句。
2. **不混写角色**：`#provenance` 仅填原论文作者、年份、DOI 与证据；`#pubinfo` 仅填 `curator` 与时间，绝不把 `curator` 当作者。
3. **不编造元数据**：原文未给年份、DOI、作者、页码或条件一律填 `not_reported`。
4. **不污染来源**：引文仅取自真实论文材料，禁引 `case.json` 或题干，区分实测、推论与引用背景。
5. **不跳过双校验**：每次改完 `/app/output/result.json` 必复跑 `export` 与 `verify_contract.py`。

## 配套资源

- 字段与边界速查：`/skills/weekly-skill/references/field_checklist.md`
- 合成最小示例（非正式答案）：`/skills/weekly-skill/examples/minimal_example.md`
- 索引与导出工具：`/skills/weekly-skill/scripts/nanopub_helper.py`
- 契约核验工具：`/skills/weekly-skill/scripts/verify_contract.py`
