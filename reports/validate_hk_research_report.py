from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


OUTPUT_ROOT_DEFAULT = Path("/Users/administrator/Documents/博士后/研究所/20260414/研报初稿")
REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Issue:
    level: str
    location: str
    issue_type: str
    original: str
    description: str
    suggestion: str
    owner: str = "Codex"
    status: str = "open"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _format_multiple(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}倍"


def _add_issue(issues: list[Issue], level: str, location: str, issue_type: str, original: str, description: str, suggestion: str) -> None:
    issues.append(
        Issue(
            level=level,
            location=location,
            issue_type=issue_type,
            original=original,
            description=description,
            suggestion=suggestion,
        )
    )


def _validate_metric_logic_consistency(md_text: str, issues: list[Issue]) -> None:
    required_global_phrases = [
        "正文中的效率指标默认均指TTM口径",
        "TTM ROE、TTM销售净利率和TTM总资产周转率",
        "量价拆分",
        "均特指TTM销售净利率与TTM总资产周转率的组合变化",
    ]
    for phrase in required_global_phrases:
        if phrase not in md_text:
            _add_issue(
                issues,
                "P1",
                "方法说明",
                "TTM口径披露不足",
                phrase,
                "正文未明确声明效率指标默认均使用TTM口径，容易与半年口径混淆。",
                "在方法说明中补充“效率指标默认均指TTM口径”的统一说明，并列出具体指标。",
            )

    for figure_phrase in ["一级行业TTM量价变化", "重点二级行业TTM量价分化"]:
        if figure_phrase not in md_text:
            _add_issue(
                issues,
                "P1",
                "图表标题",
                "TTM口径标注不足",
                figure_phrase,
                "量价图表标题未显式标注TTM口径，读者可能误解为其他效率指标口径。",
                "将图表8/9标题改为显式TTM口径，并与正文量价拆分表述保持一致。",
            )

    logic_specs = [
        {
            "label": "半年同比",
            "source": REPO_ROOT / "indicators" / "yoy.py",
            "code_patterns": [
                r"common-available-sample basis",
                r"groupby\(group_col, dropna=False\)\[\[curr, prev\]\]\.sum\(min_count=1\)",
                r"yoy = \(grouped\[curr\] - grouped\[prev\]\) / grouped\[prev\]",
            ],
            "report_phrases": [
                "共样本汇总后同比",
                "不对公司层同比做简单平均",
            ],
        },
        {
            "label": "TTM销售净利率",
            "source": REPO_ROOT / "indicators" / "net_margin.py",
            "code_patterns": [
                r'grouped\["revenue_ttm"\] = grouped\["revenue_curr"\] \+ grouped\["revenue_prev"\]',
                r'grouped\["profit_ttm"\] = grouped\["profit_curr"\] \+ grouped\["profit_prev"\]',
                r'_net_margin_from_grouped\(grouped, "revenue_ttm", "profit_ttm"\)',
            ],
            "report_phrases": [
                "先构造TTM分子分母、再计算比率",
                "不对两个半年度净利率做平均",
            ],
        },
        {
            "label": "TTM ROE",
            "source": REPO_ROOT / "indicators" / "roe.py",
            "code_patterns": [
                r'profit_ttm = temp_valid\["profit_curr_h1"\] \+ temp_valid\["profit_prev_h2"\] - temp_valid\["profit_prev_h1"\]',
                r'avg_equity = \(temp_valid\["equity_start"\]\.sum\(min_count=1\) \+ temp_valid\["equity_end"\]\.sum\(min_count=1\)\) / 2',
            ],
            "report_phrases": [
                "当期H1 + 上年H2 - 上年H1",
                "分母取期初与期末净资产均值",
            ],
        },
        {
            "label": "TTM总资产周转率",
            "source": REPO_ROOT / "indicators" / "asset_turnover.py",
            "code_patterns": [
                r'temp_valid\["revenue_curr_h1"\] \+ temp_valid\["revenue_prev_h2"\] - temp_valid\["revenue_prev_h1"\]',
                r'avg_assets = \(temp_valid\["asset_start"\]\.sum\(min_count=1\) \+ temp_valid\["asset_end"\]\.sum\(min_count=1\)\) / 2',
            ],
            "report_phrases": [
                "除以期初与期末总资产均值",
                "不对半年度周转率做二次平均",
            ],
        },
    ]

    for spec in logic_specs:
        source_path = spec["source"]
        if not source_path.exists():
            _add_issue(
                issues,
                "P1",
                "代码逻辑校验",
                "指标源码缺失",
                str(source_path),
                f"无法找到用于校验 {spec['label']} 口径的源码文件，当前一致性检查不完整。",
                "补齐源码路径，或同步更新验收脚本中的源码定位规则。",
            )
            continue

        source_text = _read_text(source_path)
        missing_code_patterns = [
            pattern for pattern in spec["code_patterns"] if re.search(pattern, source_text, flags=re.S) is None
        ]
        if missing_code_patterns:
            _add_issue(
                issues,
                "P1",
                "代码逻辑校验",
                "源码特征缺失",
                spec["label"],
                f"{spec['label']} 的源码特征与验收规则不再匹配，当前无法确认正文披露是否仍对应最新公式。",
                "检查指标脚本是否调整过公式；如已调整，同步更新正文方法说明和验收规则。",
            )

        missing_report_phrases = [phrase for phrase in spec["report_phrases"] if phrase not in md_text]
        if missing_report_phrases:
            _add_issue(
                issues,
                "P1",
                "方法说明",
                "指标逻辑披露不足",
                spec["label"],
                f"正文未完整披露与 {spec['label']} 对应的代码口径，缺少：{'；'.join(missing_report_phrases)}。",
                "在方法说明中补充与指标脚本一致的计算口径，并明确正文未对比率做二次加工。",
            )

    contradiction_checks = {
        r"(?<!不)对公司层同比做简单平均": "半年同比在源码中采用共样本汇总后同比，不应在正文中表述为公司层同比简单平均。",
        r"(?<!不)对两个半年度净利率直接做平均": "TTM销售净利率在源码中先构造TTM利润与收入，再计算比率，不应表述为半年度净利率直接平均。",
        r"(?<!不)对两个半年度净利率做平均": "TTM销售净利率在源码中先构造TTM利润与收入，再计算比率，不应表述为半年度净利率平均。",
        r"(?<!不)对两个半年度ROE直接做平均": "TTM ROE在源码中基于TTM利润和平均净资产计算，不应表述为半年度ROE直接平均。",
        r"(?<!不)对半年度周转率做二次平均": "TTM总资产周转率在源码中基于TTM收入和平均总资产计算，不应表述为半年度周转率二次平均。",
    }
    for pattern, description in contradiction_checks.items():
        if re.search(pattern, md_text):
            _add_issue(
                issues,
                "P0",
                "方法说明",
                "指标逻辑与源码冲突",
                pattern,
                description,
                "按指标源码公式改写正文表述，避免方法说明与计算口径相冲突。",
            )

    ambiguous_roe_matches = re.findall(r"(?<!TTM )(?<!TTM)ROE", md_text)
    if ambiguous_roe_matches:
        _add_issue(
            issues,
            "P1",
            "正文表述",
            "ROE口径标注不明确",
            "ROE",
            "正文仍存在未显式标注为TTM的 ROE 表述，可能与半年ROE口径混淆。",
            "将正文、图表标题和表头中的 ROE 统一改为 TTM ROE，或在方法部分明确约定后保持一致。",
        )


