# Writing-09 V5：方法与实验章节写作及溯源审计

零第三方依赖的科研 Methods/Experiments 写作辅助与确定性审计 Skill。以 V3 的精确事实溯源、计划/实测分离和 SI `Fraction` 等价为主体，保留 V4 的表文双向核查、良性结构编号豁免和自适应交付路径，并加入直接审计、多设置 variation 和严格硬错误分类。

## 核心接口

```bash
# 可选：显式公开事实账本
python3 -B scripts/methods_extractor_auditor.py extract \
  --input-dir /input --out-json /app/work/extracted_facts.json \
  --out-table /app/work/param_table.md

# 核心：直接读取任意工程，审实际终稿并同时验 result.json
python3 -B scripts/methods_extractor_auditor.py audit \
  --input-dir /input --draft /app/output/methods_and_experiments.md \
  --case /input/case.json --result /app/output/result.json \
  --report /app/work/audit_report.json --out-table /app/work/param_table.md

# 可选独立复核；与上一步同给 case/result 时无需重复
python3 -B scripts/verify_contract.py /input/case.json /app/output/result.json
```

正常主流程在保存终稿后只有一个核心命令；`extract` 与独立 verifier 均可选。`audit --input-dir` 在内存抽取，无强制 facts 中间文件。`--facts` 仅向后兼容已有公开账本，和 `--input-dir` 二选一。

## 数据与判定模型

- 扫描 `.py/.yaml/.yml/.json/.toml/.ini/.cfg/.sh/.bash/.log/.out/.txt/.md/.csv/.tsv`，跳过常见环境/版本库目录；`case.json` 只用于契约，不当作实验事实。
- 事实包含 `raw_value`、`origin_stage`、`source=file:line`、精确 canonical `Fraction`、`comparison_class` 和尽可能推断的 `run_scope`。
- `conflicts[]` 只装可确定的同作用域数值矛盾；`variations[]` 保留多 run/sweep/结果宽表差异；`equivalent_units_no_conflict[]` 保存 SI 或精确数值等价。
- CSV/TSV 空单元格不会成为 `0`；脚本计算、复杂嵌套数组和隐含配置合并不会被假装解析成功。
- 六支柱、泄漏、缺失、套话和契约 review 是启发式警告；只有真实数值/无出处实验数/契约错误为 rc=1。操作/用法错误为 `INPUT_ERROR` rc=2。

`audit_report.json` 包含 `hard_errors`、`warnings`、`extraction`、`variations`、`pillar_coverage`、`table_vs_prose_conflicts`、`ungrounded_prose_numbers`、`leakage_warnings`、`author_clarification_questions` 和（提供 case/result 时）`contract`。

## 依赖、边界与复用

Python 3.9+ 标准库；无 pip、网络、数据库、私有 API 或用户代码执行。Agent 负责依据真实材料撰写最终答案、同步结构化字段和处理自由文本语义，脚本不自动生成“标准答案”。脚本审计 `.md/.tex` 与 JSON；不自行渲染 Office/PDF。

已知限制：文本抽取无法覆盖全部动态代码/别名/单位；`run_scope` 为保守推断，未识别作用域必须人工核对；契约器不解析 `$ref`，此类条目留在 review，不支持的自然语言约束须看原题。`rc=0` 不等于科学正确或正式评测成功。

## 验证

在 Skill 根目录可运行内置自测：

```bash
python3 -B scripts/methods_extractor_auditor.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

所有随附示例均为合成示意；自测仅覆盖确定性逻辑，不包含或替代正式案例与预制答案。
