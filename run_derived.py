import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from indicators.asset_turnover import build_asset_halfyear
from indicators.halfyear import (
    calculate_flow_halfyear,
    calculate_stock_halfyear_from_quarterly,
    write_halfyear_output,
)


SUPPORTED_KINDS = ("flow_halfyear", "stock_halfyear", "asset_halfyear")


def build_parser():
    parser = argparse.ArgumentParser(description="基于统一配置生成半年频中间表。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 derived 任务名")
    parser.add_argument(
        "--kind",
        choices=SUPPORTED_KINDS,
        default=None,
        help="任务类型：flow_halfyear / stock_halfyear / asset_halfyear",
    )
    parser.add_argument("--input-quarterly", default=None, help="季度结果 Excel 路径")
    parser.add_argument("--input-stock", default=None, help="原始存量 workbook 路径")
    parser.add_argument("--sheet-name", default=None, help="原始存量 sheet 名称")
    parser.add_argument("--output-path", default=None, help="输出 Excel 路径")
    parser.add_argument("--start-year", type=int, default=None, help="起始年份，默认自动识别")
    parser.add_argument("--end-year", type=int, default=None, help="结束年份，默认自动识别")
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
        task_name, options = resolve_task_config(config, "derived", task_name)

    cli_values = {
        "kind": args.kind,
        "input_quarterly": args.input_quarterly,
        "input_stock": args.input_stock,
        "sheet_name": args.sheet_name,
        "output_path": args.output_path,
        "start_year": args.start_year,
        "end_year": args.end_year,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    return task_name, options


def run_derived_task(options: dict, task_name: str | None = None):
    _validate_required(options, ["kind", "output_path"])
    ensure_parent_dir(options["output_path"])

    kind = options["kind"]
    if kind == "flow_halfyear":
        _validate_required(options, ["input_quarterly"])
        df_halfyear = calculate_flow_halfyear(options["input_quarterly"])
    elif kind == "stock_halfyear":
        _validate_required(options, ["input_quarterly"])
        df_halfyear = calculate_stock_halfyear_from_quarterly(options["input_quarterly"])
    elif kind == "asset_halfyear":
        _validate_required(options, ["input_stock", "sheet_name"])
        df_halfyear = build_asset_halfyear(
            input_assets=options["input_stock"],
            sheet_name=options["sheet_name"],
            start_year=options.get("start_year"),
            end_year=options.get("end_year"),
        )
    else:
        raise ValueError(f"不支持的 derived kind: {kind}")

    final_output_path = write_halfyear_output(df_halfyear, options["output_path"])

    print(f"Done: {task_name or kind}")
    print(f"Kind: {kind}")
    print(f"Rows: {len(df_halfyear)}")
    print(f"Output: {final_output_path}")
    return df_halfyear, final_output_path


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_derived_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
