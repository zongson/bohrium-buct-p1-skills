# Writing-13 V5：LaTeX 写作、严格编译与 PDF 审计

这是基于 V4 的标准 Skill 资源目录：双模式 LaTeX 写作/修复、自动主文件发现、期刊模板容错、隔离多遍编译，以及严格成功判定和真实 PDF 审计。仅使用 Python 标准库，不依赖任何会话 scratch 路径。

## V5 功能

1. **关闭 P0 假成功**：`passed` 同时约束最后一遍 TeX 返回码、BibTeX/Biber 返回码、根因错误、收敛、未定义引用/引文、缺字与超时；失败 PDF 仅用于取证。
2. **确定根因后停止无效重跑**：fatal root error 在日志落盘后终止，保留 PDF/log/PNG；正常工程仍执行多遍辅助文件哈希闭环。
3. **Windows/发行版诊断**：支持带盘符的 `file:line` 错误；识别过旧 `expl3/fontspec`，与真正缺字体建议分流。
4. **真实 PDF 审计**：实际调用 `pdffonts`、`pdftotext -bbox-layout` 和 `pdftoppm`，报告未嵌入/Type 3、越界词框、Overfull 与 PNG 可用性。
5. **预览防旧文件污染**：先在新临时目录渲染并检查子进程 rc，再复制本次 PNG，校验签名/IHDR/尺寸；无工具或失败均明确降级。
6. **状态独立**：`build passed/status` 与 `pdf_audit passed/status` 不互相覆盖。`bbox=0` 或 PNG 文件有效不等于视觉内容合格。

## 标准目录

- `SKILL.md`：Agent 执行入口与最少命令流程。
- `scripts/latex_build_and_audit.py`：`probe/static-audit/parse-log/pdf-audit/build` 及内置自检。
- `scripts/verify_contract.py`：Harbor `output_contract` 与 `case_id` 校验。
- `references/field_checklist.md`：最终状态、视觉与语义核对卡。
- `references/latex_diagnostics_and_recipes.md`：写作/诊断配方。
- `examples/minimal_example.md`：合成最小调用示例。

## 环境与降级

- Python 3.9+ 标准库，无第三方 `pip` 依赖。
- TeX Live/MiKTeX：`xelatex/pdflatex/lualatex`，按需 `bibtex/biber`。
- Poppler：`pdftoppm/pdffonts/pdftotext/pdfinfo`；`fc-list` 用于 CJK 字体探测。
- 缺编译器时 `status=compiler_unavailable`；缺 Poppler 时 PDF 审计为 `partial`，不伪报成功。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python3 -B scripts/latex_build_and_audit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测只覆盖确定性逻辑，不执行真实工程的 TeX/Poppler 构建。实际交付仍须按 `SKILL.md` 完成构建、PDF 技术审计、逐页视觉检查与语义复核。
