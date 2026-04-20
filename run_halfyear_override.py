import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from derived.halfyear_override import calculate_halfyear_override, write_halfyear_override_output


def build_parser():
    parser = argparse.ArgumentParser(description="对 CYT=1 且单季度完全没拆出来的公司执行半年频直通覆盖。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 halfyear_override 任务名")
    parser.add_argument("--input-halfyear", default=None, help="正常生成的半年频结果路径")
    parser.add_argument("--input-standard-workbook", default=None, help="港股标准主 workbook 路径")
    parser.add_argument("--input-missing-cases", default=None, help="missing_cases 名单路径")
    parser.add_argument("--metric-name", default=None, help="指标名，例如 营业收入 / 归母净利润 / 营业成本")
    parser.add_argument("--sheet-name", default=None, help="标准主 workbook 中对应指标的 sheet 名称")
    parser.add_argument("--output-halfyear-final", default=None, help="覆盖后的半年频结果路径")
    parser.add_argument("--output-audit", default=None, help="覆盖审计输出路径")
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
        task_name, options = resolve_task_config(config, "halfyear_override", task_name)

    cli_values = {
        "input_halfyear": args.input_halfyear,
        "input_standard_workbook": args.input_standard_workbook,
        "input_missing_cases": args.input_missing_cases,
        "metric_name": args.metric_name,
        "sheet_name": args.sheet_name,
        "output_halfyear_final": args.output_halfyear_final,
        "output_audit": args.output_audit,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    return task_name, options


def run_halfyear_override_task(options: dict, task_name: str | None = None):
    _validate_required(
        options,
        [
            "input_halfyear",
            "input_standard_workbook",
            "input_missing_cases",
            "metric_name",
            "sheet_name",
            "output_halfyear_final",
            "output_audit",
        ],
    )
    ensure_parent_dir(options["output_halfyear_final"])
    ensure_parent_dir(options["output_audit"])

    df_final, df_audit = calculate_halfyear_override(
        input_halfyear=options["input_halfyear"],
        input_standard_workbook=options["input_standard_workbook"],
        input_missing_cases=options["input_missing_cases"],
        metric_name=options["metric_name"],
        sheet_name=options["sheet_name"],
    )
    output_halfyear_final, output_audit = write_halfyear_override_output(
        df_halfyear_final=df_final,
        df_audit=df_audit,
        output_halfyear_final=options["output_halfyear_final"],
        output_audit=options["output_audit"],
    )

    print(f"Done: {task_name or options['metric_name']}")
    print(f"Rows: {len(df_final)}")
    print(f"Halfyear output: {output_halfyear_final}")
    print(f"Audit output: {output_audit}")
    return df_final, df_audit, output_halfyear_final, output_audit


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_halfyear_override_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
