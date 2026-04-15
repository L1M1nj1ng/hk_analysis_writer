import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from quarterly_split import calculate_quarterly_split, write_quarterly_split_output


SUPPORTED_FALLBACK_MODES = ("previous_year_ratio", "equal_split")


def build_parser():
    parser = argparse.ArgumentParser(
        description="将港股个股累计值按A股申万二级行业权重拆分为单季度数据。"
    )
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 flow 任务名")
    parser.add_argument(
        "--input-quarterly",
        default=None,
        help="输入1：A股申万二级行业历史季度数据 Excel 路径",
    )
    parser.add_argument(
        "--input-cumulative",
        default=None,
        help="输入2：港股个股累计值数据 Excel 路径",
    )
    parser.add_argument(
        "--sheet-name",
        default=None,
        help="需要处理的 sheet 名称，例如 营业收入 或 归母净利润",
    )
    parser.add_argument(
        "--output-path",
        default=None,
        help="输出 Excel 路径",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="起始年份，默认自动识别",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="结束年份，默认自动识别",
    )
    parser.add_argument(
        "--no-timestamp",
        action="store_true",
        help="输出文件名不附加时间戳",
    )
    parser.add_argument(
        "--fallback-mode",
        choices=SUPPORTED_FALLBACK_MODES,
        default=None,
        help="A股后端权重不足时的处理方式：previous_year_ratio 或 equal_split",
    )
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
        task_name, options = resolve_task_config(config, "flow", task_name)

    cli_values = {
        "input_quarterly": args.input_quarterly,
        "input_cumulative": args.input_cumulative,
        "sheet_name": args.sheet_name,
        "output_path": args.output_path,
        "start_year": args.start_year,
        "end_year": args.end_year,
        "fallback_mode": args.fallback_mode,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if args.no_timestamp:
        options["use_timestamp"] = False
    if "use_timestamp" not in options:
        options["use_timestamp"] = True
    if "fallback_mode" not in options or options["fallback_mode"] in (None, ""):
        options["fallback_mode"] = "previous_year_ratio"

    return task_name, options


def run_flow_task(options: dict, task_name: str | None = None) -> tuple[object, str]:
    _validate_required(options, ["input_quarterly", "input_cumulative", "sheet_name", "output_path"])
    ensure_parent_dir(options["output_path"])

    df_final_all = calculate_quarterly_split(
        input_quarterly=options["input_quarterly"],
        input_cumulative=options["input_cumulative"],
        sheet_name=options["sheet_name"],
        start_year=options.get("start_year"),
        end_year=options.get("end_year"),
        fallback_mode=options.get("fallback_mode", "previous_year_ratio"),
    )

    final_output_path = write_quarterly_split_output(
        df_final_all=df_final_all,
        output_path=options["output_path"],
        use_timestamp=options.get("use_timestamp", True),
    )

    print(f"Done: {task_name or options['sheet_name']}")
    print(f"Rows: {len(df_final_all)}")
    print(f"Fallback mode: {options.get('fallback_mode', 'previous_year_ratio')}")
    print(f"Output: {final_output_path}")
    return df_final_all, final_output_path


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_flow_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
