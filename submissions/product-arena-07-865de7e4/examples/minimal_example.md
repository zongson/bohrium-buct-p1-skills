# Minimal Invocation Example — Writing-13 (`writing-latex-compiler` V4)

> **示例 — 非正式评测答案（Synthetic Example Only）**：以下为最小合成调用样例，演示 V4 双模式（从零写作 / 已有工程修复）、自动主文件发现（无需硬编码 `--tex`）、容器字体替换建议、SHA-256 收敛与契约校验流程，不代表任何正式评测案例或答案。

## 1. Exact CLI Invocation Pipeline (与脚本 100% 一致，自动发现主 `.tex`)

```bash
# 1. 环境与字体探测（Mode A 写作前可不传 --project-root；工程就绪后传 --project-root 自动发现主文件）
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --project-root /app/work/project \
  --out /app/work/probe.json

# 2. 跨文件静态预检（自动发现主 .tex，兼容 IEEEtran/ACM/Springer/RevTeX/ctexart）
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --project-root /app/work/project \
  --out /app/work/static_audit.json

# 3. 隔离式多遍 SHA-256 收敛编译 + 自动字体/溢出修复提示 + PNG 渲染
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --project-root /app/work/project \
  --out-dir /app/output \
  --preview-dir /app/output/previews \
  --engine auto \
  --bib auto \
  --max-passes 6 \
  --timeout 180 \
  --report /app/work/build_report.json

# 4. (按需) 独立解析 .log/.blg 根因与 CJK 字体建议
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log \
  --out /app/work/log_diag.json

# 5. Harbor 输出契约校验
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

*(单文件场景亦可直接传 `--tex /app/work/project/paper.tex` 替代 `--project-root`。)*

## 2. Illustrative Build & Auto-Fix Diagnostic JSON Output (示例输出 — 非正式评测答案)

```json
{
  "passed": true,
  "status": "converged",
  "converged": true,
  "timed_out": false,
  "main_tex": "main.tex",
  "engine": "xelatex",
  "bib_tool": "bibtex",
  "pass_count": 3,
  "source_sha256": "example_sha256_of_tex_and_bib_sources",
  "pdf_created": true,
  "pdf_sha256": "example_sha256_of_compiled_pdf",
  "pdf_page_count": 4,
  "max_overfull_pt": 0.0,
  "overfull_locations": [],
  "suggested_cjk_font_replacement": null,
  "auto_fix_hints": [],
  "preview_status": "rendered_pdftoppm",
  "previews": ["page-1.png", "page-2.png", "page-3.png", "page-4.png"],
  "diagnostics": {
    "passed": true,
    "root_cause_errors": [],
    "cascade_errors": [],
    "suppressed_noise_count": 2,
    "warnings": {
      "overfull_hbox_count": 0,
      "max_overfull_pt": 0.0,
      "undefined_citations": [],
      "undefined_references": [],
      "missing_characters_count": 0,
      "rerun_needed": false
    }
  }
}
```
