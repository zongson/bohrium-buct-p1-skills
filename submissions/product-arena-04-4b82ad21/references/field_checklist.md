# 边界现场核对卡 — Writing-08（边界声明与 Fail-Closed 防旧稿残留）

- **典型陷阱（虚构示意）**：
  1. 某条研究空白（`gap_to_evidence`）或贡献表述缺少显式适用边界（`boundary`），导致结论被过度泛化；
  2. 第二轮审计检出未注册引用、流水账段落或占位符报错后，`/app/output/` 目录中仍残留第一轮的旧正式稿 `intro_and_related_work.md` 被下游误提交。
- **脚本自动处理（`scripts/intro_rw_auditor.py` + `scripts/verify_contract.py`）**：
  1. **跨格式矩阵构建（`build-matrix`）**：自适应解析 `.bib`/`.json`/`.jsonl`/`.csv`/`.md` 文献池，产出 `citation_registry` 白名单与 `taxonomy_skeleton` 聚类骨架（>5 篇自动提示二次拆分）。
  2. **7 门强制审计 + `boundary` 显式校验（`audit`）**：套话开头黑名单（EN/ZH）、连续 ≥3 句按年流水账检测（EN/ZH）、未注册引用拦截（`[n]`/`\cite`/`[@k]`/`(Author, Year)`）、孤立 Gap + `boundary` 检查、贡献 1-to-1 锚定 + `boundary` 检查、占位符检测（`TODO`/`TBD`/`XXX`/`[insert`/`待补充`）、`output_contract` + `case_id` 校验。
  3. **Fail-Closed 写盘保护（`--final-out <path>`）**：存在任意硬错误时仅写入 `<path>.review.md` 并**删除陈旧 `<path>`**，返回退出码 `1`；全部 0 硬错误后才写出干净正式稿并清理 `.review.md`，返回退出码 `0`。
  4. **终审契约校验**：调用 `verify_contract.py /input/case.json /app/output/result.json` 复核最终 JSON。
- **Agent 必须语义裁定**：
  1. 对仅支撑半句论断的引用应拆句分别锚定，避免整段末尾堆砌引用；
  2. 明确区分“所引文献原文结论”与“作者综合推导判断”，每条 `boundary` 写清温度/体系/数据集/假设条件等真实限定。
