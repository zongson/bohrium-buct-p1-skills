# 边界现场核对卡 — Writing-08（三表脊梁、2 级严重度与安全写盘）

- **典型陷阱（虚构示意）**：
  1. 相关工作退化为按年份逐篇摘抄，缺乏横向对比维度（假设、优势、具体局限），导致研究空白显得凭空冒出；
  2. 末轮交付前因风格类提示（如某段含近似套话或未写特定 `boundary` 键名）触发过严 Fail-Closed，意外删除本已验核的 `/app/output/intro_and_related_work.md`；
  3. 反复在 `evidence_traceability.json` 与 `result.json` 之间搬运重复字段，浪费上下文与工具轮次。
- **脚本自动处理（`scripts/intro_rw_auditor.py` + `scripts/verify_contract.py`）**：
  1. **跨格式矩阵构建（`build-matrix`）**：自适应解析 `.bib`/`.json`/`.jsonl`/`.csv`/`.md` 文献池，产出 `citation_registry` 白名单、`taxonomy_skeleton` 聚类骨架和 `author_anchor_candidates`；一步同时写出默认 `corpus_matrix.md`，包含带列结构的多维路线对比、证据→Gap 与贡献锚定三张工作草表。草表无年份罗列列，`TODO` 是必须用真实材料消除的待核实位。
  2. **2 级严控审计（`audit`）+ Direct-on-Output**：可直接从 `--result /app/output/result.json` 读取 `gap_to_evidence`/`research_gaps`/`gaps`、`contributions`/`contribution_matrix`、`taxonomy_groups`/`related_work_matrix`（`--traceability` 可选）：
     - **`HARD_ERROR`（阻断 `--final-out`，退出码 `1`）**：Gate 3 未注册引用、Gate 4 孤立空白、Gate 5 贡献失锚、Gate 6 占位符（`TODO`/`TBD`/`XXX`/`待补充`）、Gate 7 Harbor 契约失败。
     - **`ADVISORY_WARN`（高亮提示润色，绝不删除干净正式稿，退出码 `0`）**：Gate 1 套话开头提示、Gate 2 流水账节奏提示、缺失显式 `boundary` 或过强断言提示、单组 >5 篇拆分建议。
  3. **终审契约校验**：调用 `verify_contract.py /input/case.json /app/output/result.json` 复核最终 JSON。
- **Agent 必须语义裁定**：
  1. 严格围绕**三表证据脊梁**（多维相关工作对比矩阵 → 证据推导研究空白表 → 1-to-1 贡献-正文锚定表）展开正文论述；
  2. 对仅支撑半句论断的引用拆句精确锚定，清晰区分“所引文献原文结论”与“作者归纳推导”，写明温度/体系/数据集/假设条件等真实适用边界。