def validate_report(output_root: Path) -> dict[str, object]:
    issues: list[Issue] = []

    summary_files = sorted(output_root.glob("*_摘要.json"))
    if not summary_files:
        raise FileNotFoundError(f"No summary json found in {output_root}")
    summary_path = summary_files[0]
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    latest_half = summary["latest_half"]
    report_path = output_root / f"港股财报研究报告_{latest_half}_终稿.md"
    docx_path = output_root / f"港股财报研究报告_{latest_half}_终稿.docx"
    pdf_path = output_root / f"港股财报研究报告_{latest_half}_终稿.pdf"
    figures_dir = output_root / "figures"
    data_dir = output_root / "data"
    acceptance_dir = output_root / "验收"
    acceptance_dir.mkdir(parents=True, exist_ok=True)

    required_paths = {
        "report_md": report_path,
        "report_docx": docx_path,
        "report_pdf": pdf_path,
        "summary_json": summary_path,
        "figures_dir": figures_dir,
        "data_dir": data_dir,
    }
    for label, path in required_paths.items():
        if not path.exists():
            _add_issue(
                issues,
                "P0",
                label,
                "文件缺失",
                str(path),
                f"{label} 不存在，交付包不完整。",
                "重新生成缺失产物，并在验收通过后再进入交付阶段。",
            )

    if issues:
        return _write_acceptance_outputs(output_root, summary, issues, acceptance_dir)

    md_text = _read_text(report_path)
    summary_title = summary["title"]
    selected_version = summary["selected_version"]
    alternate_version = summary["alternate_version"]

    if summary_title not in md_text:
        _add_issue(
            issues,
            "P0",
            "标题",
            "主线不一致",
            summary_title,
            "摘要文件中的标题未在正文中准确出现，主线口径不一致。",
            "统一摘要与正文标题，确保标题、投资要点、正文主线一致。",
        )

    if f"| 正文主版本 | {selected_version} |" not in md_text or f"| 校验版本 | {alternate_version} |" not in md_text:
        _add_issue(
            issues,
            "P0",
            "封面信息",
            "版本口径不一致",
            f"{selected_version}/{alternate_version}",
            "摘要文件中的主版本与正文封面信息不一致。",
            "同步封面表格、方法说明与摘要文件中的版本信息。",
        )

    bad_patterns = {
        r"\newpage": ("P1", "Markdown", "未渲染控制符", "Markdown 正文出现分页控制符。", "将分页控制符从交付版 Markdown 中移除，仅用于导出链路。"),
        "<!-- PAGEBREAK -->": ("P1", "Markdown", "占位符残留", "Markdown 正文出现分页占位注释。", "清理交付版 Markdown 中的分页占位符，仅保留导出链路中的分页控制。"),
        "回落-": ("P1", "正文表述", "数值表达不规范", "正文存在“回落-0.3个百分点”类表达。", "统一改为“回落0.3个百分点”之类的规范表述。"),
        "提升+": ("P1", "正文表述", "数值表达不规范", "正文存在“提升+5.9个百分点”类表达。", "统一改为“提升5.9个百分点”之类的规范表述。"),
        "下降-": ("P1", "正文表述", "数值表达不规范", "正文存在“下降-0.9个百分点”类表达。", "统一改为“下降0.9个百分点”之类的规范表述。"),
    }
    for pattern, (level, location, issue_type, description, suggestion) in bad_patterns.items():
        if pattern in md_text:
            _add_issue(issues, level, location, issue_type, pattern, description, suggestion)

    _validate_metric_logic_consistency(md_text, issues)

    expected_figure_count = summary["figure_count"]
    figure_files = sorted(figures_dir.glob("fig*.png"))
    if len(figure_files) != expected_figure_count:
        _add_issue(
            issues,
            "P0",
            "图表包",
            "图表数量不一致",
            f"summary={expected_figure_count}, actual={len(figure_files)}",
            "摘要文件中的图表数量与目录实际文件数量不一致。",
            "重新生成图表，并确保摘要文件、正文与目录中的数量一致。",
        )

    for figure in summary["figures"]:
        marker = f"图表{figure['number']}：{figure['title']}"
        if marker not in md_text:
            _add_issue(
                issues,
                "P0",
                f"图表{figure['number']}",
                "图文不一致",
                marker,
                "图表标题未在正文图表目录或核心图表中准确出现。",
                "统一图表目录、图标题、摘要文件与图像文件的命名口径。",
            )
        if not (figures_dir / figure["filename"]).exists():
            _add_issue(
                issues,
                "P0",
                f"图表{figure['number']}",
                "图表缺失",
                figure["filename"],
                "摘要文件登记的图表文件不存在。",
                "重新输出缺失图表。",
            )

    overall_metrics = pd.read_csv(data_dir / "overall_metrics.csv")
    metric_checks = {
        "总体营收同比": ("1.7%", "1.4%"),
        "非金融营收同比": ("1.4%", "0.7%"),
        "总体利润同比": ("5.2%", "3.1%"),
        "非金融利润同比": ("9.1%", "-1.7%"),
        "总体TTM ROE": ("9.4%", "9.1%"),
        "非金融TTM ROE": ("8.9%", "8.0%"),
    }
    for indicator, expected_values in metric_checks.items():
        row = overall_metrics[overall_metrics["指标"] == indicator]
        if row.empty:
            _add_issue(
                issues,
                "P0",
                "数据附表",
                "关键指标缺失",
                indicator,
                "关键总体指标未在 overall_metrics.csv 中找到。",
                "补齐附表并重新生成文稿。",
            )
            continue
        prev_value, latest_value = row.iloc[0]["2025H1"], row.iloc[0]["2025H2"]
        if (prev_value, latest_value) != expected_values:
            _add_issue(
                issues,
                "P0",
                "数据附表",
                "关键数字异常",
                indicator,
                f"{indicator} 与预期抽样值不一致：{prev_value}/{latest_value}",
                "复核汇总表与生成逻辑，确认是否为口径变更或数据错误。",
            )
        table_row = f"| {indicator} | {prev_value} | {latest_value} |"
        if table_row not in md_text:
            _add_issue(
                issues,
                "P0",
                "正文表格",
                "关键数字未对齐",
                table_row,
                f"{indicator} 在正文表格中未按附表口径出现。",
                "统一正文关键指标表与 overall_metrics.csv 的数值口径。",
            )

    style_summary = pd.read_csv(data_dir / "style_summary.csv")
    for style_name in ["金融地产", "消费"]:
        row = style_summary[style_summary["名称"] == style_name]
        if row.empty or style_name not in md_text:
            _add_issue(
                issues,
                "P0",
                "风格分析",
                "风格样本缺失",
                style_name,
                "正文未覆盖硬验收要求中的风格关键样本。",
                "补齐金融地产/消费等关键风格的正文论述与表格引用。",
            )

    primary_up = pd.read_csv(data_dir / "primary_industry_up.csv")
    primary_down = pd.read_csv(data_dir / "primary_industry_down.csv")
    secondary_up = pd.read_csv(data_dir / "secondary_industry_up.csv")
    secondary_down = pd.read_csv(data_dir / "secondary_industry_down.csv")
    for name in list(primary_up["名称"].head(2)) + list(primary_down["名称"].head(2)) + list(secondary_up["名称"].head(2)) + list(secondary_down["名称"].head(2)):
        if name not in md_text:
            _add_issue(
                issues,
                "P0",
                "行业扫描",
                "行业引用缺失",
                name,
                "硬验收抽样要求中的重点行业未在正文中出现。",
                "补齐行业正文或调整抽样范围后重新验收。",
            )

    missing_companies = pd.read_csv(data_dir / "missing_companies.csv")
    if len(missing_companies) != summary["missing_company_count"]:
        _add_issue(
            issues,
            "P0",
            "样本边界",
            "缺失样本数量不一致",
            str(summary["missing_company_count"]),
            "摘要文件中的缺失样本数量与 missing_companies.csv 不一致。",
            "统一摘要文件、正文和缺失样本附表中的样本数量。",
        )
    for sample_name in ["阿里巴巴-W", "联想集团", "周大福"]:
        if sample_name not in md_text:
            _add_issue(
                issues,
                "P1",
                "样本边界",
                "关键缺失样本披露不足",
                sample_name,
                "正文未明确提示关键缺失样本对细分行业判断的潜在影响。",
                "在数据边界部分补充关键缺失样本名称及影响方向。",
            )

    expected_multiple_strings = [
        _format_multiple(summary["concentration"]["top10_share"]),
        _format_multiple(summary["concentration"]["top20_share"]),
        _format_multiple(abs(summary["concentration"]["bottom10_share"])),
    ]
    for item in expected_multiple_strings:
        if item not in md_text:
            _add_issue(
                issues,
                "P1",
                "集中度表述",
                "贡献度表述不规范",
                item,
                "集中度未按倍数形式出现在正文，可能降低可读性。",
                "统一集中度写法，优先使用倍数而非超过 100% 的百分比。",
            )

    for phrase in [
        "这条主线是否具备可交易性",
        "当前变化更接近趋势还是噪音",
        "行业改善是否具有足够广度",
        "版本选择是否影响主结论",
        "标题级结论在多大程度上依赖拆分假设",
    ]:
        if phrase not in md_text:
            _add_issue(
                issues,
                "P1",
                "买方视角检验",
                "问题覆盖不足",
                phrase,
                "买方验收部分未完整覆盖既定的核心反诘问题。",
                "补齐缺失问题及其对应回答。",
            )

    for phrase in ["少数龙头", "低基数", "缺值样本", "版本差异"]:
        if phrase not in md_text:
            _add_issue(
                issues,
                "P1",
                "结论边界",
                "边界披露不足",
                phrase,
                "结论边界与保留意见未覆盖约定的关键风险类别。",
                "在结论边界部分补充对应的限制说明。",
            )

    with zipfile.ZipFile(docx_path) as zf:
        xml_blobs = "".join(zf.read(name).decode("utf-8", "ignore") for name in zf.namelist() if name.endswith(".xml"))
        media_count = len([name for name in zf.namelist() if name.startswith("word/media/")])
    if "\\newpage" in xml_blobs:
        _add_issue(
            issues,
            "P1",
            "DOCX",
            "控制符泄漏",
            "\\newpage",
            "Word 文件中仍存在分页控制符文本。",
            "将分页控制符从 Markdown 交付稿中剥离，仅保留在导出链路。",
        )
    if "![图表" in xml_blobs:
        _add_issue(
            issues,
            "P1",
            "DOCX",
            "Markdown 语法泄漏",
            "![图表",
            "Word 文件中仍残留 Markdown 图片语法。",
            "检查 Pandoc 资源路径与导出源文件，确保图片被正确嵌入。",
        )
    if media_count < expected_figure_count:
        _add_issue(
            issues,
            "P0",
            "DOCX",
            "图片嵌入不足",
            str(media_count),
            "Word 文件中嵌入的图片数量少于核心图数量，可能存在图像丢失。",
            "复核 DOCX 导出链路，确保所有核心图被嵌入。",
        )

    pdf_head = pdf_path.read_bytes()[:8]
    if not pdf_head.startswith(b"%PDF"):
        _add_issue(
            issues,
            "P0",
            "PDF",
            "文件格式错误",
            repr(pdf_head),
            "PDF 文件头异常，可能导出失败或文件损坏。",
            "重新导出 PDF 并复核导出日志。",
        )
    if pdf_path.stat().st_size < 100_000:
        _add_issue(
            issues,
            "P1",
            "PDF",
            "文件体积异常",
            str(pdf_path.stat().st_size),
            "PDF 体积明显偏小，可能存在图片未嵌入或内容缺失。",
            "复核 PDF 导出内容与图片嵌入情况。",
        )

    return _write_acceptance_outputs(output_root, summary, issues, acceptance_dir)


