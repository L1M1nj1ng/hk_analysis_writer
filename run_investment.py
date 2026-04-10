import argparse

import pandas as pd

from indicators.investment import (
    build_capex_yearly_from_quarterly,
    build_cwip_yearly,
    build_investment_proxy_yearly,
    build_yearly_yoy_report,
    invalidate_sparse_years,
)


def build_parser():
    parser = argparse.ArgumentParser(description="生成年度资本开支、年末在建工程、年度投资代理值及其同比报表。")
    parser.add_argument(
        "--input-capex-quarterly",
        required=True,
        help="资本开支季度/报告期视图 Excel 路径",
    )
    parser.add_argument(
        "--input-workbook",
        required=True,
        help="包含在建工程原始 sheet 的 Excel 路径",
    )
    parser.add_argument(
        "--cwip-sheet-name",
        default="在建工程",
        help="在建工程 sheet 名称，默认值为 在建工程",
    )
    parser.add_argument(
        "--output-capex-yearly",
        required=True,
        help="年度资本开支输出路径",
    )
    parser.add_argument(
        "--output-cwip-yearly",
        required=True,
        help="年末在建工程输出路径",
    )
    parser.add_argument(
        "--output-proxy-yearly",
        required=True,
        help="年度投资代理值输出路径",
    )
    parser.add_argument(
        "--output-capex-yoy",
        required=True,
        help="年度资本开支同比输出路径",
    )
    parser.add_argument(
        "--output-cwip-yoy",
        required=True,
        help="在建工程同比输出路径",
    )
    parser.add_argument(
        "--output-proxy-yoy",
        required=True,
        help="年度投资代理值同比输出路径",
    )
    parser.add_argument(
        "--min-nonzero-count",
        type=int,
        default=10,
        help="年度非零样本数阈值，低于该阈值的年份将被整体置空，默认值为 10",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_capex_quarterly = pd.read_excel(args.input_capex_quarterly)
    df_capex_yearly = build_capex_yearly_from_quarterly(df_capex_quarterly)
    df_cwip_yearly = build_cwip_yearly(args.input_workbook, sheet_name=args.cwip_sheet_name)
    df_proxy_yearly = build_investment_proxy_yearly(df_capex_yearly, df_cwip_yearly)

    df_capex_yearly_filtered, capex_stats = invalidate_sparse_years(df_capex_yearly, min_nonzero_count=args.min_nonzero_count)
    df_cwip_yearly_filtered, cwip_stats = invalidate_sparse_years(df_cwip_yearly, min_nonzero_count=args.min_nonzero_count)
    df_proxy_yearly_filtered, proxy_stats = invalidate_sparse_years(df_proxy_yearly, min_nonzero_count=args.min_nonzero_count)

    capex_yoy = build_yearly_yoy_report(df_capex_yearly_filtered)
    cwip_yoy = build_yearly_yoy_report(df_cwip_yearly_filtered)
    proxy_yoy = build_yearly_yoy_report(df_proxy_yearly_filtered)

    df_capex_yearly_filtered.to_excel(args.output_capex_yearly, index=False)
    df_cwip_yearly_filtered.to_excel(args.output_cwip_yearly, index=False)
    df_proxy_yearly_filtered.to_excel(args.output_proxy_yearly, index=False)
    capex_yoy.to_excel(args.output_capex_yoy, index=False)
    cwip_yoy.to_excel(args.output_cwip_yoy, index=False)
    proxy_yoy.to_excel(args.output_proxy_yoy, index=False)

    print("Done: investment indicators")
    print(f"Capex yearly rows: {len(df_capex_yearly_filtered)}")
    print(f"CWIP yearly rows: {len(df_cwip_yearly_filtered)}")
    print(f"Proxy yearly rows: {len(df_proxy_yearly_filtered)}")
    print(f"Capex invalid years: {[year for year, stats in capex_stats.items() if stats['invalidated']]}")
    print(f"CWIP invalid years: {[year for year, stats in cwip_stats.items() if stats['invalidated']]}")
    print(f"Proxy invalid years: {[year for year, stats in proxy_stats.items() if stats['invalidated']]}")
    print(f"Capex yearly output: {args.output_capex_yearly}")
    print(f"CWIP yearly output: {args.output_cwip_yearly}")
    print(f"Proxy yearly output: {args.output_proxy_yearly}")
    print(f"Capex yoy output: {args.output_capex_yoy}")
    print(f"CWIP yoy output: {args.output_cwip_yoy}")
    print(f"Proxy yoy output: {args.output_proxy_yoy}")


if __name__ == "__main__":
    main()
