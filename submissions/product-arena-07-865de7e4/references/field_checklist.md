# Writing-13 V5：LaTeX 交付边界核对卡

## A. 真实输入与可编辑源码

- 读取 `case.json/task.md/input` 全部材料；公式、数值、单位和参考文献必须回溯真实来源。
- 最终保留 `.tex/.bib` 与本地图片/模板资源；不能只交 PDF/PNG。
- 自动发现的主文件必须核对；有歧义时显式 `--tex`，不要按字典序猜。

## B. 静态与构建独立判定

- 静态 `error` 仅用于确证硬错误；未决引用可为 warning，但最终 build 仍阻断。
- `pdf_created=true`、辅助文件哈希稳定或 CLI rc=0 单独都不能证明成功。
- 核对 `last_tex_returncode`、文献后端 rc、`root_cause_errors`、`undefined_references/citations`、`missing_characters_count`、超时与 rerun。
- 状态必须是构建结果与 `pdf_audit` 两组字段；失败 PDF/PNG 只能取证。

## C. 字体、版式与预览

- 运行 `pdffonts`，核对未嵌入与 Type 3；支持包过旧时先更新发行版，不能把所有缺字都归因于字体选择。
- 查看 `max_overfull_pt/overfull_locations`，同时注意日志行号不保证精确映射。
- 阅读 bbox 结果：越界词框是确定性告警；`bbox=0` 不排除 Poppler 省略完全离页文字。
- 预览必须是本次新生成且通过 PNG 签名/IHDR/正尺寸检查。工具缺失为 partial，渲染 rc 非零为 failed。
- **Agent 必须看图**：宽表/公式裁切、中文缺字、空白页、异常小字和 `[?]/??`；PNG 技术可用不等于视觉合格。

## D. 交付与降级

- 无编译器、无 Poppler、渲染失败都要保留结构化非成功状态，不编环境状态。
- `result.json` 填写诚实的 `status/sources/uncertainty/change_records/build_provenance`。
- 最后运行 `verify_contract.py /input/case.json /app/output/result.json`，并对照原契约做人工复核。
