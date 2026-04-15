from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


DEFAULT_INFO_COLUMNS = ["代码", "证券", "二级行业", "一级行业", "风格", "是否日历年"]
HALFYEAR_PATTERN = re.compile(r"^\d{4}H[12]$")


def _has_nonzero_effective_values(series: pd.Series, tolerance: float = 1e-8) -> bool:
    numeric = pd.to_numeric(series, errors="coerce")
    return bool(((numeric.notna()) & (numeric.abs() > tolerance)).any())


def _trim_empty_halfyear_columns(df_halfyear: pd.DataFrame, info_cols: list[str]) -> pd.DataFrame:
    ordered_cols = list(info_cols)
    for col in df_halfyear.columns:
        if col in info_cols:
            continue
        if isinstance(col, str) and HALFYEAR_PATTERN.fullmatch(col) and _has_nonzero_effective_values(df_halfyear[col]):
            ordered_cols.append(col)
    return df_halfyear[ordered_cols].copy()


def _resolve_info_columns(df: pd.DataFrame, info_cols: list[str] | None = None) -> list[str]:
    candidates = info_cols or DEFAULT_INFO_COLUMNS
    return [col for col in candidates if col in df.columns]


def _resolve_quarter_years(df: pd.DataFrame) -> list[int]:
    quarter_pattern = re.compile(r"^\d{4}Q[1-4]$")
    return sorted(
        {
            int(str(col)[:4])
            for col in df.columns
            if isinstance(col, str) and quarter_pattern.fullmatch(col)
        }
    )


def calculate_flow_halfyear_from_frame(
    df_quarterly: pd.DataFrame,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    """
    Build H1 / H2 cumulative-period views from quarterly flow data.

    H1 is calculated only when Q1 and Q2 are both available.
    H2 is calculated only when Q1, Q2, Q3 and Q4 are all available.
    """
    resolved_info_cols = _resolve_info_columns(df_quarterly, info_cols=info_cols)
    years = _resolve_quarter_years(df_quarterly)

    df_halfyear = df_quarterly[resolved_info_cols].copy()

    for year in years:
        q1 = f"{year}Q1"
        q2 = f"{year}Q2"
        q3 = f"{year}Q3"
        q4 = f"{year}Q4"
        h1 = f"{year}H1"
        h2 = f"{year}H2"

        if q1 in df_quarterly.columns and q2 in df_quarterly.columns:
            df_halfyear[h1] = df_quarterly[[q1, q2]].sum(axis=1, min_count=2)
        else:
            df_halfyear[h1] = pd.NA

        if all(col in df_quarterly.columns for col in [q1, q2, q3, q4]):
            df_halfyear[h2] = df_quarterly[[q1, q2, q3, q4]].sum(axis=1, min_count=4)
        else:
            df_halfyear[h2] = pd.NA

    return _trim_empty_halfyear_columns(df_halfyear, resolved_info_cols)


def calculate_flow_halfyear(
    input_quarterly_path: str | Path,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    df_quarterly = pd.read_excel(input_quarterly_path)
    return calculate_flow_halfyear_from_frame(df_quarterly, info_cols=info_cols)


def calculate_stock_halfyear_from_quarterly_frame(
    df_quarterly: pd.DataFrame,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    """
    Build H1 / H2 point-in-time views from a standardized stock quarterly panel.

    H1 maps to Q2 and H2 maps to Q4.
    """
    resolved_info_cols = _resolve_info_columns(df_quarterly, info_cols=info_cols)
    years = _resolve_quarter_years(df_quarterly)

    df_halfyear = df_quarterly[resolved_info_cols].copy()

    for year in years:
        q2 = f"{year}Q2"
        q4 = f"{year}Q4"
        h1 = f"{year}H1"
        h2 = f"{year}H2"

        df_halfyear[h1] = df_quarterly[q2] if q2 in df_quarterly.columns else pd.NA
        df_halfyear[h2] = df_quarterly[q4] if q4 in df_quarterly.columns else pd.NA

    return _trim_empty_halfyear_columns(df_halfyear, resolved_info_cols)


def calculate_stock_halfyear_from_quarterly(
    input_quarterly_path: str | Path,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    df_quarterly = pd.read_excel(input_quarterly_path)
    return calculate_stock_halfyear_from_quarterly_frame(df_quarterly, info_cols=info_cols)


def write_halfyear_output(
    df_halfyear: pd.DataFrame,
    output_path: str | Path,
) -> str:
    output_path = Path(output_path)
    df_halfyear.to_excel(output_path, index=False)
    return str(output_path)
