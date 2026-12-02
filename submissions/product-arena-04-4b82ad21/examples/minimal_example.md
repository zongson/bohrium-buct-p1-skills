# 合成最小调用示例

> 合成示例，仅演示接口与流程，**非正式案例或答案**。

## 1. 合成输入（`/input/`）
- `/input/case.json`：
```json
{"case_id": "synth-01", "language": "zh",
 "output_contract": {"required_fields": ["case_id", "status", "draft_path", "sections", "citation_map", "contribution_map", "uncertainty"]}}
```
- `/input/refs.bib`：
  - `chen2022dense`（Chen, 2022）：全注意力精度高，显存二次增长。
  - `lin2024window`（Lin, 2024）：滑窗显存线性，跨窗召回降。
- `/input/notes.md`：分层路由 Table 1 F1 +4.2%，Fig. 2 显存 -38%。

## 2. 三步调用
```bash
python3 -B /skills/weekly-skill/scripts/intro_helper.py inventory --input /input --out /app/work/inventory.json
# 落盘 /app/output/introduction_and_related_work.md 与 /app/output/result.json
python3 -B /skills/weekly-skill/scripts/intro_helper.py audit --inventory /app/work/inventory.json --result /app/output/result.json --draft /app/output/introduction_and_related_work.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（非正式答案）
- 稿件节选：
  - **背景与分组**：受限显存下长序列推理存在召回与复杂度矛盾。全注意力 \cite{chen2022dense} 呈二次开销；滑窗 \cite{lin2024window} 线性扩展但失跨窗依赖。
  - **空白与贡献**：上述局限表明仍缺兼顾召回与显存的稀疏路由。本文分层路由（Method）实现 F1 +4.2%、显存 -38%（Table 1、Fig. 2）。
- `/app/output/result.json`：
```json
{
  "case_id": "synth-01",
  "status": "completed",
  "draft_path": "/app/output/introduction_and_related_work.md",
  "sections": {"background": "...", "related_work": "...", "research_gap": "...", "contributions": ["..."]},
  "citation_map": [{"cite_key": "chen2022dense", "claim": "二次显存"}, {"cite_key": "lin2024window", "claim": "跨窗召回降"}],
  "contribution_map": [{"contribution": "F1 +4.2%, 显存 -38%", "anchor": "Table 1, Fig. 2"}],
  "uncertainty": ["未测超 32k 外推。"]
}
```
