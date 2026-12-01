---
name: latex-writing-compilation
description: Academic LaTeX writing, template adaptation, formula/table/citation editing, multi-pass compilation debugging, and reproducible TeX build verification.
---

# LaTeX 写作与编译工作流

兼顾新稿撰写、模板迁移与工程排错。目标：编译得通、改得对、交得可用、复现得了。

## 适用边界

- **触发**：LaTeX 撰写、模板适配、公式/三线表/引用修复、多遍编译与排错。
- **原则**：绝不硬编码文件名；不编造 `/input/` 外的数据、文献或宏包状态。

## 三步工作流

### 1. 探测契约、工程与 TeX 环境

1. 读 `/input/case.json` 与 `/input/task.md`，锁定 `case_id`、`output_contract` 及素材。
2. 扫描输入，识别入口 `.tex`、引擎（中文/`xeCJK`/`ctex`/`fontspec` 用 `xelatex`，其余 `pdflatex`）及工具版本：
   ```bash
   python3 -B /skills/weekly-skill/scripts/tex_helper.py inspect --dir /input
   ```
3. 将工程或素材复制到 `/app/work` 修改；缺依赖或冲突先登记。

### 2. 撰写或修复 `.tex` 并落盘

1. 忠实于 `/input/` 撰写或修复：公式对齐编号、`booktabs` 三线表控宽、核对 `\cite`/`\ref` 并补齐必填项。
2. 为事实、数字、引用与改动留痕；缺口或冲突标明人工确认项。
3. 尽早将完整源码（`.tex`/`.bib`/`.cls`/`.sty` 及图）写入 `/app/output/`，禁仅交 PDF 或片段。

### 3. 收敛编译、预览与终检

1. 对 `/app/output/` 入口 `.tex` 多遍编译（按需 `bibtex`/`biber`，`engine -> bib -> engine x 2`），提取全量 `file:line` 报错并生成 PNG：
   ```bash
   python3 -B /skills/weekly-skill/scripts/tex_helper.py build --tex /app/output/<main.tex> --out-dir /app/output --engine auto
   ```
2. 按报告一次修尽报错至无 `??`；记录 TeX 版本、命令、轮次与局限。
3. 写入 `/app/output/result.json`（含 `case_id`、`output_contract` 全字段、来源修改与复现信息）并终检：
   ```bash
   python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 五条防错铁律

1. **动态入口**：依 `inspect` 与 `/input/case.json` 定位主 `.tex`，不假设路径。
2. **全量排错**：用 `-interaction=nonstopmode -file-line-error` 一次抓全报错，多遍消 `??`。
3. **事实保真**：不编造数据、文献或宏包状态；缺字体/宏包时降级并写局限。
4. **结构控宽**：宽表用 `tabularx`/`p{}`/`\tabcolsep`/`\small`，勿盲目 `\resizebox`。
5. **告警分层**：仅致命错阻断；Overfull hbox 或缺渲染器属 `ADVISORY`，按需优化。

## 配套资源

- `scripts/tex_helper.py`：探测（`inspect`）与多遍编译/日志解析/PNG 预览（`build`）。
- `scripts/verify_contract.py`：校验 `/app/output/result.json` 与 `output_contract`。
- `references/field_checklist.md`：复现字段、排错、公式/三线表与降级清单。
- `examples/minimal_example.md`：合成最小示例（非正式答案）。
