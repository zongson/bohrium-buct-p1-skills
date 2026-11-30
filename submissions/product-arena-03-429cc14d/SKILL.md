---
name: writing-citation-manager
description: "V5 low-friction Writing-04 citation manager. inspect auto-routes direct Markdown numeric renumbering or BibTeX/RIS/EndNote/CSL-JSON processing; masks code/math/comments/links, synchronizes citations and bibliographies, formats GB/T 7714-2015 or APA 7th, prevents Part/DOI/CJK false merges, and audits claim support without a new mandatory intermediate JSON."
---

# Writing-04｜参考文献与引用管理（v5.0）

## 触发与原则
- 用于引用定位、正文—文末编号同步、外部文献库去重、GB/T 7714-2015 / APA 7th 转换、元数据静态检查和论断支撑核验。
- 保留 V4 双入口：单文件 Markdown 直接改稿；外部库按 `parse → dedup → format` 处理；混合输入组合两路。
- 只依赖 Python 3 标准库，无网络或第三方包强依赖；不联网核验时不得声称已证明文献真实存在。
- 不补造作者、题名、DOI、页码或证据；缺来源标 `[CITATION_NEEDED: 原因]` 并写入 `uncertainty`。

## 契约与自动路由
1. 读取 `/input/case.json`、`/input/task.md` 和真实稿件/文献库，锁定原样 `case_id` 与全部 `output_contract` 字段。
2. 中间日志放 `/app/work/`，正式可编辑稿、参考文献和 `result.json` 放 `/app/output/`，尽早保存部分结果。
3. 首先执行现有 `inspect`，不增加任何强制私有中间 JSON：
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py inspect \
  --input-dir /input --out /app/work/inspect_report.json
```
4. 查看 `recommended_workflow`、`ready_to_run_commands` 和 `preflight`；后者汇总屏蔽区域与待人工语义复核项。
5. 路由为 `path_a_md`、`path_b_external_lib`、`hybrid_md_and_lib` 或 `latex_with_bib`；不支持的输入如实披露。

## Path A：直接处理 Markdown 数字书目
先审计原稿：
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py audit-md \
  --manuscript /input/manuscript.md --report /app/work/md_audit_before.json
```
- Agent 将语义修改稿写至 `/app/work/manuscript_edited.md`：引用紧跟被支撑句/分句，不一堆到段末。
- 检查 `first_appearance_order`、悬空引用、断号、重号与相似条目；`uncited_references` 默认只告警，不强迫删文献。
- 代码围栏、行内代码、HTML 注释、LaTeX 数学、行内/引用式链接及链接定义均先屏蔽并原样恢复。
- 特别回归 `arr[1]`、`$x[2]$`、`[1](url)`、`[1]: url`、`[protocol][1]` 与 `[1][protocol]`，均不得当成引文重排。
再确定性同步正文、图表注与文末条目：
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py reorder-md \
  --manuscript /app/work/manuscript_edited.md \
  --out-manuscript /app/output/updated_manuscript.md \
  --report /app/work/md_reorder_report.json
```
- 按首次出现重排，连续至少三项压缩为 `[1-3]`；保留 `old_to_new` 和 `change_records`。
- 默认保留未引条目并告警；仅任务明确要求删除时才追加 `--drop-uncited`。

## Path B：外部文献库与混排稿件
支持 `.bib`、`.ris`、`.enw`/CNKI 标签文本和 CSL-JSON；BibTeX 使用大括号深度状态机，保护 `{CO$_2$}` 与 `@string`。
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py parse \
  --inputs /input/refs.bib /input/extra.ris --out /app/work/canonical_refs.json
python3 -B /skills/weekly-skill/scripts/citation_manager.py dedup \
  --input /app/work/canonical_refs.json --out /app/work/deduped_refs.json
```
- 去重保留 `merge_decisions`、`non_merge_near_matches`、`alias_map`；优先正式发表版，同时保留 arXiv ID。
- Part I/II、中文（一）/（二）及冲突报告号不得自动合并；高相似但 DOI 明确冲突也禁止自动合并并记录原因。
- 中文 CNKI 无西方 DOI 仅报 `CJK_NO_WESTERN_DOI` 信息，不据此判为虚构；英文题名按英文规则使用 `et al`。
按任务指定 `--style gbt7714 | apa7 | bibtex`：
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py format \
  --input /app/work/deduped_refs.json --style gbt7714 \
  --out /app/output/references_formatted.md
```
- GB/T：文献类型码、前三位作者后 `等`/`et al`、英文姓大写无点首字母、卷期页与 `[EB/OL]` + 引用日期 + URL。
- APA 7：2–20 位作者末位 `&`，超过 20 位用前 19 位 + `...` + 末位；句首大写保护专名/公式，DOI 用 `https://doi.org/...`。
若有稿件，同步 LaTeX `\cite{}` 或 Pandoc `[@key]`，穿透去重别名：
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py renumber-and-audit \
  --manuscript /app/work/manuscript_edited.md --refs /app/work/deduped_refs.json \
  --style gbt7714 --case /input/case.json --result /app/output/result.json \
  --out-manuscript /app/output/updated_manuscript.md --report /app/work/audit_report.json
```
- `.tex` 输入额外屏蔽 LaTeX 注释、`verbatim`/`lstlisting`/`minted` 和 `\verb`，其中假 `\cite` 不参与重排。

## 论断支撑：Agent 判定，脚本查完整性
- 沿用 `/app/work/claim_support.json`；每条含 `claim_id`、`claim_text`、`cited_keys`、`verdict`、`evidence_basis`。
- `verdict` 为 `supported | partially_supported | mismatched | citation_needed`；依据须写明原文位置、数据或结论，而非“看似相关”。
- 对照真实文献全文/摘要逐条判断方向、数值、条件和适用范围；脚本不能替代这一语义步骤。
```bash
python3 -B /skills/weekly-skill/scripts/citation_manager.py audit-claims \
  --claims /app/work/claim_support.json --refs /app/work/deduped_refs.json \
  --manuscript /app/output/updated_manuscript.md --report /app/work/claims_audit.json
```
- 不存在键、无参考池却声称已支撑、无引用的 `supported`、空依据为硬错；`mismatched`/`citation_needed` 如实报告不阻塞。
- 传入手稿时另报 `anchor_status` 和 `citation_attachment`；定位或附着疑似不符只告警，默认 rc=0，交由 Agent 复核。

## 严重度、终检与资源
- **硬错 rc=1**：悬空/非法引用、重号断号、无参考池的支撑声明、无效 DOI/年份、契约不匹配；输出仍保留供修复。
- **启发警告默认 rc=0**：未引条目、相似重复候选、论断定位/附着复核、中文无 DOI 信息；不得为消警告删除有效内容。
- `dedup` 会先写出结果再对静态硬错返回 1；`inspect` 对不存在目录返回 1，对一般预检建议返回 0。
- 最终运行：`python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json`。
- 必交按任务契约确定，通常含 `result.json`、可编辑更新稿和/或格式化书目；保留来源、变更记录与不确定性。
- 脚本：`citation_manager.py` 的全部上述子命令及 `--self-test`；`verify_contract.py` 支持 `--self-test`。
- 规则详见 `references/field_checklist.md`、`references/citation_styles_and_rules.md`；`examples/minimal_example.md` 为合成示例。
- 自测：`python3 -B scripts/citation_manager.py --self-test` 和 `python3 -B scripts/verify_contract.py --self-test`。
- 限制：离线静态检查不能证明外部元数据真实性；语义支撑、合理引用位置与最终契约仍需结合原材料复核。
