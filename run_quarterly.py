import argparse

from quarterly_split import calculate_quarterly_split, write_quarterly_split_output


def build_parser():
    parser = argparse.ArgumentParser(
        description="将港股个股累计值按A股申万二级行业权重拆分为单季度数据。"
    )
    parser.add_argument(
        "--input-quarterly",
        required=True,
        help="输入1：A股申万二级行业历史季度数据 Excel 路径",
    )
    parser.add_argument(
        "--input-cumulative",
        required=True,
        help="输入2：港股个股累计值数据 Excel 路径",
    )
    parser.add_argument(
        "--sheet-name",
        required=True,
        help="需要处理的 sheet 名称，例如 营业收入 或 归母净利润",
    )
    parser.add_argument(
        "--output-path",
        required=True,
        help="输出 Excel 路径",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="起始年份，默认自动识别",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="结束年份，默认自动识别",
    )
    parser.add_argument(
        "--no-timestamp",
        action="store_true",
        help="输出文件名不附加时间戳",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_final_all = calculate_quarterly_split(
        input_quarterly=args.input_quarterly,
        input_cumulative=args.input_cumulative,
        sheet_name=args.sheet_name,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    final_output_path = write_quarterly_split_output(
        df_final_all=df_final_all,
        output_path=args.output_path,
        use_timestamp=not args.no_timestamp,
    )

    print(f"Done: {args.sheet_name}")
    print(f"Rows: {len(df_final_all)}")
    print(f"Output: {final_output_path}")


if __name__ == "__main__":
    main()
