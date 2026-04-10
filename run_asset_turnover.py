import argparse

import pandas as pd

from indicators.asset_turnover import (
    build_asset_halfyear,
    build_ttm_asset_turnover_report,
)


def build_parser():
    parser = argparse.ArgumentParser(description="基于半年营业收入和半年总资产生成 TTM 总资产周转率报表。")
    parser.add_argument(
        "--input-revenue-halfyear",
        required=True,
        help="半年营业收入 Excel 路径",
    )
    parser.add_argument(
        "--input-assets",
        required=True,
        help="总资产原始 Excel 路径",
    )
    parser.add_argument(
        "--assets-sheet-name",
        default="总资产",
        help="总资产 sheet 名称，默认值为 总资产",
    )
    parser.add_argument(
        "--output-assets-halfyear",
        required=True,
        help="半年总资产输出路径",
    )
    parser.add_argument(
        "--output-ttm",
        required=True,
        help="TTM 总资产周转率输出路径",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_revenue_halfyear = pd.read_excel(args.input_revenue_halfyear)
    df_assets_halfyear = build_asset_halfyear(
        input_assets=args.input_assets,
        sheet_name=args.assets_sheet_name,
    )
    ttm_report = build_ttm_asset_turnover_report(df_revenue_halfyear, df_assets_halfyear)

    df_assets_halfyear.to_excel(args.output_assets_halfyear, index=False)
    ttm_report.to_excel(args.output_ttm, index=False)

    print("Done: asset turnover")
    print(f"Assets halfyear rows: {len(df_assets_halfyear)}")
    print(f"TTM rows: {len(ttm_report)}")
    print(f"Assets halfyear output: {args.output_assets_halfyear}")
    print(f"TTM output: {args.output_ttm}")


if __name__ == "__main__":
    main()
