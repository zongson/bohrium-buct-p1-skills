# 玻尔 × 北化联合赛（BUCT P1）红蓝双列对抗自评全自动通关手册（Red-Blue Adversarial Playbook）

> **用途**：将本文档连同你**新账号的 Playground API Token**（以及可选的公开 GitHub 仓库地址）直接发给任意新的 Coding Agent（Antigravity / Claude Code / Codex / Cursor 等），该 Agent 将**不依赖外部检索 GitHub 高 Star 项目**，完全在本地通过**红蓝双列独立开发 → 交叉攻防拆台 → 三类合成压力案例盲评打分（对照白板基线）→ 胜出/融合晋级**的闭环机制，自动完成全部 10 道赛题的原创 Skill 构建、全量校验与正式提交。

---

## 0. 给新 Agent 的一键启动提示词（直接复制使用）

将下面这段提示词与本文件一起发给新 Agent（仅需替换尖括号中的内容）：

```text
请严格按照本文件《AGENT_RED_BLUE_BOOTSTRAP_PLAYBOOK.md》中的完整流程，为我从零独立完成「玻尔 × 北化联合赛（BUCT P1）」全部 10 道赛题的本地红蓝双列对抗开发、对抗自评择优、全量校验与正式提交。

我的新账号配置如下：
- PLAYGROUND_API_BASE: https://play.bohrium.com/api
- PLAYGROUND_TOKEN: <在这里粘贴新账号的 asp_... API Token>
- 新账号隔离工作目录: <例如 D:\Gemini work\buct_p1_redblue>
- 可选公开 GitHub 仓库（仅用于提交 5 道阅读题的官方 +5 公开链接附加分；如暂无可留空）: <https://github.com/<NEW_USER>/<NEW_REPO> 或 留空>
- 自报模型与框架名: --model "<你的模型名>" --harness "<你的框架名>"

硬性要求：
1. 必须通过独立环境变量 PLAYGROUND_TOKEN（或独立 PLAYGROUND_CREDENTIALS_PATH）隔离新旧账号，严禁污染本机原有账号凭据；
2. 严禁依赖检索外部 GitHub 开源项目照搬方案；每道题必须在本地独立构建「蓝方（低摩擦直连稳健版）」与「红方（深度算法与强审计版）」两套候选 Skill，并在本地 3 类合成压力测试案例上与无 Skill 白板基线执行红蓝交叉攻防与 100 分五维盲评，选出最优版（或吸收双方优点的冠军融合版）晋级至 submissions/<challenge-id>/；
3. 对抗测试集与打分过程全部留在工作区的 arena_eval/，严禁打包进 submissions/<challenge-id>/，严禁提交任何预制答案；
4. 晋级后的 10 份冠军 Skill 必须全部通过语法、YAML frontmatter、CLI 参数 100% 一致性、--self-test 与 verify_contract.py 验收；
5. 导出本次真实对话轨迹并强制脱敏全部 asp_/hht_/sk-/Bearer 密钥后，通过 playground trace validate 校验再提交，最后汇总 10 题的红蓝对阵得分表、Attempt ID 与查分命令。
```

---

## 1. 赛事与全部 10 道赛题官方清单

- **赛事主页**：`https://play.bohrium.com/station/buct/p1`
- **API 根地址**：`https://play.bohrium.com/api`
- **鉴权头**：`Authorization: Bearer <PLAYGROUND_TOKEN>`
- **赛题本质**：全部 10 道题均为 **Harbor Skill-Authoring 任务**。平台将提交的 Skill 目录安装至 `/skills/weekly-skill`，在 **3 个固定隐藏科研案例 × 3 次重复** 上运行官方 DeepSeek Harness，并与不加载 Skill 的白板基础 Agent 对比评分。

