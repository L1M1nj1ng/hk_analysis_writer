import argparse

from config_loader import ensure_parent_dir
from derived.halfyear_override import calculate_halfyear_override, write_halfyear_override_output


def build_parser():
    parser = argparse.ArgumentParser(description="对 CYT=1 且单季度完全没拆出来的公司执行半年频直通覆盖。")
    parser.add_argument("--input-halfyear", required=True, help="正常生成的半年频结果路径")
    parser.add_argument("--input-standard-workbook", required=True, help="港股标准主 workbook 路径")
    parser.add_argument("--input-missing-cases", required=True, help="missing_cases 名单路径")
    parser.add_argument("--metric-name", required=True, help="指标名，例如 营业收入 / 归母净利润 / 营业成本")
    parser.add_argument("--sheet-name", required=True, help="标准主 workbook 中对应指标的 sheet 名称")
    parser.add_argument("--output-halfyear-final", required=True, help="覆盖后的半年频结果路径")
    parser.add_argument("--output-audit", required=True, help="覆盖审计输出路径")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    ensure_parent_dir(args.output_halfyear_final)
    ensure_parent_dir(args.output_audit)

    df_final, df_audit = calculate_halfyear_override(
        input_halfyear=args.input_halfyear,
        input_standard_workbook=args.input_standard_workbook,
        input_missing_cases=args.input_missing_cases,
        metric_name=args.metric_name,
        sheet_name=args.sheet_name,
    )
    output_halfyear_final, output_audit = write_halfyear_override_output(
        df_halfyear_final=df_final,
        df_audit=df_audit,
        output_halfyear_final=args.output_halfyear_final,
        output_audit=args.output_audit,
    )

    print(f"Done: {args.metric_name}")
    print(f"Rows: {len(df_final)}")
    print(f"Halfyear output: {output_halfyear_final}")
    print(f"Audit output: {output_audit}")


if __name__ == "__main__":
    main()
