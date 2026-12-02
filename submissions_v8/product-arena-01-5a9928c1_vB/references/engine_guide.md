# 不变量掩码翻译引擎指南（T1 参考）

## 1. 确定性掩码与还原协议
- `extract` 为每段自动生成 `masked_text` 与 `mask_map`，将公式（`⟦FORM_k⟧`）、引用（`⟦CITE_k⟧`）与图表编号（`⟦REF_k⟧`）锁定为不可变占位符。
- 翻译 `masked_text` 时原样保留占位符位置；运行 `verify --restore` 后脚本自动将其精确还原为原文公式、引用与编号，并标记任何漏还原或损坏的占位符。
- 若直接翻译 `text` 原文，`verify` 仍自动执行全锚点（数字/单位/公式/引用/图表号）保真核验。

## 2. 长文分块续译与跨章节术语回扫
- `chunks` 按 ~3,500 字符切分批次，确保单轮输出远低于 16,384-token 上限。
- 每段自动标注 `section_role`（`title`/`abstract`/`caption`/`body`/`conclusion`），`verify` 自动报告术语在不同章节角色间的漂移定位（如 `S014(caption)`）。

## 3. 否定与让步极性校验
- 逐段核对英文否定词（`not`/`never`/`without`/`unlikely`）与让步/限定词（`however`/`although`/`whereas`/`only`）是否在中文译文中得到忠实对应。

## 4. 异常分级
- `completed`：全段完成翻译、占位符 100% 还原、无不可解析缺口。
- `partial`：含扫描图公式/表格或残缺页面，已标 `[待人工确认]` 并列出定位。
- `unverifiable`：无文本层、严重乱码或材料缺失，明确写清人工接管位置。
