from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from postprocess.final_outputs import build_labeled_filename, copy_labeled_output


DEFAULT_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]
HALFYEAR_COLUMN_RE = re.compile(r"^(\d{4})H([12])$")
DEFAULT_SHEET_MAPPING = {
    "营业收入": "营业收入",
    "归母净利润": "归母净利润",
    "营业成本": "营业成本",
    "净资产": "净资产",
}


def _sort_halfyear_columns(columns: list[str]) -> list[str]:
    parsed: list[tuple[int, int, str]] = []
    for col in columns:
        match = HALFYEAR_COLUMN_RE.fullmatch(str(col))
        if match:
            parsed.append((int(match.group(1)), int(match.group(2)), str(col)))
    parsed.sort()
    return [col for _, _, col in parsed]


def _trim_halfyear_columns(df: pd.DataFrame, start_year: int = 2009) -> pd.DataFrame:
    keep_cols: list[str] = [col for col in DEFAULT_INFO_COLUMNS if col in df.columns]
    halfyear_cols = _sort_halfyear_columns([str(col) for col in df.columns if HALFYEAR_COLUMN_RE.fullmatch(str(col))])
    keep_cols.extend(
        [col for col in halfyear_cols if int(col[:4]) >= start_year]
    )
    return df.loc[:, keep_cols].copy()


def build_company_workbook(
    sheet_frames: dict[str, pd.DataFrame],
    output_path: str | Path,
    channel_label: str | None = None,
    start_year: int = 2009,
) -> dict[str, str | list[str]]:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    written_sheets: list[str] = []
    with pd.ExcelWriter(output) as writer:
        for sheet_name, df in sheet_frames.items():
            trimmed = _trim_halfyear_columns(df, start_year=start_year)
            trimmed.to_excel(writer, sheet_name=sheet_name, index=False)
            written_sheets.append(sheet_name)

    result: dict[str, str | list[str]] = {
        "output_path": str(output),
        "sheets": written_sheets,
    }
    if channel_label:
        labeled_output = copy_labeled_output(output, channel_label=channel_label)
        result["labeled_output_path"] = labeled_output
    return result


def build_company_workbook_from_paths(
    input_revenue_halfyear: str | Path,
    input_profit_halfyear: str | Path,
    input_cost_halfyear: str | Path,
    input_equity_halfyear: str | Path,
    output_path: str | Path,
    channel_label: str | None = None,
    start_year: int = 2009,
) -> dict[str, str | list[str]]:
    sheet_frames = {
        "营业收入": pd.read_excel(input_revenue_halfyear),
        "归母净利润": pd.read_excel(input_profit_halfyear),
        "营业成本": pd.read_excel(input_cost_halfyear),
        "净资产": pd.read_excel(input_equity_halfyear),
    }
    return build_company_workbook(
        sheet_frames=sheet_frames,
        output_path=output_path,
        channel_label=channel_label,
        start_year=start_year,
    )
