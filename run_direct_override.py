import argparse

from config_loader import ensure_parent_dir, load_project_config, resolve_task_config
from direct_disclosure.override import build_direct_override


def build_parser():
    parser = argparse.ArgumentParser(
        description="使用季报直拆结果覆盖主流程季度结果，并输出覆盖审计表。"
    )
    parser.add_argument("--config", default=None, help="统一 JSON 配置文件路径")
    parser.add_argument("--task", default=None, help="配置文件中的 override 任务名")
    parser.add_argument("--input-main-quarterly", default=None, help="主流程季度结果 Excel 路径")
    parser.add_argument("--input-direct-quarterly", default=None, help="季报直拆季度结果 Excel 路径")
    parser.add_argument("--output-final-quarterly", default=None, help="覆盖后的最终季度结果输出路径")
    parser.add_argument("--output-override-audit", default=None, help="覆盖审计表输出路径")
    parser.add_argument("--codes", default=None, help="可选，仅覆盖指定代码，多个代码用逗号分隔")
    parser.add_argument(
        "--source-label",
        default=None,
        help="覆盖来源标签，默认值为 direct_disclosure",
    )
    return parser


def _validate_required(options: dict, required_fields: list[str]) -> None:
    missing = [field for field in required_fields if options.get(field) in (None, "")]
    if missing:
        raise ValueError(f"缺少必需参数: {missing}")


def _load_task_options(args) -> tuple[str | None, dict]:
    options = {}
    task_name = args.task
    if args.config:
        config = load_project_config(args.config)
        task_name, options = resolve_task_config(config, "override", task_name)

    cli_values = {
        "input_main_quarterly": args.input_main_quarterly,
        "input_direct_quarterly": args.input_direct_quarterly,
        "output_final_quarterly": args.output_final_quarterly,
        "output_override_audit": args.output_override_audit,
        "codes": args.codes,
        "source_label": args.source_label,
    }
    for key, value in cli_values.items():
        if value is not None:
            options[key] = value

    if "source_label" not in options:
        options["source_label"] = "direct_disclosure"

    return task_name, options


def run_direct_override_task(options: dict, task_name: str | None = None):
    _validate_required(
        options,
        ["input_main_quarterly", "input_direct_quarterly", "output_final_quarterly", "output_override_audit"],
    )
    ensure_parent_dir(options["output_final_quarterly"])
    ensure_parent_dir(options["output_override_audit"])

    df_final, df_audit = build_direct_override(
        input_main_quarterly=options["input_main_quarterly"],
        input_direct_quarterly=options["input_direct_quarterly"],
        codes=options.get("codes"),
        source_label=options.get("source_label", "direct_disclosure"),
    )

    df_final.to_excel(options["output_final_quarterly"], index=False)
    df_audit.to_excel(options["output_override_audit"], index=False)

    override_count = 0
    if "是否发生覆盖" in df_audit.columns:
        override_count = int(df_audit["是否发生覆盖"].fillna(False).astype(bool).sum())

    print(f"Done: {task_name or 'direct override'}")
    print(f"Final rows: {len(df_final)}")
    print(f"Audit rows: {len(df_audit)}")
    print(f"Overrides applied: {override_count}")
    print(f"Final output: {options['output_final_quarterly']}")
    print(f"Audit output: {options['output_override_audit']}")
    return df_final, df_audit


def main():
    parser = build_parser()
    args = parser.parse_args()
    task_name, options = _load_task_options(args)
    run_direct_override_task(options, task_name=task_name)


if __name__ == "__main__":
    main()
