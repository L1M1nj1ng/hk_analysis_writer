# 仓库组织建议

本文档用于说明当前仓库在 GitHub 上的展示方式，以及后续适合演进的目录结构。

## 当前状态

当前仓库已经具备最小可用结构：

- `README.md`：项目说明与流程概览
- `quarterly_split.py`：当前流量数据核心拆分逻辑
- `run_quarterly.py`：当前流量数据标准脚本入口
- `Income.ipynb`：营业收入 notebook 入口
- `Return.ipynb`：归母净利润 notebook 入口
- `Cost.ipynb`：营业成本 notebook 入口
- `sync.sh`：本地 Git 同步脚本
- `.gitignore`：忽略本地数据和缓存文件
- `reports/`：研究报告生成、验收与发布打包脚本

这种结构适合早期验证，但在 GitHub 上会有两个明显限制：

1. 根目录承担了脚本、notebook、说明文档三种角色，可读性一般。
2. 流量数据与存量数据尚未在结构层面明确分开。

## 推荐目标结构

在当前主逻辑稳定后，推荐逐步整理为以下结构：

```text
hk_analysis/
├── README.md
├── requirements.txt
├── .gitignore
├── reports/
│   ├── README.md
│   ├── generate_hk_research_report.py
│   ├── validate_hk_research_report.py
│   └── package_hk_release.py
├── flow/
│   ├── quarterly_split.py
│   ├── run_quarterly.py
│   └── notebooks/
│       ├── Income.ipynb
│       ├── Return.ipynb
│       └── Cost.ipynb
├── stock/
│   ├── stock_quarterly.py
│   └── notebooks/
├── docs/
│   ├── repo-organization.md
│   └── data-processing-structure.md
├── configs/
│   └── example.yaml
├── data/
│   ├── raw/
│   └── processed/
└── output/
```

当前仓库已经开始预留 `stock/` 分支结构，用于承接净资产等存量数据任务。
同时，`reports/` 目录已经作为研究产出层存在，用于把处理后的财报数据继续组织成正式研报风格终稿。

## 迁移顺序建议

为了避免打断当前工作，建议按下面顺序推进：

1. 先完善 `README.md`、`.gitignore`、`requirements.txt` 等门面文件。
2. 为 `reports/` 补齐 README、命令行入口和发布打包说明。
3. 先在逻辑上区分流量处理与存量处理。
4. 再新增或沉淀存量处理模块。
5. 等 notebook 和核心脚本都稳定后，再把 notebook 迁入分层目录。
6. 最后引入 `configs/`、`data/`、`output/` 等标准目录。

## GitHub 展示层建议

为了让 GitHub 仓库更适合作为长期项目入口，推荐逐步补齐：

- 更完整的 README 使用说明
- 环境依赖文件
- 研究报告流程说明
- LICENSE
- 示例配置文件
- 基础测试或 smoke test

其中 `LICENSE` 需要根据你希望的开放方式单独决定，因此目前未自动添加。
