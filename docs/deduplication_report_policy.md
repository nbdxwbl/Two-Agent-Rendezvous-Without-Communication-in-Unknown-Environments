# 去重报告文件策略（v1.3.1）

- 普通预览 `python -m tools.deduplicate_results`：只在终端显示，不生成报告文件。
- 需要保存预览时，显式使用 `--report <路径>`。
- `--apply` 确实完成删除或清理索引后：生成 `deduplication_report.csv`。
- 默认报告使用固定文件名；下一次成功清理覆盖上一份，不再生成带时间戳的文件。
- 没有可清理内容、用户取消或仅执行 `--verify`：不生成默认报告。

旧版本留下的 `deduplication_report_YYYYMMDD_HHMMSS.csv` 不会由新版本自动删除。确认不再需要后，可在 PowerShell 的项目根目录执行：

```powershell
Get-ChildItem .\results\experiments -File -Filter 'deduplication_report_????????_??????.csv' | Remove-Item
```

该命令只匹配结果根目录中旧版自动生成的带时间戳报告，不会删除实验 Run 文件夹或新的 `deduplication_report.csv`。
