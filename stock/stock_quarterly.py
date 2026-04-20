"""
Utilities for stock-data quarterly standardization.

This module is designed for point-in-time metrics such as net assets.
Unlike flow-data processing, stock-data processing maps report dates to
standard quarter endpoints and fills missing quarters to build a
consistent panel.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_INFO_COLS = ["代码", "二级行业", "是否日历年"]
OPTIONAL_INFO_COLS = ["证券", "一级行业", "风格"]
DEFAULT_INFO_COLS = REQUIRED_INFO_COLS + OPTIONAL_INFO_COLS
SUPPORTED_CALENDAR_TYPES = (1, 2, 3, 4)
REPORT_DATE_TO_QUARTER = {
    1: {"06-30": (0, 2), "12-31": (0, 4)},
    2: {"06-30": (-1, 4), "12-31": (0, 2)},
    3: {"06-30": (-1, 3), "12-31": (0, 1)},
    4: {"06-30": (0, 1), "12-31": (0, 3)},
}
REPORT_ONLY_DATE_TO_QUARTER = {"06-30": 2, "12-31": 4}


def safe_interpolate_with_zero_edge(row: pd.Series) -> np.ndarray:
    """Fill gaps by preserving zero edges before linear interpolation."""
    values = row.to_numpy(copy=True)
    for idx in range(1, len(values) - 1):
        if pd.isna(values[idx]):
            left = values[idx - 1]
            right = values[idx + 1]
            if (left == 0 and not pd.isna(right)) or (right == 0 and not pd.isna(left)):
                values[idx] = 0
    return pd.Series(values).interpolate(method="linear", limit_direction="both").to_numpy()


def _standardize_raw_stock_columns(df_stock: pd.DataFrame) -> pd.DataFrame:
    rename_map = {}
    if "证券代码" in df_stock.columns and "代码" not in df_stock.columns:
        rename_map["证券代码"] = "代码"
    if "证券名称" in df_stock.columns and "证券" not in df_stock.columns:
        rename_map["证券名称"] = "证券"
    return df_stock.rename(columns=rename_map)


def _load_metadata_table(input_stock: str | Path) -> pd.DataFrame | None:
    try:
        df_meta = pd.read_excel(input_stock, sheet_name="表")
    except Exception:
        return None

    df_meta = _standardize_raw_stock_columns(df_meta)
    if "代码" not in df_meta.columns:
        return None

    keep_cols = [col for col in ["代码", "证券", "一级行业", "二级行业", "风格"] if col in df_meta.columns]
    if not keep_cols:
        return None

    return df_meta[keep_cols].drop_duplicates(subset=["代码"])


def _merge_missing_metadata(df_stock: pd.DataFrame, df_meta: pd.DataFrame | None) -> pd.DataFrame:
    if df_meta is None or "代码" not in df_stock.columns:
        return df_stock

    needs_merge = [col for col in ["证券", "一级行业", "二级行业", "风格"] if col not in df_stock.columns]
    if not needs_merge:
        return df_stock

    merged = df_stock.merge(df_meta[["代码"] + [col for col in needs_merge if col in df_meta.columns]], on="代码", how="left")
    return merged


def load_stock_input(input_stock: str | Path, sheet_name: str) -> pd.DataFrame:
    """Load the point-in-time source table from Excel and enrich missing metadata from 表."""
    df_stock = pd.read_excel(input_stock, sheet_name=sheet_name)
    df_stock = _standardize_raw_stock_columns(df_stock)
    df_meta = _load_metadata_table(input_stock)
    return _merge_missing_metadata(df_stock, df_meta)


def _validate_stock_columns(df_stock: pd.DataFrame, required_info_cols: list[str]) -> None:
    missing_cols = [col for col in required_info_cols if col not in df_stock.columns]
    if missing_cols:
        raise ValueError(f"Missing required stock-data columns: {missing_cols}")


def _resolve_info_cols(
    df_stock: pd.DataFrame,
    info_cols: list[str] | None = None,
) -> list[str]:
    if info_cols is not None:
        return [col for col in info_cols if col in df_stock.columns]
    return REQUIRED_INFO_COLS + [col for col in OPTIONAL_INFO_COLS if col in df_stock.columns]


def _standardize_date_columns(df_stock: pd.DataFrame, info_cols: list[str]) -> pd.DataFrame:
    """Normalize report-date columns after the info columns to YYYY-MM-DD."""
    df_standardized = df_stock.copy()
    report_cols = list(df_standardized.columns[len(info_cols) :])
    rename_map = {}

    for col in report_cols:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")

    return df_standardized.rename(columns=rename_map)


def _get_report_date_columns(df_stock: pd.DataFrame, info_cols: list[str]) -> list[str]:
    report_cols = []
    for col in df_stock.columns[len(info_cols) :]:
        if isinstance(col, str):
            parsed = pd.to_datetime(col, errors="coerce")
            if not pd.isna(parsed):
                report_cols.append(parsed.strftime("%Y-%m-%d"))
    return sorted(set(report_cols))


def _map_report_date_to_quarter(report_date: str, calendar_type: int) -> str | None:
    if calendar_type not in REPORT_DATE_TO_QUARTER:
        return None

    report_date = str(report_date)
    if len(report_date) < 10:
        return None

    year = int(report_date[:4])
    month_day = report_date[5:]
    mapping = REPORT_DATE_TO_QUARTER[calendar_type].get(month_day)
    if mapping is None:
        return None

    year_offset, quarter = mapping
    return f"{year + year_offset}Q{quarter}"


def _quarter_to_index(quarter_label: str) -> int:
    year_str, quarter_str = quarter_label.split("Q")
    return int(year_str) * 4 + int(quarter_str) - 1


def _index_to_quarter(index: int) -> str:
    year, quarter_offset = divmod(index, 4)
    return f"{year}Q{quarter_offset + 1}"


def _build_quarter_columns(
    mapped_quarters: set[str],
    start_year: int | None = None,
    end_year: int | None = None,
) -> list[str]:
    if not mapped_quarters and start_year is None and end_year is None:
        return []

    if mapped_quarters:
        min_index = min(_quarter_to_index(col) for col in mapped_quarters)
        max_index = max(_quarter_to_index(col) for col in mapped_quarters)
    else:
        min_index = start_year * 4 if start_year is not None else None
        max_index = end_year * 4 + 3 if end_year is not None else None

    if start_year is not None:
        min_index = start_year * 4
    if end_year is not None:
        max_index = end_year * 4 + 3

    if min_index is None or max_index is None:
        return []

    return [_index_to_quarter(idx) for idx in range(min_index, max_index + 1)]


def _build_sparse_quarter_columns(
    mapped_quarters: set[str],
    quarter_numbers: list[int],
    start_year: int | None = None,
    end_year: int | None = None,
) -> list[str]:
    if mapped_quarters:
        years = sorted({int(col.split("Q")[0]) for col in mapped_quarters})
    elif start_year is not None and end_year is not None:
        years = list(range(start_year, end_year + 1))
    else:
        return []

    if start_year is not None:
        years = [year for year in years if year >= start_year]
    if end_year is not None:
        years = [year for year in years if year <= end_year]

    return [f"{year}Q{quarter}" for year in years for quarter in quarter_numbers]


def _prepare_quarter_frame(
    df_subset: pd.DataFrame,
    quarter_cols: list[str],
    info_cols: list[str],
) -> pd.DataFrame:
    df_prepared = df_subset.copy()
    for col in quarter_cols:
        if col not in df_prepared.columns:
            df_prepared[col] = pd.NA
    return df_prepared[info_cols + quarter_cols]


def _apply_stock_fill(df_stock_quarterly: pd.DataFrame, quarter_cols: list[str]) -> pd.DataFrame:
    if not quarter_cols:
        return df_stock_quarterly

    df_filled = df_stock_quarterly.copy()
    df_filled[quarter_cols] = df_filled[quarter_cols].where(pd.notna(df_filled[quarter_cols]), np.nan)
    df_filled[quarter_cols] = df_filled[quarter_cols].astype(float)
    df_filled[quarter_cols] = df_filled[quarter_cols].apply(
        safe_interpolate_with_zero_edge,
        axis=1,
        result_type="broadcast",
    )
    return df_filled


def calculate_stock_quarterly_from_frame(
    df_stock: pd.DataFrame,
    start_year: int | None = None,
    end_year: int | None = None,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    """Standardize stock-data rows into a quarterly panel."""
    _validate_stock_columns(df_stock, REQUIRED_INFO_COLS)
    info_cols = _resolve_info_cols(df_stock, info_cols)

    df_standardized = _standardize_date_columns(df_stock, info_cols)
    df_standardized["是否日历年"] = pd.to_numeric(df_standardized["是否日历年"], errors="coerce")

    report_date_cols = _get_report_date_columns(df_standardized, info_cols)
    mapped_quarters: set[str] = set()
    subset_frames: list[pd.DataFrame] = []

    for calendar_type in SUPPORTED_CALENDAR_TYPES:
        df_subset = df_standardized[df_standardized["是否日历年"] == calendar_type].copy()
        if df_subset.empty:
            continue

        for report_date in report_date_cols:
            quarter_col = _map_report_date_to_quarter(report_date, calendar_type)
            if quarter_col is None or report_date not in df_subset.columns:
                continue
            df_subset[quarter_col] = df_subset[report_date]
            mapped_quarters.add(quarter_col)

        subset_frames.append(df_subset)

    quarter_cols = _build_quarter_columns(
        mapped_quarters=mapped_quarters,
        start_year=start_year,
        end_year=end_year,
    )

    prepared_frames = [
        _apply_stock_fill(_prepare_quarter_frame(df_subset, quarter_cols, info_cols), quarter_cols)
        for df_subset in subset_frames
    ]

    if not prepared_frames:
        return pd.DataFrame(columns=info_cols + quarter_cols)

    return pd.concat(prepared_frames, axis=0, ignore_index=True)


def calculate_stock_quarterly(
    input_stock: str | Path,
    sheet_name: str,
    start_year: int | None = None,
    end_year: int | None = None,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    """Load point-in-time stock data from Excel and standardize it."""
    df_stock = load_stock_input(input_stock=input_stock, sheet_name=sheet_name)
    return calculate_stock_quarterly_from_frame(
        df_stock=df_stock,
        start_year=start_year,
        end_year=end_year,
        info_cols=info_cols,
    )


def calculate_stock_report_view_from_frame(
    df_stock: pd.DataFrame,
    start_year: int | None = None,
    end_year: int | None = None,
    info_cols: list[str] | None = None,
    report_date_to_quarter: dict[str, int] | None = None,
) -> pd.DataFrame:
    """
    Standardize report-date stock data into a sparse quarter view.

    This is intended for tasks such as annual capital expenditure where the
    source should be relabeled to quarter tags like Q2/Q4, but should not be
    interpolated into a full quarterly panel.
    """
    _validate_stock_columns(df_stock, REQUIRED_INFO_COLS)
    info_cols = _resolve_info_cols(df_stock, info_cols)
    report_date_to_quarter = dict(report_date_to_quarter or REPORT_ONLY_DATE_TO_QUARTER)

    df_standardized = _standardize_date_columns(df_stock, info_cols)
    report_date_cols = _get_report_date_columns(df_standardized, info_cols)
    df_result = df_standardized[info_cols].copy()
    mapped_quarters: set[str] = set()

    for report_date in report_date_cols:
        if report_date not in df_standardized.columns:
            continue

        month_day = report_date[5:]
        quarter = report_date_to_quarter.get(month_day)
        if quarter is None:
            continue

        quarter_col = f"{int(report_date[:4])}Q{quarter}"
        df_result[quarter_col] = pd.to_numeric(df_standardized[report_date], errors="coerce")
        mapped_quarters.add(quarter_col)

    quarter_cols = _build_sparse_quarter_columns(
        mapped_quarters=mapped_quarters,
        quarter_numbers=sorted(set(report_date_to_quarter.values())),
        start_year=start_year,
        end_year=end_year,
    )

    for col in quarter_cols:
        if col not in df_result.columns:
            df_result[col] = np.nan

    return df_result[info_cols + quarter_cols]


def calculate_stock_report_view(
    input_stock: str | Path,
    sheet_name: str,
    start_year: int | None = None,
    end_year: int | None = None,
    info_cols: list[str] | None = None,
    report_date_to_quarter: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Load report-date stock data from Excel and relabel it to quarter tags."""
    df_stock = load_stock_input(input_stock=input_stock, sheet_name=sheet_name)
    return calculate_stock_report_view_from_frame(
        df_stock=df_stock,
        start_year=start_year,
        end_year=end_year,
        info_cols=info_cols,
        report_date_to_quarter=report_date_to_quarter,
    )


