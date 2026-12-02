# Nanopublication Extractor Skill

轻量级科研论文 Nanopublication 抽取 Skill，聚焦四项指标：**拆得细**（原子单句断言）、**对得上**（原文证据与位置）、**追得回**（`#provenance` 与 `#pubinfo` 隔离）、**读得懂**（四命名图 TriG/JSON-LD/JSON 导出）。

## 依赖与格式
- **零必需第三方依赖**：纯 Python 3 标准库运行，适配离线容器。
- 支持嵌套 JSON/MD/TXT/XML；PDF 可选 `pypdf`/`fitz`/`pdftotext`，扫描件安全降级告警。

## 目录结构
```text
.
├── SKILL.md                   # 主协议（三步流 + 五条铁律）
├── README.md                  # 用法与复用说明
├── GITHUB_URL.txt             # 公开仓库链接
├── references/
│   └── field_checklist.md     # 字段、受控谓词与角色边界速查
├── examples/
│   └── minimal_example.md     # 合成最小示例（非正式答案）
└── scripts/
    ├── nanopub_helper.py      # 来源索引（inspect）与四命名图导出（export）
    └── verify_contract.py     # result.json 与 output_contract 校验
```

## 三步用法
1. **锁定来源**（排除 `case.json`/`task.md`/`result.json`）：
   `python3 -B /skills/weekly-skill/scripts/nanopub_helper.py inspect --input /input --out /app/work/source_index.json`
2. **直写结果**：生成 `/app/output/result.json`，保留 `case_id` 与 `output_contract` 字段并拆解原子断言。
3. **导出与双校验**：
   `python3 -B /skills/weekly-skill/scripts/nanopub_helper.py export --result /app/output/result.json --source /input --out-dir /app/output`
   `python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json`

## 返回码约定
- 产出 `nanopubs.trig`、`nanopubs.jsonld`（四图 `@id + @graph`）与 `nanopubs.json`。
- 仅 JSON 非法、无有效断言或语法失败返回 `rc=1`；复合句、引文未精确命中、缺年份/DOI、角色混写及单条被隔离至 `rejected_claims`（仍有有效条目）均为 `ADVISORY`（`rc=0`）。

## 自检与复用
```bash
python3 -B scripts/nanopub_helper.py --help
python3 -B scripts/nanopub_helper.py --self-test
python3 -B scripts/verify_contract.py --self-test
```
`nanopub_helper.py` 与 `field_checklist.md` 可直接复用；无文本层 PDF 需先 OCR。
