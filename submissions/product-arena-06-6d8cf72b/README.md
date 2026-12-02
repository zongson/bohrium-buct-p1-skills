# 文献总结与结构化笔记 Skill

轻量科研阅读 Skill，围绕**对得上、留得住、找得回、用得上**，产出章节对齐笔记、论文卡片、归并术语知识点与原文锚点。

## 依赖与格式
- **必需**：Python 3.9+ 标准库（零第三方硬依赖）。
- **可选 PDF**：探测 `fitz`→`pdfplumber`→`pypdf`→`PyPDF2`→`pdftotext`，受限时输出警告。
- **格式**：PDF、嵌套 JSON、XML/JATS、Markdown、TXT。

## 目录结构
```text
.
├── SKILL.md                 # Skill 本体：三步流与铁律
├── README.md                # 依赖、用法与自检
├── GITHUB_URL.txt           # 公开作品链接
├── scripts/
│   ├── notes_helper.py      # outline & audit 微工具
│   └── verify_contract.py   # output_contract 终检
├── references/
│   └── field_checklist.md   # 字段、锚点与异常处置
└── examples/
    └── minimal_example.md   # 合成最小示例
```

## 三步用法
1. **提取骨架**（排除 `case.json`/`task.md`）：
   ```bash
   python3 -B /skills/weekly-skill/scripts/notes_helper.py outline --input /input --out /app/work/outline.json
   ```
2. **产出成果**：依 `/input/case.json` 与原文写 `/app/output/result.json` 与 `/app/output/structured_notes.md`。
3. **复核终检**（`audit` 仅空/坏/缺失报 `rc=1`，其余 `ADVISORY`）：
   ```bash
   python3 -B /skills/weekly-skill/scripts/notes_helper.py audit --outline /app/work/outline.json --result /app/output/result.json
   python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 本地自检
```bash
python -B scripts/notes_helper.py --help
python -B scripts/notes_helper.py --self-test
python -B scripts/verify_contract.py --self-test
```

## 复用说明
不编造缺失字段或扫描件内容（见 `references/field_checklist.md`）；可挂载 `/skills/weekly-skill` 或独立复用 `scripts/notes_helper.py`。
