from __future__ import annotations

import argparse
from pathlib import Path

from postprocess.final_outputs import build_labeled_filename
from postprocess.indicator_packaging import package_indicator_workbook


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="将指标输出结果合并为一个 Excel，并按维度标题行做颜色美化。"
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        help="指标结果所在目录，例如 参考上一季度 或 均分 目录",
    )
    parser.add_argument(
        "--output-path",
        required=True,
        help="合并后的 Excel 输出路径",
    )
    parser.add_argument(
        "--channel-label",
        default=None,
        help="可选，若提供则在输出文件名后追加通道标签，例如 参考上一季度 / 均分",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    output_path = args.output_path
    if args.channel_label:
        output = Path(args.output_path)
        output_path = str(output.with_name(build_labeled_filename(output.name, args.channel_label)))

    result = package_indicator_workbook(
        input_dir=args.input_dir,
        output_path=output_path,
    )
    print(f"Done: {result['output_path']}")
    print(f"Sheets: {result['sheet_count']}")
    print("Included:")
    for name in result["sheets"]:
        print(f"- {name}")


if __name__ == "__main__":
    main()
