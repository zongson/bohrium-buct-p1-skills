# Writing-09: `writing-methods-experiments` (V5)

面向科研论文“方法与实验（Methods & Experiments）”章节的确定性要素抽取、计划/实测分离、精确 SI 单位对齐、表文双向数值核查与反编造审计 Skill。

## 核心能力与 V5 升级亮点

综合参考 `SakanaAI/AI-Scientist`（基于真实脚本与日志的反幻觉写作和评审清单）与 `going-doer/Paper2Code`（单源配置锚定、显式 `Anything UNCLEAR` 缺口追踪与可复现偏差分级），在 V5 中进一步闭合 4 项关键工程能力（零第三方依赖）：

1. **多格式抽取与 `planned` / `observed` 严格分离 (`extract`)**：扫描 `.py` / `.yaml` / `.yml` / `.json` / `.toml` / `.ini` / `.cfg` / `.sh` / `.log` / `.txt` / `.csv` / `.md`，为每条参数记录精确 `file:line` 溯源，并按来源区分 `planned`（配置/代码默认/启动脚本）与 `observed`（日志/指标/实测结果）。
2. **精确有理数 `Fraction` 单位等价与冲突检测**：支持时间、质量、体积、长度、电压、功率、压强、频率、内存及浓度单位精确换算；将 `6 s == 6000 ms`、`0.001 == 1e-3` 归类为 `equivalent_units_no_conflict`（零误报）。V5 进一步把 `0.125 == 12.5%` 与 `1 GiB == 1024 MiB` 纳入同一精确等价归并，同时保留 `planned_vs_observed_drift` 和真实冲突。
3. **双向 Markdown 表文数值一致性核查 + 零误报无出处审计 (`audit`)**：
   - 解析草稿中的 Markdown 表格并双向比对正文参数表述与 `extracted_facts.json`，输出 `table_vs_prose_conflicts[]`（在 SI 精确等价空间内比对，避免 `6 s` vs `6000 ms` 误报）。
   - 对章节/图表编号（`Section 3.1`、`Table 2`、`Fig. 1`、`Step 3`、`3.2.1`）、列表编号（`1.`/`2)`）、引用（`[1-3]`）、年份（`1990–2030`）与结构计数（`6 pillars`/`3 splits`）内置零误报豁免，使 `ungrounded_prose_numbers[]` 精准聚焦真实补造实验数值。
   - 校验全部 6 大可复现支柱、拦截测试集调参/划分前归一化等泄漏红旗（`leakage_warnings[]`），并自动生成 `author_clarification_questions[]`。V5 对抗回归覆盖被动倒序 “The test set was used to select ...” 的真实泄漏，同时豁免 “were not tuned on the test set” 等明确防护句。
4. **自适应交付格式 + 四张高分结构化表格 + Harbor 契约递归校验 (`verify_contract.py`)**：
   - 输出文件名与格式自适应 `/input/case.json` `output_contract`（未指定时默认 `/app/output/methods_and_experiments.md`）。
   - 配套 4 张标准化表格模板（Executable Method Pipeline、Planned vs Observed Parameter Provenance、Fair-Budget Baseline Comparison、Reproducibility Manifest & Failure-Mode Boundary）及 4 组失效前后对照样例。

## 环境与依赖

- **Python 3.9+ 标准库**（纯 stdlib，零外部 `pip` 依赖）。

## 目录结构

- `SKILL.md`：Agent 执行入口规范与端到端 SOP
- `scripts/methods_extractor_auditor.py`：核心 CLI（`extract` / `audit` / `--self-test`）
- `scripts/verify_contract.py`：Harbor `output_contract` 递归校验器
- `references/field_checklist.md`：边界现场核对卡
- `references/methods_checklist_and_templates.md`：六支柱核查表、4 张交付表格模板、4 组失效前后对照样例与追问清单 Schema
- `examples/minimal_example.md`：合成最小调用示例（示例 — 非正式评测答案）

## 快速自检

```bash
python3 -B scripts/methods_extractor_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
