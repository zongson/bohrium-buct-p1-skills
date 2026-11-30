# Reading-03｜科研文献翻译 Skill (`reading-academic-translator` v5.0)

面向 Harbor DeepSeek Harness（64 请求 / 900 秒预算）的零强制依赖科研文献翻译 Skill。V5 保持**三步直达流水线**（一步 `segment --out-glossary --quality-report` → 直接翻译交付 → 直接 `verify --target` + `verify_contract.py`），新增源文风险/质量基线报告，并修复重复数值共享同一目标出现、组内 `ms/min` 等价换算误判；保留 V4 数值、单位、限定词保护与两级非阻塞审查。

---

## 1. V5 架构总览 / Architecture

```text
/input/case.json + /input/task.md + /input/<source.{md,txt,json,xml,pdf}>
        │
        ▼  [Step 1] translation_pipeline.py segment --out-glossary --quality-report (1-Command Prep)
  Schema 自适应切段 (MD / TXT / JSON / JATS XML / PDF) + 同步抽取锁定术语模板 + 源文预检报告
  • 固定 para_id (P001..Pnnn) + char_start/char_end + 跨页/跨栏续接提示
  • 无碰撞占位保护: [[MATH_k]] / [[CODE_k]] / [[URL_k]] / [[CITE_k]] / [[REF_k]] / [[NUM_k]]
  • 自动抽取缩写 Full Name (ABBR)、领域短语与化学式 (TiO2/Fe3O4)，支持 --existing-glossary
  • preflight_report.json 汇总页/节/块覆盖、六类保护项、数值锚点、跨组精确基线、否定/限定与锁词；仅 ADVISORY_WARN
        │
        ▼  [Step 2] 5–8 段/批上下文感知翻译 → 直接写出交付物
  /app/output/bilingual_translation.md + /app/output/result.json (覆盖标题/摘要/正文/图注/表格/结论)
        │
        ▼  [Step 3] translation_pipeline.py verify --target /app/output/result.json  +  verify_contract.py
  • 直接自适应解析 result.json (aligned_paragraphs/bilingual_pairs/translations/paragraphs/segments)、
    双语 Markdown 表格/对照稿或纯文本译文
  • 两级精准分流:
    - HARD_ERROR (rc=1): 缺/重段、空译/未译、真实数值错 (5 mg→50 mg)、跨组数值调换 (A/B 互换)、
      LaTeX/引文/URL/代码丢失、跨章节锁定术语漂移
    - REVIEW_WARN (rc=0 默认, rc=2 仅 --strict): Fraction 精确 SI 换算 (5 mg↔0.005 g, 25 °C↔298.15 K)、
      否定极性与谨慎模态语义核查
```

---

## 2. 开源标杆综合与 V5 创新增量 / OSS Benchmarks & V5 Deltas

| 开源标杆项目 | 借鉴的核心设计 | 本 Skill (V5) 的工程创新 |
|---|---|---|
| `PDFMathTranslate` (~38k★) | 公式/符号保护占位与纯公式跳过策略 | 扩展为六类无碰撞语义保护令牌（`MATH`/`CODE`/`URL`/`CITE`/`REF`/`NUM`），原生支持 MD/TXT/JSON/JATS XML/PDF，且纯保护块自动豁免未译误报 |
| `funstory-ai/BabelDOC` | IR 段落锚点、先抽词后译、跨页上下文配对、1-to-1 双射防线 | V5：**① 同命令输出预检报告与锁词模板**；**② 直审 `result.json` / 双语 MD**；**③ `Fraction` SI 等价仅警告、跨组调换硬错**；**④ 数值逐次消耗匹配，杜绝两个源 `5 mg` 共用一个目标值**；**⑤ 可选 `--strict` 三态退出码** |

---

## 3. 依赖与运行环境 / Dependencies

- **必需依赖**：仅 Python 3.9+ 标准库（`fractions`, `xml.etree.ElementTree`, `re`, `json` 等，零外部强制依赖）。
- **可选 PDF 增强后端（仅当输入为 `.pdf` 时自动探测）**：`PyMuPDF` (`fitz`) 或 Poppler `pdftotext`。

---

## 4. 快速使用 / Quickstart (V5 3-Step Direct CLI)

```bash
# Step 1) 单命令完成自适应切段 + 占位保护 + 初始锁定术语表抽取
python3 -B scripts/translation_pipeline.py segment \
  --input source.md \
  --out /app/work/segments.json \
  --out-glossary /app/work/glossary_template.json \
  --quality-report /app/work/preflight_report.json

# Step 2) 直接翻译写出 /app/output/bilingual_translation.md 与 /app/output/result.json

# Step 3a) 直接核验 /app/output/result.json（亦支持双语 MD 表格或纯文本；--strict 时警告返回 2）
python3 -B scripts/translation_pipeline.py verify \
  --segments /app/work/segments.json \
  --target /app/output/result.json \
  --glossary /app/output/glossary_locked.json \
  --out /app/work/qa_report.json

# Step 3b) Harbor 输出契约校验
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

---

## 5. 自测验收 / Self-Tests

所有脚本均内置零依赖对抗单元测试（使用 `python3 -B` 避免生成 `__pycache__`）：

```bash
python3 -B scripts/translation_pipeline.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测覆盖：MD/TXT/JSON（含 pages）/JATS XML 自适应切段、占位符防碰撞、案例术语最高优先级、源文预检报告可序列化、直接 `verify --target` 的 JSON/MD 输入、重复数值逐次消耗匹配、`Fraction` SI 等价 `REVIEW_WARN` vs 数值硬错、同段 A/B 调换、组内 `ms/min` 等价豁免、锁词漂移、保护占位丢失、否定/模态预警及 `--strict` 的 `0/1/2` 路径。

---

## 6. 维护信息 / Maintenance Metadata

- **Skill ID**: `reading-academic-translator` (`product-arena-01-5a9928c1`)
- **Version**: `v5.0.0`
- **License / Reuse**: 零外部强制依赖 UTF-8 文本与 Python 标准库脚本，可直接复用于任意学科科研文献双语翻译与质量门禁。

## 7. 限制 / Limitations

- 预检与否定/模态检查是锚点和启发式提醒，不证明语义等价；当前极性词规则主要面向英文→中文，其他语言方向需人工复核。
- PDF 文本提取依赖可选 `fitz`/`pdftotext`，脚本不内置 OCR 或双栏版面重建；低文字层会显式警告并降级，不能声称完整解析。
- 纯文本终稿按顺序对齐；若译文重排段序，应交付带 `para_id` 的 JSON 或双语 Markdown。
