<div align="center">

# Bohrium × BUCT 科研 Agent Skill 作品集（V4）

**玻尔科学空间 × 北京化工大学联合赛（Product Arena · 第一期）全部 10 道赛题完整开源方案**

[中文](README.md) · [English](README_EN.md) · [红蓝对抗通关手册](AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md) · [赛事主页](https://play.bohrium.com/station/buct/p1)

![Skills](https://img.shields.io/badge/Harbor_Skills-10_Challenges-0969da)
![Python](https://img.shields.io/badge/Python-3.9%2B_Zero--Dependency-2da44e)
![Validation](https://img.shields.io/badge/Self--Tests-21%2F21_Passing-2da44e)
![Version](https://img.shields.io/badge/Release-V4.0-8250df)

</div>

---

## 项目简介

本仓库收录了 **Bohrium × BUCT Product Arena P1** 全部 **10 道科研阅读与学术写作赛题** 的原创 Harbor Skill（5 道科研阅读 + 5 道学术写作）。

每一份 Skill 均围绕真实科研工作流设计，吸收了 GitHub 领域内高 Star 开源标杆项目的核心工程思想，并针对 **Harbor 运行契约**（64 次请求 / 900 秒预算、确定性输出契约、零幻觉溯源）做了深度重构与实测迭代至 **V4 版本**。

### 核心设计原则（V4）

1. **零外部强依赖 + 运行时自动探测**：所有核心辅助引擎均基于 Python 3 标准库构建，自动探测容器内可选工具（`pymupdf`、`pdfplumber`、`pdftotext`、`pdftoppm`、`tesseract`、`xelatex`、`pdflatex`、`biber`、`fc-list` 等）并优雅降级。
2. **直面真实输入，低摩擦 3 步闭环**：消除冗余的私有中间格式转换，支持直接读取 `/input/` 真实材料、直接审计 `/app/output/result.json` 与可编辑终稿，把模型预算集中在核心科研质量提升上。
3. **硬错误与审查提示分级（零误报阻塞）**：严格区分 `HARD_ERROR`（未注册引文、编造锚点、真实数值冲突、契约不符、元数据串篇）与 `REVIEW/ADVISORY`（精确 SI 等价换算、疑似笔误复核、文体提示），避免误伤合法学术表达。
4. **全链路可核验与契约守门**：每个 Skill 内置递归 `verify_contract.py`、对抗式 `--self-test` 单元测试、现场边界核对卡（`references/field_checklist.md`）以及明确标注的最小合成调用示例（`examples/minimal_example.md`）。

---

## 新 Agent 红蓝对抗全自动通关手册

> 核心文档：**[AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md](AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md)**

如果你希望使用**全新的 Coding Agent**（如 Antigravity、Claude Code、Codex、Cursor 等）搭配**新的比赛账号与 API Token** 从零重新完成整季 10 道赛题，可直接复用仓库根目录下的这份红蓝对抗全自动通关手册。

### 一、这份文案的具体作用

1. **零人工编排，端到端全自动通关**：手册完整封装了多账号环境变量隔离、Playground CLI 安装与鉴权、官方 10 题拉取、Harbor 运行契约规范、自动化合规自检、脱敏真实轨迹导出、dry-run 打包与一键正式提交的全部流程——新 Agent 拿到文档与 API Token 后即可独立跑完全程。
2. **本地红蓝双列对抗自评，先在本地淘汰弱版本**：不依赖外部检索 GitHub 高 Star 项目，而是让 Agent 对每道题在本地独立构建两套风格互补的候选 Skill：
   - **蓝方（稳健极简·直连契约流）**：追求低摩擦（≤ 3 条 CLI 命令）、零私有中间层、两级严重度防误报、100% 契约稳健；
   - **红方（深度算法·硬核审计流）**：追求相对白板 Agent 的最大质量与创新增益、强确定性算法兜底与高信息密度结构化交付表。
3. **三类本地压力测试 + 交叉攻防 + 100 分五维盲评择优**：在隔离的 `arena_eval/` 目录中用「标准科研样例」「格式变异与边界陷阱」「残缺/冲突反幻觉压力」三类合成案例让红蓝双方互相找茬，再对照无 Skill 白板基线按官方五维 100 分量表盲评打分；优胜方或**冠军融合版（蓝方低摩擦骨架 + 红方核心算法）**才会晋级到 `submissions/` 参与提交，从源头避免盲目提交和假阳性扣分。
4. **严格防串号与零泄露保护**：内置独立 `PLAYGROUND_TOKEN` / `PLAYGROUND_CREDENTIALS_PATH` 多账号隔离策略、强制剥离对抗评测目录（绝不误提交测试集）、以及提交前自动正则脱敏与 `playground trace validate` 校验。

### 二、具体使用方式（3 步启动）

1. **获取文档与凭证**：
   - 下载或复制仓库中的 [AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md](AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md)；
   - 准备好新账号在玻尔平台个人中心生成的 `PLAYGROUND_TOKEN`（形如 `asp_...`），以及一个全新的本地隔离工作目录（如 `D:\buct_p1_account2`）。
2. **填入一键启动提示词并交给新 Agent**：
   - 复制文档第 0 节的「一键启动提示词」，将 `<PLAYGROUND_TOKEN>`、`<新账号隔离工作目录>`、`<模型与框架名>`（以及可选的用于 5 道阅读题 +5 附加分的公开 GitHub 仓库地址）替换为你的实际值；
   - 把这份 Markdown 文档和填好的提示词一起发送给新 Agent。
3. **自动执行与查分迭代**：
   - 新 Agent 将按手册自动完成：环境隔离配置 → 10 题官方题面拉取 → 红蓝双列开发、交叉攻防与本地盲评晋级 → 全量自测与轨迹脱敏 → 一键正式提交并汇报全部 10 题 `Attempt ID`；
   - 平台出分后，可直接按手册 Phase 7 的「卫冕者 vs 挑战者」二轮红蓝复盘法则继续定向提分。

---

## 10 道赛题导航

### 一、科研阅读系列（5 题）

| 题号 | 赛题名称 | Challenge ID | 借鉴的高 Star 开源标杆 | V4 核心工程能力 | 快速入口 |
|---|---|---|---|---|---|
| 阅读01 | 文献文档解析 | `product-arena-08-3027d350` | `docling` · `marker` · `MinerU` · `pymupdf4llm` | 稀疏双栏守卫 XY-Cut、booktabs/空白列无框表恢复、`--ocr-pages` 非重叠 OCR 叠加、**逐页覆盖率对账与漏行自动找回**、`render` PNG 视觉巡检 | [SKILL.md](submissions/product-arena-08-3027d350/SKILL.md) · [README](submissions/product-arena-08-3027d350/README.md) · [脚本](submissions/product-arena-08-3027d350/scripts/pdf_parser_toolkit.py) |
| 阅读03 | 文献翻译 | `product-arena-01-5a9928c1` | `PDFMathTranslate` · `BabelDOC` | `segment --out-glossary` 单命令分段+术语锁定、数学/引用/URL 占位保护、**`Fraction` 精确 SI 等价换算审查**、同段跨组数值调换（A/B 组互换）拦截、直审 `result.json` | [SKILL.md](submissions/product-arena-01-5a9928c1/SKILL.md) · [README](submissions/product-arena-01-5a9928c1/README.md) · [脚本](submissions/product-arena-01-5a9928c1/scripts/translation_pipeline.py) |
| 阅读10 | 文献总结与结构化笔记 | `product-arena-06-6d8cf72b` | `PaperQA2` · `ChatPaper` · `claude-scientific-writer` | 多格式大纲索引（`[char_start, char_end)` + SHA-256）、`requested_fields` 动态裁剪、作者工作 vs 引用前人隔离、数字位序颠倒与跨节数值冲突 `CRITICAL_REVIEW` 预警、直审终稿 | [SKILL.md](submissions/product-arena-06-6d8cf72b/SKILL.md) · [README](submissions/product-arena-06-6d8cf72b/README.md) · [脚本](submissions/product-arena-06-6d8cf72b/scripts/notes_engine.py) |
| 阅读14 | Nanopublication | `product-arena-09-0e8befd4` | `nanopub-py` · `precis-mcp` · `delphi` | `curator`（`:pubinfo`）与论文作者（`:provenance`）严格隔离、宽容连字符/希腊字母的引文接地、**错引局部隔离（`rejected_claims[]`）容错导出**、一键生成四命名图 TriG + JSON-LD + 语法审计 | [SKILL.md](submissions/product-arena-09-0e8befd4/SKILL.md) · [README](submissions/product-arena-09-0e8befd4/README.md) · [脚本](submissions/product-arena-09-0e8befd4/scripts/nanopub_toolkit.py) |
| 阅读15 | 文献知识图谱构建 | `product-arena-10-760d1a0b` | `LightRAG` · `graphrag` · `PaperQA2` | 全模式多篇语料入库（双篇 DOI/作者严格隔离、防伪造 PDF 页码）、希腊字母/复数/连字符宽容实体提及接地、**`query --auto --write-back` 一键执行 4 条真实证据查询**（含同名 `ambiguous` 歧义保护）与 GraphML 导出 | [SKILL.md](submissions/product-arena-10-760d1a0b/SKILL.md) · [README](submissions/product-arena-10-760d1a0b/README.md) · [脚本](submissions/product-arena-10-760d1a0b/scripts/kg_engine.py) |

### 二、学术写作系列（5 题）

| 题号 | 赛题名称 | Challenge ID | 借鉴的高 Star 开源标杆 | V4 核心工程能力 | 快速入口 |
|---|---|---|---|---|---|
| 写作02 | 学术语言润色 | `product-arena-02-7051d92d` | `gpt_academic` · `academic-writing-skills` | 最小编辑保真策略、**基于内容词 Jaccard 对齐的智能分句限定词/否定词迁移检测**（区分合法从句前置与恶意篡改）、科研白名单防误杀、中英 AI 套话拦截、4 类语域手册与逐句修订表 | [SKILL.md](submissions/product-arena-02-7051d92d/SKILL.md) · [README](submissions/product-arena-02-7051d92d/README.md) · [脚本](submissions/product-arena-02-7051d92d/scripts/polish_auditor.py) |
| 写作04 | 参考文献与引用管理 | `product-arena-03-429cc14d` | `bibtex-tidy` · `zotero-better-bibtex` · `refchecker` · `OneCite` · `bib-check` | `inspect` 单命令自动路由、**单文件 MD 屏蔽代码/公式/注释/链接后的双向重排（`audit-md`/`reorder-md`）**、外部 Bib/RIS/EndNote/CSL-JSON 可解释去重、GB/T 7714-2015 & APA 7th 格式化、`audit-claims` 论断支撑审计 | [SKILL.md](submissions/product-arena-03-429cc14d/SKILL.md) · [README](submissions/product-arena-03-429cc14d/README.md) · [脚本](submissions/product-arena-03-429cc14d/scripts/citation_manager.py) |
| 写作08 | 引言与相关工作写作 | `product-arena-04-4b82ad21` | `STORM` · `claude-scientific-writer` | 主题聚类矩阵、多维对比表 → 证据推导 Gap → 1-to-1 贡献锚定三表骨架、7 门分级审计（`HARD_ERROR` 与 `ADVISORY_WARN` 严格分层）与安全 `--final-out` 落盘守卫 | [SKILL.md](submissions/product-arena-04-4b82ad21/SKILL.md) · [README](submissions/product-arena-04-4b82ad21/README.md) · [脚本](submissions/product-arena-04-4b82ad21/scripts/intro_rw_auditor.py) |
| 写作09 | 方法与实验章节写作 | `product-arena-05-64faa4a2` | `AI-Scientist` · `Paper2Code` | 多格式 `file:line` 参数抽取并分离 `planned` vs `observed`、`Fraction` 精确 SI 单位归一、**正文 vs 稿件内表格双向数值对账**、4 张结构化复现表（步骤/参数/公平预算基线/失效边界）、数据泄漏与 `[MISSING: author_confirm]` 追问队列 | [SKILL.md](submissions/product-arena-05-64faa4a2/SKILL.md) · [README](submissions/product-arena-05-64faa4a2/README.md) · [脚本](submissions/product-arena-05-64faa4a2/scripts/methods_extractor_auditor.py) |
| 写作13 | LaTeX 写作与编译 | `product-arena-07-865de7e4` | `LaTeX-Workshop` · `tex-fmt` · `chktex` · `academic-writing-skills` | **从零排版规范 + 既有工程排错双模式**、自动主 `.tex` 发现、递归 `\input` 静态预检（兼容 IEEEtran/acmart/ctexart）、隔离多遍 `.aux`/`.bbl`/`.toc` SHA-256 真收敛、容器 CJK 字体自动替换提示与 `pdftoppm` 视觉渲染 | [SKILL.md](submissions/product-arena-07-865de7e4/SKILL.md) · [README](submissions/product-arena-07-865de7e4/README.md) · [脚本](submissions/product-arena-07-865de7e4/scripts/latex_build_and_audit.py) |

---

## 目录结构

每个赛题目录均遵循统一的 Harbor Skill 规范（单题 7–9 个 UTF-8 文本文件，总大小 90–137 KB，远低于 50 文件 / 2 MB 限制）：

```text
submissions/<challenge-id>/
├── SKILL.md                   # Agent 入口规范（YAML frontmatter + 契约优先 SOP + 精确 CLI 命令）
├── README.md                  # 架构设计、开源借鉴对照、依赖说明与自检指南
├── GITHUB_URL.txt             # 公开作品锚点（5 道阅读题专用）
├── scripts/
│   ├── <domain_engine>.py     # 零外部依赖核心解析 / 抽取 / 审计 / 构建引擎（内置 --self-test）
│   └── verify_contract.py     # 递归 Harbor output_contract 与 case_id 精确验收器
├── references/
│   ├── field_checklist.md     # 高频边界陷阱与自动/语义裁定分工核对卡
│   └── <domain_rules>.md      # 领域 Schema、格式规范、模板与失败模式对照
└── examples/
    └── minimal_example.md     # 最小端到端合成调用示例（明确标注为示例，非评测答案）
```

---

## 快速本地自检

克隆本仓库后，无需安装任何第三方 Python 包即可运行任意 Skill 的内置对抗自测：

```bash
git clone https://github.com/zongson/bohrium-buct-p1-skills.git
cd bohrium-buct-p1-skills

# 以写作09与阅读15为例运行内置自测与契约校验器自测
python3 -B submissions/product-arena-05-64faa4a2/scripts/methods_extractor_auditor.py --self-test
python3 -B submissions/product-arena-10-760d1a0b/scripts/kg_engine.py --self-test
python3 -B submissions/product-arena-05-64faa4a2/scripts/verify_contract.py --self-test
```

一键跑完本仓库全部 21 个 Python 脚本的自测：

```bash
python3 -c "
import pathlib, subprocess, sys
scripts = sorted(pathlib.Path('submissions').glob('*/scripts/*.py'))
for s in scripts:
    r = subprocess.run([sys.executable, '-B', str(s), '--self-test'], capture_output=True, text=True)
    print(f'[{\"PASS\" if r.returncode==0 else \"FAIL\"}] {s}')
    if r.returncode != 0:
        print(r.stderr); sys.exit(1)
print(f'All {len(scripts)}/{len(scripts)} self-tests PASSED.')
"
```

---

## 致谢与说明

- 所有示例文件（`examples/minimal_example.md`）均为人工构造的最小合成样例，仅用于演示接口与工作流，不包含任何平台隐藏测试案例或预制答案。
- 各 Skill 的方法论与工程架构受到上述开源社区高 Star 项目启发，并结合科研阅读/写作实测反馈进行了原创重写与零依赖工程实现。
