from __future__ import annotations

import argparse

from postprocess.final_outputs import finalize_channel_outputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="为双通道最终输出生成带通道标签的文件名副本。"
    )
    parser.add_argument(
        "--input-individual-workbook",
        required=True,
        help="个股输出 workbook 路径，例如 港股个股.xlsx",
    )
    parser.add_argument(
        "--input-indicator-summary",
        required=True,
        help="指标汇总 workbook 路径，例如 指标结果汇总.xlsx",
    )
    parser.add_argument(
        "--channel-label",
        required=True,
        help="通道标签，例如 参考上一季度 / 均分",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="可选，带标签副本的输出目录，默认与原文件同目录",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    result = finalize_channel_outputs(
        input_individual_workbook=args.input_individual_workbook,
        input_indicator_summary=args.input_indicator_summary,
        channel_label=args.channel_label,
        output_dir=args.output_dir,
    )
    print(f"Individual output: {result['individual_output']}")
    print(f"Indicator output: {result['indicator_output']}")


if __name__ == "__main__":
    main()
