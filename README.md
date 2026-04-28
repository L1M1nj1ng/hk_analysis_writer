# 港股季度标准化处理

本项目用于对港股个股财务数据进行季度标准化处理，并在标准化结果之上继续生成半年频中间表和研究指标。

当前仓库已经形成一条相对完整的处理链：

1. 原始 workbook 预处理
2. A股季度历史预处理与可支撑性检查
3. 原始数据标准化与特殊样本覆盖
4. 单季度缺失识别
5. 半年频整合与直通覆盖
6. 指标计算
7. 指数成分股同比
8. 交付层打包与双通道输出

整个项目当前围绕三类数据主线组织：

1. 流量数据
2. 存量数据
3. 季报直拆数据

其中，流量数据主线的核心思想不是直接用港股自身历史季度数据拆分，而是：

1. 用 A 股申万二级行业历史季度数据构造行业季度权重
2. 将行业权重映射到港股个股累计值数据
3. 按不同财年口径拆成单季度值

## 研究报告工作流

在季度标准化结果、半年频中间表和指标结果都准备好之后，仓库也支持继续自动生成研究报告终稿、验收报告和发布版交付包。

相关脚本位于：

- [`reports/generate_hk_research_report.py`](reports/generate_hk_research_report.py)
- [`reports/validate_hk_research_report.py`](reports/validate_hk_research_report.py)
- [`reports/package_hk_release.py`](reports/package_hk_release.py)
- [`reports/README.md`](reports/README.md)

如果需要在逻辑、图表和数据口径锁定之后再做终稿润色，仓库内还提供了一版面向中文券商研报的写作 skill：

- [`skills/research-material-logic-sanitizer/SKILL.md`](skills/research-material-logic-sanitizer/SKILL.md)
- [`skills/research-report-human-writing/SKILL.md`](skills/research-report-human-writing/SKILL.md)

其中，`research-material-logic-sanitizer` 用于把路演材料、会议纪要、录音转写等非标准材料先做逻辑筛选和表达降级；`research-report-human-writing` 用于在研究逻辑已经确认后做终稿语言润色。

推荐流程为：

1. 先准备好同一数据根目录下的两套结果：
   - `参考上一季度/指标结果汇总.xlsx`
   - `参考上一季度/港股个股.xlsx`
   - `均分/指标结果汇总.xlsx`
   - `均分/港股个股.xlsx`
2. 生成研报初稿、图表、附表、DOCX 与 PDF：

```bash
python reports/generate_hk_research_report.py \
  --data-root /path/to/data_root \
  --output-root /path/to/data_root/研报初稿
```

3. 对终稿执行验收：

```bash
python reports/validate_hk_research_report.py \
  --output-root /path/to/data_root/研报初稿
```

4. 打包发布版：

```bash
python reports/package_hk_release.py \
  --source-dir /path/to/data_root/研报初稿 \
  --target-dir /path/to/data_root/研报发布版
```

需要注意：

- 正文中的效率指标默认使用 `TTM` 口径。
- “量价拆分”特指 `TTM销售净利率` 与 `TTM总资产周转率` 的组合变化。
- DOCX/PDF 导出依赖本机安装 `pandoc` 与 `xelatex`。

## 仓库定位

这个仓库当前承担两个角色：

1. 作为港股季度标准化处理流程的代码仓库。
2. 作为后续每个季度可重复调用的分析模板。

因此 GitHub 侧的组织目标不是只“存代码”，而是同时做到：

- 首页说明清楚
- 运行依赖明确
- 数据文件不误入版本控制
- 结构方便后续季度复用

## 快速开始

如果你现在要正式跑一轮，推荐从配置文件开始：

1. 复制并修改 [`configs/project.example.json`](configs/project.example.json)
   `configs/project.local.json` 仅建议作为本地运行配置，不建议直接纳入版本控制。
2. 如果是第一次接入新的原始港股 workbook，先填写 `preprocess.raw_workbook`
3. 如果要运行 `flow`，再填写 `preprocess_a_share.flow_inputs`
4. 再填写三类后续输入路径：
   - 流量数据通用拆分输入
   - 存量数据 workbook 输入
   - 特殊代码季报直拆输入
