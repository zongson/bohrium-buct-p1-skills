# 最小调用示例（合成示例，非正式赛题）

> 以下路径、命令与 JSON 均为合成演示，仅说明调用接口。

## 1. 合成输入
```text
/input/case.json            # case_id 与 output_contract
/input/task.md              # 修复报错并生成可复现 PDF
/input/manuscript/paper.tex
/input/manuscript/refs.bib
```

## 2. 探测工程与环境
```bash
python -B scripts/tex_helper.py inspect --dir /input/manuscript
```
示意输出（节选）：
```json
{
  "main_candidates": ["paper.tex"],
  "recommended_engine": "pdflatex",
  "env_issues": [{"file": "paper.tex", "line": 42, "issue": "unclosed \\begin{align}"}],
  "undefined_refs": ["tab:metrics"],
  "missing_citations": ["smith2024"]
}
```

## 3. 多遍编译与契约终检
```bash
python -B scripts/tex_helper.py build --tex /app/output/paper.tex --out-dir /app/output --engine auto
python -B scripts/verify_contract.py /input/case.json /app/output/result.json
```
示意 `result.json`（合成示例）：
```json
{
  "case_id": "demo-latex-001",
  "status": "completed",
  "deliverables": {"tex": "/app/output/paper.tex", "pdf": "/app/output/paper.pdf", "previews": ["/app/output/paper_page-1.png"]},
  "reproducibility": {"engine": "pdflatex", "passes": 4},
  "uncertainty": ["示例：若需期刊模板，需补充官方 .cls 后复核"]
}
```