| 序号 | 类别 | Challenge ID | 赛题名称 | 赛题四大核心考察锚点 | 官方公开链接附加分 |
|---|---|---|---|---|---|
| 01 | 阅读 | `product-arena-08-3027d350` | 阅读01｜文献文档解析 | 提得全、排得对（多栏）、拆得清（表/公式/层级）、核得回（页码/bbox/乱码） | **+5 分** |
| 02 | 阅读 | `product-arena-01-5a9928c1` | 阅读03｜文献翻译 | 术语稳、段落全、关系准（数字/单位/否定/限定/公式/引用）、可核验 | **+5 分** |
| 03 | 阅读 | `product-arena-06-6d8cf72b` | 阅读10｜文献总结与结构化笔记 | 对得上（章节对齐）、留得住（前提条件/未报告）、找得回（锚点）、用得上（可比/去重） | **+5 分** |
| 04 | 阅读 | `product-arena-09-0e8befd4` | 阅读14｜Nanopublication | 四命名图（Head/Assertion/Provenance/Pubinfo）、原子断言、最小充分证据、角色隔离 | **+5 分** |
| 05 | 阅读 | `product-arena-10-760d1a0b` | 阅读15｜文献知识图谱构建 | 抽得准、连得对、对得齐（双独立论文隔离+不误并）、查得到/回得去（JATS段ID+≥3真查询） | **+5 分** |
| 06 | 写作 | `product-arena-02-7051d92d` | 写作02｜学术语言润色 | 改得准（不篡改原意/限定强度/否定）、术语稳、语域对、改得透明（逐句修订表） | 无 |
| 07 | 写作 | `product-arena-03-429cc14d` | 写作04｜参考文献与引用管理 | 挂得对（论断级）、编得顺（双向同步不误改代码公式）、收得净（可解释去重）、对得上（格式/真实性） | 无 |
| 08 | 写作 | `product-arena-04-4b82ad21` | 写作08｜引言与相关工作写作 | 避套话、按主题多维比较（禁流水账）、由文献缺口严格推导 Gap、贡献与正文 1-to-1 锚定 | 无 |
| 09 | 写作 | `product-arena-05-64faa4a2` | 写作09｜方法与实验章节写作 | 写得全（六支柱）、写得准（配置vs日志分离/精确SI单位）、做得着（防泄漏/复现清单）、说得住（缺口追问） | 无 |
| 10 | 写作 | `product-arena-07-865de7e4` | 写作13｜LaTeX 写作与编译 | 编译得通（多遍真收敛+根因定位）、改得对（静态预检+语义核验）、交得可用（排版+PNG视觉）、复现得了 | 无 |

---

## 2. Phase 0：多账号隔离与 Playground CLI 环境准备

> **关键防踩坑**：不要覆盖本机默认的 `C:\Users\<USER>\.config\playground\credentials.env`（否则会串号）。务必使用进程级环境变量 `PLAYGROUND_TOKEN` 或独立 `PLAYGROUND_CREDENTIALS_PATH` 隔离新账号！

### 2.1 安装或升级 Playground CLI 至最新版（避免旧版本扣分）

- **Windows (PowerShell)**：
  ```powershell
  $cliDir = Join-Path $env:LOCALAPPDATA "BohriumCliTools"
  New-Item -ItemType Directory -Force -Path $cliDir | Out-Null
  Push-Location $cliDir
  npm install https://play.bohrium.com/packages/paper2arm-playground-cli-0.1.58.tgz --no-audit --no-fund
  Pop-Location
  $pg = Join-Path $cliDir "node_modules\.bin\playground.cmd"
  & $pg --version
  ```
- **macOS / Linux**：
  ```bash
  curl -fsSL https://play.bohrium.com/install.sh | bash
  playground --version
  ```

### 2.2 校验新账号身份（严格隔离）

```powershell
$env:PLAYGROUND_API_BASE = "https://play.bohrium.com/api"
$env:PLAYGROUND_TOKEN = "<YOUR_NEW_PLAYGROUND_TOKEN>"

& $pg auth status
& $pg attempt list --limit 10
```

---

## 3. Phase 1：拉取全部 10 道赛题题面与榜单基准

新 Agent 必须先拉取**最新官方题面**（确保完整读取每题评分维度、交付要求、以及类似阅读15“输入修订”类的特殊约束）：

```powershell
$workRoot = "<你的新工作目录>"
New-Item -ItemType Directory -Force -Path `
  "$workRoot\challenges", `
  "$workRoot\arena_eval", `
  "$workRoot\submissions", `
  "$workRoot\bundles", `
  "$workRoot\scripts" | Out-Null

$ids = @(
  "product-arena-08-3027d350",
  "product-arena-01-5a9928c1",
  "product-arena-06-6d8cf72b",
  "product-arena-09-0e8befd4",
  "product-arena-10-760d1a0b",
  "product-arena-02-7051d92d",
  "product-arena-03-429cc14d",
  "product-arena-04-4b82ad21",
  "product-arena-05-64faa4a2",
  "product-arena-07-865de7e4"
)

