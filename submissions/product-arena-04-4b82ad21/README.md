# Writing-08 V5：引言与相关工作证据写作

零依赖的引言与相关工作 Skill：文献证据生成对比草表，Agent 直接编辑 `result.json`，再以非破坏审计和独立契约校验完成交付。保留 V3 的跨格式 BibTeX 深度解析、注册引用核对、分类骨架、占位符/契约检查和可选旧接口；取消“缺 Gap/贡献即删稿”和“文体问题即删稿”。

## 文件

- `SKILL.md`：触发条件、三命令 SOP、写作约束和异常处理。
- `scripts/intro_rw_auditor.py`：`prepare`、`audit`、兼容 `build-matrix`、自测。
- `scripts/verify_contract.py`：递归 Harbor 契约终审与自测。
- `references/synthesis_templates_and_checks.md`：可编辑三表结构及审计语义。
- `examples/minimal_example.md`：合成最小调用示例，非正式答案。

## 三条命令

```bash
python3 scripts/intro_rw_auditor.py prepare \
  --input-dir /input --case /input/case.json \
  --result /app/output/result.json \
  --comparison-out /app/work/literature_comparison_draft.md

# Agent 读原文与草表，直接编辑 /app/output/result.json（不是第 4 条 CLI）

python3 scripts/intro_rw_auditor.py audit \
  --input-dir /input --case /input/case.json \
  --result /app/output/result.json \
  --final-out /app/output/intro_and_related_work.md \
  --report /app/work/audit_report.json

python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

`--final-out` 和 `--report` 可省略；主结果始终在 `result.json`。审稿失败时不会删除或截断已有 Markdown 终稿。正式流程无需手工生成或搬运中间矩阵/追溯 JSON。

## 严重度

| 类别 | 检查 | 行为 |
|---|---|---|
| `HARD_ERROR` | 未注册引用、明确未完成占位、case/output contract 或必要输入读取失败 | 审计 rc=1；有 `--final-out` 时仅旁路写 `.review.md`，原终稿保留 |
| `ADVISORY_WARN` | 套话、流水账、Gap/贡献缺失、缺边界/锚点、分类结构、过强措辞 | 审计 rc=0；正常保留/导出非空正文，并列出建议 |
| 独立终审 | `case_id`、必需字段、类型、枚举 | 通过/失败独立返回；其他高级约束给人工复核提示 |

自动通过只代表这些机械检查通过，不代表转述语义、科研结论或元数据已经外部验证。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python -B scripts/intro_rw_auditor.py --self-test
python -B scripts/verify_contract.py --self-test
```

自测只覆盖确定性逻辑，不替代真实材料核对、Agent 语义复核或正式评测。