5. 修改全局输出目录：
   - `globals.output_root`
6. 在仓库根目录运行：

```bash
python run_pipeline.py --config configs/project.local.json
```

如果你只是第一次接新底稿，建议先只跑预处理层：

```bash
python run_preprocess_raw_workbook.py --config configs/project.local.json --task raw_workbook
```

如果你暂时还没有特殊代码季报数据，也可以先只跑目前可用的链路：

```bash
python run_pipeline.py --config configs/project.local.json --sections flow,stock,override,missing_cases,derived,halfyear_override,indicators,index_indicators,postprocess
```

## 每季度主要修改什么

正常情况下，你每个季度主要只需要改：

1. `preprocess.tasks.raw_workbook.input_raw_workbook`
   最新原始港股 workbook
1. `flow.input_quarterly`
   A 股申万二级行业历史季度数据
2. `flow.input_cumulative`
   港股个股累计值数据，或 preprocess 输出的 `standard_workbook.xlsx`
3. `stock.input_stock`
   港股原始 workbook，或 preprocess 输出的 `standard_workbook.xlsx`
4. `direct_disclosure.input_cumulative`
   特殊代码单独披露数据，或 preprocess 输出的 `direct_disclosure_raw/` 下某个指标文件
5. `globals.output_root`
   当期输出目录

其中：

- `derived` 里需要再次读取原始存量 workbook 的任务，会默认继承 `stock.input_stock`
- `indicators` 里的年度投资指标也会默认继承 `stock.input_stock`
- `missing_cases` 用于记录 `flow` 中完全没拆出来、且 `CYT=1` 的公司
- `index_indicators` 用于计算 `HSI / HSTECH` 成分股的收入与归母净利润同比
- 所以如果不跑特殊代码分支，通常只需要改前 3 个输入路径和 1 个输出目录

## 双通道输出命名

当同一轮任务需要并行保留两套 fallback 结果时，建议在最终输出文件名上直接区分通道，而不是只依赖目录名。

当前推荐命名为：

- `港股个股_参考上一季度.xlsx`
- `指标结果汇总_参考上一季度.xlsx`
- `港股个股_均分.xlsx`
- `指标结果汇总_均分.xlsx`

这样做的好处是：

- 文件被单独拷出目录后，仍然能看出通道来源
- 发给别人时不容易混淆
- 后续对比时更容易定位是哪一套 fallback 规则

仓库里已经补了一个轻量后处理入口：

- [`run_finalize_outputs.py`](run_finalize_outputs.py)

它可以基于已有的 `港股个股.xlsx` 和 `指标结果汇总.xlsx`，直接生成带通道标签的副本。

而当前正式的交付层入口是：

- [`run_postprocess.py`](run_postprocess.py)
- [`run_index_yoy.py`](run_index_yoy.py)

它负责三类正式输出任务：

- 生成基础版 `港股个股.xlsx`
- 生成基础版 `指标结果汇总.xlsx`
- 在刷新基础版之后，再同步生成带通道标签的副本

## 恒指 / 恒科同比

仓库当前支持单独计算：

- 恒生指数（`HSI`）成分股的半年营业收入同比
- 恒生科技指数（`HSTECH`）成分股的半年营业收入同比
- 恒生指数（`HSI`）成分股的半年归母净利润同比
- 恒生科技指数（`HSTECH`）成分股的半年归母净利润同比

对应入口：

- [`run_index_yoy.py`](run_index_yoy.py)

当前规则是：

1. 先读取 `HSI` / `HSTECH` 成分股名单，并按需要剔除显式排除代码
2. 先检查名单中的代码是否都已进入半年频个股结果
3. 若存在缺失成分股：
   - 读取 `恒生指数成分股.xlsx` / `恒生科技指数成份股.xlsx`
   - 先做 `原始输入检查`
   - 再做 `路由检查`
     - 有效 `03-31 / 09-30` 季报披露的股票优先走 `direct`
     - 其余再按 `CYT` 走普通补处理
   - 先生成：
     - `指数缺失成分股_路由检查.xlsx`
     - `指数补处理_半年营业收入.xlsx`
     - `指数补处理_半年归母净利润.xlsx`
     - `指数专用_半年营业收入.xlsx`
     - `指数专用_半年归母净利润.xlsx`
