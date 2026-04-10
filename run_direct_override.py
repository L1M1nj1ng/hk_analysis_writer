import argparse

from direct_disclosure.override import build_direct_override


def build_parser():
    parser = argparse.ArgumentParser(
        description="使用季报直拆结果覆盖主流程季度结果，并输出覆盖审计表。"
    )
    parser.add_argument("--input-main-quarterly", required=True, help="主流程季度结果 Excel 路径")
    parser.add_argument("--input-direct-quarterly", required=True, help="季报直拆季度结果 Excel 路径")
    parser.add_argument("--output-final-quarterly", required=True, help="覆盖后的最终季度结果输出路径")
    parser.add_argument("--output-override-audit", required=True, help="覆盖审计表输出路径")
    parser.add_argument("--codes", default=None, help="可选，仅覆盖指定代码，多个代码用逗号分隔")
    parser.add_argument(
        "--source-label",
        default="direct_disclosure",
        help="覆盖来源标签，默认值为 direct_disclosure",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    df_final, df_audit = build_direct_override(
        input_main_quarterly=args.input_main_quarterly,
        input_direct_quarterly=args.input_direct_quarterly,
        codes=args.codes,
        source_label=args.source_label,
    )

    df_final.to_excel(args.output_final_quarterly, index=False)
    df_audit.to_excel(args.output_override_audit, index=False)

    override_count = 0
    if "是否发生覆盖" in df_audit.columns:
        override_count = int(df_audit["是否发生覆盖"].fillna(False).astype(bool).sum())

    print("Done: direct override")
    print(f"Final rows: {len(df_final)}")
    print(f"Audit rows: {len(df_audit)}")
    print(f"Overrides applied: {override_count}")
    print(f"Final output: {args.output_final_quarterly}")
    print(f"Audit output: {args.output_override_audit}")


if __name__ == "__main__":
    main()
