# Literature Translation Skill — Streamline Dual-Core Edition (`vA`)

面向真实科研文献的可核验双语翻译 Skill，解决基础 Agent 在长文文献翻译中常见的**术语漂移、跨栏/跨页漏段、数字/引用/公式篡改、否定限定词丢失**与**双份输出耗尽上下文**问题。

## 核心能力与方法
1. **跨栏感知分段与自动术语挖掘 (`prepare`)**：支持 PDF（PyMuPDF 双栏块排序 + `pdfplumber`/`pypdf`/`pdftotext` 回退）、Markdown、TXT、XML/HTML、LaTeX 与 JSON；自动标记跨页续段、提取数字/单位/引用/图表/公式/否定限定锚点，并挖掘高频专业短语与 `Full Term (ABBR)` 术语候选。
2. **直连输出与一键双语渲染 (`audit --render-md`)**：Agent 只需高质量写一次 `/app/output/result.json`，脚本自动审计覆盖率、锚点保真、极性提示与术语一致性，并同步渲染可直接复核的 `/app/output/bilingual_translation.md`。
3. **严格两级严重度（不卡死）**：所有启发式检查均以 `ADVISORY`（退出码 `0`）输出；仅 JSON 语法错或空译文返回非零退出码。

## 依赖与运行方式
- 运行环境：Python 3.9+（纯标准库即可运行；PDF 解析自动调用已安装的 `fitz`/`pdfplumber`/`pypdf`/`pdftotext`）。
- 完整调用流程与防错规则见 [SKILL.md](SKILL.md)，最小合成示例见 [examples/minimal_example.md](examples/minimal_example.md)。
- 内置自检：`python3 -B scripts/trans_toolkit.py --self-test`、`python3 -B scripts/verify_contract.py --self-test`。

## 适用边界与限制
- 对纯扫描图片 PDF 或图片型公式/表格，脚本会输出无文本层告警并引导 Agent 标记 `[待人工确认]` 与 `status: partial/unverifiable`，不做臆测补译。
