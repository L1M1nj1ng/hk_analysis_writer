from __future__ import annotations

import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from postprocess.company_workbook import build_company_workbook_from_paths
from postprocess.final_outputs import finalize_channel_outputs
from postprocess.indicator_packaging import package_indicator_workbook


SUPPORTED_KINDS = ("company_workbook", "indicator_packaging", "finalize_outputs")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="执行最终输出后处理：个股总表、指标汇总、带标签副本。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 postprocess 任务名")
    parser.add_argument("--kind", choices=SUPPORTED_KINDS, default=None, help="任务类型")
    parser.add_argument("--input-revenue-halfyear", default=None)
    parser.add_argument("--input-profit-halfyear", default=None)
    parser.add_argument("--input-cost-halfyear", default=None)
    parser.add_argument("--input-equity-halfyear", default=None)
    parser.add_argument("--input-dir", default=None)
    parser.add_argument("--input-individual-workbook", default=None)
    parser.add_argument("--input-indicator-summary", default=None)
    parser.add_argument("--output-path", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--channel-label", default=None)
    parser.add_argument("--start-year", type=int, default=None)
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
        task_name, options = resolve_task_config(config, "postprocess", task_name)

    cli_values = {
        "kind": args.kind,
        "input_revenue_halfyear": args.input_revenue_halfyear,
        "input_profit_halfyear": args.input_profit_halfyear,
        "input_cost_halfyear": args.input_cost_halfyear,
        "input_equity_halfyear": args.input_equity_halfyear,
        "input_dir": args.input_dir,
        "input_individual_workbook": args.input_individual_workbook,
        "input_indicator_summary": args.input_indicator_summary,
        "output_path": args.output_path,
        "output_dir": args.output_dir,
        "channel_label": args.channel_label,
        "start_year": args.start_year,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value
    if "start_year" not in options:
        options["start_year"] = 2009
    return task_name, options


def run_postprocess_task(options: dict, task_name: str | None = None):
    _validate_required(options, ["kind"])
    kind = options["kind"]

    if kind == "company_workbook":
        _validate_required(
            options,
            [
                "input_revenue_halfyear",
                "input_profit_halfyear",
                "input_cost_halfyear",
                "input_equity_halfyear",
                "output_path",
            ],
        )
        ensure_parent_dir(options["output_path"])
        result = build_company_workbook_from_paths(
            input_revenue_halfyear=options["input_revenue_halfyear"],
            input_profit_halfyear=options["input_profit_halfyear"],
            input_cost_halfyear=options["input_cost_halfyear"],
            input_equity_halfyear=options["input_equity_halfyear"],
            output_path=options["output_path"],
            channel_label=options.get("channel_label"),
            start_year=int(options.get("start_year", 2009)),
        )
        print(f"Done: {task_name or kind}")
        print(f"Output: {result['output_path']}")
        if result.get("labeled_output_path"):
            print(f"Labeled output: {result['labeled_output_path']}")
        return result

    if kind == "indicator_packaging":
        _validate_required(options, ["input_dir", "output_path"])
        ensure_parent_dir(options["output_path"])
        result = package_indicator_workbook(
            input_dir=options["input_dir"],
            output_path=options["output_path"],
            channel_label=options.get("channel_label"),
        )
        print(f"Done: {task_name or kind}")
        print(f"Output: {result['output_path']}")
        if result.get("labeled_output_path"):
            print(f"Labeled output: {result['labeled_output_path']}")
        return result

    if kind == "finalize_outputs":
        _validate_required(options, ["input_individual_workbook", "input_indicator_summary", "channel_label"])
        result = finalize_channel_outputs(
            input_individual_workbook=options["input_individual_workbook"],
            input_indicator_summary=options["input_indicator_summary"],
            channel_label=options["channel_label"],
            output_dir=options.get("output_dir"),
        )
        print(f"Done: {task_name or kind}")
        print(f"Individual output: {result['individual_output']}")
        print(f"Indicator output: {result['indicator_output']}")
        return result

    raise ValueError(f"不支持的 postprocess kind: {kind}")


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_postprocess_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
