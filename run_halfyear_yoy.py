import argparse

import pandas as pd

from indicators.yoy import build_halfyear_yoy_report


def build_parser():
    parser = argparse.ArgumentParser(description="基于半年频数据生成同比分析报表。")
    parser.add_argument(
        "--input-halfyear",
        required=True,
        help="输入半年频 Excel 路径",
    )
    parser.add_argument(
        "--output-path",
        required=True,
        help="输出同比报表 Excel 路径",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_halfyear = pd.read_excel(args.input_halfyear)
    report = build_halfyear_yoy_report(df_halfyear)
    report.to_excel(args.output_path, index=False)

    print(f"Done: {args.input_halfyear}")
    print(f"Rows: {len(report)}")
    print(f"Output: {args.output_path}")


if __name__ == "__main__":
    main()
