import argparse

from direct_disclosure.quarterly_from_reports import rebuild_quarters_from_direct_reports


def build_parser():
    parser = argparse.ArgumentParser(
        description="对披露完整季报的公司执行直接季度重组，当前已实现 CYT=3 规则。"
    )
    parser.add_argument(
        "--input-cumulative",
        required=True,
        help="单独拉取的原始累计披露 Excel 路径",
    )
    parser.add_argument(
        "--sheet-name",
        required=True,
        help="需要处理的 sheet 名称，例如 营业收入、归母净利润、营业成本",
    )
    parser.add_argument(
        "--output-quarterly",
        required=True,
        help="直拆后的自然年季度输出路径",
    )
    parser.add_argument(
        "--output-validation",
        required=True,
        help="回加校验结果输出路径",
    )
    parser.add_argument(
        "--output-candidates",
        required=True,
        help="直拆候选公司识别结果输出路径",
    )
    parser.add_argument(
        "--codes",
        default=None,
        help="可选，限定需要重组的代码列表，多个代码用逗号分隔",
    )
    parser.add_argument(
        "--supported-cyt",
        default="3",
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


def main():
    parser = build_parser()
    args = parser.parse_args()

    supported_cyt = _parse_supported_cyt(args.supported_cyt)
    df_quarterly, df_validation, df_candidates = rebuild_quarters_from_direct_reports(
        input_cumulative=args.input_cumulative,
        sheet_name=args.sheet_name,
        supported_cyt=supported_cyt,
        codes=args.codes,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    df_quarterly.to_excel(args.output_quarterly, index=False)
    df_validation.to_excel(args.output_validation, index=False)
    df_candidates.to_excel(args.output_candidates, index=False)

    candidate_count = int(df_candidates["支持直拆"].fillna(False).astype(bool).sum()) if "支持直拆" in df_candidates.columns else 0

    print(f"Done: {args.sheet_name}")
    print(f"Supported CYT: {supported_cyt}")
    print(f"Direct-disclosure candidates: {candidate_count}")
    print(f"Quarterly rows: {len(df_quarterly)}")
    print(f"Validation rows: {len(df_validation)}")
    print(f"Candidates output: {args.output_candidates}")
    print(f"Quarterly output: {args.output_quarterly}")
    print(f"Validation output: {args.output_validation}")


if __name__ == "__main__":
    main()
