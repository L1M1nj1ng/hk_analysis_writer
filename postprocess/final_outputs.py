from __future__ import annotations

import shutil
from pathlib import Path


def build_labeled_filename(filename: str, channel_label: str) -> str:
    path = Path(filename)
    suffix = path.suffix or ".xlsx"
    stem = path.stem if path.suffix else filename
    return f"{stem}_{channel_label}{suffix}"


def copy_labeled_output(
    input_path: str | Path,
    channel_label: str,
    output_dir: str | Path | None = None,
) -> str:
    source = Path(input_path)
    target_dir = Path(output_dir) if output_dir is not None else source.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / build_labeled_filename(source.name, channel_label)
    shutil.copy2(source, target)
    return str(target)


def finalize_channel_outputs(
    input_individual_workbook: str | Path,
    input_indicator_summary: str | Path,
    channel_label: str,
    output_dir: str | Path | None = None,
) -> dict[str, str]:
    individual_output = copy_labeled_output(
        input_path=input_individual_workbook,
        channel_label=channel_label,
        output_dir=output_dir,
    )
    indicator_output = copy_labeled_output(
        input_path=input_indicator_summary,
        channel_label=channel_label,
        output_dir=output_dir,
    )
    return {
        "individual_output": individual_output,
        "indicator_output": indicator_output,
    }

