# 参考文献与引用管理 Skill

面向学术写作引用整理任务，围绕「**挂得对、编得顺、收得净、对得上**」提供极简、确定性、可复核的 Agent 工作流与零依赖脚本。

## 核心能力
- **多源解析与去重**：原生读取 BibTeX、RIS、JSON 与文本文献库，按 DOI 与题名相似度检出重复及预印本冲突，避免误并同作者不同论文。
- **掩码提取与重排**：先保护代码块、行内代码与 LaTeX 公式，再处理 `[1]`/`[1-3]`、`\\cite{}` 与著者—出版年引用，不误改 `[0]` 或公式。
- **双向同步审计**：检出孤立引用、未引条目、跳号、顺偏与缺字段，可选一键重排正文与文末列表并输出 `renumber_map`。
- **规范化与核验**：配套 `references/field_checklist.md` 支持 GB/T 7714—2015、APA 7th、IEEE 与存疑标注，零编造。

## 环境与依赖
- **零第三方依赖**：仅用 Python 3.9+ 标准库（`argparse`、`difflib`、`json`、`pathlib`、`re`）。
- 离线即可完成解析、去重、重排与契约校验；离线时保留原 DOI 并标明待核验。

## 目录结构
```text
.
├── SKILL.md                   # Agent 入口、3 步工作流与 5 条防错铁律
├── README.md                  # 本说明文档
├── scripts/
│   ├── cite_helper.py         # 零依赖分析、去重与双向同步/重排脚本
│   └── verify_contract.py     # result.json 契约完整性终检脚本
├── references/
│   └── field_checklist.md     # GB/T 7714 / APA 7th / IEEE 与去重速查
└── examples/
    └── minimal_example.md     # 合成最小调用示例（非正式答案）
```

## 3 步用法（容器标准路径）
1. **分析**：`python3 -B /skills/weekly-skill/scripts/cite_helper.py analyze --input /input --out /app/work/cite_analysis.json`
2. **整理**：依 `SKILL.md` 与 `references/field_checklist.md` 去重、挂引、格式化并输出稿件与 `/app/output/result.json`。
3. **校验**：
   - `python3 -B /skills/weekly-skill/scripts/cite_helper.py sync-audit --draft /app/output/manuscript_synced.md --result /app/output/result.json --renumber-out /app/work/manuscript_renumbered.md`
   - `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json`

## 自检与复用
```bash
python3 -B scripts/cite_helper.py --help
python3 -B scripts/cite_helper.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
`sync-audit` 仅在文件缺失、JSON 非法或稿件与文献均空时返回 `rc=1`，其余均以 `ADVISORY`（`rc=0`）输出；整套资源可直接复用于论文投稿与改稿。
