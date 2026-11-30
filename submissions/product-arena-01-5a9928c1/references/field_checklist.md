# 边界现场核对卡 — Reading-03（v5.0 两级严重度、单位换算与跨组数值调换）

- **典型陷阱（虚构示意）**：原文写 `Group A reached 12.4% while Group B showed 8.1% at 5 mg and 25 °C`，译文把 12.4% 与 8.1% 在 A/B 组间互换，或把 `5 mg` 误译为 `50 mg`，或擅自把 `5 mg` 改写成 `0.005 g` / `25 °C` 改写成 `298.15 K`（改变了有效数字或违背任务禁止换算约定）。
- **V5 脚本直审防线（`translation_pipeline.py verify --target /app/output/result.json`）**：
  1. **直接适配最终交付物**：`--target`（兼容别名 `--translated`）直接接受 `/app/output/result.json`（自动识别 `aligned_paragraphs`/`bilingual_pairs`/`translations`/`paragraphs`/`segments` 与 `source`/`target`/`zh`/`en`/`translation`）、双语 Markdown 表格或纯文本译文，无需额外中间 JSON 改写。
  2. **`HARD_ERROR`（退出码 `1`，必须修复）**：
     - 缺/重/多段、空译或大段自然语言未译抄写（纯公式/代码/URL 块自动豁免）。
     - 真实数值错误（`5 mg → 50 mg`）或同段跨组数值调换（`Group A/B`、`Sample 1/2`、`Control/Treated` ↔ `A组/B组`、`样品1/2`、`对照组/实验组` 互换 → `cross_group_number_swap`）。
     - LaTeX 公式、引文标记、URL/DOI 或代码片段丢失。
     - 跨标题/摘要/正文/图注的锁定术语（`lock: true`）违规漂移。
  3. **`REVIEW_WARN`（默认退出码 `0`，仅 `--strict` 时退出码 `2`）**：
     - **精确分数 SI 单位等价换算（`fractions.Fraction`）**：识别质量、体积、长度、时间、电压、电流、功率、压强、能量、物质的量、浓度与温度（`°C ↔ K`）的精确等价换算（如 `5 mg ↔ 0.005 g`、`25 °C ↔ 298.15 K`），归入 `unit_conversion_review` 供 Agent 复核政策与有效数字。
     - 否定极性（`negation_polarity_drift`）与谨慎模态膨胀（`hedge_inflation`）语义提醒。
  4. **一步源文预检（`segment --quality-report`）**：与切段/锁词同命令生成 `preflight_report.json`，以 `ADVISORY_WARN` 提供页/节/块覆盖、保护占位与数值锚点、`cross_group_baseline`（精确分数以字符串序列化）、否定/限定和待锁术语；它只指导翻译，不制造硬错误或译文答案。
  5. **V5 数值真实修复**：`verify` 对每个源数值优先消耗一个未用的精确目标，再消耗一个等价 SI 目标；两个源 `5 mg` 不能共同匹配一个目标 `5 mg`。组绑定单位按最长符号解析，`120 ms ↔ 0.12 s`、`3 s ↔ 0.05 min` 不再被截成 `m`。
- **Agent 必须语义裁定**：逐条复核 `review_warnings` 中的否定作用域、比较方向（高于/低于）与长句指代；完整覆盖标题、摘要、正文、图表题注、表格与结论；交付前运行 `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json`。
