# 港股季度拆分分析

本项目用于将港股个股的累计值数据拆分为单季度数据。

当前流程的核心思想不是直接使用港股自身的历史季度数据进行拆分，而是：

1. 使用 A 股申万二级行业历史季度数据构造行业季度权重。
2. 将行业季度权重映射到港股个股累计值数据。
3. 按不同财年口径将港股累计值拆分为单季度值。

## 仓库定位

这个仓库当前承担两个角色：

1. 作为港股季度拆分流程的代码仓库。
2. 作为后续每个季度可重复调用的分析模板。

因此 GitHub 侧的组织目标不是只“存代码”，而是同时做到：

- 首页说明清楚
- 运行依赖明确
- 数据文件不误入版本控制
- 结构方便后续季度复用

## 当前流程概览

```mermaid
flowchart LR
    A["输入1<br/>A股申万二级行业历史季度数据"] --> B["按二级行业构造季度权重"]
    C["输入2<br/>港股个股累计值数据"] --> D["按个股所属二级行业匹配权重"]
    B --> D
    D --> E["按财年类型拆分累计值<br/>是否日历年 = 1 / 2 / 3 / 4"]
    E --> F["输出港股个股单季度结果"]
```

## 输入

### 输入1：A股申万二级行业历史数据

作用：
用于构造申万二级行业层面的季度权重，是整个拆分流程的参考模板。

在当前代码中，这部分数据会被读取为历史季度数据表，并按 `二级行业` 组织，用于后续计算季度比例权重。

### 输入2：港股个股累计值数据

作用：
这是我们真正需要处理的目标数据。脚本会根据每只港股个股所属的 `二级行业`，匹配对应的行业季度权重，再将半年报或年报累计值拆分为单季度值。

## 处理逻辑

当前核心逻辑位于 `quarterly_split.py`，命令行入口位于 `run_quarterly.py`。

其中：

- `calculate_quarterly_split()`：负责计算，不直接写文件
- `write_quarterly_split_output()`：负责输出 Excel
- `run_quarterly.py`：负责命令行参数解析与标准化运行

整体处理过程可分为以下几步：

1. 读取 A 股申万二级行业历史季度数据。
2. 标准化日期列名，便于统一识别报告期。
3. 基于行业历史季度值构造季度拆分权重。
4. 读取港股个股累计值数据。
5. 根据港股个股所属的 `二级行业` 合并行业权重。
6. 按 `是否日历年` 的不同取值分别处理不同财年口径。
7. 将累计值拆分为对应的单季度值。
8. 合并结果并导出为 Excel。

## 输出

输出结果为港股个股层面的单季度数据表，当前主要包括：

- 单季营业收入
- 单季归母净利润
- 单季营业成本

输出文件通常包含以下字段：

- `代码`
- `二级行业`
- `是否日历年`
- 若干季度列，例如 `2024Q1`、`2024Q2`、`2024Q3`、`2024Q4`

## 当前运行方式

当前仓库现在已经支持两种运行方式：

1. 标准脚本入口 `run_quarterly.py`
2. notebook 辅助入口

### 推荐方式：标准脚本入口

推荐后续每个季度都优先使用 `run_quarterly.py`，因为它比 notebook 更稳定、更适合复用。

示例：

```bash
python run_quarterly.py \
  --input-quarterly "/path/to/季节性计算2025中报.xlsx" \
  --input-cumulative "/path/to/港股累计值数据.xlsx" \
  --sheet-name "营业收入" \
  --output-path "/path/to/单季营业收入.xlsx"
```

如果不想给输出文件名附加时间戳，可以加：

```bash
python run_quarterly.py \
  --input-quarterly "/path/to/季节性计算2025中报.xlsx" \
  --input-cumulative "/path/to/港股累计值数据.xlsx" \
  --sheet-name "归母净利润" \
  --output-path "/path/to/单季归母净利润.xlsx" \
  --no-timestamp
```

营业成本同样可以直接通过 `sheet_name` 接入统一流程：

```bash
python run_quarterly.py \
  --input-quarterly "/path/to/季节性计算2025中报.xlsx" \
  --input-cumulative "/path/to/港股累计值数据.xlsx" \
  --sheet-name "营业成本" \
  --output-path "/path/to/单季营业成本.xlsx"
```

可选参数：

- `--start-year`：手动指定起始年份
- `--end-year`：手动指定结束年份
- `--no-timestamp`：不在输出文件名后追加时间戳

### 推荐季度工作流

建议以后每个季度都按下面的顺序执行：

1. 准备最新的 A 股申万二级行业历史季度数据。
2. 准备最新的港股个股累计值数据。
3. 运行 `run_quarterly.py` 生成三个指标的结果：
   `营业收入`、`归母净利润`、`营业成本`
4. 抽样检查输出结果。
5. 如有需要，再用 notebook 做辅助分析或展示。

### notebook 方式

当前仓库中保留了三个 notebook，主要用于结果检查和临时分析：

- `Income.ipynb`：处理营业收入
- `Return.ipynb`：处理归母净利润
- `Cost.ipynb`：处理营业成本

三个 notebook 目前都已经整理成统一的辅助检查模板，会调用 `quarterly_split.py` 中的核心分层函数，并通过手动修改配置项指定：

- 输入1路径
- 输入2路径
- `sheet_name`
- 输出路径
- 年份范围
- 是否附加时间戳

notebook 当前的设计目标是：

- 结构尽量轻量
- 不保留历史运行输出
- 只承担检查和临时分析职责

## notebook 是否保留

当前建议是：保留，但降级为辅助工具。

保留 notebook 的原因：

- 方便快速查看结果
- 方便做临时分析
- 方便人工抽样检查

不再把 notebook 作为主入口的原因：

- 依赖手动修改参数，容易出错
- 不适合季度复用
- 不如标准脚本易于沉淀和维护

因此，当前推荐策略是：

- 主流程使用 `run_quarterly.py`
- notebook 只用于检查和补充分析

## 环境依赖

当前项目的最小 Python 依赖已整理在 `requirements.txt` 中，可作为后续标准化运行环境的基础：

```bash
pip install -r requirements.txt
```

## 推荐仓库结构

为了让 GitHub 仓库更适合长期维护，推荐后续逐步演进为如下结构：

```text
hk_analysis/
├── README.md
├── requirements.txt
├── .gitignore
├── quarterly_split.py
├── run_quarterly.py
├── notebooks/
├── docs/
├── configs/
├── data/
└── output/
```

更详细的组织说明见 `docs/repo-organization.md`。

## 后续优化方向

后续我们会在此 README 基础上持续更新，重点包括：

1. 增加统一配置文件，减少命令行参数输入成本。
2. 继续压缩 `quarterly_split.py` 中不同财年口径的重复逻辑。
3. 在合适时机补充数据质量检查和最小化测试。
4. 等主流程完全稳定后，再考虑将 notebook 迁移到 `notebooks/` 目录。
5. 继续完善 GitHub 仓库结构和使用说明。