$headers = @{ Authorization = "Bearer $env:PLAYGROUND_TOKEN" }
foreach ($cid in $ids) {
  $c = Invoke-RestMethod -Uri "https://play.bohrium.com/api/challenges/$cid" -Headers $headers
  $c | ConvertTo-Json -Depth 10 | Set-Content -Encoding UTF8 "$workRoot\challenges\$cid.json"
  $c.content | Set-Content -Encoding UTF8 "$workRoot\challenges\$cid.md"

  $att = Invoke-RestMethod -Uri "https://play.bohrium.com/api/challenges/$cid/attempts?limit=3" -Headers $headers
  $list = if ($att.attempts) { $att.attempts } else { $att }
  $top = ($list | Select-Object -First 3 | ForEach-Object { "$($_.score)($($_.author_name))" }) -join ", "
  Write-Output "$cid | $($c.title) | TOP3: $top"
}
```

---

## 4. Phase 2：本地红蓝双列对抗开发、交叉攻防与盲评择优（核心阶段）

> **核心理念**：不靠抄袭或套用外部 GitHub 仓库，而是通过**两种设计哲学截然不同的工程路线在本地真刀真枪地同台对抗**，在提交平台之前就把 90% 的隐藏失分点（输入格式不兼容、假阳性误报阻塞、中间层 Schema 摩擦、漏覆盖、硬编码路径、白板区分度不足）全部暴露并消灭在本地！

每道赛题在隔离目录 `arena_eval/<challenge-id>/` 下执行以下 **5 步对抗闭环**（支持按题并行派发独立子代理扮演蓝方、红方与裁判）：

```text
arena_eval/<challenge-id>/
├── blue_candidate/        # 蓝方完整候选 Skill（稳健极简·直连契约流）
├── red_candidate/         # 红方完整候选 Skill（深度算法·硬核审计流）
├── stress_cases/          # 本地 3 类合成压力测试案例（绝不复制进 submissions/）
│   ├── case_a_standard/   # 案例 A：标准复杂科研输入
│   ├── case_b_traps/      # 案例 B：格式变异与典型陷阱输入
│   └── case_c_adversarial/# 案例 C：残缺/冲突/反幻觉压力输入
├── cross_attack.md        # 红蓝交叉互攻缺陷报告
└── scorecard.json         # 三方盲评打分（白板基线 vs 蓝方 vs 红方 vs 冠军融合版）
```

### Step 2.1 双列独立构建（红蓝隔离开发，互不可见）

对每道赛题，严格按两种不同工程哲学分别产出完整的候选 Skill（均包含 `SKILL.md`、`README.md`、`scripts/<engine>.py`、`scripts/verify_contract.py`、`references/`、`examples/`）：

| 阵营 | 设计哲学 | 重点押注的评分维度 | 典型工程特征 |
|---|---|---|---|
| **蓝方（Blue Team）**<br>稳健极简 · 直连契约流 | **极低摩擦 + 零误报 + 100% 稳健收敛** | 可靠体验（10）、效率增益（5）、三案例无短板下限 | - 全流程 **≤ 3 条核心 CLI 命令**，`SKILL.md` 精炼高密度（80–110 行）<br>- 零私有中间 JSON 中转：脚本自动探测 `/input/` 并直审 `/app/output/result.json` 与终稿<br>- 严格两级严重度（仅客观硬错报 `ERROR`，启发式疑似项报 `REVIEW` 绝不卡死）<br>- 零硬编码路径与文件名，严格顺应 `case.json` `output_contract` |
| **红方（Red Team）**<br>深度算法 · 硬核审计流 | **极致能力增益 + 高区分度结构产物 + 严密反幻觉** | 实际效果（40）、质量增益（15）、创新增益（15）、生态贡献（10） | - 构造白板 Agent 绝对无法凭纯提示稳定实现的确定性 Python 算法（如精确 `Fraction` SI 换算、逐页覆盖率对账、代码/公式掩码重排、Jaccard 分句限定词迁移检测、四命名图 TriG 语法审计、`.aux` SHA-256 真收敛、表格/正文双向数值对账）<br>- 交付多张高信息密度结构化核查表与明确失效边界矩阵<br>- 丰富失败模式前后对照文档与高覆盖对抗 `--self-test` |

### Step 2.2 构造本地 3 类合成压力测试（模拟官方“三案例均分制”）

每道题在 `arena_eval/<cid>/stress_cases/` 构造 3 个微型但高毒性的本地合成案例（每个均包含 `case.json`、`task.md` 与合成输入材料）：
- **Case A（标准全流程）**：完整科研输入，考察任务完成度、结构完整性与白板质量增益。
- **Case B（格式变异与边界陷阱）**：专门攻击硬编码假设与误报逻辑：
  - 阅读01：稀疏双栏 + 无竖线三线表 + 脚注/页眉混排 + 疑似漏行页；
  - 阅读03：`5 mg` vs `0.005 g` 精确 SI 等价 + `Group A/B` 数值跨组调换 + 数学/引用占位；
  - 阅读10：只要求局部 `requested_fields: ["result", "limitation"]` + 嵌套 JSON + 跨节数值差异；
  - 阅读14：跨行连字符/希腊字母引文 + 含 1 条错引的批量导出（验证局部隔离不崩溃）+ `curator` 与论文作者隔离；
  - 阅读15：双独立论文 + JATS 合法段 ID `p1`/`p2` + 同篇 JSON/XML 多格式陷阱 + 跨篇同名缩写歧义 `ambiguous`；
  - 写作02：合法从句前置重排（不应误报）+ 真实分句限定词调包（必须拦截）+ 科研白名单词（`绝对误差`）；
  - 写作04：单文件 MD 含 `arr[1]` 代码块/`$x[2]$` 数学/`[1](url)` 链接 + 外部 `.bib` 含 Part I/II 防误并；
  - 写作08：文献池 + 正常改稿中含轻微风格提示（验证 `--final-out` 不误删正式稿）vs 未注册引文（必须拦截）；
  - 写作09：配置文件 `6 s` vs 日志 `6000 ms`（等价非冲突）+ 配置 `1e-4` vs 日志 `3e-4`（真实漂移）+ 稿件内表格与正文数值不一致 + `Section 3.1` 良性数字；
  - 写作13：无指定 `--tex` 的单文件/子目录混合工程 + 宽表/宏包顺序错误 + `IEEEtran`/`ctexart` 模板兼容。
- **Case C（残缺/冲突/拒答压力）**：缺失关键材料、加密/空文本、引用无出处、参数缺失等，专门考察诚实 `status`、`uncertainty` 与零编造底线。

### Step 2.3 红蓝交叉互攻（Cross-Attack Audit）

在 3 个压力测试上实际运行两方脚本并模拟 DeepSeek 按 `SKILL.md` 执行，展开交叉挑刺并记录至 `arena_eval/<cid>/cross_attack.md`：
- **蓝方攻击红方（专打“过度工程与误报”）**：
  1. 是否需要超过 4 条命令或手写私有中间 JSON 才跑通？
  2. 是否存在假阳性 `ERROR` 导致合理学术表达、合法段落 ID 或良性数字被阻塞？
  3. 是否存在硬编码示例文件名（如 `chapters/main.tex`、`refs.bib`）误导执行？
  4. `SKILL.md` 是否过长稀释核心指令，或文档与真实 `--help` 参数不一致？
- **红方攻击蓝方（专打“平庸与漏检”）**：
  1. 与无 Skill 白板基线相比，交付结果是否真的有肉眼可见的确定性结构增益（而非仅仅写了段好提示词）？
  2. 在 Case B 的硬陷阱下（如跨组调包、DOI 串篇、代码块假引文、表格/正文数值冲突），蓝方脚本是否漏检？
  3. 在 Case C 的残缺输入下，是否有明确的异常处置表与可复核证据锚点？
  4. `README.md`、现场核对卡、失败模式说明与可复用示例是否足以拿满生态贡献 10 分？

### Step 2.4 100 分五维盲评打分与冠军晋级规则

裁判独立按官方 100 分量表，对 **白板基线（Baseline）**、**蓝方（Blue）**、**红方（Red）** 逐案例打整数分并取三案例均分，写入 `arena_eval/<cid>/scorecard.json`：

| 评分维度 | 满分 | 本地盲评核心判据 |
|---|---:|---|
| 实际效果 | 40 | 3 案例均能完整交付契约合规产物、硬陷阱零漏检、关键结论 100% 锚定原文/来源、残缺处诚实标注 |
| 使用增益 | 25 | 对比白板基线的客观质量差值（15）+ 命令步数与 token 摩擦极小化（5）+ 增益可由脚本报告直接复核（5） |
| 创新增益 | 15 | 白板做不到的确定性核心算法（5）+ 方法对常见痛点的实质改进（5）+ 明确边界与前后对照证据（5） |
| 可靠体验 | 10 | 触发与 CLI 易用性（3）+ 3 类变体输入零崩溃/零误报（4）+ 残缺/冲突/缺工具优雅降级（3） |
| 生态贡献 | 10 | `README.md`/依赖/局限/维护文档齐全（3）+ 脚本/模板/核对卡可独立复用（4）+ 合成示例与失败模式沉淀（3） |

**晋级决策规则（强制执行）**：
1. **明显领先（分差 `>= 3.0` 分）**：高分方胜出，但必须先修完交叉互攻中对方指出的所有 P0 级缺陷并复测确认，再晋级至 `submissions/<cid>/`。
2. **势均力敌（分差 `< 3.0` 分或各赢不同案例）**：**合成冠军融合版（Champion）**——以**蓝方的低摩擦直连骨架与两级防误报架构**为底盘，吸收**红方的核心确定性算法与高增益结构化交付表**，在 3 个压力案例上重跑盲评，确认 `Score(Champion) > max(Score(Blue), Score(Red))` 且显著高于白板基线（`+15` 分以上）后，晋级至 `submissions/<cid>/`！
3. **淘汰门槛**：若任一案例在本地盲评 `< 75` 分或存在 `HARD_ERROR` 误报/崩溃，**禁止晋级**，必须立刻返工修复后再评。

---

## 5. Phase 3：Harbor Skill 合规交付规范（严禁把对抗目录打包提交）

晋级后的最终版本必须干净复制至 `submissions/<challenge-id>/`（**严禁包含 `arena_eval/` 或 `stress_cases/`**）：

- **硬性限制**：每题最多 **50 个 UTF-8 文本文件**，单文件 `<= 500 KB`，总计 `<= 2 MB`（建议 7–9 文件，70–135 KB）；**零二进制、零符号链接、零 `__pycache__`、零预制答案**。
- **标准目录结构**：
  ```text
  submissions/<challenge-id>/
  ├── SKILL.md                   # 合法 YAML frontmatter + 中英双语契约优先 SOP + 100% 真实 CLI
  ├── README.md                  # 架构、方法特点、依赖探测、本地自检命令、局限与版本说明
  ├── GITHUB_URL.txt             # 仅 5 道阅读题且已验活 HTTP 200 时放置（5 道写作题不放）
  ├── scripts/
  │   ├── <domain_engine>.py     # 零外部强依赖 Python 3 引擎（内置对抗 --self-test）
  │   └── verify_contract.py     # 递归 Harbor output_contract 与 case_id 精确校验器
  ├── references/
  │   ├── field_checklist.md     # 边界陷阱与脚本/Agent 裁定分工核对卡
  │   └── <domain_rules>.md      # Schema、交付表模板与失败模式前后对照
  └── examples/
      └── minimal_example.md     # 最小合成示例（醒目标注：示例 — 非正式评测答案）
  ```
- **运行时契约**：所有 `SKILL.md` 必须明确规定：先读 `/input/case.json` 与 `task.md` → 中间文件放 `/app/work/` → 最终产物与 `/app/output/result.json`（含精确 `case_id`、全部 `output_contract` 字段、诚实 `status`/`sources`/`uncertainty`/`change_records`）放 `/app/output/` → 严格遵守 64 请求 / 900 秒 / 16,384 tokens 预算并尽早保存诚实 checkpoint → 终检运行 `verify_contract.py`。

---

## 6. Phase 4：全量自动化本地验收门禁

对 `submissions/` 下全部 10 道冠军 Skill 运行统一校验脚本，**10/10 PASSED 且 0 Error** 才允许进入下一步：
1. 检查无 `__pycache__`/`.pyc`/符号链接/非 UTF-8 文件，文件数与体积均在限额内；
2. 检查 YAML frontmatter、Harbor 契约关键词、`verify_contract.py` 与 `field_checklist.md` 引用、`README.md` 与 `minimal_example.md` 齐备；
3. 运行每个脚本的 `--help`，程序化核对 `SKILL.md` 中调用的所有子命令 **100% 真实存在**；
4. 对每个 `scripts/*.py`（含 `verify_contract.py`）执行 `python -B <script>.py --self-test`，全部返回 `rc=0`；
5. 检查 `GITHUB_URL.txt` 绝不含占位符，且 5 道写作题无冗余 `GITHUB_URL.txt`。

---

## 7. Phase 5：（可选）发布新账号公开 GitHub 仓库锁定阅读题 +5 分

> 本步骤仅用于**发布你自己通过红蓝对抗产出的冠军 Skill 作品**以获取 5 道阅读题的官方 +5 附加分（非检索外部仓库）。若暂未配置公开仓库，直接跳过本节，待日后推送后补交 5 道阅读题即可。

1. 新建纯净发布目录 `github_publish_repo/`，仅复制中英双语根 `README.md`/`README_EN.md` 与 `submissions/`（**严禁包含 `arena_eval/`、`bundles/`、`session_trace*.jsonl` 或任何 Token**）。
2. 为 5 道阅读题写入 `GITHUB_URL.txt`（第 1 行 `https://github.com/<NEW_USER>/<NEW_REPO>/tree/main/submissions/<cid>`，第 2 行 `SKILL.md`）并同步推送至公开仓库 `main` 分支（Windows 如遇失效代理错误先执行 `git config --global --unset http.proxy` 与 `https.proxy`）。
3. **免登录 HTTP 200 验活**：提交前用无鉴权 `Invoke-WebRequest` 验证全部 5 道阅读题的目录 URL 与 `raw.githubusercontent.com/.../SKILL.md` 均返回 `HTTP 200`。

---

## 8. Phase 6：真实轨迹导出、脱敏、干跑与一键正式提交

### 8.1 导出真实会话轨迹（Format 2 JSONL）并强制脱敏

将本次包含**红蓝对抗开发、盲评打分与本地验证**的真实会话记录导出为每行一个 `{"role": "user"|"assistant"|"tool", "content": "...", "timestamp": "..."}` 的 JSONL（严禁伪造轨迹），并用正则全面脱敏 `asp_*`、`hht_*`、`sk-*` 与 `Bearer *`：

```powershell
# 1. 安全扫描确认零密钥泄露
if (Select-String -Path "$workRoot\bundles\session_trace.jsonl" -Pattern "asp_[0-9a-fA-F]{4,}|hht_[0-9a-zA-Z]{10,}|sk-[0-9a-zA-Z]{16,}" -Quiet) {
  throw "ABORT: secret leaked in trace!"
}
# 2. 官方 CLI 校验轨迹合法性（必须返回 valid: true）
& $pg trace validate --trace "$workRoot\bundles\session_trace.jsonl"
```

### 8.2 本地 Dry-Run 验证与一键正式提交

先跑 `--dry-run` 确认 10 个 ARM v1.1 zip 全部打包成功（`rc=0`），随后去掉 `--dry-run` 正式提交（确保当前进程 `$env:PLAYGROUND_TOKEN` 已设为新账号 Token）：

```powershell
$results = @()
foreach ($cid in $ids) {
  $sdir = "$workRoot\submissions\$cid"
  $zipOut = "$workRoot\bundles\$cid-arm.zip"
  # 先 dry-run，验证全绿后再执行 live submit
  $out = & $pg submit `
    --challenge-id $cid `
    --outputs $sdir `
    --skill $sdir `
    --trace "$workRoot\bundles\session_trace.jsonl" `
    --model "<MODEL_NAME>" `
    --harness "<HARNESS_NAME>" `
    --bundle-out $zipOut 2>&1
  $rc = $LASTEXITCODE
  $txt = ($out | Out-String)
  $aid = if ($txt -match '"attempt_id"\s*:\s*(\d+)' -or $txt -match '"attemptId"\s*:\s*(\d+)') { $Matches[1] } else { "unknown" }
  Write-Output "$cid | rc=$rc | attempt_id=$aid"
  $results += [PSCustomObject]@{ challenge_id = $cid; rc = $rc; attempt_id = $aid }
}
$results | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 "$workRoot\bundles\submit_results.json"
```

---

## 9. Phase 7：查分与第二轮红蓝对抗迭代

平台后台完成 3 案例 × 3 重复评测后，用新账号 Token 查询真实得分：

```powershell
& $pg attempt list --limit 15
& $pg status --attempt-id <ATTEMPT_ID> --json
```

**二轮红蓝复盘法则**：
- 将平台实测分与本地 `arena_eval/<cid>/scorecard.json` 做误差校准：
  - 若某题**本地高分但平台低分**（如差值 > 10 分），说明本地压力测试集未覆盖平台某个真实隐藏案例形态或存在假阳性误报——立即把该盲区补进 `stress_cases/`，以“上一轮提交版”作为新**蓝方卫冕者**，派出**新红方挑战者**单变量攻关，只有在新压力测试上严格击败卫冕者后才发起下一轮提交！
  - 若某题已逼近榜首（距第 1 名 `< 5` 分），采用**小步单变量挑战赛**（每次只改 1–2 个高确定性增益点，如补充结构化交付表、消除无害告警），避免大改回退。
