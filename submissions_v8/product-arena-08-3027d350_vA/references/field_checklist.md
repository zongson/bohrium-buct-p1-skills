# 科研 PDF 结构解析核查清单（Field & Exception Checklist）

## 1. 必覆结构要素

| 要素 | 关注要点 | 推荐锚点 |
|---|---|---|
| 标题 / 作者 / 单位 | 区分通讯作者角标与正文，不混入页眉 | `[p.1 b.1]` |
| 摘要 / 关键词 | 保持原段落边界，修复跨行连字符 | `[p.1 b.M]` |
| 章节层级 | 依据 `doc_map.json` 的 `headings` 与字号/编号还原 H1/H2/H3 | `[p.N b.M]` |
| 图表与题注 | 独立保留 `Figure/Table` 编号与完整题注 | `[p.N b.M]` (caption) |
| 复杂表格 | 还原行列归属；跨页表核查 `likely_continuation` 并说明续接页 | `[p.N t.K]` |
| 数学公式 | 保留公式编号 `(1)`、上下标 `^{}`/`_{}` 与希腊字母 | `[p.N eq.K]` |
| 脚注与参考文献 | 脚注与页眉页脚隔离；参考文献保持原始条目序号 | `[p.N b.M]` |

## 2. 异常版式处置规范

- **`encrypted`**：标记 `status="unverifiable"` 或 `"refused"`，在 `uncertainty` 说明加密限制。
- **`scan_suspected`**：若 `ocr_fallback_applied` 存在，明确标注 OCR 来源并提示人工核对低置信公式/符号；若无 OCR 文本，标记 `status="partial"` 并附 `pages_png/page_XXX.png` 路径。
- **`garbled_font`**：检测到 `(cid:...)` 或私用区乱码时，不猜测补字，标记 `partial` 并记录异常页与 PNG 路径。
- **图片型表格/公式**：若表格或公式为嵌入位图导致文字层缺失，在对应位置写明 `image_only_unparsed` 与页码。