4. 再对“指数专用半年频表”做最终匹配检查
5. 只有全部匹配通过后，才继续输出指数同比结果 workbook；否则只保留检查文件，不继续正式计算

指数同比本身沿用现有行业同比口径：

- 逐期做共同样本过滤
- 先汇总成分股
- 再计算同比
- 这意味着每个同比时点内部使用的是共同样本，但不同年份的同比时点样本池不必固定一致

## 首次接新底稿

当你拿到一份新的原始港股 workbook，但还没有把它整理进现有流程时，建议先只跑预处理层。

预处理层会做这些事情：

1. 将主财务 sheet 统一整理成标准主 workbook
2. 从 `表` sheet 补齐 `证券 / 一级行业 / 二级行业 / 风格`
3. 将 `证券代码` 统一改成 `代码`
4. 将报告期列统一标准化为 `YYYY-MM-DD`
5. 将 `阿里联想季度数据` 拆成可供后续季报直拆读取的原始输入文件

这一层不会：

- 执行 `flow`
- 执行 `stock`
- 执行 `direct_disclosure`
- 覆盖主流程结果
- 执行半年频整合或指标计算

对应入口：

- [`run_preprocess_raw_workbook.py`](run_preprocess_raw_workbook.py)

主要输出：

- `preprocess/standard_workbook.xlsx`
- `preprocess/direct_disclosure_raw/*.xlsx`

## A股输入检查

在真正执行 `flow` 之前，建议先对 A 股季度历史 workbook 跑一次单独预处理。

这一层会做两件事：

1. 只筛出当前 `flow` 真正需要的 3 张原料 sheet：
   - `营业收入`
   - `归母净利润`
   - `营业成本`
2. 按现有 `CYT=1/2/3/4` 的拆分依赖，检查这些 A 股季度历史是否足以支撑当前港股原始累计数据的拆分

这一层现在支持两种输入模式：

1. 直接读取已经按 `二级行业` 整理好的 A 股季度历史 workbook
2. 直接读取 3 份原始单指标 workbook：
   - `！【营业收入-单季+环比+累计+TTM】.xlsx`
   - `！【归母净利润-单季+环比+累计+TTM】.xlsx`
   - `！【营业成本-单季+环比+累计+TTM】.xlsx`

如果走原始单指标 workbook 模式，当前预处理模块会采用统一标准口径：

- 原始 `"无"` 先转为 `NaN`
- 过滤 `板块 == 北证`
- 个股清洗后按 `二级行业` 直接加总
- 不额外做 `.abs()`
- `归母净利润` 会自动修正已知的 `2023-12-31` 错位列名

这意味着后续 A 股行业序列的标准定义是：

**个股单季值经基础清洗后，按二级行业直接加总。**

如果 A 股范围不足，这一层不会额外生成说明表，而是直接在任务输出中指出：

- 哪些 `CYT` 不能完全拆
- 卡住的第一个港股原始累计报告期
- 缺失的 A 股日期
- 无法拆出的自然年季度范围
- 下一步可选解决办法

这一步当前默认只关注**后端时间范围**是否足以支撑本轮港股拆分。

- 如果 A 股起始年份晚于港股最早年份，前端历史缺口只作为背景事实记录
- 不会因为 1999 / 2000 这类历史前段缺口就阻塞当前任务
- 真正会被当成阻塞问题的是：A 股最新季度历史不足以支撑港股近期报告期拆分

对应入口：

- [`run_preprocess_ashare.py`](run_preprocess_ashare.py)

## 数据结构分层

在数据处理结构上，当前建议明确分成三条主线：

### 1. 流量数据

典型指标：

- 营业收入
- 归母净利润
- 营业成本

这类数据描述的是“一段时间内发生了多少”，通常输入是累计值，因此需要做季度拆分。

对于流量数据，当前还额外增加了一层“缺失识别”：

