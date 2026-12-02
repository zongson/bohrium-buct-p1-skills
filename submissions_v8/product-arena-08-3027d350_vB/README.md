# Scientific PDF Structural Reconstructor (`vB`)

面向复杂版面科研 PDF 的确定性结构重建 Skill，主打 **XY-Cut 递归版面切分、跨页续表合并与逐行溯源、跨栏断句缝合、章节树与公式/参考文献解析**。

## 架构组件

- `scripts/layout_engine.py`：XY-Cut 递归阅读序引擎、三线表与跨页续表合并、上下标/公式保真、章节树与参考文献抽取，输出 `structure_index.json` 与 `clean_document.md`。
- `scripts/post_audit.py`：基于 `structure_index.json` 的锚点越界、表/公式覆盖与异常披露复核（全部启发式检查仅输出 `ADVISORY`，退出码 `0`）。
- `scripts/verify_contract.py`：官方 `output_contract` 与 `case_id` 递归校验。
- `references/reconstruction_guide.md` 与 `examples/minimal_example.md`：映射说明与合成调用示例。

## 依赖与自测

- Python 3.10+（核心零硬依赖），按 `pymupdf/fitz → pdfplumber → pypdf/PyPDF2 → pdftotext` 降级。
- 自测：`python3 -B scripts/layout_engine.py --self-test`、`python3 -B scripts/post_audit.py --self-test`。
