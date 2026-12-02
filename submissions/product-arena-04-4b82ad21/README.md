# Introduction & Related Work Writer Skill

面向「引言与相关工作」的轻量 Skill：**立得住**、**分得清**、**说得实**、**对得上**。

## 环境与范围
- **零依赖**：Python 3.10+ 标准库，无需外网。
- **范围**：跨学科通用，支持中/英文双语。
- **格式**：输入 `.bib`/`.json`/`.md`/`.txt`/`.tex`；引用 `\cite{}`、`[1]`、`(Author, YYYY)`、`（作者，YYYY）`。

## 目录
```text
.
├── SKILL.md                       # 三步流与五条铁律
├── README.md                      # 说明、边界与复用
├── references/field_checklist.md  # 四要素与异常速查
├── examples/minimal_example.md    # 合成示例（非答案）
└── scripts/
    ├── intro_helper.py            # inventory 与 audit
    └── verify_contract.py         # 契约校验器
```

## 三步用法
1. **盘点**：
   ```bash
   python3 -B /skills/weekly-skill/scripts/intro_helper.py inventory --input /input --out /app/work/inventory.json
   ```
2. **落盘**：生成 `/app/output/introduction_and_related_work.md` 与 `/app/output/result.json`（含 `case_id`、`output_contract` 与不确定性）。
3. **终检**：
   ```bash
   python3 -B /skills/weekly-skill/scripts/intro_helper.py audit --inventory /app/work/inventory.json --result /app/output/result.json --draft /app/output/introduction_and_related_work.md
   python3 -B /skills/weekly-skill/scripts/verify_contract.py /input/case.json /app/output/result.json
   ```

## 自检
```bash
python -B scripts/intro_helper.py --help
python -B scripts/intro_helper.py --self-test
python -B scripts/verify_contract.py --self-test
```

## 边界与复用
- `audit` 仅对缺文件、非法 JSON 或空正文返回 `rc=1`；其余返回 `ADVISORY`（`rc=0`）。
- 不解析扫描 PDF、不联网补文献；缺口须标人工确认项。
- 与案例解耦，可复用于投稿重写与审稿核对。