- 如果某家公司在单季度结果中季度列整行全空
- 且 `是否日历年 = 1`
- 就会被识别为可进入后续半年频直通覆盖的候选公司

这一步不会直接改写单季度结果，但会生成后续 `halfyear_override` 所需的缺失名单。

另外，流量主线当前还增加了一条“占位 0 保护”：

- 如果某个港股累计报告期列只是人工预拉出的未来时点
- 且它在当前 `CYT` 子样本里整列都是 `0` 占位
- 那么这列不会被当成有效累计值参与拆分

同样的保护也应用到：

- A 股行业权重列可用性判断
- 后端 fallback 触发判断
- 输出季度列生成

这条规则主要用于避免类似 `2026-12-31` 全局占位，或 `CYT=1` 下 `2026-06-30` 全 0 占位，被误拆成错误季度值。

### 2. 存量数据

典型指标：

- 股东权益(净资产)
- 资本开支

这类数据描述的是“某一时点有多少”或“以报告期时点披露的数据视图”，因此通常不是做累计拆分，而是做：

- 报告期到标准季度时点的映射
- 缺失季度的插值或补全

### 3. 季报直拆数据

典型情形：

- 公司自身披露了一季报 / 中报 / 三季报 / 年报
- 披露点已经足以直接通过累计差分重组自然年季度

这类任务不应继续依赖 A 股行业权重，而应优先使用公司自身披露数据做“直接重组”。

这三类任务的输入性质、计算逻辑和输出解释都不同，所以后续代码结构也应分开管理。

还需要强调一点：由于 A 股与港股样本池每轮都会受上市、退市和行业映射变化影响，历史版本与当前版本在重合年份的差异，不能简单等同于程序错误。重合时点对比更适合用来发现明显 bug 或口径漂移，而不是要求逐格高度一致。

## 当前流程概览

```mermaid
flowchart LR
    A["港股财务研究数据处理任务"] --> B{"处理层级"}
    B --> C["原始 workbook 预处理"]
    B --> C2["原始数据标准化"]
    B --> D["指标计算与分析"]

    C --> C1["标准主 workbook<br/>standard_workbook.xlsx"]
    C --> C3["季报直拆原始目录<br/>direct_disclosure_raw/"]
    C1 --> E{"数据类型判断"}
    E --> F["流量数据<br/>营业收入 / 归母净利润 / 营业成本"]
    E --> G["存量数据<br/>股东权益(净资产) / 资本开支"]
    C3 --> W["季报直拆数据<br/>披露完整季报的公司"]

    F --> H["输入1<br/>A股申万二级行业历史季度数据"]
    F --> I["输入2<br/>港股个股累计值数据"]
    H --> J["按二级行业构造季度权重"]
    I --> K["按个股所属二级行业匹配权重"]
    J --> K
    K --> L["按财年类型拆分累计值<br/>是否日历年 = 1 / 2 / 3 / 4"]
    L --> M["输出港股个股单季度结果<br/>Q1 / Q2 / Q3 / Q4"]
    M --> M2["缺失识别层<br/>记录 CYT=1 且单季度全空的公司"]

    G --> N["输入<br/>港股个股时点数据"]
    N --> O["按财年类型映射到标准季度时点<br/>是否日历年 = 1 / 2 / 3 / 4"]
    O --> P["对缺失季度做插值或保留报告期视图"]
    P --> Q["输出港股个股季度/报告期面板"]

    W --> X["输入<br/>公司自身完整披露点<br/>03-31 / 06-30 / 09-30 / 12-31"]
    X --> Y["按财年类型调用直拆规则<br/>当前已实现 CYT=3"]
    Y --> Z["直接差分重组自然年季度<br/>不使用行业权重"]
    Z --> AA["独立输出<br/>候选公司 / 重组结果 / 回加校验"]
    AA --> AB["后处理覆盖层<br/>特殊结果覆盖主流程结果"]

    M --> R["半年聚合<br/>H1 / H2"]
    M2 --> R2["半年频直通覆盖<br/>使用原始 06-30 / 12-31 补空"]
    R --> S["同比计算<br/>YoY"]
    R --> T["指标计算<br/>毛利率 / 销售净利率 / ROE / 总资产周转率 / TTM指标"]
    Q --> U["存量研究指标<br/>净资产 / 资本开支相关扩展"]
    AB -.产出最终修正季度表.-> R
    R2 --> S
    R2 --> T
    D --> V["年度投资指标<br/>资本开支 / 在建工程 / 投资代理值"]
    D --> R
    D --> U
```

