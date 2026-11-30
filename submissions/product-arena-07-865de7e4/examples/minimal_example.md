# Writing-13 V5：LaTeX 构建最小调用示例

> 合成示例，非正式评测答案。

```bash
# 1. 环境与主文件探测；从零写作前可以完全省略 --project-root。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project --out /app/work/probe.json

# 2. 静态预检（自动发现主文件；有歧义时显式 --tex）。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project --out /app/work/static_audit.json

# 3. 隔离多遍构建 + PDF 字体/bbox/Overfull/PNG 审计。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --project-root /app/work/project --out-dir /app/output \
  --preview-dir /app/output/previews --report /app/work/build_report.json

# 按需独立复查既有 PDF；正常流程不需要额外执行。
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py pdf-audit \
  --pdf /app/output/main.pdf --log /app/output/main.log \
  --preview-dir /app/output/previews --render-previews \
  --report /app/work/pdf_audit.json

# 4. 最终契约校验。
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json /app/output/result.json
```

构建返回 `passed=true/status=converged` 只代表严格构建门禁已通过；`pdf_audit.passed=true` 只代表已执行的字体/bbox/Overfull/PNG 技术检查未发现问题。两者都不能替代 Agent 看图和核对科学语义。

示例结构：

```json
{
  "passed": true,
  "status": "converged",
  "converged": true,
  "last_tex_returncode": 0,
  "blocking_reasons": [],
  "pdf_created": true,
  "pdf_audit": {
    "status": "completed",
    "passed": true,
    "font_check": {"status": "completed", "unembedded_fonts": [], "type3_fonts": []},
    "text_bbox_check": {"status": "completed", "out_of_page_word_count": 0},
    "preview_check": {"status": "inspected", "usable": true}
  }
}
```

即使 `out_of_page_word_count=0`，仍要检查 Overfull 和渲染图；完全离页文字可能不会返回词框。
