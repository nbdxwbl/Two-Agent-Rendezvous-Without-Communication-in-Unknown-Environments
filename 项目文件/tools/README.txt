# 预览，不删除
python -m tools.deduplicate_results

# 确认后删除重复文件夹并更新 CSV/JSON 索引
python -m tools.deduplicate_results --apply

# 手动删除文件夹后重建索引
python -m tools.deduplicate_results --verify

# 预览重复汇总表
python -m tools.deduplicate_results --summaries

# 确认后删除
python -m tools.deduplicate_results --summaries --apply