当前仓库里已经工程化完成的是“流量数据处理”主线，并在其上补充了两个常驻补充层：

- `missing_cases`：在单季度结果阶段记录“完全没拆出来且 `CYT=1`”的公司
- `halfyear_override`：在半年频阶段直接使用原始 `06-30 / 12-31` 累计值补齐这些公司的 `H1 / H2`

这里还有两条和最近 debug 直接相关的常驻规则：

- `direct_disclosure` 只把“非空且非 0”的披露点当成有效季报节点，形式上存在但全 0 占位的 `03-31 / 09-30` 不会被纳入直拆
- `halfyear_override` 不会把原始 `06-30 / 12-31` 的 0 占位重新补回半年频

在此基础上，仓库也已经补充了半年聚合、同比、毛利率、销售净利率、ROE 和总资产周转率等指标计算模块；“存量数据处理”分支也已经完成净资产第一版模块化，并纳入了资本开支这类报告期映射型任务；另外还单独新增了“年度投资指标”分支，用于处理资本开支、在建工程及其组合代理值的年度同比分析。现在还额外预留了一条“季报直拆分支”，用于处理披露完整季报、可直接通过累计差分重组自然年季度的公司。最新新增的“原始 workbook 预处理层”则负责把新底稿先整理成标准主 workbook 和直拆原始目录，再交给后续各条主线使用。需要特别强调的是，季报直拆分支当前不会直接改写通用 `CYT=3` 主流程，而是先独立输出，再通过后处理覆盖层将特殊结果选择性覆盖回主样本。核心文件位于 `stock/stock_quarterly.py`，辅助 notebook 位于 `stock/notebooks/NetAssets.ipynb` 和 `stock/notebooks/Capex.ipynb`。

存量数据分支的当前输入前提、净资产补全口径和后续优化方向，已经整理在 `stock/README.md` 中。

## 输入

### 输入1：A股申万二级行业历史数据

作用：
用于构造申万二级行业层面的季度权重，是整个拆分流程的参考模板。

在当前代码中，这部分数据会被读取为历史季度数据表，并按 `二级行业` 组织，用于后续计算季度比例权重。

### 输入2：港股个股累计值数据

作用：
这是我们真正需要处理的目标数据。脚本会根据每只港股个股所属的 `二级行业`，匹配对应的行业季度权重，再将半年报或年报累计值拆分为单季度值。

## 流量数据处理逻辑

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

当前拆解逻辑还有一个重要口径：

- 如果某个季度因为缺历史权重、缺报告期或当前时点尚不可拆解而无法可靠生成，则保留为 `NaN`
- 不再默认将这类技术性缺失落成 `0`

这样下游在计算半年指标、同比和其他衍生指标时，才能区分“真实业务值为 0”和“当前不可用”。

## 流量数据输出

输出结果为港股个股层面的单季度数据表，当前主要包括：

- 单季营业收入
- 单季归母净利润
- 单季营业成本

输出文件通常包含以下字段：

- `代码`
- `二级行业`
- `是否日历年`
- 若干季度列，例如 `2024Q1`、`2024Q2`、`2024Q3`、`2024Q4`

## 指标计算

在基础季度数据之上，仓库里已经开始沉淀指标计算模块，当前位于 `indicators/` 目录。

### 半年聚合

`indicators/halfyear.py` 用于从单季流量数据生成 `H1 / H2` 视图。

当前口径为：

- `H1 = Q1 + Q2`，但仅在 `Q1` 和 `Q2` 都可用时计算
- `H2 = Q1 + Q2 + Q3 + Q4`，但仅在四个季度都可用时计算
- 任一必要季度缺失，则对应半年值保留 `NaN`

