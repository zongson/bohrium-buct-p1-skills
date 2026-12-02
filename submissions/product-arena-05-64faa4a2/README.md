# Methods & Experiments Writing Skill

面向论文「方法与实验」写作的极简 Skill：抽事实，对齐正文与表，标缺口与冲突。

## 依赖与边界
- **零依赖**：Python 3.9+ 标准库。
- **格式**：`.py/.yaml/.yml/.json/.toml/.ini/.log/.txt/.md/.sh`（排除 `case.json`/`task.md`）。
- **原则**：禁脑补，缺口标 `[待作者确认]`。

## 目录（6 文件）
- `SKILL.md`：总控与铁律。
- `scripts/methods_helper.py`：抽取与对账。
- `scripts/verify_contract.py`：契约终检。
- `references/field_checklist.md`：六要素清单。
- `examples/minimal_example.md`：合成示例。
- `README.md`：用法与自检。

## 三步用法
```bash
# 1. 抽取事实
python3 -B /skills/weekly-skill/scripts/methods_helper.py extract-facts --input /input --out /app/work/facts.json

# 2. 按 SKILL.md 写稿并输出 /app/output/result.json
# 3. 对账与终检
python3 -B /skills/weekly-skill/scripts/methods_helper.py audit --facts /app/work/facts.json --result /app/output/result.json --draft /app/output/methods_and_experiments.md
python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
```

## 容错
- 跨文件冲突写入 `facts.json`。
- `audit` 仅缺件/坏 JSON/空稿 `rc=1`；其余 `ADVISORY`（`rc=0`）。

## 自检
```bash
python -B scripts/methods_helper.py --help
python -B scripts/methods_helper.py --self-test
python -B scripts/verify_contract.py --self-test
```

## 复用
- 用于投稿自查、SI 对账与复现核查；扩展键名改 `PK`。
