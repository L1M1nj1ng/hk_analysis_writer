from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from postprocess.final_outputs import copy_labeled_output


INDICATOR_FILE_ORDER = [
    "半年营业收入同比.xlsx",
    "半年归母净利润同比.xlsx",
    "半年毛利率.xlsx",
    "TTM半年毛利率.xlsx",
    "半年销售净利率.xlsx",
    "TTM半年销售净利率.xlsx",
    "半年ROE.xlsx",
    "TTM半年ROE.xlsx",
    "TTM总资产周转率_半年频.xlsx",
    "年度资本开支同比.xlsx",
    "在建工程同比.xlsx",
    "年度投资代理值同比.xlsx",
]

DIMENSION_FILL_MAP = {
    "总体": "1F4E79",
    "非金融": "2E7D32",
    "一级行业": "8E5A2B",
    "二级行业": "7B1FA2",
    "风格": "AD1457",
}

HEADER_FILL = PatternFill(fill_type="solid", fgColor="D9E2F3")
HEADER_FONT = Font(bold=True, color="1F1F1F")
SECTION_FONT = Font(bold=True, color="FFFFFF")
SECTION_ALIGNMENT = Alignment(horizontal="left", vertical="center")
BODY_ALIGNMENT = Alignment(horizontal="center", vertical="center")
TEXT_ALIGNMENT = Alignment(horizontal="left", vertical="center")

HALFYEAR_COLUMN_RE = re.compile(r"^(\d{4})H([12])$")
YEAR_COLUMN_RE = re.compile(r"^(\d{4})$")


def list_indicator_files(input_dir: str | Path) -> list[Path]:
    directory = Path(input_dir)
    existing = []
    for filename in INDICATOR_FILE_ORDER:
        path = directory / filename
        if path.exists():
            existing.append(path)
    return existing


def trim_output_columns(df: pd.DataFrame, start_halfyear_year: int = 2010) -> pd.DataFrame:
    keep_cols: list[str] = []
    for col in df.columns:
        text = str(col)
        halfyear_match = HALFYEAR_COLUMN_RE.match(text)
        if halfyear_match:
            year = int(halfyear_match.group(1))
            if year >= start_halfyear_year:
                keep_cols.append(col)
            continue

        year_match = YEAR_COLUMN_RE.match(text)
        if year_match:
            year = int(year_match.group(1))
            if year >= start_halfyear_year:
                keep_cols.append(col)
            continue

        keep_cols.append(col)

    return df.loc[:, keep_cols].copy()


def sanitize_sheet_name(name: str, used_names: set[str]) -> str:
    cleaned = re.sub(r"[:\\\\/?*\\[\\]]", "_", name)
    cleaned = cleaned[:31] or "Sheet"
    candidate = cleaned
    idx = 1
    while candidate in used_names:
        suffix = f"_{idx}"
        candidate = f"{cleaned[:31-len(suffix)]}{suffix}"
        idx += 1
    used_names.add(candidate)
    return candidate


def _is_section_row(row: pd.Series) -> bool:
    first = row.iloc[0] if len(row) >= 1 else None
    second = row.iloc[1] if len(row) >= 2 else None
    return pd.notna(first) and (pd.isna(second) or str(second).strip() == "")


def _auto_width(values: list[object], min_width: int = 10, max_width: int = 24) -> int:
    rendered = ["" if pd.isna(v) else str(v) for v in values]
    width = max((len(v) for v in rendered), default=min_width) + 2
    return max(min_width, min(width, max_width))


def write_indicator_sheet(workbook: Workbook, df: pd.DataFrame, sheet_name: str):
    ws = workbook.create_sheet(title=sheet_name)

    headers = list(df.columns)
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = BODY_ALIGNMENT

    for _, row in df.iterrows():
        values = [None if pd.isna(v) else v for v in row.tolist()]
        ws.append(values)

    total_cols = len(headers)
    for row_idx in range(2, ws.max_row + 1):
        first_value = ws.cell(row=row_idx, column=1).value
        second_value = ws.cell(row=row_idx, column=2).value if total_cols >= 2 else None
        is_section = first_value not in (None, "") and second_value in (None, "")

        if is_section:
            fill_color = DIMENSION_FILL_MAP.get(str(first_value), "5B5B5B")
            fill = PatternFill(fill_type="solid", fgColor=fill_color)
            for col_idx in range(1, total_cols + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.fill = fill
                cell.font = SECTION_FONT
                cell.alignment = SECTION_ALIGNMENT
        else:
            ws.cell(row=row_idx, column=1).alignment = TEXT_ALIGNMENT
            if total_cols >= 2:
                ws.cell(row=row_idx, column=2).alignment = TEXT_ALIGNMENT
            for col_idx in range(3, total_cols + 1):
                ws.cell(row=row_idx, column=col_idx).alignment = BODY_ALIGNMENT

    for idx, column in enumerate(headers, start=1):
        series_values = [column] + df.iloc[:, idx - 1].tolist()
        ws.column_dimensions[get_column_letter(idx)].width = _auto_width(series_values)

    ws.freeze_panes = "C2" if total_cols >= 3 else "A2"
    ws.auto_filter.ref = ws.dimensions


def package_indicator_workbook(
    input_dir: str | Path,
    output_path: str | Path,
    channel_label: str | None = None,
) -> dict:
    files = list_indicator_files(input_dir)
    if not files:
        raise FileNotFoundError(f"未在目录中找到可打包的指标文件: {input_dir}")

    workbook = Workbook()
    default_sheet = workbook.active
    workbook.remove(default_sheet)

    used_sheet_names: set[str] = set()
    included_files: list[str] = []
    for path in files:
        df = pd.read_excel(path)
        df = trim_output_columns(df, start_halfyear_year=2010)
        sheet_name = sanitize_sheet_name(path.stem, used_sheet_names)
        write_indicator_sheet(workbook, df, sheet_name)
        included_files.append(path.name)

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)

    result = {
        "output_path": str(output),
        "sheet_count": len(included_files),
        "sheets": included_files,
    }
    if channel_label:
        result["labeled_output_path"] = copy_labeled_output(output, channel_label=channel_label)
    return result
