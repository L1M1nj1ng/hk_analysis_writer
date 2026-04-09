# 存量数据 Notebook

本目录用于放置存量数据相关的辅助 notebook。

当前已纳入：

- `NetAssets.ipynb`：`股东权益(净资产)` 的辅助检查 notebook
- `Capex.ipynb`：`资本开支` 的辅助检查 notebook

这些 notebook 的定位是：

- 手动调整输入输出参数
- 快速查看季度化结果
- 做轻量抽样检查

核心计算逻辑应优先放在 `stock/stock_quarterly.py` 中维护，而不是继续堆积在 notebook cell 里。
