import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from direct_disclosure.quarterly_from_reports import rebuild_quarters_from_direct_reports


def build_parser():
    parser = argparse.ArgumentParser(
        description="对披露完整季报的公司执行直接季度重组，当前已实现 CYT=3 规则。"
    )
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 direct_disclosure 任务名")
    parser.add_argument(
        "--input-cumulative",
        default=None,
        help="单独拉取的原始累计披露 Excel 路径",
    )
    parser.add_argument(
        "--sheet-name",
        default=None,
        help="需要处理的 sheet 名称，例如 营业收入、归母净利润、营业成本",
    )
    parser.add_argument(
        "--output-quarterly",
        default=None,
        help="直拆后的自然年季度输出路径",
    )
    parser.add_argument(
        "--output-validation",
        default=None,
        help="回加校验结果输出路径",
    )
    parser.add_argument(
        "--output-candidates",
        default=None,
        help="直拆候选公司识别结果输出路径",
    )
    parser.add_argument(
        "--codes",
        default=None,
        help="可选，限定需要重组的代码列表，多个代码用逗号分隔",
    )
    parser.add_argument(
        "--supported-cyt",
        default=None,
        help="支持的 CYT 列表，多个值用逗号分隔，默认仅实现 3",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="起始报告年度，默认自动识别",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="结束报告年度，默认自动识别",
    )
    return parser


def _parse_supported_cyt(value: str) -> tuple[int, ...]:
    return tuple(sorted({int(item.strip()) for item in value.split(",") if item.strip()}))


def _coerce_supported_cyt(value) -> tuple[int, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(sorted({int(item) for item in value}))
    if value is None:
        return (3,)
    return _parse_supported_cyt(str(value))


def _validate_required(options: dict, required_fields: list[str]) -> None:
    missing = [field for field in required_fields if options.get(field) in (None, "")]
    if missing:
        raise ValueError(f"缺少必需参数: {missing}")


def _load_task_options(args) -> tuple[str | None, dict]:
    options = {}
    task_name = args.task
    if args.config:
        config = load_project_config(args.config)
        task_name, options = resolve_task_config(config, "direct_disclosure", task_name)

    cli_values = {
        "input_cumulative": args.input_cumulative,
        "sheet_name": args.sheet_name,
        "output_quarterly": args.output_quarterly,
        "output_validation": args.output_validation,
        "output_candidates": args.output_candidates,
        "codes": args.codes,
        "supported_cyt": args.supported_cyt,
        "start_year": args.start_year,
        "end_year": args.end_year,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    return task_name, options


def run_direct_disclosure_task(options: dict, task_name: str | None = None):
    _validate_required(
        options,
        ["input_cumulative", "sheet_name", "output_quarterly", "output_validation", "output_candidates"],
    )
    ensure_parent_dir(options["output_quarterly"])
    ensure_parent_dir(options["output_validation"])
    ensure_parent_dir(options["output_candidates"])

    supported_cyt = _coerce_supported_cyt(options.get("supported_cyt"))
    df_quarterly, df_validation, df_candidates = rebuild_quarters_from_direct_reports(
        input_cumulative=options["input_cumulative"],
        sheet_name=options["sheet_name"],
        supported_cyt=supported_cyt,
        codes=options.get("codes"),
        start_year=options.get("start_year"),
        end_year=options.get("end_year"),
    )

    df_quarterly.to_excel(options["output_quarterly"], index=False)
    df_validation.to_excel(options["output_validation"], index=False)
    df_candidates.to_excel(options["output_candidates"], index=False)

    candidate_count = int(df_candidates["支持直拆"].fillna(False).astype(bool).sum()) if "支持直拆" in df_candidates.columns else 0

    print(f"Done: {task_name or options['sheet_name']}")
    print(f"Supported CYT: {supported_cyt}")
    print(f"Direct-disclosure candidates: {candidate_count}")
    print(f"Quarterly rows: {len(df_quarterly)}")
    print(f"Validation rows: {len(df_validation)}")
    print(f"Candidates output: {options['output_candidates']}")
    print(f"Quarterly output: {options['output_quarterly']}")
    print(f"Validation output: {options['output_validation']}")
    return df_quarterly, df_validation, df_candidates


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_direct_disclosure_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
