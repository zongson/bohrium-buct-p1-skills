# 边界现场核对卡 — Reading-03（单位等价换算与跨组数值调换）

- **典型陷阱（虚构示意）**：原文写 `Group A reached 12.4% while Group B showed 8.1% at 5 mg and 25 °C`，译文把 12.4% 与 8.1% 在 A/B 组间互换，或把 `5 mg` 误译为 `50 mg`，或擅自把 `5 mg` 改写成 `0.005 g` / `25 °C` 改写成 `298.15 K`（改变了有效数字或违背任务禁止换算约定）。
- **脚本自动处理（`translation_pipeline.py verify --strict` v3.0）**：
  1. **精确分数 SI 单位换算（`fractions.Fraction`）**：覆盖质量（`mg/g/kg`）、体积（`mL/L`）、长度（`nm/μm/mm/cm/m`）、时间（`ms/s/min/h`）、电压/电流/功率/压强/温度（`°C ↔ K`）；识别 `5 mg ↔ 0.005 g` 等价换算并归入 `unit_conversion_review`（警告），同时对 `5 mg → 50 mg` 直接报 `ERROR: numeric_mismatch`。
  2. **同段跨组数值调换检测**：配对原文与译文的 `Group A/B`、`Sample 1/2`、`Control/Treated` 与 `A组/B组`、`样品1/2`、`对照组/实验组` 数值绑定，一旦检出跨组互换立即报 `ERROR: cross_group_number_swap`。
  3. **严格门禁退出码**：`verify --strict` 在硬错误时返回退出码 `1`，在零硬错误但存在任何未决警告（单位换算审查、否定极性漂移、模态词膨胀）时返回退出码 `2`，全清零返回 `0`。
- **Agent 必须语义裁定**：逐句复核否定作用域、比较方向（高于/低于）与长句指代对象；对锁定术语表（`lock: true`）中的多义词在 `rationale` 中记录译法依据；交付前执行 `verify_contract.py /input/case.json /app/output/result.json`。
