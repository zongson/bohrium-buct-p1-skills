# Minimal Invocation Example（合成示例）

> **声明**：人工合成示例，仅演示接口与结构，**非正式案例答案**。

## 1. 模拟输入（`/input/draft.md`）
- 原稿：
  > In this paper, we made a new porous carbon (PC) which may obviously improve capacity by 18.4% (p = 0.021) in Fig. 2 [1]. The porous carbon also suggest stable cycling under 300 K.
- 目标：材料期刊摘要；首现 `porous carbon (PC)` 后用 `PC`；守住限定强度与数据引用。

## 2. 三步命令
```bash
python3 /skills/weekly-skill/scripts/polish_helper.py extract-invariants --orig /input/draft.md
python3 /skills/weekly-skill/scripts/polish_helper.py audit --orig /input/draft.md --result /app/output/result.json
python3 /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 3. 示意输出（`/app/output/result.json`）
```json
{
  "case_id": "synthetic-polish-001",
  "status": "completed",
  "polished_text": "In this study, we prepared a novel porous carbon (PC) that may improve capacity by 18.4% (p = 0.021; Fig. 2) [1]. The PC also indicates stable cycling at 300 K.",
  "change_records": [
    {
      "id": 1,
      "original": "made a new",
      "revised": "prepared a novel",
      "change_type": "academic_tone",
      "reason": "去口语动词"
    },
    {
      "id": 2,
      "original": "which may obviously improve",
      "revised": "that may improve",
      "change_type": "academic_tone",
      "reason": "去宣传副词并保留 may"
    },
    {
      "id": 3,
      "original": "porous carbon also suggest ... under 300 K",
      "revised": "PC also indicates ... at 300 K",
      "change_type": "grammar",
      "reason": "统一 PC，修主谓与介词"
    }
  ],
  "terminology_table": [{"term": "porous carbon", "form": "PC"}],
  "needs_human_review": []
}
```
