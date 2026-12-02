---
name: introduction-related-work-writer
description: "撰写、改写或核查论文引言与相关工作（写引言、整理相关工作、研究空白、补引用、核对贡献）；Write or audit academic Introduction and Related Work with grouped comparison, evidence-derived gaps, citation grounding, and contribution alignment."
---

# 引言与相关工作写作

将科研材料转化为可入稿、可复核的引言与相关工作，严守四项标准：
- **立得住**：紧扣具体脉络与技术约束，杜绝空转套话。
- **分得清**：按问题、方法或技术维度分组比较，拒绝流水账。
- **说得实**：研究空白由已引文献缺口推出，区分事实与判断。
- **对得上**：贡献与方法、图表、实验对应，引用 100% 对齐输入库。

## 三步直连工作流

### 1. 盘点文献库与事实锚点
- 通读 `/input/case.json`、`task.md` 及实际材料，禁凭标签臆测。
- 运行盘点脚本落盘 `/app/work/inventory.json`：

```bash
python3 -B /skills/weekly-skill/scripts/intro_helper.py inventory --input /input --out /app/work/inventory.json
```

- 核对 `cite_keys` 与 `manuscript_anchors`；缺失写入不确定性。

### 2. 按四要素撰写并直接落盘
先写 `/app/output/introduction_and_related_work.md`，再写 `/app/output/result.json`（保留 `case_id` 与全部 `output_contract` 字段，附来源映射与人工确认项）：
- **研究背景**：从具体约束与失败场景切入，阐明为何此刻值得做。
- **相关工作**：按 2–4 个维度分组比较结论、适用条件与局限。
- **研究空白**：由已引文献局限或冲突推出并承接本文。
- **本文贡献**：3–4 条可核对条目，显式绑定方法、图/表或指标。

### 3. 双重终检与微调
运行 `audit` 与契约校验（容器绝对路径）：

```bash
python3 -B /skills/weekly-skill/scripts/intro_helper.py audit --inventory /app/work/inventory.json --result /app/output/result.json --draft /app/output/introduction_and_related_work.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

- `audit` 仅在缺文件、JSON 非法或空正文时返回 `rc=1`。
- 其余以 `ADVISORY`（`rc=0`）提示，修正后复跑确认。

## 五条致命防错铁律

1. **零虚构文献与数据**：每条引用键（`\cite{}`/`[n]`/`(Author, YYYY)`）须回溯输入库，绝不补造论文或数值。
2. **严禁流水账拼接**：先立维度再比取舍，禁按时间逐篇罗列。
3. **空白须有文献锚点**：缺口由已引文献局限推出，禁凭空断言。
4. **贡献严禁夸大边界**：禁用 `first ever`/`completely solves`/`首次彻底解决`；每条绑定真实证据。
5. **契约与边界诚实**：保留 `case_id` 与 `output_contract`；缺原文、文献不足、格式未指定或结论冲突须标注。

## 配套资源

- 速查清单：`references/field_checklist.md`
- 盘点/审计：`scripts/intro_helper.py`
- 契约校验：`scripts/verify_contract.py`
- 最小示例：`examples/minimal_example.md`
