# 边界现场核对卡 — Writing-02（学术语言润色 V3）

| 常见高危失分陷阱（虚构示意） | 脚本自动拦截（`polish_auditor.py audit --strict`） | Agent 必须完成的语义裁定 |
|---|---|---|
| **分句级限定词迁移**：`Method A may improve yield; Method B did not change selectivity.` → `Method A improves yield; Method B may not change selectivity.`（全段 `may` 总数仍为 1，简单词频漏检）。 | 按 `;`/`.`/`。`/`；`/`, whereas `/`, while `/`, but `/`, however `/` ，但`/`，而` 对齐分句，立即报 `ERROR: clause_hedge_migration`（退出码 `1`）。 | 逐分句核对每个科学主张的限定强度与因果/相关关系，保持六级确定性阶梯同级对应。 |
| **否定丢失或数值/单位篡改**：`did not reduce` → `reduced`、`350 °C` → `350 K`、`12.5%` → `15.0%`、漏 `\cite{}` 或 `Fig. 2`。 | 报 `ERROR: negation_drift` / `unit_drift` / `invariant_drift_*`（退出码 `1`）。 | 100% 原样保留数值、符号、单位、公式、引文编号与图表指向；修完重跑直至 `error_count == 0`。 |
| **科学白名单词被误杀**：中文 `绝对误差为 0.02 K`、`绝对温度`、`统计显著性 (p < 0.05)` 或英文 `absolute error`、`statistical significance`。 | 内置科学白名单自动豁免上述科技术语，不产生误报；仅拦截真正新增的绝对化夸大词（如 `绝对成立`、`proves that`、`universally`）。 | 区分统计显著性（配 `p` 值）与宣传性形容词，避免把正当科学术语改成含糊说法。 |
| **AI 宣传套话与语域漂移**：润色时顺手塞入 `delve`、`tapestry`、`groundbreaking`、`毋庸置疑`、`里程碑式`，或在 `journal` 文体中混入缩写词 `don't` / 过度整段改写。 | 检出新增 AI 套话、语域违规（`--register journal\|grant\|abstract\|response`）或过度改写；开启 `--strict` 时返回退出码 `2`。 | 恪守最小编辑原则；清零新增 AI 套话与语域违规词，或对合理结构调整在修订台账写清理由。 |
| **修订台账缺字段或契约漏项**：只交润色建议不交完整稿，或修订表缺 `category`/`rationale`/`meaning_preserved`/`human_confirm`，或漏 `/input/case.json` 契约字段。 | `--revisions` 校验每条台账必填字段；`verify_contract.py` 递归校验 `/app/output/result.json` 与 `case_id`。 | 脚本始终输出 `meaning_check: "NEEDS-LLM"`；对存在歧义或术语冲突的句子设 `human_confirm: true` 并写入 `uncertainty`。 |
