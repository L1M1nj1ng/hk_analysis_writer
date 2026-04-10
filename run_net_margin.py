import argparse

import pandas as pd

from indicators.net_margin import (
    build_halfyear_net_margin_report,
    build_ttm_net_margin_report,
)


def build_parser():
    parser = argparse.ArgumentParser(description="基于半年营业收入和半年归母净利润生成半年销售净利率及 TTM 销售净利率报表。")
    parser.add_argument(
        "--input-revenue-halfyear",
        required=True,
        help="半年营业收入 Excel 路径",
    )
    parser.add_argument(
        "--input-profit-halfyear",
        required=True,
        help="半年归母净利润 Excel 路径",
    )
    parser.add_argument(
        "--output-halfyear",
        required=True,
        help="半年销售净利率输出路径",
    )
    parser.add_argument(
        "--output-ttm",
        required=True,
        help="TTM 销售净利率输出路径",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_revenue_halfyear = pd.read_excel(args.input_revenue_halfyear)
    df_profit_halfyear = pd.read_excel(args.input_profit_halfyear)

    halfyear_report = build_halfyear_net_margin_report(df_revenue_halfyear, df_profit_halfyear)
    ttm_report = build_ttm_net_margin_report(df_revenue_halfyear, df_profit_halfyear)

    halfyear_report.to_excel(args.output_halfyear, index=False)
    ttm_report.to_excel(args.output_ttm, index=False)

    print("Done: net margin")
    print(f"Halfyear rows: {len(halfyear_report)}")
    print(f"TTM rows: {len(ttm_report)}")
    print(f"Halfyear output: {args.output_halfyear}")
    print(f"TTM output: {args.output_ttm}")


if __name__ == "__main__":
    main()
