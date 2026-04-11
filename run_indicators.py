import argparse

import pandas as pd

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from indicators.asset_turnover import build_ttm_asset_turnover_report
from indicators.gross_margin import (
    build_halfyear_gross_margin_report,
    build_ttm_gross_margin_report,
)
from indicators.investment import (
    build_capex_yearly_from_quarterly,
    build_cwip_yearly,
    build_investment_proxy_yearly,
    build_yearly_yoy_report,
    invalidate_sparse_years,
)
from indicators.net_margin import (
    build_halfyear_net_margin_report,
    build_ttm_net_margin_report,
)
from indicators.roe import build_halfyear_roe_report, build_ttm_roe_report
from indicators.yoy import build_halfyear_yoy_report


SUPPORTED_KINDS = ("yoy", "gross_margin", "net_margin", "roe", "asset_turnover", "investment")


def build_parser():
    parser = argparse.ArgumentParser(description="基于统一配置生成指标报表。")
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 indicators 任务名")
    parser.add_argument(
        "--kind",
        choices=SUPPORTED_KINDS,
        default=None,
        help="任务类型：yoy / gross_margin / net_margin / roe / asset_turnover / investment",
    )
    parser.add_argument("--input-halfyear", default=None, help="半年基础表路径，适用于 yoy")
    parser.add_argument("--input-revenue-halfyear", default=None, help="半年营业收入路径")
    parser.add_argument("--input-cost-halfyear", default=None, help="半年营业成本路径")
    parser.add_argument("--input-profit-halfyear", default=None, help="半年归母净利润路径")
    parser.add_argument("--input-equity-halfyear", default=None, help="半年净资产路径")
    parser.add_argument("--input-assets-halfyear", default=None, help="半年总资产路径")
    parser.add_argument("--input-capex-quarterly", default=None, help="资本开支季度/报告期视图路径")
    parser.add_argument("--input-workbook", default=None, help="包含在建工程 sheet 的 workbook 路径")
    parser.add_argument("--cwip-sheet-name", default=None, help="在建工程 sheet 名称")
    parser.add_argument("--output-path", default=None, help="单输出任务结果路径")
    parser.add_argument("--output-halfyear", default=None, help="半年指标输出路径")
    parser.add_argument("--output-ttm", default=None, help="TTM 指标输出路径")
    parser.add_argument("--output-capex-yearly", default=None, help="年度资本开支输出路径")
    parser.add_argument("--output-cwip-yearly", default=None, help="年末在建工程输出路径")
    parser.add_argument("--output-proxy-yearly", default=None, help="年度投资代理值输出路径")
    parser.add_argument("--output-capex-yoy", default=None, help="年度资本开支同比输出路径")
    parser.add_argument("--output-cwip-yoy", default=None, help="在建工程同比输出路径")
    parser.add_argument("--output-proxy-yoy", default=None, help="年度投资代理值同比输出路径")
    parser.add_argument("--min-nonzero-count", type=int, default=None, help="年度投资指标非零样本数阈值")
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
        task_name, options = resolve_task_config(config, "indicators", task_name)

    cli_values = {
        "kind": args.kind,
        "input_halfyear": args.input_halfyear,
        "input_revenue_halfyear": args.input_revenue_halfyear,
        "input_cost_halfyear": args.input_cost_halfyear,
        "input_profit_halfyear": args.input_profit_halfyear,
        "input_equity_halfyear": args.input_equity_halfyear,
        "input_assets_halfyear": args.input_assets_halfyear,
        "input_capex_quarterly": args.input_capex_quarterly,
        "input_workbook": args.input_workbook,
        "cwip_sheet_name": args.cwip_sheet_name,
        "output_path": args.output_path,
        "output_halfyear": args.output_halfyear,
        "output_ttm": args.output_ttm,
        "output_capex_yearly": args.output_capex_yearly,
        "output_cwip_yearly": args.output_cwip_yearly,
        "output_proxy_yearly": args.output_proxy_yearly,
        "output_capex_yoy": args.output_capex_yoy,
        "output_cwip_yoy": args.output_cwip_yoy,
        "output_proxy_yoy": args.output_proxy_yoy,
        "min_nonzero_count": args.min_nonzero_count,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if "cwip_sheet_name" not in options:
        options["cwip_sheet_name"] = "在建工程"
    if "min_nonzero_count" not in options:
        options["min_nonzero_count"] = 10

    return task_name, options


def _write_single_output(df: pd.DataFrame, output_path: str) -> str:
    ensure_parent_dir(output_path)
    df.to_excel(output_path, index=False)
    return output_path


def _write_dual_output(df_halfyear: pd.DataFrame, df_ttm: pd.DataFrame, output_halfyear: str, output_ttm: str) -> tuple[str, str]:
    ensure_parent_dir(output_halfyear)
    ensure_parent_dir(output_ttm)
    df_halfyear.to_excel(output_halfyear, index=False)
    df_ttm.to_excel(output_ttm, index=False)
    return output_halfyear, output_ttm


def run_indicator_task(options: dict, task_name: str | None = None):
    _validate_required(options, ["kind"])
    kind = options["kind"]

    if kind == "yoy":
        _validate_required(options, ["input_halfyear", "output_path"])
        df_halfyear = pd.read_excel(options["input_halfyear"])
        df_result = build_halfyear_yoy_report(df_halfyear)
        final_output = _write_single_output(df_result, options["output_path"])
        print(f"Done: {task_name or kind}")
        print(f"Rows: {len(df_result)}")
        print(f"Output: {final_output}")
        return {"output_path": final_output, "rows": len(df_result)}

    if kind == "gross_margin":
        _validate_required(options, ["input_revenue_halfyear", "input_cost_halfyear", "output_halfyear", "output_ttm"])
        df_revenue = pd.read_excel(options["input_revenue_halfyear"])
        df_cost = pd.read_excel(options["input_cost_halfyear"])
        df_halfyear = build_halfyear_gross_margin_report(df_revenue, df_cost)
        df_ttm = build_ttm_gross_margin_report(df_revenue, df_cost)
        output_halfyear, output_ttm = _write_dual_output(df_halfyear, df_ttm, options["output_halfyear"], options["output_ttm"])
        print(f"Done: {task_name or kind}")
        print(f"Halfyear rows: {len(df_halfyear)}")
        print(f"TTM rows: {len(df_ttm)}")
        print(f"Halfyear output: {output_halfyear}")
        print(f"TTM output: {output_ttm}")
        return {"output_halfyear": output_halfyear, "output_ttm": output_ttm}

    if kind == "net_margin":
        _validate_required(options, ["input_revenue_halfyear", "input_profit_halfyear", "output_halfyear", "output_ttm"])
        df_revenue = pd.read_excel(options["input_revenue_halfyear"])
        df_profit = pd.read_excel(options["input_profit_halfyear"])
        df_halfyear = build_halfyear_net_margin_report(df_revenue, df_profit)
        df_ttm = build_ttm_net_margin_report(df_revenue, df_profit)
        output_halfyear, output_ttm = _write_dual_output(df_halfyear, df_ttm, options["output_halfyear"], options["output_ttm"])
        print(f"Done: {task_name or kind}")
        print(f"Halfyear rows: {len(df_halfyear)}")
        print(f"TTM rows: {len(df_ttm)}")
        print(f"Halfyear output: {output_halfyear}")
        print(f"TTM output: {output_ttm}")
        return {"output_halfyear": output_halfyear, "output_ttm": output_ttm}

    if kind == "roe":
        _validate_required(options, ["input_profit_halfyear", "input_equity_halfyear", "output_halfyear", "output_ttm"])
        df_profit = pd.read_excel(options["input_profit_halfyear"])
        df_equity = pd.read_excel(options["input_equity_halfyear"])
        df_halfyear = build_halfyear_roe_report(df_profit, df_equity)
        df_ttm = build_ttm_roe_report(df_profit, df_equity)
        output_halfyear, output_ttm = _write_dual_output(df_halfyear, df_ttm, options["output_halfyear"], options["output_ttm"])
        print(f"Done: {task_name or kind}")
        print(f"Halfyear rows: {len(df_halfyear)}")
        print(f"TTM rows: {len(df_ttm)}")
        print(f"Halfyear output: {output_halfyear}")
        print(f"TTM output: {output_ttm}")
        return {"output_halfyear": output_halfyear, "output_ttm": output_ttm}

    if kind == "asset_turnover":
        _validate_required(options, ["input_revenue_halfyear", "input_assets_halfyear", "output_path"])
        df_revenue = pd.read_excel(options["input_revenue_halfyear"])
        df_assets = pd.read_excel(options["input_assets_halfyear"])
        df_result = build_ttm_asset_turnover_report(df_revenue, df_assets)
        final_output = _write_single_output(df_result, options["output_path"])
        print(f"Done: {task_name or kind}")
        print(f"Rows: {len(df_result)}")
        print(f"Output: {final_output}")
        return {"output_path": final_output, "rows": len(df_result)}

    if kind == "investment":
        required_fields = [
            "input_capex_quarterly",
            "input_workbook",
            "output_capex_yearly",
            "output_cwip_yearly",
            "output_proxy_yearly",
            "output_capex_yoy",
            "output_cwip_yoy",
            "output_proxy_yoy",
        ]
        _validate_required(options, required_fields)
        df_capex_quarterly = pd.read_excel(options["input_capex_quarterly"])
        df_capex_yearly = build_capex_yearly_from_quarterly(df_capex_quarterly)
        df_cwip_yearly = build_cwip_yearly(options["input_workbook"], sheet_name=options.get("cwip_sheet_name", "在建工程"))
        df_proxy_yearly = build_investment_proxy_yearly(df_capex_yearly, df_cwip_yearly)

        df_capex_yearly_filtered, capex_stats = invalidate_sparse_years(
            df_capex_yearly, min_nonzero_count=options.get("min_nonzero_count", 10)
        )
        df_cwip_yearly_filtered, cwip_stats = invalidate_sparse_years(
            df_cwip_yearly, min_nonzero_count=options.get("min_nonzero_count", 10)
        )
        df_proxy_yearly_filtered, proxy_stats = invalidate_sparse_years(
            df_proxy_yearly, min_nonzero_count=options.get("min_nonzero_count", 10)
        )

        capex_yoy = build_yearly_yoy_report(df_capex_yearly_filtered)
        cwip_yoy = build_yearly_yoy_report(df_cwip_yearly_filtered)
        proxy_yoy = build_yearly_yoy_report(df_proxy_yearly_filtered)

        for path in [
            options["output_capex_yearly"],
            options["output_cwip_yearly"],
            options["output_proxy_yearly"],
            options["output_capex_yoy"],
            options["output_cwip_yoy"],
            options["output_proxy_yoy"],
        ]:
            ensure_parent_dir(path)

        df_capex_yearly_filtered.to_excel(options["output_capex_yearly"], index=False)
        df_cwip_yearly_filtered.to_excel(options["output_cwip_yearly"], index=False)
        df_proxy_yearly_filtered.to_excel(options["output_proxy_yearly"], index=False)
        capex_yoy.to_excel(options["output_capex_yoy"], index=False)
        cwip_yoy.to_excel(options["output_cwip_yoy"], index=False)
        proxy_yoy.to_excel(options["output_proxy_yoy"], index=False)

        print(f"Done: {task_name or kind}")
        print(f"Capex invalid years: {[year for year, stats in capex_stats.items() if stats['invalidated']]}")
        print(f"CWIP invalid years: {[year for year, stats in cwip_stats.items() if stats['invalidated']]}")
        print(f"Proxy invalid years: {[year for year, stats in proxy_stats.items() if stats['invalidated']]}")
        print(f"Proxy yoy output: {options['output_proxy_yoy']}")
        return {
            "output_capex_yearly": options["output_capex_yearly"],
            "output_cwip_yearly": options["output_cwip_yearly"],
            "output_proxy_yearly": options["output_proxy_yearly"],
            "output_capex_yoy": options["output_capex_yoy"],
            "output_cwip_yoy": options["output_cwip_yoy"],
            "output_proxy_yoy": options["output_proxy_yoy"],
        }

    raise ValueError(f"不支持的 indicators kind: {kind}")


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_indicator_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
