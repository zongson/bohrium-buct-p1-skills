# Writing-13 V5：LaTeX 写作配方、诊断与审计边界

## 1. 抗溢出表格

```latex
\begin{table}[htbp]
  \centering
  \caption{Summary of matched-budget results.}\label{tab:results}
  \small\setlength{\tabcolsep}{4pt}
  \begin{tabularx}{\linewidth}{l X c c}
    \toprule
    Method & Configuration & Accuracy (\%) & Latency (ms) \\
    \midrule
    Baseline & Default schedule & 88.4 $\pm$ 0.3 & 14.2 \\
    Proposed & Matched budget & \textbf{91.2 $\pm$ 0.2} & 13.8 \\
    \bottomrule
  \end{tabularx}
\end{table}
```

优先 `booktabs + tabularx/longtable`，使用合理的 X/p 列宽、短表头、拆表/续表和局部列间距调整。不要把 `\resizebox{\linewidth}{!}{...}` 当通用修复；整体缩小会造成不可读小字。修改后务必复看 Overfull 和 PNG。

## 2. 数学、单位与中文导言区

- 使用 `amsmath` 的 `align/split/cases`，避免 `eqnarray` 和裸 `$$...$$`；长公式先分行。
- 使用 `siunitx` 或 `\mathrm{...}` 表示单位，不把单位写成数学斜体单词。

```latex
% !TEX program = xelatex
\documentclass[UTF8]{ctexart}
\usepackage{amsmath,amssymb,graphicx,booktabs,tabularx,siunitx}
\usepackage{hyperref}
\usepackage{cleveref}
% 显式字体只能从 probe 已确认可用的 family 中选择。
```

不要在 XeLaTeX/LuaLaTeX 的 `ctex/xeCJK/fontspec` 组合中加载 `inputenc`。若日志为过旧 `expl3/fontspec`，优先更新支持包并刷新格式文件，而非换合法模板。

## 3. 引用与宏包卫生

- `\label` 放在 `\caption` 后；`cleveref` 放在 `hyperref` 后。
- `.bib` 或 `\bibitem` 键必须与 `\cite` 精确匹配；跨外部 `xr` 关系无法静态确证时保留 warning 并最终构建验证。
- 主文件自动发现只辅助定位；多个强候选时使用 `% !TEX root` 或显式 `--tex`。

## 4. 根因而非级联

| 证据 | 分类与处理 |
|---|---|
| `file.tex:42: Undefined control sequence` | 根因；定位文件/行并修复宏或包。Windows 盘符路径须完整保留。 |
| `Package fontspec Error: The font ... cannot be found` | 真正缺字体；从 probe 已安装 family 中选择替代。 |
| `Support package 'expl3' too old` / `fontspec too old` | 发行版根因；先更新包/格式，勿误导为换字体。 |
| `Missing character: There is no ...` | 阻断构建；检查字体与 PDF，不能因 PDF 存在而忽略。 |
| `Emergency stop` / `Fatal error` | 常为级联；优先处理更早根因。 |
| `Overfull \\hbox` | 独立版式风险；重排宽度、断行并视觉复核。 |
| `Citation/Reference ... undefined` | 第一遍可触发 rerun；末遍仍存在则阻断。 |

根因字段、`cascade_errors` 和 `blocking_reasons` 分开。日志截断文件名时保留 raw 值，不虚构精确映射。

## 5. 真正收敛与成功

构建须同时满足：PDF 创建、末遍 TeX rc=0、文献后端 rc=0、无根因错误、aux/bbl/toc/out 哈希稳定、无 rerun、无未定义引用/引文、无缺字、无超时。确定性 fatal 根因可在一遍后停止；正常 BibTeX/Biber 与多遍闭环不能省略。

## 6. PDF 审计语义

- `pdffonts`：未嵌入字体与 Type 3 是独立风险。
- `pdftotext -bbox-layout`：越界词框有价值，但完全离页文字可能被 Poppler 省略；零越界不证明无裁切。
- `pdftoppm`：检查 rc，使用全新临时目录并校验 PNG；旧图不能补成功。
- 无工具为 `partial/*_unavailable`，渲染失败为 `failed/render_failed`。
- 构建成功与 PDF 技术审计通过仍是不同结论，最后必须人工/Agent 视觉与语义复核。
