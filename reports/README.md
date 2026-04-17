# 研报生成与验收

本目录用于在财报处理结果之上自动生成港股研究报告，并完成验收与发布打包。

## 目录说明

- `generate_hk_research_report.py`
  基于两套处理结果自动完成主版本择优、正文生成、图表输出、DOCX/PDF 导出与摘要附表落盘。
- `validate_hk_research_report.py`
  对终稿、图表、附表和验收口径做交叉检查，包括正文与指标源码逻辑的一致性检查。
- `package_hk_release.py`
  将“研报初稿”目录整理成更干净的“研报发布版”交付包。

## 输入前提

运行前需要先准备好同一数据根目录下的两套结果：

- `<data_root>/参考上一季度/指标结果汇总.xlsx`
- `<data_root>/参考上一季度/港股个股.xlsx`
- `<data_root>/均分/指标结果汇总.xlsx`
- `<data_root>/均分/港股个股.xlsx`

默认的数据根目录是本地研究目录，但脚本都支持通过命令行参数切换到任意目录。

## 推荐流程

1. 生成初稿、图表和附表：

```bash
python reports/generate_hk_research_report.py \
  --data-root /path/to/data_root \
  --output-root /path/to/data_root/研报初稿
```

2. 验收初稿：

```bash
python reports/validate_hk_research_report.py \
  --output-root /path/to/data_root/研报初稿
```

3. 打包发布版：

```bash
python reports/package_hk_release.py \
  --source-dir /path/to/data_root/研报初稿 \
  --target-dir /path/to/data_root/研报发布版
```

## 口径说明

- 正文中的效率指标默认均使用 TTM 口径：
  - `TTM ROE`
  - `TTM销售净利率`
  - `TTM总资产周转率`
- “量价拆分”特指 `TTM销售净利率 + TTM总资产周转率` 的组合变化。
- 主版本从 `参考上一季度` 与 `均分` 两套结果中择优，另一版本仅作为校验与反证。

## 环境说明

- Python 依赖安装见根目录 [requirements.txt](../requirements.txt)
- DOCX/PDF 导出依赖本机安装：
  - `pandoc`
  - `xelatex`

## 版本控制建议

- `reports/generated/` 为本地示例输出目录，默认不纳入 Git。
- 研究产物建议继续保存在外部数据目录，不直接提交到仓库。
