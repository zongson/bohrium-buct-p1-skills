# 结构重建字段映射与异常处置指南（Reconstruction Guide）

## 1. `structure_index.json` 到 `/app/output/result.json` 映射

- **`section_tree`**：包含 `level` (1/2/3)、`heading`、`page`、`anchor`，直接用于还原论文多级章节骨架。
- **`merged_tables`**：跨页同构表已自动合并，每行带 `{"page": N, "cells": [...]}` 与多页 `anchors`（如 `["[p.4 t.1]", "[p.5 t.1]"]`），避免把续表拆成两张孤立表。
- **`equations`**：包含编号公式及其 `[p.N eq.K]` 锚点，保留上下标（`^{}`/`_{}`）与希腊字母。
- **`captions` / `references_preview`**：题注与参考文献均带精确页码与块锚点，避免与正文混淆。
- **`clean_document.md` 中的 `continues_from`**：提示跨栏/跨页续接段落，合并输出时保留双锚点如 `[p.2 b.9 → p.3 b.1]`。

## 2. 异常版式诚实降级

| 诊断标志 | 推荐 `status` | `uncertainty` 必填内容 |
|---|---|---|
| `encrypted` | `unverifiable` / `refused` | 加密状态，无法读取正文 |
| `scan_suspected`（无 OCR） | `partial` | 扫描页页码 + `pages_png/page_XXX.png` 路径 |
| `scan_suspected` + `ocr_fallback_applied` | `partial` | 注明 OCR 降级页码，提示公式/符号需人工核对 |
| `garbled_font` | `partial` | 乱码页页码 + `(cid:...)`/私用区提示 + PNG 路径 |
