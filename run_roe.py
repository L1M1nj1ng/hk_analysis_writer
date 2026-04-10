import argparse

import pandas as pd

from indicators.roe import (
    build_halfyear_roe_report,
    build_ttm_roe_report,
)


def build_parser():
    parser = argparse.ArgumentParser(description="基于半年归母净利润和半年净资产生成半年 ROE 及 TTM ROE 报表。")
    parser.add_argument(
        "--input-profit-halfyear",
        required=True,
        help="半年归母净利润 Excel 路径",
    )
    parser.add_argument(
        "--input-equity-halfyear",
        required=True,
        help="半年净资产 Excel 路径",
    )
    parser.add_argument(
        "--output-halfyear",
        required=True,
        help="半年 ROE 输出路径",
    )
    parser.add_argument(
        "--output-ttm",
        required=True,
        help="TTM ROE 输出路径",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_profit_halfyear = pd.read_excel(args.input_profit_halfyear)
    df_equity_halfyear = pd.read_excel(args.input_equity_halfyear)

    halfyear_report = build_halfyear_roe_report(df_profit_halfyear, df_equity_halfyear)
    ttm_report = build_ttm_roe_report(df_profit_halfyear, df_equity_halfyear)

    halfyear_report.to_excel(args.output_halfyear, index=False)
    ttm_report.to_excel(args.output_ttm, index=False)

    print("Done: roe")
    print(f"Halfyear rows: {len(halfyear_report)}")
    print(f"TTM rows: {len(ttm_report)}")
    print(f"Halfyear output: {args.output_halfyear}")
    print(f"TTM output: {args.output_ttm}")


if __name__ == "__main__":
    main()
