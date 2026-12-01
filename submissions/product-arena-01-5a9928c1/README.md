# 科研文献可核验双语翻译 Skill

聚焦科研文献双语翻译：**术语稳、段落全、关系准、可核验**，零依赖脚本 + 三步直连流程。

## 依赖与格式

- **Python 3.9+**，仅用标准库，**零必需第三方依赖**。
- 原生支持 `.md`/`.txt`/`.json`/`.xml`/`.html`/`.tex`；`.pdf` 自动探测 `fitz`/`pdfplumber`/`pypdf`/`PyPDF2`/`pdftotext`，无文本层时优雅输出 `warnings`。

## 目录

```text
.
├── SKILL.md                  # 核心指令与三步工作流
├── README.md                 # 使用说明与限制
├── GITHUB_URL.txt            # 公开仓库链接
├── scripts/
│   ├── trans_helper.py       # 分段/锚点 + 质量审计
│   └── verify_contract.py    # result.json 契约校验
├── references/
│   └── field_checklist.md    # 术语、对齐与异常清单
└── examples/
    └── minimal_example.md    # 合成最小示例
```

## 三步用法与自检

```bash
python -B scripts/trans_helper.py segment --input /input --out /app/work/segments.json
# 锁术语表并逐段翻译，写入 /app/output/result.json 与 bilingual_translation.md
python -B scripts/trans_helper.py audit --segments /app/work/segments.json --result /app/output/result.json
python -B scripts/verify_contract.py /input/case.json /app/output/result.json

python -B scripts/trans_helper.py --help
python -B scripts/trans_helper.py --self-test
python -B scripts/verify_contract.py --self-test
```

## 限制与复用

- 扫描 PDF 或图片公式/表格不猜译，标 `[待人工确认]` 并写入 `uncertainty`。
- 超长文献分批续译并尽早落盘 `/app/output/result.json`；规则学科无关，可直接复用。
