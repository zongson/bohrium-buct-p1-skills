# Field Checklist — 学术润色速查

## 1. 修改类型（`change_type`）
- `grammar`：语法、主谓一致、时态语态、冠词介词与病句。
- `terminology`：术语统一、中英对齐、缩写 `Full (ABBR)`、大小写与连字符。
- `academic_tone`：贴合论文/摘要/基金/回复语域，去口语与宣传语。
- `conciseness_flow`：去直译腔与冗余名词化，理顺信息重心。
- `punctuation_format`：标点与 Markdown/LaTeX 排版规范。
- `flag_for_human`：原稿冲突或歧义仅标注，不擅改。

## 2. 限定词强度（严禁跨档）
| 档位 | 英文示例 | 中文示例 | 禁区 |
|---|---|---|---|
| 弱推测 | `may`, `might`, `could` | 可能、或许、初步 | 禁升为 `prove`/`confirm` |
| 温和推断 | `suggest`, `indicate` | 提示、倾向于、相关 | 禁将“相关”改为“导致” |
| 审慎支持 | `support`, `partially` | 支持、部分解释 | 禁删限定条件 |
| 强断言 | `confirm`, `prove` | 证明、证实、始终 | 有据时勿无故弱化 |

## 3. 不变量保护项
- 数值、有效位数、`p` 值、`CI`、`±` 误差、`n` 与百分比。
- 单位（`mg/kg`、`kJ/mol`、`°C`、`μM` 等）及大小写。
- 引用（`\cite`/`[1]`/`(Author, YYYY)`）与图表/公式号。
- 公式（`$...$`/`$$...$$`）与 LaTeX/Markdown 标记。

## 4. 歧义与异常处置
- 数据冲突：保留原值并记入 `needs_human_review`。
- 术语冲突/文体不明：在 `uncertainty` 明示默认策略。
- 乱码/缺稿：交付可核验部分，`status` 标 `partial`/`unverifiable`。
