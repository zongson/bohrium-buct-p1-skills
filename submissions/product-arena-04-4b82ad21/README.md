# Writing-08｜引言与相关工作写作 (`writing-intro-related-work` v5.0)

面向学术论文引言（Introduction）与相关工作（Related Work）写作任务的**零外部依赖、三表证据脊梁 + 2 级严控审计（`HARD_ERROR` vs `ADVISORY_WARN`）** Harbor Skill，系统解决“立得住、分得清、说得实、对得上”四大写作痛点，同时杜绝因风格提示误删已核验成品。

## 核心架构：三表脊梁 + 2 级严控审计

### 1. 三表证据脊梁 (3-Table Evidence Backbone)
1. **Multi-Dimensional Related Work Comparison Matrix**：`Theme / Method Route | Representative Works | Problem / Core Assumption | Data / Evaluation | Strength / Trade-off | Concrete Limitation | Evidence Source`
2. **Evidence-Derived Research Gap Table**：`Gap ID | Cited Limitation Evidence | Evidence Citations | Derived Gap (Author Synthesis) | Applicability Boundary | Why Unresolved / Verification`
3. **1-to-1 Contribution-to-Manuscript Anchor Matrix**：`Contribution ID | Actual Method / Result Claim | Manuscript Section / Method Anchor | Figure / Table / Experiment Anchor | Scope Boundary | Verification`

`build-matrix` 一步同时写出 `corpus_matrix.json` 与默认同名 `corpus_matrix.md`；后者直接包含上述三张带列结构的草表及真实稿件锚点候选。`TODO` 仅表示必须从原始材料核实补全，不是预制答案，遗留到终稿会被硬错审计阻断。

### 2. 严格 2 级门禁分离 (`scripts/intro_rw_auditor.py`)

| 门禁 | 严重度 | 检查目标 | `--final-out` 行为 |
|---|---|---|---|
| **Gate 3** | `HARD_ERROR` | 未注册/编造引用（`[n]` / `\cite{k}` / `[@k]` / `(Author, Year)`） | 阻断正式稿，仅写 `.review.md` 并删旧正式稿（退出码 `1`） |
| **Gate 4** | `HARD_ERROR` | 孤立研究空白（无 Gap 或 0 篇白名单文献支撑 / 引用未注册来源） | 阻断正式稿（退出码 `1`） |
| **Gate 5** | `HARD_ERROR` | 贡献失锚（无贡献或缺少具体章节/方法/表/图/实验锚点） | 阻断正式稿（退出码 `1`） |
| **Gate 6** | `HARD_ERROR` | 未完成占位符（`TODO` / `TBD` / `XXX` / `FIXME` / `[insert` / `待补充`） | 阻断正式稿（退出码 `1`） |
| **Gate 7** | `HARD_ERROR` | Harbor `output_contract` 与 `case_id` 精确一致性 | 阻断正式稿（退出码 `1`） |
| **Gate 1** | `ADVISORY_WARN` | 中英文空转套话开头提示 | 报告提示以供润色，**不删除干净正式稿**（退出码 `0`） |
| **Gate 2** | `ADVISORY_WARN` | 连续 ≥3 句按年/逐篇流水账节奏提示 | 报告提示以供润色，**不删除干净正式稿**（退出码 `0`） |
| **Gate 4/5/6** | `ADVISORY_WARN` | 缺失显式 `boundary` 措辞、过强断言、`taxonomy_groups < 2` 或单组 `> 5` 篇拆分建议 | 报告提示以供润色，**不删除干净正式稿**（退出码 `0`） |

### 3. Direct-on-Output 零搬运支持
`audit` 支持直接读取 `--result /app/output/result.json`（省略 `--traceability` 即可），自动识别 `gap_to_evidence` / `research_gaps` / `gaps`、`contributions` / `contribution_matrix`、`taxonomy_groups` / `related_work_matrix` 等常用键别名。

## 目录结构

```text
.
├── SKILL.md                                     # Agent 执行主规范（v5.0 三表脊梁 + 3 命令 SOP + 2 级审计）
├── README.md                                    # 项目说明、2 级门禁表与本地自测指南
├── scripts/
│   ├── intro_rw_auditor.py                      # V5 跨格式文献矩阵构建与 2 级严控审计引擎
│   └── verify_contract.py                       # Harbor output_contract 递归校验器
├── references/
│   ├── field_checklist.md                       # 三表证据脊梁、2 级门禁与安全写盘现场核对卡
│   └── synthesis_templates_and_checks.md        # 三表模板、result.json 键别名表与 2 级检查规则
└── examples/
    └── minimal_example.md                       # 3 命令 + 三表脊梁最小调用示例（非正式评测答案）
```

## 快速自测 (Local Verification)

所有脚本仅依赖 Python 3 标准库，可直接离线运行对抗性测试（使用 `-B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/intro_rw_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## CLI 速查（仅 3 条核心命令，与 `--help` 100% 一致）

```bash
# 1. 跨格式解析文献池；一步生成 JSON 注册表和默认 corpus_matrix.md 三表草拟
python3 scripts/intro_rw_auditor.py build-matrix \
  --input-dir /input --out /app/work/corpus_matrix.json
# 可选：--out-md /app/work/synthesis_skeleton.md

# 2. 2 级自动审计 + 安全写盘（可直接读 --result，--traceability 可选）
python3 scripts/intro_rw_auditor.py audit \
  --draft /app/work/draft.md \
  --matrix /app/work/corpus_matrix.json \
  [--traceability /app/output/evidence_traceability.json] \
  --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

# 3. Harbor 契约独立终审
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 适用边界与限制

1. **严格基于提供材料**：所有引用必须来自 `/input` 文献池；脚本不联网抓取外部论文，材料不足时如实写入 `uncertainty` 与 `status: "partial"`。
2. **语义转述保真需 Agent 协同**：脚本保证 0 未注册引用、0 孤立空白、0 失锚贡献、0 占位符与 0 契约错误，并对套话、流水账和边界措辞给出清晰优化提示；他人结论的学术转述准确性仍由 Agent 对照原文逐句把关。
