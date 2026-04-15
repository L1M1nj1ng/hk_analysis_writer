import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from flow.missing_cases import calculate_missing_cases, write_missing_cases_output


def build_parser():
    parser = argparse.ArgumentParser(description="识别 flow 结果中完全没拆出来的 CYT=1 公司。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 missing_cases 任务名")
    parser.add_argument("--input-quarterly-output", default=None, help="单季度结果 Excel 路径")
    parser.add_argument("--metric-name", default=None, help="指标名，例如 营业收入 / 归母净利润 / 营业成本")
    parser.add_argument("--input-a-share-quarterly", default=None, help="A股行业季度历史 Excel 路径，可选")
    parser.add_argument("--sheet-name", default=None, help="A股行业季度历史 sheet 名称，可选")
    parser.add_argument("--output-path", default=None, help="缺失公司名单输出路径")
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
        task_name, options = resolve_task_config(config, "missing_cases", task_name)

    cli_values = {
        "input_quarterly_output": args.input_quarterly_output,
        "metric_name": args.metric_name,
        "input_a_share_quarterly": args.input_a_share_quarterly,
        "sheet_name": args.sheet_name,
        "output_path": args.output_path,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    return task_name, options


def run_missing_cases_task(options: dict, task_name: str | None = None):
    _validate_required(options, ["input_quarterly_output", "metric_name", "output_path"])
    ensure_parent_dir(options["output_path"])

    df_missing = calculate_missing_cases(
        input_quarterly_output=options["input_quarterly_output"],
        metric_name=options["metric_name"],
        input_a_share_quarterly=options.get("input_a_share_quarterly"),
        sheet_name=options.get("sheet_name"),
    )
    final_output_path = write_missing_cases_output(df_missing, options["output_path"])

    print(f"Done: {task_name or options['metric_name']}")
    print(f"Rows: {len(df_missing)}")
    print(f"Output: {final_output_path}")
    return df_missing, final_output_path


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_missing_cases_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
