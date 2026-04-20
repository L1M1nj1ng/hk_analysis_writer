from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from indicators.index_yoy import (
    build_index_match_check,
    build_index_supplement_halfyear,
    build_index_yoy_report,
    build_index_routing_check,
    load_index_constituents,
    load_index_raw_inputs,
    merge_index_halfyear_base_and_supplement,
    write_index_match_check_workbook,
    write_index_routing_check_workbook,
    write_halfyear_workbook,
    write_index_yoy_workbook,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="计算恒生指数/恒生科技指数成分股的半年收入与利润同比。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 index_indicators 任务名")
    parser.add_argument("--input-constituents-workbook", default=None, help="恒指/恒科成分股名单 workbook")
    parser.add_argument("--input-revenue-halfyear", default=None, help="半年营业收入个股表路径")
    parser.add_argument("--input-profit-halfyear", default=None, help="半年归母净利润个股表路径")
    parser.add_argument("--input-hsi-raw-workbook", default=None, help="恒生指数缺失成分股原始财务 workbook")
    parser.add_argument("--input-hstech-raw-workbook", default=None, help="恒生科技指数缺失成分股原始财务 workbook")
    parser.add_argument("--output-match-check", default=None, help="成分股匹配检查输出路径")
    parser.add_argument("--output-routing-check", default=None, help="缺失成分股路由检查输出路径")
    parser.add_argument("--output-supplement-revenue-halfyear", default=None, help="指数补处理半年营业收入输出路径")
    parser.add_argument("--output-supplement-profit-halfyear", default=None, help="指数补处理半年归母净利润输出路径")
    parser.add_argument("--output-index-revenue-halfyear", default=None, help="指数专用半年营业收入输出路径")
    parser.add_argument("--output-index-profit-halfyear", default=None, help="指数专用半年归母净利润输出路径")
    parser.add_argument("--output-workbook", default=None, help="指数同比结果输出路径")
    parser.add_argument("--exclude-codes", default="0823.HK", help="需要从指数名单中剔除的代码，逗号分隔")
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
        task_name, options = resolve_task_config(config, "index_indicators", task_name)

    cli_values = {
        "input_constituents_workbook": args.input_constituents_workbook,
        "input_revenue_halfyear": args.input_revenue_halfyear,
        "input_profit_halfyear": args.input_profit_halfyear,
        "input_hsi_raw_workbook": args.input_hsi_raw_workbook,
        "input_hstech_raw_workbook": args.input_hstech_raw_workbook,
        "output_match_check": args.output_match_check,
        "output_routing_check": args.output_routing_check,
        "output_supplement_revenue_halfyear": args.output_supplement_revenue_halfyear,
        "output_supplement_profit_halfyear": args.output_supplement_profit_halfyear,
        "output_index_revenue_halfyear": args.output_index_revenue_halfyear,
        "output_index_profit_halfyear": args.output_index_profit_halfyear,
        "output_workbook": args.output_workbook,
        "exclude_codes": args.exclude_codes,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    return task_name, options


def run_index_yoy_task(options: dict, task_name: str | None = None):
    _validate_required(
        options,
        [
            "input_constituents_workbook",
            "input_revenue_halfyear",
            "input_profit_halfyear",
            "output_match_check",
            "output_routing_check",
            "output_supplement_revenue_halfyear",
            "output_supplement_profit_halfyear",
            "output_index_revenue_halfyear",
            "output_index_profit_halfyear",
            "output_workbook",
        ],
    )
    ensure_parent_dir(options["output_match_check"])
    ensure_parent_dir(options["output_routing_check"])
    ensure_parent_dir(options["output_supplement_revenue_halfyear"])
    ensure_parent_dir(options["output_supplement_profit_halfyear"])
    ensure_parent_dir(options["output_index_revenue_halfyear"])
    ensure_parent_dir(options["output_index_profit_halfyear"])
    ensure_parent_dir(options["output_workbook"])

    exclude_codes = [item.strip() for item in str(options.get("exclude_codes", "")).split(",") if item.strip()]
    constituents = load_index_constituents(options["input_constituents_workbook"], exclude_codes=exclude_codes)
    df_revenue_halfyear = pd.read_excel(options["input_revenue_halfyear"])
    df_profit_halfyear = pd.read_excel(options["input_profit_halfyear"])

    initial_summary, initial_missing = build_index_match_check(constituents, df_revenue_halfyear, df_profit_halfyear)

    df_year_type_raw, raw_metric_frames = load_index_raw_inputs(
        options.get("input_hsi_raw_workbook"),
        options.get("input_hstech_raw_workbook"),
    )
    revenue_raw = raw_metric_frames.get("营业收入", pd.DataFrame())
    profit_raw = raw_metric_frames.get("归母净利润", pd.DataFrame())

    route_summary, route_check = build_index_routing_check(initial_missing, df_year_type_raw, revenue_raw, profit_raw)
    routing_check_path = write_index_routing_check_workbook(route_summary, route_check, options["output_routing_check"])

    if route_check.empty:
        df_supplement_revenue_halfyear = pd.DataFrame(columns=df_revenue_halfyear.columns)
        df_supplement_profit_halfyear = pd.DataFrame(columns=df_profit_halfyear.columns)
    else:
        if (route_summary.loc[0, "是否允许继续补处理"] if not route_summary.empty else "否") != "是":
            match_check_path = write_index_match_check_workbook(initial_summary, initial_missing, options["output_match_check"])
            output_workbook = Path(options["output_workbook"])
            if output_workbook.exists():
                output_workbook.unlink()
            print(f"Done: {task_name or 'index_indicators'}")
            print(f"Routing check output: {routing_check_path}")
            print(f"Match check output: {match_check_path}")
            print("因缺失成分股路由检查未通过，计算已停止")
            raise RuntimeError("指数缺失成分股路由检查未通过，已停止指数同比计算")

        df_supplement_revenue_halfyear = build_index_supplement_halfyear(revenue_raw, route_check)
        df_supplement_profit_halfyear = build_index_supplement_halfyear(profit_raw, route_check)

    supplement_revenue_path = write_halfyear_workbook(
        df_supplement_revenue_halfyear,
        options["output_supplement_revenue_halfyear"],
    )
    supplement_profit_path = write_halfyear_workbook(
        df_supplement_profit_halfyear,
        options["output_supplement_profit_halfyear"],
    )

    df_index_revenue_halfyear = merge_index_halfyear_base_and_supplement(
        df_revenue_halfyear,
        df_supplement_revenue_halfyear,
    )
    df_index_profit_halfyear = merge_index_halfyear_base_and_supplement(
        df_profit_halfyear,
        df_supplement_profit_halfyear,
    )
    index_revenue_path = write_halfyear_workbook(df_index_revenue_halfyear, options["output_index_revenue_halfyear"])
    index_profit_path = write_halfyear_workbook(df_index_profit_halfyear, options["output_index_profit_halfyear"])

    df_summary, df_missing = build_index_match_check(constituents, df_index_revenue_halfyear, df_index_profit_halfyear)
    match_check_path = write_index_match_check_workbook(df_summary, df_missing, options["output_match_check"])

    if not df_missing.empty:
        output_workbook = Path(options["output_workbook"])
        if output_workbook.exists():
            output_workbook.unlink()
        print(f"Done: {task_name or 'index_indicators'}")
        print(f"Routing check output: {routing_check_path}")
        print(f"Supplement revenue output: {supplement_revenue_path}")
        print(f"Supplement profit output: {supplement_profit_path}")
        print(f"Index revenue output: {index_revenue_path}")
        print(f"Index profit output: {index_profit_path}")
        print(f"Match check output: {match_check_path}")
        print("因成分股未全部进入个股表，计算已停止")
        raise RuntimeError("成分股名单存在未匹配代码，已停止指数同比计算")

    df_revenue_yoy = build_index_yoy_report(df_index_revenue_halfyear, constituents)
    df_profit_yoy = build_index_yoy_report(df_index_profit_halfyear, constituents)
    output_workbook = write_index_yoy_workbook(df_revenue_yoy, df_profit_yoy, options["output_workbook"])

    print(f"Done: {task_name or 'index_indicators'}")
    print(f"Routing check output: {routing_check_path}")
    print(f"Supplement revenue output: {supplement_revenue_path}")
    print(f"Supplement profit output: {supplement_profit_path}")
    print(f"Index revenue output: {index_revenue_path}")
    print(f"Index profit output: {index_profit_path}")
    print(f"Match check output: {match_check_path}")
    print(f"Output workbook: {output_workbook}")
    return {
        "output_routing_check": routing_check_path,
        "output_supplement_revenue_halfyear": supplement_revenue_path,
        "output_supplement_profit_halfyear": supplement_profit_path,
        "output_index_revenue_halfyear": index_revenue_path,
        "output_index_profit_halfyear": index_profit_path,
        "output_match_check": match_check_path,
        "output_workbook": output_workbook,
        "revenue_rows": len(df_revenue_yoy),
        "profit_rows": len(df_profit_yoy),
    }


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_index_yoy_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
