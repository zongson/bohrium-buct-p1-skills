# Writing-08｜引言与相关工作写作 (`writing-intro-related-work`)

面向学术论文引言（Introduction）与相关工作（Related Work）写作任务的**零外部依赖、7 门自动审计 + Fail-Closed 写盘保护** Harbor Skill，系统解决“立得住、分得清、说得实、对得上”四大写作痛点。

## 核心能力与 7 门审计架构

| 门禁 | 拦截目标 | 自动化实现 (`scripts/intro_rw_auditor.py`) |
|---|---|---|
| **Gate 1** | 套话空转开头（立得住） | 中英文黑名单（`"With the rapid development"`、`"In recent years, ... has attracted"`、`"plays a crucial role"`、`"has witnessed rapid"`、`"随着……快速发展"`、`"近年来，……受到了广泛关注"`、`"在当今社会"`） |
| **Gate 2** | 逐篇按年流水账（分得清） | 检测同一段落内连续 ≥3 句按年份/逐篇罗列且缺乏主题归纳对比（EN/ZH 均覆盖） |
| **Gate 3** | 未注册/编造引用（对得上） | 屏蔽代码/公式后交叉核对 `[n]`、`\cite{k}`、`[@k]`、`(Author, Year)`，阻断白名单外引用 |
| **Gate 4** | 孤立研究空白 & 缺边界（说得实） | 校验 `gap_to_evidence` 每条均引用 ≥1 篇已核实文献且携带非空 `boundary` 适用范围 |
| **Gate 5** | 贡献失锚 & 夸大范围（对得上） | 校验每条贡献 1-to-1 绑定正文/图表/实验真实锚点且携带非空 `boundary`，拦截 `"no prior work exists"` |
| **Gate 6** | 未完成占位符 | 拦截 `TODO`、`TBD`、`XXX`、`FIXME`、`[insert`、`待补充` 并检查分类维度深度 |
| **Gate 7** | Harbor 契约一致性 | 校验 `case_id` 精确类型/值及全部 `output_contract` 字段与枚举 |
| **Fail-Closed 写盘保护** | 防止旧正式稿残留被下游误提交 | 传入 `--final-out <path>` 时，有任意硬错误仅写 `<path>.review.md` 并**删除陈旧 `<path>`**（退出码 1）；全部 0 硬错误才写出干净正式稿（退出码 0） |

## 目录结构

```text
.
├── SKILL.md                                     # Agent 执行主规范（CARS + 7 门审计 + Fail-Closed）
├── README.md                                    # 项目说明与本地自测指南
├── scripts/
│   ├── intro_rw_auditor.py                      # V3 跨格式文献矩阵构建与 7 门 Fail-Closed 审计引擎
│   └── verify_contract.py                       # Harbor output_contract 递归校验器
├── references/
│   ├── field_checklist.md                       # 边界声明与 Fail-Closed 防旧稿残留核对卡
│   └── synthesis_templates_and_checks.md        # CARS 模板、追溯表结构与中英套话黑名单
└── examples/
    └── minimal_example.md                       # 最小完整调用示例（非正式评测答案）
```

## 快速自测 (Local Verification)

所有脚本仅依赖 Python 3 标准库，可直接离线执行对抗性测试（使用 `-B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/intro_rw_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## CLI 速查

```bash
# 1. 跨格式解析 .bib/.json/.jsonl/.csv/.md 文献池并生成分类骨架
python3 scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input --out /app/work/corpus_matrix.json

# 2. 7 门自动审计 + Fail-Closed 写盘保护
python3 scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  --traceability /app/output/evidence_traceability.json \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

# 3. Harbor 契约独立终审
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 适用边界与限制

1. **严格基于提供材料**：所有引用必须来自 `/input` 文献池；脚本不联网抓取外部论文，材料不足时应如实写入 `uncertainty` 与 `status: "partial"`。
2. **语义转述保真需 Agent 协同**：脚本保证 0 套话开头、0 流水账、0 未注册引用、0 孤立空白、0 缺失边界与 0 未审旧稿残留；他人结论的学术转述准确性仍由 Agent 对照原文逐句把关。
