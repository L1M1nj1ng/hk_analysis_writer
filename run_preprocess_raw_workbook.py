import argparse

from config_loader import load_project_config, resolve_task_config
from preprocess.raw_workbook import preprocess_raw_workbook


def build_parser():
    parser = argparse.ArgumentParser(description="预处理港股原始 workbook，生成标准主 workbook 和直拆原始输入层。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 preprocess 任务名")
    parser.add_argument("--input-raw-workbook", default=None, help="原始港股 workbook 路径")
    parser.add_argument("--output-standard-workbook", default=None, help="标准主 workbook 输出路径")
    parser.add_argument("--output-direct-disclosure-dir", default=None, help="直拆原始输入目录")
    parser.add_argument("--metadata-sheet", default=None, help="元信息 sheet 名称，默认 表")
    parser.add_argument("--direct-sheet-name", default=None, help="季报直拆原始 sheet 名称，默认 阿里联想季度数据")
    parser.add_argument(
        "--enabled-sheets",
        default=None,
        help="可选，仅预处理指定主财务 sheet，多个名称用逗号分隔",
    )
    parser.add_argument(
        "--direct-metrics",
        default=None,
        help="可选，仅导出指定直拆指标，多个名称用逗号分隔",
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


def _load_task_options(args) -> tuple[str | None, dict]:
    options = {}
    task_name = args.task
    if args.config:
        config = load_project_config(args.config)
        task_name, options = resolve_task_config(config, "preprocess", task_name)

    cli_values = {
        "input_raw_workbook": args.input_raw_workbook,
        "output_standard_workbook": args.output_standard_workbook,
        "output_direct_disclosure_dir": args.output_direct_disclosure_dir,
        "metadata_sheet": args.metadata_sheet,
        "direct_sheet_name": args.direct_sheet_name,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if args.enabled_sheets is not None:
        options["enabled_sheets"] = _parse_csv_list(args.enabled_sheets)
    if args.direct_metrics is not None:
        options["direct_metrics"] = _parse_csv_list(args.direct_metrics)

    if "metadata_sheet" not in options:
        options["metadata_sheet"] = "表"
    if "direct_sheet_name" not in options:
        options["direct_sheet_name"] = "阿里联想季度数据"

    return task_name, options


def run_preprocess_task(options: dict, task_name: str | None = None):
    _validate_required(
        options,
        ["input_raw_workbook", "output_standard_workbook", "output_direct_disclosure_dir"],
    )
    result = preprocess_raw_workbook(
        input_raw_workbook=options["input_raw_workbook"],
        output_standard_workbook=options["output_standard_workbook"],
        output_direct_disclosure_dir=options["output_direct_disclosure_dir"],
        enabled_sheets=options.get("enabled_sheets"),
        metadata_sheet=options.get("metadata_sheet", "表"),
        direct_sheet_name=options.get("direct_sheet_name", "阿里联想季度数据"),
        direct_metrics=options.get("direct_metrics") or ("营业收入", "归母净利润", "营业成本"),
    )

    print(f"Done: {task_name or 'preprocess'}")
    print(f"Standard workbook: {result.standard_workbook_path}")
    print(f"Workbook sheets: {result.workbook_sheets}")
    print(f"Direct-disclosure dir: {result.direct_disclosure_dir}")
    print(f"Direct-disclosure outputs: {result.direct_disclosure_outputs}")
    return result


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_preprocess_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