这一步不再使用简单裸加法，以避免上游技术性缺失被误汇总成正常半年值。

### 同比计算

`indicators/yoy.py` 用于计算半年同比。

当前口径为：

- 对每个当前期与上年同期，只保留两个时期都可用的共同样本
- 先按分组汇总，再计算同比
- 不再使用 `curr != 0` / `prev != 0` 这种以 `0` 代替缺失的过滤方式
- 不再对 `2025H1` 这类具体时点写死特殊规则

同比报表会根据输入里实际可用的元信息自动展开维度：

- 若已有 `一级行业`、`风格`，则会一并生成这些维度的结果
- 若当前基础数据只有 `二级行业`，则至少会生成 `总体` 与 `二级行业` 两部分

也就是说，未来某个时点是否可比，不再由“这是不是某个特殊半年”决定，而是由该期数据是否真正可用决定。

### 毛利率计算

`indicators/gross_margin.py` 用于计算半年毛利率和 TTM 毛利率。

当前口径为：

- 半年毛利率先按分组汇总半年营业收入和半年营业成本，再计算 `(收入 - 成本) / 收入`
- TTM 毛利率不再对两个半年度毛利率直接做平均
- TTM 毛利率改为先构造 TTM 收入和 TTM 成本，再按 `(TTM收入 - TTM成本) / TTM收入` 计算
- 仍然遵循共同可用样本原则，不再对某个具体时点写死例外规则

### 销售净利率计算

`indicators/net_margin.py` 用于计算半年销售净利率和 TTM 销售净利率。

当前口径为：

- 半年销售净利率先按分组汇总半年营业收入和半年归母净利润，再计算 `归母净利润 / 营业收入`
- TTM 销售净利率不再对两个半年度净利率直接做平均
- TTM 销售净利率改为先构造 TTM 归母净利润和 TTM 营业收入，再按 `TTM归母净利润 / TTM营业收入` 计算
- 在计算前先按 `代码` 对齐收入表和利润表，降低对原始行顺序完全一致的依赖

### ROE 计算

`indicators/roe.py` 用于计算半年 ROE 和 TTM ROE。

当前口径为：

- 半年 ROE 先按分组汇总半年归母净利润和半年净资产，再计算 `归母净利润 / 净资产`
- TTM ROE 不再对两个半年度 ROE 直接做平均
- `H1` 的 TTM 净利润按 `当期H1 + 上年H2 - 上年H1` 构造
- `H2` 的 TTM 净利润按当年 `H2` 累计值直接使用
- TTM ROE 的分母使用期初期末平均净资产，即 `TTM净利润 / ((期初净资产 + 期末净资产) / 2)`
- 在计算前先按 `代码` 对齐净利润表和净资产表，减少对原始行顺序的依赖

### 总资产周转率计算

`indicators/asset_turnover.py` 用于计算 TTM 总资产周转率，并支持从总资产原始 sheet 直接生成半年总资产视图。

当前口径为：

- 半年总资产先从原始 `总资产` sheet 中提取 `06-30 -> H1`、`12-31 -> H2`
- `H1` 的 TTM 收入按 `当期H1 + 上年H2 - 上年H1` 构造
- `H2` 的 TTM 收入按当年 `H2` 累计值直接使用
- 分母使用期初期末平均总资产，即 `TTM收入 / ((期初总资产 + 期末总资产) / 2)`
- 在计算前先按 `代码` 对齐收入表和总资产表
- 总体和分组维度统一按“先汇总，再计算比率”的口径处理

### 年度投资指标

`indicators/investment.py` 用于生成年度资本开支、年末在建工程、年度投资代理值及其同比报表。

当前口径为：

- 年度资本开支沿用当前数据条件下的简化口径，取 `Q4` 作为该年资本开支值
- 年末在建工程直接取每年 `12-31` 时点值
- 年度投资代理值定义为 `年度资本开支 + 年末在建工程`
- 该分支不强行按标准 TTM 指标解释，而是作为年度投资相关代理指标管理
- 同比计算统一要求 `prev` 非 0 且 `curr / prev` 都非缺失，允许 `curr` 为 0
- 对明显低覆盖的年份自动整体置空，默认规则为“年度非零样本数小于 10”

