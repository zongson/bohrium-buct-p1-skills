# Academic Language Polishing Skill（学术语言润色）

面向论文、摘要、基金与审稿回复的**可核验学术语言润色 Skill**：以最小编辑修语法与直译腔、统一术语语域，守住限定强度与数据引用。

## 依赖
- Python 3.9+（纯标准库，零第三方依赖，不联网）。
- 兼容 Harbor 路径（`/skills/weekly-skill`、`/input/case.json`、`/app/work`、`/app/output`）与本地目录。

## 目录结构
- `SKILL.md`：触发边界、三步工作流与五条防错铁律。
- `scripts/polish_helper.py`：不变量抽取与改后审计工具。
- `scripts/verify_contract.py`：Harbor 契约校验器。
- `references/field_checklist.md`：标签、限定强度与异常速查。
- `examples/minimal_example.md`：合成最小示例（非正式答案）。
- `README.md`：使用与复用说明。

## 三步用法
```bash
# 1. 润色前锁定不变量
python3 scripts/polish_helper.py extract-invariants --orig /input/<原稿或目录>

# 2. 润色落盘后执行审计
python3 scripts/polish_helper.py audit --orig /input/<原稿或目录> --result /app/output/result.json

# 3. 契约终检
python3 scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 自测
```bash
python3 -B scripts/polish_helper.py --help
python3 -B scripts/polish_helper.py --self-test
python3 -B scripts/verify_contract.py --self-test
```

## 边界与复用
- **触发边界**：仅限学术润色与校对；不用于纯事实问答或数据编造。
- **审计分级**：仅缺文件、JSON 非法或改稿为空返回 rc=1；差异与限定漂移一律 `ADVISORY`（rc=0）。
- **跨学科复用**：替换输入术语表与风格说明即可复用。
- **人工复核**：深层逻辑仍须结合 `change_records` 人工确认。

## 维护
- 全为 UTF-8 文本，无预制答案或隐藏测试集。
