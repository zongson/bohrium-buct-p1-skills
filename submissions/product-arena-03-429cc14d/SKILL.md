---
name: citation-reference-manager
description: "学术写作参考文献与引用管理（挂得对、编得顺、收得净、对得上）：BibTeX/RIS/JSON 去重、论断级挂引、编号双向同步、GB/T 7714/APA/IEEE 格式化与核验。Use for citation management, bibliography deduplication, reference formatting, and numbering sync."
---

# 参考文献与引用管理 Skill

面向真实稿件与文献库，完成「挂得对、编得顺、收得净、对得上」全流程，交付可编辑稿件、同步文献表与可追溯结果。

## 3 步直连工作流

### 1. 解析输入并一键扫描
1. 读取 `/input/case.json`（确认 `case_id`、`output_contract` 与目标规范）及真实稿件与文献库。
2. 运行分析脚本，一次检出重复候选、缺字段条目与正文引用（自动保护代码与公式内方括号）：

```bash
python3 -B /skills/weekly-skill/scripts/cite_helper.py analyze \
  --input /input --out /app/work/cite_analysis.json
```

### 2. 去重归并、精准挂引与规范落盘
参照 `references/field_checklist.md` 与 `/app/work/cite_analysis.json` 完成整理并写入 `/app/output`：
- **收得净**：按同归一化 DOI 或高相似题名归并重复项（含预印本/正式版、双语副本），记录合并依据，严禁误并同作者不同论文。
- **挂得对**：引用精准挂至对应论断句，区分一句多引（`[1,3]`/`[1-3]`）与多句一引，不堆至段尾；适配顺序编码、著者—出版年与 `\cite{}`。
- **对得上**：按目标规范（GB/T 7714—2015 / APA 7th / IEEE）格式化，保留 DOI、卷期页与类型标识；核对论断匹配并标注缺失/存疑项。
- **落盘**：写出可编辑稿件、同步文献表与 `/app/output/result.json`（含 `case_id`、全部 `output_contract` 键及修改/合并/不确定性记录）。

### 3. 确定性同步校验与契约终检
1. 运行 `sync-audit` 校验正文与文末列表 100% 双向同步；需重排时加 `--renumber-out` 并将结果回填最终稿件与 `result.json`：

```bash
python3 -B /skills/weekly-skill/scripts/cite_helper.py sync-audit \
  --draft /app/output/manuscript_synced.md \
  --result /app/output/result.json \
  --renumber-out /app/work/manuscript_renumbered.md
```

2. 运行契约终检，确保 `result.json` 满足 `/input/case.json` 的 `output_contract`：

```bash
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

## 5 条致命防错铁律
1. **零编造**：严禁编造 DOI、页码、卷期或文献；缺失/无法核实时标 `MISSING` / `UNVERIFIED`。
2. **禁段尾堆引**：引用必须落到具体论断句，并记录论断—文献对应依据与不匹配告警。
3. **禁作者误并**：仅凭同 DOI 或高相似题名合并，严禁因同作者/同年合并不同论文。
4. **护非引括号**：重排不得改动代码块、LaTeX 公式、`arr[0]` 或链接括号，且同步图表注与附录。
5. **契约优先**：必含 `case_id` 与全部 `output_contract` 键，严禁以 `examples/minimal_example.md` 冒充正式结果。

## 配套资源
- `scripts/cite_helper.py`：零依赖分析、去重与双向同步/重排工具。
- `scripts/verify_contract.py`：`result.json` 契约终检脚本。
- `references/field_checklist.md`：GB/T 7714 / APA 7th / IEEE 与去重速查清单。
- `examples/minimal_example.md`：合成最小调用示例（非正式答案）。