当前这条分支会并行输出：

- 年度资本开支
- 年末在建工程
- 年度投资代理值
- 三者各自的年度同比报表

## 当前运行方式

当前推荐的主入口已经不是 notebook，而是统一配置 + 标准脚本。

核心入口包括：

- [`run_pipeline.py`](run_pipeline.py)
- [`run_quarterly.py`](run_quarterly.py)
- [`run_stock_quarterly.py`](run_stock_quarterly.py)
- [`run_direct_disclosure.py`](run_direct_disclosure.py)
- [`run_direct_override.py`](run_direct_override.py)
- [`run_missing_cases.py`](run_missing_cases.py)
- [`run_derived.py`](run_derived.py)
- [`run_halfyear_override.py`](run_halfyear_override.py)
- [`run_indicators.py`](run_indicators.py)
- [`run_postprocess.py`](run_postprocess.py)
- [`run_indicator_packaging.py`](run_indicator_packaging.py)
- [`run_finalize_outputs.py`](run_finalize_outputs.py)

推荐后续每个季度都优先使用统一 JSON 配置：

- `globals`：统一输出根目录
- `flow`：流量数据通用拆分
- `stock`：存量数据处理
- `direct_disclosure`：特殊代码季报直拆
- `override`：直拆结果覆盖回主流程结果
- `missing_cases`：识别 `CYT=1` 且单季度整行全空的公司
- `derived`：季度结果生成半年频中间表
- `halfyear_override`：对 `missing_cases` 中的公司补半年频
- `indicators`：同比、利润率、ROE、周转率和年度投资指标
- `index_indicators`：恒指/恒科成分股同比（带硬门槛匹配检查）
- `postprocess`：生成 `港股个股.xlsx`、`指标结果汇总.xlsx` 及带标签副本

配置模板见：

- [`configs/project.example.json`](configs/project.example.json)

### 单任务运行示例

如果你只想单独跑某一步，可以直接指定 `--task`。

例如：

```bash
python run_quarterly.py --config configs/project.local.json --task income
python run_stock_quarterly.py --config configs/project.local.json --task net_assets
python run_direct_disclosure.py --config configs/project.local.json --task income
python run_direct_override.py --config configs/project.local.json --task income
python run_derived.py --config configs/project.local.json --task halfyear_income
python run_indicators.py --config configs/project.local.json --task gross_margin
```

下面这种旧式命令行也仍然保留，适合临时调试：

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

### 配置化运行方式

配置里可以只写相对输出路径，例如：

- `flow/单季营业收入.xlsx`
- `stock/净资产.xlsx`
- `direct/单季营业收入_direct.xlsx`
- `final/单季营业收入_final.xlsx`

运行时会自动在 `output_root` 下拼出完整路径。

如果希望按标准顺序一次运行配置中的多个模块，可以使用：

```bash
python run_pipeline.py --config configs/project.example.json
```

如果只想运行其中某一类模块，可以加：

```bash
python run_pipeline.py --config configs/project.example.json --sections stock
```

当前 `run_pipeline.py` 的标准 section 顺序已经扩展为：

1. `preprocess`
2. `preprocess_a_share`
3. `flow`
4. `stock`
5. `direct_disclosure`
6. `override`
7. `missing_cases`
8. `derived`
9. `halfyear_override`
10. `indicators`
11. `index_indicators`
12. `postprocess`

### 推荐季度工作流

建议以后每个季度都按下面的顺序执行：

1. 更新配置文件中的输入路径与 `globals.output_root`
2. 跑 `flow`，生成通用单季结果
3. 跑 `stock`，生成净资产和资本开支视图
4. 如果当期有特殊代码季报数据，再跑 `direct_disclosure` 和 `override`
5. 跑 `missing_cases`，记录 `CYT=1` 且单季度整行全空的公司
6. 跑 `derived`，生成半年频中间表
7. 跑 `halfyear_override`，补半年频空值
8. 跑 `indicators`，生成同比与比率指标
9. 跑 `index_indicators`，生成恒指/恒科同比，或在成分股缺失时输出匹配检查名单
10. 跑 `postprocess`，刷新 `港股个股.xlsx`、`指标结果汇总.xlsx` 及带标签副本
11. 抽样检查输出结果和覆盖审计表

