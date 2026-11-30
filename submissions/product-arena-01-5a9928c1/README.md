# Reading-03｜科研文献翻译 Skill (`reading-academic-translator` v4.0)

面向 Harbor DeepSeek Harness（64 请求 / 900 秒预算）的零强制依赖科研文献翻译 Skill。V4 升级为**三步直达流水线**（一步 `segment --out-glossary` → 直接翻译交付 → 直接 `verify --target` + `verify_contract.py`），围绕**术语稳、段落全、关系准、可核验**消除中间格式搬运损耗与假阳性阻断。

---

## 1. V4 架构总览 / Architecture

```text
/input/case.json + /input/task.md + /input/<source.{md,txt,json,xml,pdf}>
        │
        ▼  [Step 1] translation_pipeline.py segment --out-glossary (1-Command Prep)
  Schema 自适应切段 (MD / TXT / JSON / JATS XML / PDF) + 同步抽取锁定术语模板
  • 固定 para_id (P001..Pnnn) + char_start/char_end + 跨页/跨栏续接提示
  • 无碰撞占位保护: [[MATH_k]] / [[CODE_k]] / [[URL_k]] / [[CITE_k]] / [[REF_k]] / [[NUM_k]]
  • 自动抽取缩写 Full Name (ABBR)、领域短语与化学式 (TiO2/Fe3O4)，支持 --existing-glossary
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

## 2. 开源标杆综合与 V4 创新增量 / OSS Benchmarks & V4 Deltas

| 开源标杆项目 | 借鉴的核心设计 | 本 Skill (V4) 的工程创新 |
|---|---|---|
| `PDFMathTranslate` (~38k★) | 公式/符号保护占位与纯公式跳过策略 | 扩展为六类无碰撞语义保护令牌（`MATH`/`CODE`/`URL`/`CITE`/`REF`/`NUM`），原生支持 MD/TXT/JSON/JATS XML/PDF，且纯保护块自动豁免未译误报 |
| `funstory-ai/BabelDOC` | IR 段落锚点、先抽词后译、跨页上下文配对、1-to-1 双射防线 | V4 新增：**① 单命令 `segment --out-glossary` 准备**；**② `verify --target` 直接核验最终 `result.json` / 双语 MD 表格**；**③ `Fraction` 精确 SI 等价换算 (`REVIEW_WARN`) vs 数值硬错误 (`HARD_ERROR`) 与同段 A/B 跨组数值调换拦截**；**④ `--strict` 三态退出码 (`0`/`1`/`2`)** |

---

## 3. 依赖与运行环境 / Dependencies

- **必需依赖**：仅 Python 3.9+ 标准库（`fractions`, `xml.etree.ElementTree`, `re`, `json` 等，零外部强制依赖）。
- **可选 PDF 增强后端（仅当输入为 `.pdf` 时自动探测）**：`PyMuPDF` (`fitz`) 或 Poppler `pdftotext`。

---

## 4. 快速使用 / Quickstart (V4 3-Step Direct CLI)

```bash
# Step 1) 单命令完成自适应切段 + 占位保护 + 初始锁定术语表抽取
python3 -B scripts/translation_pipeline.py segment \
  --input source.md \
  --out /app/work/segments.json \
  --out-glossary /app/work/glossary_template.json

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

自测覆盖：单命令 `segment --out-glossary`、MD/JSON/JATS XML 自适应切段、直接 `verify --target` 核验自定义 `bilingual_pairs` 的 `result.json` 与双语 Markdown 表格、`Fraction` 精确 SI 单位换算（`REVIEW_WARN`）vs 数值硬错（`HARD_ERROR`）、同段 A/B 跨组数值调换、跨节锁定术语漂移、四类保护占位丢失、否定/模态预警，以及 `--strict` 下退出码 `0` / `1` / `2` 全路径验证。

---

## 6. 维护信息 / Maintenance Metadata

- **Skill ID**: `reading-academic-translator` (`product-arena-01-5a9928c1`)
- **Version**: `v4.0.0`
- **License / Reuse**: 零外部强制依赖 UTF-8 文本与 Python 标准库脚本，可直接复用于任意学科科研文献双语翻译与质量门禁。
