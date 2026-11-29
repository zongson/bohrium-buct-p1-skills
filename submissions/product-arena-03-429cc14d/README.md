# Writing-04｜学术参考文献与引用管理 (`writing-citation-manager`)

面向学术论文写作与 Harbor 评测任务的**双入口、零外部依赖**参考文献与引用管理 Skill，覆盖“挂得对、编得顺、收得净、对得上”四大核心能力。

## 核心架构 (Dual-Entry Architecture)

本 Skill 仅依赖 Python 3 标准库（无第三方包、无网络强依赖），提供两条正交且可组合的处理路径：

| 入口 | 适用材料 | 子命令 | 核心保障 |
|---|---|---|---|
| **Path A：单文件 Markdown 数字书目** | 含 `[1]`/`[1,2]`/`[1-3]` 正文引用与文末 `## References` / `## 参考文献` 的 `.md` 稿件 | `audit-md`, `reorder-md` | 屏蔽代码围栏（`` ``` `` / `~~~`）、行内代码、HTML 注释、Markdown 链接/链接定义、行内/行间 LaTeX 数学公式；双向同步重排 + `[1-3]` 区间压缩 + `old_to_new` 与 `change_records` 追溯 |
| **Path B：外部多源文献库** | `.bib` / `.ris` / `.enw` / CSL-JSON 文献库与 LaTeX/Markdown 稿件 | `parse`, `dedup`, `format`, `renumber-and-audit` | 大括号深度状态机解析（保 `{CO$_2$}`）；DOI / arXiv / 加权多信号去重（输出 `merge_decisions` + `non_merge_near_matches`）；静态元数据核验（CNKI 中文友好）；GB/T 7714-2015 / APA 7th / Clean BibTeX 格式化 |
| **契约校验门禁** | Harbor `/input/case.json` 与 `/app/output/result.json` | `verify_contract.py` | 递归校验 `case_id` 类型/值一致性及全部 `output_contract` 字段与枚举 |

## 目录结构

```text
.
├── SKILL.md                               # Agent 执行主规范（双入口 SOP + Harbor 契约）
├── README.md                              # 项目说明与本地自测指南
├── scripts/
│   ├── citation_manager.py                # V3 双入口引用审计、去重、格式化与重排引擎
│   └── verify_contract.py                 # Harbor output_contract 递归校验器
├── references/
│   ├── field_checklist.md                 # 假引文屏蔽与边界现场核对卡
│   └── citation_styles_and_rules.md       # GB/T 7714-2015 / APA 7th 规范与去重矩阵
└── examples/
    └── minimal_example.md                 # Path A + Path B 最小调用示例（非正式评测答案）
```

## 快速自测 (Local Verification)

所有脚本均为纯 Python 3 标准库实现，可直接离线运行对抗性单元测试（使用 `-B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/citation_manager.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## CLI 速查

```bash
# Path A: 单文件 Markdown 数字书目审计与重排
python3 scripts/citation_manager.py audit-md --manuscript draft.md --report audit.json
python3 scripts/citation_manager.py reorder-md --manuscript draft.md --out-manuscript updated.md --report reorder.json [--drop-uncited]

# Path B: 外部文献库解析、去重、格式化与正文同步
python3 scripts/citation_manager.py parse --inputs refs.bib extra.ris --out canonical.json
python3 scripts/citation_manager.py dedup --input canonical.json --out deduped.json
python3 scripts/citation_manager.py format --input deduped.json --style gbt7714|apa7|bibtex --out refs_formatted.md
python3 scripts/citation_manager.py renumber-and-audit --manuscript draft.md --refs deduped.json --style gbt7714 --out-manuscript updated.md --report audit.json [--case case.json --result result.json]

# Harbor 契约终审
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 适用边界与限制

1. **离线静态核验边界**：本脚本可在断网容器内完成格式、DOI 语法、年份、必填字段、去重与双向编号同步，但不调用外部付费数据库；对缺失 DOI 的中文期刊文献只做 `INFO` 提示，不误报编造。
2. **语义匹配需 Agent 协同**：正文论断与所引文献结论是否真正吻合，必须由 Agent 结合原文/摘要做语义裁定，脚本负责保证 0% 编号漂移与 0% 代码/公式误伤。
