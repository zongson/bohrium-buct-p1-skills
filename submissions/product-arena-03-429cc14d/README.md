# Writing-04｜学术参考文献与引用管理 (`writing-citation-manager` v5.0)

面向学术论文写作与 Harbor 评测任务的**零外部依赖、一键自动路由（`inspect`）+ 双入口同步 + 论断支撑表核验（`audit-claims`）**参考文献与引用管理 Skill，完整覆盖“挂得对、编得顺、收得净、对得上”四大核心能力。

## 核心架构 (V5 Auto-Routed Dual-Entry Architecture)

本 Skill 仅依赖 Python 3 标准库（无第三方包、无网络强依赖），由 4 个协同模块构成：

| 模块 | 适用材料 | 子命令 | 核心保障 |
|---|---|---|---|
| **一键自动路由** | 任意 `/input` 目录（递归扫描 2 层） | `inspect` | 识别 `.md`/`.tex`/`.bib`/`.ris`/`.enw`/`.json`/`.txt`，检测行内引用风格（`numeric_[n]`/`latex_cite`/`pandoc_@key`/`author_year`）与文末参考文献区，自动输出 `recommended_workflow` 与即跑命令清单 |
| **Path A：单文件 Markdown 数字书目** | 含 `[1]`/`[1,2]`/`[1-3]` 正文引用与文末 `## References` / `## 参考文献` 的 `.md` 稿件 | `audit-md`, `reorder-md` | 屏蔽代码围栏（`` ``` `` / `~~~`）、行内代码、HTML 注释、Markdown 链接/定义与 LaTeX 数学公式；按首次出现顺序双向同步重排 + `[1-3]` 区间压缩 + `old_to_new` 与 `change_records` 追溯 |
| **Path B：外部多源文献库与混排稿件** | `.bib` / `.ris` / `.enw` / CSL-JSON 文献库及 `.md`/`.tex` 稿件 | `parse`, `dedup`, `format`, `renumber-and-audit` | 大括号深度状态机解析（保 `{CO$_2$}`）；DOI / arXiv / 加权多信号去重（输出 `merge_decisions` + `non_merge_near_matches` + `alias_map`）；CNKI 中文友好静态审计；精细化 **GB/T 7714-2015**（含 `[EB/OL]` + `[引用日期]`、中英作者与 `等`/`et al` 分流）与 **APA 7th**（≤20/`...` >20 作者、句首大写、`*Journal*`、`https://doi.org/...`） |
| **论断支撑核验 & 契约门禁** | 结构化论断支撑账本 + Harbor `/input/case.json` 与 `/app/output/result.json` | `audit-claims`, `verify_contract.py` | 校验 `claim_id`/`claim_text`/`cited_keys`/`verdict`/`evidence_basis`，拦截不存在引用键并汇总 `mismatched` / `citation_needed`；递归核验 `case_id` 与全部 `output_contract` 约束 |

### V5 增量（不改变双入口）
- 屏蔽新增 Markdown 引用式链接 `[text][1]`，以及 `.tex` 注释、`verbatim`/`lstlisting`/`minted`、`\verb`；`inspect.preflight` 一步汇总保护区域与语义复核需求。
- 去重新增高相似但 DOI 冲突的禁止自动合并；英文题名不再因个别中文作者误用 `等`。
- 未引条目、相似重复候选、论断定位/附着复核默认告警且 rc=0；不存在参考池的支撑声明、非法 DOI/年份等硬错 rc=1，结果仍先落盘。
- `audit-claims` 新增 `anchor_status` 与 `citation_attachment`，辅助核对论断是否真在稿中及引用是否附着于该句；语义真伪仍由 Agent 对原材料裁定。

## 目录结构

```text
.
├── SKILL.md                               # Agent 执行主规范（v5.0 自动路由 SOP + 论断账本 + Harbor 契约）
├── README.md                              # 项目说明、CLI 速查与本地自测指南
├── scripts/
│   ├── citation_manager.py                # V5 自动路由、双入口引用审计/去重/格式化/重排与论断核验引擎
│   └── verify_contract.py                 # Harbor output_contract 递归校验器
├── references/
│   ├── field_checklist.md                 # 假引文屏蔽、自动路由与边界现场核对卡
│   └── citation_styles_and_rules.md       # GB/T 7714-2015 / APA 7th 细则、去重矩阵与 audit-claims 规范
└── examples/
    └── minimal_example.md                 # inspect + Path A + Path B + audit-claims 最小示例（非正式评测答案）
```

## 快速自测 (Local Verification)

所有脚本均为纯 Python 3 标准库实现，可直接离线运行对抗性单元测试（使用 `-B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/citation_manager.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## CLI 速查（与 `--help` 100% 一致）

```bash
# 0. 一键自动路由（推荐作为所有任务第一步）
python3 scripts/citation_manager.py inspect --input-dir /input [--out /app/work/inspect_report.json]

# Path A: 单文件 Markdown 数字书目审计与重排
python3 scripts/citation_manager.py audit-md --manuscript draft.md [--report audit.json]
python3 scripts/citation_manager.py reorder-md --manuscript draft.md --out-manuscript updated.md [--report reorder.json] [--drop-uncited]

# Path B: 外部文献库解析、去重、格式化与正文同步
python3 scripts/citation_manager.py parse --inputs refs.bib extra.ris --out canonical.json
python3 scripts/citation_manager.py dedup --input canonical.json --out deduped.json
python3 scripts/citation_manager.py format --input deduped.json --style gbt7714|apa7|bibtex --out refs_formatted.md
python3 scripts/citation_manager.py renumber-and-audit --manuscript draft.md --refs deduped.json --out-manuscript updated.md [--style gbt7714] [--case case.json --result result.json] [--report audit.json]

# 论断-引用支撑表确定性核验
python3 scripts/citation_manager.py audit-claims --claims claim_support.json [--refs deduped.json] [--manuscript updated.md] [--report claims_audit.json]

# Harbor 契约终审
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 适用边界与限制

1. **离线静态核验边界**：脚本在断网容器内完成自动路由、格式转换、DOI 语法、年份、必填字段、去重、双向编号同步与论断账本一致性校验，不联网抓取外部数据库；对无西方 DOI 的中文 CNKI 文献只做 `INFO` 提示。
2. **语义匹配需 Agent 协同**：正文论断与所引文献结论是否吻合由 Agent 对照材料裁定并写入 `claim_support.json`，再经 `audit-claims` 确保零幽灵键与零无依据支撑断言。
