import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from preprocess.ashare_workbook import preprocess_ashare_workbook


def build_parser():
    parser = argparse.ArgumentParser(description="预处理A股季度历史 workbook，并检查是否足以支撑当前港股拆分。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 preprocess_a_share 任务名")
    parser.add_argument("--input-ashare-workbook", default=None, help="已按二级行业整理好的 A股季度历史 workbook 路径")
    parser.add_argument("--raw-income-workbook", default=None, help="原始 A股营业收入单指标 workbook 路径")
    parser.add_argument("--raw-profit-workbook", default=None, help="原始 A股归母净利润单指标 workbook 路径")
    parser.add_argument("--raw-cost-workbook", default=None, help="原始 A股营业成本单指标 workbook 路径")
    parser.add_argument("--output-filtered-workbook", default=None, help="筛选后的A股 workbook 输出路径")
    parser.add_argument("--input-hk-standard-workbook", default=None, help="港股标准主 workbook 路径")
    parser.add_argument(
        "--enabled-sheets",
        default=None,
        help="可选，仅保留指定A股 sheet，多个名称用逗号分隔",
    )
    return parser


def _parse_csv_list(value: str | None) -> list[str] | None:
    if value is None:
        return None
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or None


def _validate_required(options: dict, required_fields: list[str]) -> None:
    missing = [field for field in required_fields if options.get(field) in (None, "")]
    if missing:
        raise ValueError(f"缺少必需参数: {missing}")


def _parse_raw_metric_workbooks(args, options: dict) -> dict[str, str] | None:
    raw_metric_workbooks = dict(options.get("raw_metric_workbooks") or {})
    cli_mapping = {
        "营业收入": args.raw_income_workbook,
        "归母净利润": args.raw_profit_workbook,
        "营业成本": args.raw_cost_workbook,
    }
    for metric, path in cli_mapping.items():
        if path is not None:
            raw_metric_workbooks[metric] = path
    return raw_metric_workbooks or None


def _load_task_options(args) -> tuple[str | None, dict]:
    options = {}
    task_name = args.task
    if args.config:
        config = load_project_config(args.config)
        task_name, options = resolve_task_config(config, "preprocess_a_share", task_name)

    cli_values = {
        "input_ashare_workbook": args.input_ashare_workbook,
        "output_filtered_workbook": args.output_filtered_workbook,
        "input_hk_standard_workbook": args.input_hk_standard_workbook,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if args.enabled_sheets is not None:
        options["enabled_sheets"] = _parse_csv_list(args.enabled_sheets)

    raw_metric_workbooks = _parse_raw_metric_workbooks(args, options)
    if raw_metric_workbooks is not None:
        options["raw_metric_workbooks"] = raw_metric_workbooks

    return task_name, options


def _print_support_summary(result) -> None:
    print(f"Support check passed: {result.support_check_passed}")
    for summary in result.support_check_summary:
        print(
            f"[{summary.metric}] A股范围: {summary.ashare_date_range[0]} -> {summary.ashare_date_range[1]} | "
            f"港股有效累计范围: {summary.hk_report_range[0]} -> {summary.hk_report_range[1]}"
        )
        print(f"  检查口径: {summary.check_scope}")
        for cyt, status in summary.cyt_status.items():
            if status["fully_supported"]:
                front_note = "（前端历史缺口已忽略）" if status.get("front_gap_ignored") else ""
                print(f"  CYT={cyt}: 完全可拆，最近支持到 {status['last_supported_report_period']} {front_note}".rstrip())
            else:
                print(
                    f"  CYT={cyt}: 不完整，首个受影响报告期 {status['first_blocked_report_period']} | "
                    f"缺少A股日期 {status['first_missing_ashare_dates']} | "
                    f"无法拆出季度 {status['first_blocked_quarters']}"
                )
    if result.support_check_issues:
        print("待选择解决办法:")
        for option in result.next_action_options:
            print(f"  - {option}")


def run_preprocess_ashare_task(options: dict, task_name: str | None = None):
    if not options.get("input_ashare_workbook") and not options.get("raw_metric_workbooks"):
        raise ValueError("缺少A股输入：请提供 input_ashare_workbook 或 raw_metric_workbooks")
    _validate_required(options, ["output_filtered_workbook", "input_hk_standard_workbook"])
    ensure_parent_dir(options["output_filtered_workbook"])
    result = preprocess_ashare_workbook(
        input_ashare_workbook=options.get("input_ashare_workbook"),
        output_filtered_workbook=options["output_filtered_workbook"],
        input_hk_standard_workbook=options["input_hk_standard_workbook"],
        enabled_sheets=options.get("enabled_sheets") or ("营业收入", "归母净利润", "营业成本"),
        raw_metric_workbooks=options.get("raw_metric_workbooks"),
    )
    print(f"Done: {task_name or 'preprocess_a_share'}")
    print(f"Source mode: {result.source_mode}")
    print(f"Filtered workbook: {result.filtered_workbook_path}")
    print(f"Workbook sheets: {result.workbook_sheets}")
    _print_support_summary(result)
    return result


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_preprocess_ashare_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