对于包含季报直拆修正的指标，当前推荐的执行顺序是：

1. 运行 `run_quarterly.py`，生成主流程季度结果
2. 运行 `run_direct_disclosure.py`，生成特殊样本季度结果和回加校验表
3. 人工确认校验表通过
4. 运行 `run_direct_override.py`，生成最终修正季度结果和覆盖审计表
5. 运行 `run_missing_cases.py`，识别最终季度结果中仍然完全失效的 `CYT=1` 公司
6. 使用最终修正季度结果进入半年聚合
7. 运行 `run_halfyear_override.py`，补半年频空值
8. 运行 `run_indicators.py`，生成指标单表
9. 运行 `run_index_yoy.py`，生成指数同比结果或输出匹配检查
10. 运行 `run_postprocess.py`，刷新最终交付 workbook

如果你已经把路径都写进配置文件，当前更顺手的方式会变成：

1. 修改配置文件中的三个输入路径
2. 运行 `run_pipeline.py --config ...`
3. 检查输出、覆盖审计表和最终交付 workbook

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

为了让 GitHub 仓库更适合长期维护，推荐后续逐步演进为“流量处理”和“存量处理”并列的结构：

```text
hk_analysis/
├── README.md
├── requirements.txt
├── .gitignore
├── direct_disclosure/
│   ├── quarterly_from_reports.py
│   ├── override.py
│   └── README.md
├── flow/
│   ├── quarterly_split.py
│   ├── run_quarterly.py
│   └── notebooks/
├── stock/
│   ├── stock_quarterly.py
│   └── notebooks/
├── notebooks/
├── docs/
├── configs/
├── data/
└── output/
```

当前为了兼容已有入口，流量处理脚本仍保留在仓库根目录；后续再逐步迁移到更清晰的目录结构。

当前仓库中已经预留了 `stock/` 目录，作为存量数据处理分支的正式落点。

更详细的组织说明见 `docs/repo-organization.md` 和 `docs/data-processing-structure.md`。

## 后续优化方向

后续我们会在此 README 基础上持续更新，重点包括：

1. 优化 [`quarterly_split.py`](quarterly_split.py) 的性能 warning，减少大表逐列插入带来的碎片化问题。
2. 继续压缩流量处理逻辑中不同财年口径的重复代码。
3. 继续扩展 [`direct_disclosure/`](direct_disclosure) ，把“披露完整季报公司”的识别、直拆和覆盖流程做得更通用。
4. 为季报直拆分支补充更稳的输入标准化，例如 `是否日历年` 的格式兼容和更清晰的候选规则说明。
5. 在合适时机补充数据质量检查和最小化测试。
6. 等主流程完全稳定后，再考虑将 notebook 和脚本迁移到更清晰的分层目录中。

## 下一步可执行 Plan

如果按“低风险、高收益”的顺序往下做，我建议下一阶段按下面推进：

1. 优化主拆分性能  
   目标：处理 [`quarterly_split.py`](quarterly_split.py) 当前的 `PerformanceWarning`，让全链路运行更安静也更稳。

2. 季报直拆规则扩展  
   目标：保持当前 `CYT=3` 已落地的前提下，把“候选识别”和“已实现规则”更明确地区分开，并为未来 `CYT=2/4` 预留接口。

3. 覆盖层增强  
   目标：在当前覆盖审计表基础上，补充更清晰的统计汇总，例如每只股票覆盖了多少个季度、覆盖前后差异的量级。

4. 基础测试补齐  
   目标：至少补三类最小测试：
   - 流量拆分 smoke test
   - `CYT=3` 季报直拆差分测试
   - 覆盖层“非空覆盖 / 空值保留”测试

5. 配置与目录整理  
   目标：在功能稳定后，把运行入口进一步整理成更清晰的分层结构，并减少根目录脚本数量。
