# 边界现场核对卡 — Writing-09 V5（计划/实测分离、表文双向核查、精确 SI 等价与防泄漏审计）

- **典型陷阱（虚构示意）**：
  1. 配置文件写 `timeout: 6 s`（`planned`），运行日志记录 `timeout=6000 ms`（`observed`）—— 朴素字符串比对误报冲突；而正文混入无源码出处的 `60 s` 或 `99.7%` 却被漏检。
  2. `config.yaml` 写 `lr: 1e-4` 而实际运行日志 `run_01.log` 记录 `lr=3e-4` —— 将计划值与实测值混为一谈会导致读者按错误超参复现失败。
  3. 参数表写 `batch_size = 64`，正文某处却误写为 `batch size of 128`（表文自相矛盾）。
  4. 稿件中出现“在测试集上选择超参”或“划分前对全量数据归一化”的数据泄漏表述，或用“未来工作将进一步改进”敷衍局限性。
- **脚本自动处理（`scripts/methods_extractor_auditor.py` V5）**：
  1. `extract` 扫描 `.py/.yaml/.yml/.json/.toml/.ini/.cfg/.sh/.log/.txt/.csv/.md` 生成带 `file:line` 溯源与 `origin_stage`（`planned` vs `observed`）的事实账本，并用 `fractions.Fraction` 执行精确换算（`6 s == 6000 ms`、`0.001 == 1e-3`、`0.125 == 12.5%`、`1 GiB == 1024 MiB` 记入 `equivalent_units_no_conflict[]` 不误报；真实差异如 `1e-4` vs `3e-4`、`6 s` vs `12 s` 按 `planned_vs_observed_drift` 标红）。
  2. `audit` 自动核验 6 大可复现支柱、执行 **Markdown 表格 vs 正文双向数值对齐**（`table_vs_prose_conflicts[]`，支持精确等价）、零误报检测 `ungrounded_prose_numbers[]`（自动豁免 `Section 3.1`/`Table 2`/`Fig. 1`/`Step 3`/`3.2.1`、列表编号、`[1-3]`、年份 `1990–2030` 与结构计数）、拦截 `leakage_warnings[]` 与套话局限性，并自动生成 `author_clarification_questions[]`。V5 额外识别 “test set was used to select ...” 被动倒序泄漏，且 “not tuned on the test set” 等明确否定防护句不报警。
- **Agent 必须语义与契约裁定**：
  1. 输出路径与格式严格遵循 `/input/case.json` `output_contract`（未指定时默认 `/app/output/methods_and_experiments.md`），并交付全部 4 张高信息密度表格。
  2. 缺失的随机种子、硬件型号、数据集版本、重复次数绝不凭常识补齐，统一标注 `[MISSING: author_confirm]` 并写入追问清单。
  3. 最终交付前执行 `scripts/verify_contract.py /input/case.json /app/output/result.json` 校验契约。
