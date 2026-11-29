# 玻尔 × 北化联合赛（BUCT P1）10 题 Harbor Skill 作品集

本仓库包含 Bohrium × BUCT Product Arena (`https://play.bohrium.com/station/buct/p1`) 全部 10 道赛题的原创 Harbor Skill（`SKILL.md` + 零外部依赖 Python 引擎/审计脚本 + 规范 Schema/模板 + 最小合成调用示例）。

## 10 题目录索引

| 序号 | Challenge ID | 赛题名称 | 类别 | Skill 目录 | 标杆 GitHub 源码分析 |
|---|---|---|---|---|---|
| 01 | `product-arena-08-3027d350` | 阅读01｜文献文档解析 | Reading | `submissions/product-arena-08-3027d350/` | `MinerU` |
| 02 | `product-arena-01-5a9928c1` | 阅读03｜文献翻译 | Reading | `submissions/product-arena-01-5a9928c1/` | `BabelDOC`, `PDFMathTranslate` |
| 03 | `product-arena-06-6d8cf72b` | 阅读10｜文献总结与结构化笔记 | Reading | `submissions/product-arena-06-6d8cf72b/` | `ChatPaper`, `claude-scientific-writer` |
| 04 | `product-arena-09-0e8befd4` | 阅读14｜Nanopublication | Reading | `submissions/product-arena-09-0e8befd4/` | `nanopub-py` |
| 05 | `product-arena-10-760d1a0b` | 阅读15｜文献知识图谱构建 | Reading | `submissions/product-arena-10-760d1a0b/` | `LightRAG` |
| 06 | `product-arena-02-7051d92d` | 写作02｜学术语言润色 | Writing | `submissions/product-arena-02-7051d92d/` | `gpt_academic`, `academic-writing-skills` |
| 07 | `product-arena-03-429cc14d` | 写作04｜参考文献与引用管理 | Writing | `submissions/product-arena-03-429cc14d/` | `bibtex-tidy`, `bib-check` |
| 08 | `product-arena-04-4b82ad21` | 写作08｜引言与相关工作写作 | Writing | `submissions/product-arena-04-4b82ad21/` | `storm`, `claude-scientific-writer` |
| 09 | `product-arena-05-64faa4a2` | 写作09｜方法与实验章节写作 | Writing | `submissions/product-arena-05-64faa4a2/` | `AI-Scientist`, `Paper2Code` |
| 10 | `product-arena-07-865de7e4` | 写作13｜LaTeX 写作与编译 | Writing | `submissions/product-arena-07-865de7e4/` | `LaTeX-Workshop`, `academic-writing-skills` |

## 一键本地自检与提交准备

```powershell
# 1. 推送 submissions/ 至你的公开 GitHub 仓库后，一键回填全部 10 题的 GITHUB_URL.txt（阅读题 +5 附加分）
python -B scripts/update_github_urls.py --repo-url https://github.com/<YOUR_USER>/<YOUR_REPO>

# 2. 全量 Harbor 规范校验 + 11 个 Python 辅助脚本单元测试
python -B scripts/validate_all_submissions.py

# 3. Playground CLI 干跑打包验证（不上传）
.\scripts\prepare_submission.ps1 -ChallengeId ALL

# 4. 确认无误后正式提交单题或全量（需先确保已更新 Playground CLI 至最新版）
.\scripts\prepare_submission.ps1 -ChallengeId product-arena-08-3027d350 -Execute
```
