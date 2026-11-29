# Minimal Invocation Example — Writing-13 (`writing-latex-compiler` V3)

> **示例 — 非正式评测答案（Synthetic Example Only）**：以下为最小合成调用样例，仅用于演示本 Skill 的真实 CLI 接口、子目录工程隔离构建、`.aux` SHA-256 收敛与契约校验流程，不代表任何正式评测案例或答案。

## 1. Synthetic Project Layout (示例工程结构)

```text
/app/work/project/
├── chapters/
│   └── main.tex          # 主文件位于子目录，含 \input{../sections/results}
├── sections/
│   └── results.tex       # 含 tabularx 与 \includegraphics{figs/curve}
├── figs/
│   └── curve.pdf
└── refs.bib
```

## 2. Exact CLI Invocation Pipeline (与脚本 100% 一致)

```bash
# 1. 环境与引擎探测
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py probe \
  --tex /app/work/project/chapters/main.tex \
  --project-root /app/work/project \
  --out /app/work/probe.json

# 2. 跨子文件静态预检
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py static-audit \
  --tex /app/work/project/chapters/main.tex \
  --project-root /app/work/project \
  --out /app/work/static_audit.json

# 3. 隔离式多遍 SHA-256 收敛编译 + PNG 渲染
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py build \
  --tex /app/work/project/chapters/main.tex \
  --project-root /app/work/project \
  --out-dir /app/output \
  --preview-dir /app/output/previews \
  --engine auto \
  --bib auto \
  --max-passes 6 \
  --timeout 180 \
  --report /app/work/build_report.json

# 4. (按需) 独立解析 .log/.blg
python3 /skills/weekly-skill/scripts/latex_build_and_audit.py parse-log \
  --log /app/output/main.log \
  --out /app/work/log_diag.json

# 5. Harbor 输出契约校验
python3 /skills/weekly-skill/scripts/verify_contract.py \
  /input/case.json \
  /app/output/result.json
```

## 3. Illustrative Build & Diagnostic JSON Output (示例输出 — 非正式评测答案)

```json
{
  "passed": true,
  "status": "converged",
  "converged": true,
  "timed_out": false,
  "main_tex": "chapters/main.tex",
  "engine": "xelatex",
  "bib_tool": "bibtex",
  "pass_count": 3,
  "source_sha256": "example_sha256_of_tex_and_bib_sources",
  "pdf_created": true,
  "pdf_sha256": "example_sha256_of_compiled_pdf",
  "pdf_page_count": 4,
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