def _write_acceptance_outputs(output_root: Path, summary: dict[str, object], issues: list[Issue], acceptance_dir: Path) -> dict[str, object]:
    latest_half = summary["latest_half"]
    issue_csv_path = acceptance_dir / f"港股财报研究报告_{latest_half}_验收问题清单.csv"
    report_md_path = acceptance_dir / f"港股财报研究报告_{latest_half}_验收报告.md"

    with issue_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["级别", "位置", "问题类型", "原文/图号", "问题说明", "修改建议", "责任人", "状态"],
        )
        writer.writeheader()
        for issue in issues:
            writer.writerow(
                {
                    "级别": issue.level,
                    "位置": issue.location,
                    "问题类型": issue.issue_type,
                    "原文/图号": issue.original,
                    "问题说明": issue.description,
                    "修改建议": issue.suggestion,
                    "责任人": issue.owner,
                    "状态": issue.status,
                }
            )

    counts = {"P0": 0, "P1": 0, "P2": 0}
    for issue in issues:
        counts[issue.level] += 1

    verdict = "通过" if counts["P0"] == 0 and counts["P1"] == 0 else "不通过"
    lines = [
        "# 研报验收报告",
        "",
        f"- 报告标题：{summary['title']}",
        f"- 报告期：{summary['latest_half']}",
        f"- 正文主版本：{summary['selected_version']}",
        f"- 校验版本：{summary['alternate_version']}",
        f"- 核心图数量：{summary['figure_count']}",
        f"- 验收结论：{verdict}",
        "",
        "## 问题统计",
        "",
        f"- P0：{counts['P0']}",
        f"- P1：{counts['P1']}",
        f"- P2：{counts['P2']}",
        "",
        "## 验收范围",
        "",
        "- 终稿 Markdown / DOCX / PDF",
        "- 核心图表目录",
        "- 摘要 JSON 与附表 CSV",
        "- 标题、投资要点、正文主线、买方检验、结论边界",
        "- 指标源码逻辑与正文方法说明的一致性",
        "",
        "## 结论",
        "",
    ]

    if not issues:
        lines.extend(
            [
                "本轮验收未发现 P0/P1/P2 问题，当前版本满足“正式研报风格的内部讨论版”交付要求。",
                "",
                "## 交付说明",
                "",
                f"- 问题清单：[{issue_csv_path.name}]({issue_csv_path.name})",
                "- 问题清单当前为空，仅保留表头用于后续复验。",
            ]
        )
    else:
        lines.append("本轮验收发现如下问题，需按问题级别完成修复后再进入最终定稿。")
        lines.extend(
            [
                "",
                "## 主要问题",
                "",
            ]
        )
        for issue in issues[:10]:
            lines.append(f"- `{issue.level}` {issue.location}：{issue.description}")
        lines.extend(
            [
                "",
                "## 交付说明",
                "",
                f"- 问题清单：[{issue_csv_path.name}]({issue_csv_path.name})",
            ]
        )

    report_md_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "issue_csv_path": str(issue_csv_path),
        "acceptance_report_path": str(report_md_path),
        "counts": counts,
        "verdict": verdict,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="验收港股财报研究报告交付包。")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=OUTPUT_ROOT_DEFAULT,
        help="待验收的研报初稿目录，目录下需包含终稿、图表、摘要和附表。",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    result = validate_report(args.output_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
