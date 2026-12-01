---
name: academic-language-polishing
description: Verifiable academic language polishing for manuscripts, abstracts, grant proposals, and reviewer responses. Fixes grammar, Chinglish, register, and terminology consistency via minimal edits with invariant protection and edit logs. Trigger only for polishing; never rewrite on factual Q&A.
---

# Academic Language Polishing（学术语言润色）

## 触发边界
- **适用**：期刊论文、摘要、基金与审稿回复的语言润色、术语统一与表达优化。
- **不触发**：纯事实问答或文献检索，严禁擅自改写原稿。
- **双产物**：同时交付**完整润色文本**与**逐处修改清单**（原文、改文、类型、理由）。
- **格式保真**：原样保留纯文本、Markdown 或 LaTeX 语法与结构。

## 三步直连工作流

### 1. 读输入并锁定不变量
1. 读取 `/input/case.json`、`task.md` 及 `/input/` 下原稿、术语表与文体要求。
2. 提取精确 `case_id` 与 `output_contract`，不凭标签臆测内容。
3. 在 `/app/work` 抽取不变量（数字/单位/`p` 值、引用、图表号、公式、缩写首现）：
   ```bash
   python3 /skills/weekly-skill/scripts/polish_helper.py extract-invariants --orig /input/<原稿或目录>
   ```
4. 对照 `references/field_checklist.md` 建立术语表与语域基线，冲突项记为待确认。

### 2. 最小编辑润色并落盘
1. 逐段逐句**最小编辑**：修语法、主谓一致、时态语态、冠词介词、标点与直译腔。
2. 统一全篇术语、大小写、连字符与缩写首现 `Full Term (ABBR)`，去口语与宣传语。
3. 同步记录 `change_records`（`original`、`revised`、`change_type`、`reason`）。
4. 原稿冲突或歧义仅记入 `needs_human_review`，不擅自编改。
5. 尽早将含精确 `case_id` 与全部 `output_contract` 字段的结果写入 `/app/output/result.json`（含诚实 `status`、来源与不确定性），并输出干净成稿至 `/app/output/`。

### 3. 不变量审计与契约终检
1. 运行改后审计，核查不变量、限定强度、改动率与句级差异对齐：
   ```bash
   python3 /skills/weekly-skill/scripts/polish_helper.py audit --orig /input/<原稿或目录> --result /app/output/result.json
   ```
2. 所有差异与限定词提醒均以 `ADVISORY`（rc=0）输出，逐条复核并修正真实偏差。
3. 运行 Harbor 契约终检，确认退出码为 0：
   ```bash
   python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 五条防错铁律
1. **限定强度守恒**：绝不将弱限定词（`may`/`might`/`suggest`/`indicate`/`partially`/`可能`/`提示`）拔高为绝对断言（`prove`/`confirm`/`always`/`证明`/`必然`），也不削弱原结论或混淆相关与因果。
2. **数据标记零篡改**：数值、`p` 值、单位、引用（`\cite`/`[1]`/`(Author, YYYY)`）、图表/公式指向及 LaTeX/Markdown 语法原封不动。
3. **最小编辑与全篇一致**：优先局部精准修订而非整段重写，回扫统一跨章节术语。
4. **冲突歧义只标不编**：遇数据矛盾或指代不明，保留原句并标注人工确认。
5. **异常诚实分级**：遇缺稿、乱码或超长截断，保留可编辑产出并如实标 `status`。

## 配套资源
- `scripts/polish_helper.py`：`extract-invariants` 与 `audit`。
- `scripts/verify_contract.py`：`output_contract` 与 `case_id` 终检。
- `references/field_checklist.md`：修改类型、限定强度与异常速查。
- `examples/minimal_example.md`：合成最小示例（非正式答案）。

## 交付自查
- 已交付完整润色成稿与逐处修改记录；
- 不变量审计与契约校验均已闭环复核。
