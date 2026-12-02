---
name: scientific-pdf-structural-reconstructor
description: Deterministic XY-Cut scientific PDF structural reconstruction engine with cross-page table merging, section tree building, equation/symbol fidelity, and verifiable provenance under Harbor contracts.
---

# Scientific PDF Structural Reconstructor（硬核结构重建与跨页缝合引擎）

面向复杂版面科研 PDF（无预提取答案层）的确定性结构重建 Skill，通过 **XY-Cut 递归版面切分 + 跨页续表合并 + 跨栏断句缝合 + 章节树与参考文献抽取**，实现「提得全、排得对、拆得清、核得回」。

## 适用边界

- **适用**：多栏（双栏/三栏/混排）、跨页续表、三线表、多级章节、密集公式/希腊字母、脚注、参考文献及含扫描/乱码页的真实学术 PDF。
- **不适用**：脱离原 PDF 的主观推理或编造缺失内容。

## 三步直连工作流

### 1. 确定性版面与结构重建

```bash
python3 -B /skills/weekly-skill/scripts/layout_engine.py \
  --input /input --out-dir /app/work/reconstructed
```

- 在 `/app/work` 运行，按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 自动降级。
- **核心确定性算法**：
  1. **XY-Cut 递归版面切分**：自动适配单栏、双栏、三栏与跨栏通栏图表/标题，隔离页眉页脚与页码。
  2. **跨页续表合并与题注关联**：结合规则线与文本列策略识别三线表，自动合并跨页同构续表并保留**逐行页码来源**，绑定最近 `Table/Figure` 题注。
  3. **跨栏/跨页断句标注与公式保真**：修复连字符断词与连字（`ﬁ/ﬂ`），保留上下标（`^{}`/`_{}`）与编号公式 `[p.N eq.K]`，标注跨栏/跨页续接关系 `continues_from`。
  4. **章节树与文献解析**：输出 `structure_index.json`（含 `section_tree`、`merged_tables`、`equations`、`captions`、`references`、`diagnostics`）与带 `[p.N b.M]` 锚点的 `clean_document.md`。
  5. **异常页保全**：加密、扫描页（`scan_suspected`）或乱码页（`garbled_font`）自动渲染 PNG 至 `pages_png/` 并记录诊断。

### 2. 直连契约生成最终交付物

- 读取 `/input/case.json` 与 `/input/task.md`，锁定 `case_id`、`output_contract` 与所需解析粒度。
- 先读 `/app/work/reconstructed/structure_index.json` 获取章节树、合并表、公式与诊断全局视图，再按需细读 `clean_document.md`。
- 参考 `references/reconstruction_guide.md`，直接产出 `/app/output/result.json`（完整覆盖 `output_contract`、`case_id`、`status`、可核验锚点与 `uncertainty`）及结构化 Markdown 至 `/app/output/`（零私有中间层）。

### 3. 覆盖度复核与官方契约终检

```bash
python3 -B /skills/weekly-skill/scripts/post_audit.py \
  --result /app/output/result.json --index /app/work/reconstructed/structure_index.json
python3 -B /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

`post_audit.py` 仅 JSON 缺失/非法/为空返回非零，其余提示均为 `ADVISORY`（退出码 `0`）；以 `verify_contract.py` 通过为准。

## 五条铁律

1. **逐字溯源**：所有正文、表元、公式与参考文献必须源自实读文件并附 `[p.N b.M]` / `[p.N t.K]` / `[p.N eq.K]`，严禁补造。
2. **表格合并保真**：引用 `merged_tables` 时保留原表各页锚点与多层表头；若未合并或为图片表须如实标注。
3. **跨页续接可核验**：缝合跨栏/跨页段落时保留原始双锚点（如 `[p.2 b.9 → p.3 b.1]`）。
4. **异常诚实降级**：遇加密、扫描页、乱码或图片公式/表格，标 `partial`/`unverifiable` 并在 `uncertainty` 写明页码、原因与 PNG 路径。
5. **早落盘防截断**：在 16,384 tokens 单轮预算内尽早写入合法首版 `/app/output/result.json`，再按 `post_audit.py` 增量修补。

## 随附资源

- `scripts/layout_engine.py`：XY-Cut 切分、跨页续表合并、章节树与公式/文献重建引擎。
- `scripts/post_audit.py`：锚点边界、结构覆盖与异常披露复核（`ADVISORY` 防卡死）。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/reconstruction_guide.md`：结构字段映射、续表/公式/异常处理指南。
- `examples/minimal_example.md`：合成最小调用示例（仅作示意，非正式答案）。
