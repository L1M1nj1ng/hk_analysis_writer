import argparse

from config_loader import iter_section_tasks, load_project_config
from run_preprocess_ashare import run_preprocess_ashare_task
from run_preprocess_raw_workbook import run_preprocess_task
from run_derived import run_derived_task
from run_direct_disclosure import run_direct_disclosure_task
from run_direct_override import run_direct_override_task
from run_halfyear_override import run_halfyear_override_task
from run_indicators import run_indicator_task
from run_index_yoy import run_index_yoy_task
from run_missing_cases import run_missing_cases_task
from run_postprocess import run_postprocess_task
from run_quarterly import run_flow_task
from run_stock_quarterly import run_stock_task


SECTION_RUNNERS = {
    "preprocess": run_preprocess_task,
    "preprocess_a_share": run_preprocess_ashare_task,
    "flow": run_flow_task,
    "stock": run_stock_task,
    "direct_disclosure": run_direct_disclosure_task,
    "override": run_direct_override_task,
    "missing_cases": run_missing_cases_task,
    "derived": run_derived_task,
    "halfyear_override": run_halfyear_override_task,
    "indicators": run_indicator_task,
    "index_indicators": run_index_yoy_task,
    "postprocess": run_postprocess_task,
}
DEFAULT_SECTION_ORDER = [
    "preprocess",
    "preprocess_a_share",
    "flow",
    "stock",
    "direct_disclosure",
    "override",
    "missing_cases",
    "derived",
    "halfyear_override",
    "indicators",
    "index_indicators",
    "postprocess",
]


def build_parser():
    parser = argparse.ArgumentParser(description="基于统一 JSON 配置按顺序运行季度处理流水线。")
    parser.add_argument("--config", required=True, help="统一 JSON 配置文件路径")
    parser.add_argument(
        "--sections",
        default=None,
        help="可选，仅运行指定 section，多个 section 用逗号分隔，默认按标准顺序运行全部",
    )
    return parser


def _resolve_sections(value: str | None) -> list[str]:
    if value is None:
        return DEFAULT_SECTION_ORDER
    requested = [item.strip() for item in value.split(",") if item.strip()]
    return [section for section in DEFAULT_SECTION_ORDER if section in requested]


def main():
    parser = build_parser()
    args = parser.parse_args()

    config = load_project_config(args.config)
    sections = _resolve_sections(args.sections)

    for section_name in sections:
        runner = SECTION_RUNNERS[section_name]
        tasks = iter_section_tasks(config, section_name)
        for task_name, task_options in tasks:
            print(f"== Running {section_name}.{task_name} ==")
            runner(task_options, task_name=task_name)


if __name__ == "__main__":
    main()
