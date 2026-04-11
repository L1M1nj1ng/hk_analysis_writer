import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from stock.stock_quarterly import run_stock_quarterly as run_stock_quarterly_task
from stock.stock_quarterly import run_stock_report_view


def build_parser():
    parser = argparse.ArgumentParser(description="运行存量数据季度化或报告期视图标准化。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 stock 任务名")
    parser.add_argument("--input-stock", default=None, help="存量数据 Excel 或 workbook 路径")
    parser.add_argument("--sheet-name", default=None, help="需要处理的 sheet 名称")
    parser.add_argument("--output-path", default=None, help="输出 Excel 路径")
    parser.add_argument(
        "--mode",
        choices=["quarterly", "report_view"],
        default=None,
        help="quarterly 表示构建完整季度面板，report_view 表示仅重标季度标签",
    )
    parser.add_argument("--start-year", type=int, default=None, help="起始年份，默认自动识别")
    parser.add_argument("--end-year", type=int, default=None, help="结束年份，默认自动识别")
    parser.add_argument("--no-timestamp", action="store_true", help="输出文件名不附加时间戳")
    return parser


def _validate_required(options: dict, required_fields: list[str]) -> None:
    missing = [field for field in required_fields if options.get(field) in (None, "")]
    if missing:
        raise ValueError(f"缺少必需参数: {missing}")


def _load_task_options(args) -> tuple[str | None, dict]:
    options = {}
    task_name = args.task
    if args.config:
        config = load_project_config(args.config)
        task_name, options = resolve_task_config(config, "stock", task_name)

    cli_values = {
        "input_stock": args.input_stock,
        "sheet_name": args.sheet_name,
        "output_path": args.output_path,
        "mode": args.mode,
        "start_year": args.start_year,
        "end_year": args.end_year,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if args.no_timestamp:
        options["use_timestamp"] = False

    if "use_timestamp" not in options:
        options["use_timestamp"] = True
    if "mode" not in options:
        options["mode"] = "quarterly"

    return task_name, options


def run_stock_task(options: dict, task_name: str | None = None) -> tuple[object, str]:
    _validate_required(options, ["input_stock", "sheet_name", "output_path", "mode"])
    ensure_parent_dir(options["output_path"])

    if options["mode"] == "quarterly":
        df_result, output_path = run_stock_quarterly_task(
            input_stock=options["input_stock"],
            sheet_name=options["sheet_name"],
            output_path=options["output_path"],
            start_year=options.get("start_year"),
            end_year=options.get("end_year"),
            use_timestamp=options.get("use_timestamp", True),
        )
    else:
        df_result, output_path = run_stock_report_view(
            input_stock=options["input_stock"],
            sheet_name=options["sheet_name"],
            output_path=options["output_path"],
            start_year=options.get("start_year"),
            end_year=options.get("end_year"),
            use_timestamp=options.get("use_timestamp", True),
        )

    print(f"Done: {task_name or options['sheet_name']}")
    print(f"Mode: {options['mode']}")
    print(f"Rows: {len(df_result)}")
    print(f"Output: {output_path}")
    return df_result, output_path


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_stock_task(options, task_name=task_name)


if __name__ == "__main__":
    main()

