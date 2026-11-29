# Reading-03｜科研文献翻译 Skill (`reading-academic-translator` v3.0)

面向 Harbor DeepSeek Harness（64 请求 / 900 秒预算）的零强制依赖科研文献翻译 Skill，围绕**术语稳、段落全、关系准、可核验**四大维度提供端到端确定性分段、术语锁定、保护占位与严格门禁 QA 审计。

---

## 1. 架构总览 / Architecture

```text
/input/case.json + /input/task.md + /input/<source.{md,txt,json,xml,pdf}>
        │
        ▼  [1] translation_pipeline.py segment
  Schema 自适应切段 (MD / TXT / JSON / JATS XML / PDF)
  • 固定 para_id (P001..Pnnn) + char_start/char_end 偏移 + 跨页/跨栏续接提示
  • 无碰撞占位保护: [[MATH_k]] / [[CODE_k]] / [[URL_k]] / [[CITE_k]] / [[REF_k]] / [[NUM_k]]
        │
        ▼  [2] translation_pipeline.py glossary-init [--existing-glossary ...]
  自动抽取缩写定义 Full Name (ABBR)、高频领域短语与化学式 (TiO2/Fe3O4)，生成 lock=true 术语表
        │
        ▼  [3] 5–8 段/批上下文感知翻译 + 50% 进度早落盘 (/app/output/result.json)
        │
        ▼  [4] translation_pipeline.py verify --strict  +  verify_contract.py
  • 1-to-1 para_id 双射审计 + 空译/未译拦截
  • fractions.Fraction 精确 SI 单位换算识别 (5 mg ↔ 0.005 g → WARN; 5 mg → 50 mg → ERROR)
  • 同段跨组数值调换检测 (Group A/B ↔ A组/B组 → ERROR: cross_group_number_swap)
  • 跨章节锁定术语一致率 + 否定极性漂移 + 模态词膨胀 + 退出码 0 / 1 / 2 严格门禁
```

---

## 2. 开源标杆综合与创新增量 / OSS Benchmarks & Innovation Deltas

| 开源标杆项目 | 借鉴的核心设计 | 本 Skill (V3) 针对科研评测的创新增量 |
|---|---|---|
| `PDFMathTranslate` (~38k★) | 公式/符号保护占位与容错恢复、纯公式跳过策略 | 扩展为六类无碰撞语义保护令牌（`MATH`/`CODE`/`URL`/`CITE`/`REF`/`NUM`），并原生支持 Markdown/JSON/JATS XML/PDF 多格式输入 |
| `funstory-ai/BabelDOC` | IR 段落锚点、术语先抽后译与按批活跃词注入、跨页/跨栏上下文配对、1-to-1 双射与未译防线 | 新增**译后确定性全篇 QA 门禁**：① `fractions.Fraction` 精确 SI 等价换算 vs 数值硬错误分流；② 同段跨组数值调换（`cross_group_number_swap`）拦截；③ 跨章节 `lock: true` 术语一致率计算；④ 否定极性与谨慎模态漂移检测；⑤ `--strict` 三态退出码（`0`/`1`/`2`） |

---

## 3. 依赖与运行环境 / Dependencies

- **必需依赖**：仅 Python 3.9+ 标准库（`fractions`, `xml.etree.ElementTree`, `re`, `json` 等，零外部强制依赖）。
- **可选 PDF 增强后端（仅当输入为 `.pdf` 时自动探测）**：`PyMuPDF` (`fitz`) 或 Poppler `pdftotext`。

---

## 4. 快速使用 / Usage

```bash
# 1) 自适应切段与占位保护
python3 scripts/translation_pipeline.py segment \
  --input source.md --out /app/work/segments.json

# 2) 生成带 lock=true 的候选术语表（可选合并已有术语表）
python3 scripts/translation_pipeline.py glossary-init \
  --segments /app/work/segments.json \
  --out /app/work/glossary_candidates.json

# 3) 译后严格门禁核验（0=全通过, 1=硬错误, 2=严格模式下存在待审警告）
python3 scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --translated /app/work/translated.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json \
  --strict

# 4) Harbor 输出契约校验
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

---

## 5. 自测验收 / Self-Tests

所有脚本均内置零依赖对抗单元测试（使用 `python3 -B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/translation_pipeline.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测覆盖：Markdown/JSON/JATS XML 自适应切段与字符偏移、六类占位符保护、缩写与化学式术语锁定、`Fraction` 精确 SI 单位换算（质量/温度/长度/时间/体积/压强）vs 硬数值错误、同段 A/B 跨组数值调换拦截、锁定术语跨节漂移、否定丢失、模态词膨胀、以及 `--strict` 下退出码 `0` / `1` / `2` 全路径验证。

---

## 6. 适用范围与局限 / Scope & Limitations

- **适用**：英↔中科研论文（化学、材料、生物医学、计算机、工程）、JATS XML 文献、Markdown/JSON 结构化文献与原生文本 PDF。
- **局限**：
  - 纯扫描图片 PDF 若容器缺少 OCR 工具，脚本会在 `warnings` 中明确告警而不编造译文（可先由 Reading-01 解析再接入本管线）。
  - 复杂的长距指代消歧、否定作用域嵌套与语境多义词仍需 Agent 结合 `human_review_checklist` 完成最终语义裁定。

---

## 7. 维护信息 / Maintenance Metadata

- **Skill ID**: `reading-academic-translator` (`product-arena-01-5a9928c1`)
- **Version**: `v3.0.0`
- **License / Reuse**: 零外部强制依赖 UTF-8 文本与 Python 标准库脚本，可直接复用于任意学科科研文献双语翻译与质量门禁。