def write_stock_quarterly_output(
    df_stock_quarterly: pd.DataFrame,
    output_path: str | Path,
    use_timestamp: bool = True,
) -> str:
    """Write the standardized quarterly panel to Excel."""
    output_path = Path(output_path)
    final_path = output_path

    if use_timestamp:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        final_path = output_path.with_name(f"{output_path.stem}_{timestamp}{output_path.suffix}")

    df_stock_quarterly.to_excel(final_path, index=False)
    return str(final_path)


def run_stock_quarterly(
    input_stock: str | Path,
    sheet_name: str,
    output_path: str | Path,
    start_year: int | None = None,
    end_year: int | None = None,
    use_timestamp: bool = True,
    info_cols: list[str] | None = None,
) -> tuple[pd.DataFrame, str]:
    """Compatibility wrapper that calculates and writes the quarterly panel."""
    df_stock_quarterly = calculate_stock_quarterly(
        input_stock=input_stock,
        sheet_name=sheet_name,
        start_year=start_year,
        end_year=end_year,
        info_cols=info_cols,
    )
    final_output_path = write_stock_quarterly_output(
        df_stock_quarterly=df_stock_quarterly,
        output_path=output_path,
        use_timestamp=use_timestamp,
    )
    return df_stock_quarterly, final_output_path


def run_stock_report_view(
    input_stock: str | Path,
    sheet_name: str,
    output_path: str | Path,
    start_year: int | None = None,
    end_year: int | None = None,
    use_timestamp: bool = True,
    info_cols: list[str] | None = None,
    report_date_to_quarter: dict[str, int] | None = None,
) -> tuple[pd.DataFrame, str]:
    """Compatibility wrapper for sparse report-view stock outputs."""
    df_stock_report = calculate_stock_report_view(
        input_stock=input_stock,
        sheet_name=sheet_name,
        start_year=start_year,
        end_year=end_year,
        info_cols=info_cols,
        report_date_to_quarter=report_date_to_quarter,
    )
    final_output_path = write_stock_quarterly_output(
        df_stock_quarterly=df_stock_report,
        output_path=output_path,
        use_timestamp=use_timestamp,
    )
    return df_stock_report, final_output_path
