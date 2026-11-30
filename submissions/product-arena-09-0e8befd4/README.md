# Reading-14 V5：科学 Nanopublication 构建与双格式审计

从 `/app/output/result.json` 构建可独立判真的原子科学断言，绑定最小充分证据及位置，导出四命名图 TriG、JSON-LD 1.1 与干净 JSON。随附 Skill、两个脚本、词表/清单和合成示例均为可运行或可复用资源。

## V5 功能

| 方向 | V5 实现 |
|---|---|
| 三步直出 | `result.json → export/build（隔离+双格式导出+双审计）→ verify_contract.py`，与 V4 同为 3 步；V3 文档为 5 步 |
| 原子化和词表 | 原子 statement/SPO/条件/极性、受控谓词与证据层级；复合句只提示拆分、rc0；真实结构、谓词和证据类型错误逐条隔离 |
| 接地 | 跨行连字符/希腊字母/上下标归一化 + 有序局部窗口；不采用“整篇 80% 词袋重合即可”的伪接地通道 |
| 单条隔离 | malformed `assertion` 也不会在内容哈希阶段拖垮批次；其余有效断言继续 TriG/JSON-LD 导出 |
| 角色和来源 | curator/author 严格隔离、带 `:` 的角色键也检测、字符串 `false` 不作豁免；目录来源排除生成物，避免自接地 |
| 四图和确定性 | TriG 与 JSON-LD 均为每条四命名图；唯一同基址图 ID、非空图体、句点/前缀/转义/角色检查；时间戳仅来自输入或标 `not_reported` |
| JSON-LD | 使用 JSON-LD 1.1 `@id + @graph` 命名图，导出时自动 `audit_jsonld` |

## 安装和调用

Python 3.10+，无必需 pip 依赖。可选 PDF 解析器（fitz/pdfplumber/pypdf 或系统 pdftotext）和 rdflib 会按需探测，未安装不影响文本输入与内置审计。

```bash
python3 -B scripts/nanopub_toolkit.py export \
  --input /app/output/result.json --source /input --case /input/case.json \
  --out-trig /app/output/nanopubs.trig \
  --out-jsonld /app/output/nanopubs.jsonld \
  --out-json /app/output/nanopubs.json \
  --out-rejected /app/work/rejected_claims.json \
  --report /app/work/export_report.json
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

`build` 是等价别名。退出语义详见 `SKILL.md`：有效部分批次允许 rc0 + partial；无有效项、全局结构/来源问题或 TriG/JSON-LD 审计失败 rc1。

## 目录

- `SKILL.md`
- `scripts/nanopub_toolkit.py`
- `scripts/verify_contract.py`
- `references/field_checklist.md`
- `references/nanopub_schema_and_vocab.md`
- `examples/minimal_example.md`

## 限制与复用

字面接地和结构审计不能替代语义蕴含、作者身份或科学结论的人工判定；OCR、纯图片表格、扫描 PDF 无文本层和严重排版错位仍可能导致无法核验。有序局部容错不是任意改写或跨段拼接许可。

复用时直接维护原契约要求的 `result.json`，保留 `case_id`、独立 curator、来源、状态、不确定性和修改记录。单条错误查看 `rejected_claims.json` 后定点修复；不要删除有效断言、伪造时间戳或用导出物充当来源。`export/build` 与契约终检均成功只表示已执行确定性与结构检查，不构成科学质量或正式成绩宣称。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python3 -B scripts/nanopub_toolkit.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

自测与合成示例只说明接口和确定性规则，不是正式案例答案或平台分数证据。
