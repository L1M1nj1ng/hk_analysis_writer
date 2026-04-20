from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


REPORT_PATTERN = re.compile(r"^(\d{4})-(03-31|06-30|09-30|12-31)$")
QUARTER_PATTERN = re.compile(r"^(\d{4})Q([1-4])$")
DEFAULT_INFO_COLUMNS = ["代码", "证券", "二级行业", "一级行业", "风格", "是否日历年"]
DEFAULT_SUPPORTED_CYT = (3,)
VALIDATION_TOLERANCE = 1e-8


def _is_effective_value(value: object, tolerance: float = VALIDATION_TOLERANCE) -> bool:
    if pd.isna(value):
        return False
    try:
        return abs(float(value)) > tolerance
    except (TypeError, ValueError):
        return False


def _normalize_report_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map: dict[str, str] = {}
    for col in df.columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")
    return df.rename(columns=rename_map)


def _resolve_info_columns(df: pd.DataFrame, info_cols: list[str] | None = None) -> list[str]:
    candidates = info_cols or DEFAULT_INFO_COLUMNS
    return [col for col in candidates if col in df.columns]


def _resolve_report_columns(df: pd.DataFrame) -> list[str]:
    report_cols = []
    for col in df.columns:
        match = REPORT_PATTERN.fullmatch(str(col))
        if match:
            report_cols.append((int(match.group(1)), match.group(2), str(col)))
    report_cols.sort()
    return [col for _, _, col in report_cols]


def _resolve_report_years(df: pd.DataFrame) -> list[int]:
    return sorted({int(str(col)[:4]) for col in _resolve_report_columns(df)})


def _parse_codes(codes: str | list[str] | tuple[str, ...] | None) -> list[str] | None:
    if codes is None:
        return None
    if isinstance(codes, str):
        return [code.strip() for code in codes.split(",") if code.strip()]
    return [str(code).strip() for code in codes if str(code).strip()]


def load_direct_disclosure_input(
    input_cumulative: str | Path,
    sheet_name: str,
) -> pd.DataFrame:
    df = pd.read_excel(input_cumulative, sheet_name=sheet_name)
    return _normalize_report_date_columns(df)


def identify_direct_disclosure_candidates_from_frame(
    df_cumulative: pd.DataFrame,
    info_cols: list[str] | None = None,
    supported_cyt: tuple[int, ...] = DEFAULT_SUPPORTED_CYT,
    codes: str | list[str] | tuple[str, ...] | None = None,
    code_col: str = "代码",
    cyt_col: str = "是否日历年",
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    df_standardized = _normalize_report_date_columns(df_cumulative.copy())
    resolved_info_cols = _resolve_info_columns(df_standardized, info_cols=info_cols)
    allowed_codes = _parse_codes(codes)
    report_years = _resolve_report_years(df_standardized)

    if start_year is not None:
        report_years = [year for year in report_years if year >= start_year]
    if end_year is not None:
        report_years = [year for year in report_years if year <= end_year]

    summary_rows: list[dict[str, object]] = []
    for _, row in df_standardized.iterrows():
        code = row.get(code_col)
        cyt = row.get(cyt_col)
        complete_years: list[int] = []
        rebuildable_years: list[int] = []

        if allowed_codes and code not in allowed_codes:
            continue

        if pd.notna(code) and pd.notna(cyt) and int(cyt) in supported_cyt:
            for year in report_years:
                q1_col = f"{year}-03-31"
                h1_col = f"{year}-06-30"
                q3_col = f"{year}-09-30"
                fy_col = f"{year}-12-31"

                q1_ok = q1_col in df_standardized.columns and _is_effective_value(row.get(q1_col))
                h1_ok = h1_col in df_standardized.columns and _is_effective_value(row.get(h1_col))
                q3_ok = q3_col in df_standardized.columns and _is_effective_value(row.get(q3_col))
                fy_ok = fy_col in df_standardized.columns and _is_effective_value(row.get(fy_col))

                if q1_ok and h1_ok and q3_ok and fy_ok:
                    complete_years.append(year)

                if q1_ok or (q1_ok and h1_ok) or (h1_ok and q3_ok) or (q3_ok and fy_ok):
                    rebuildable_years.append(year)

        summary_row = {col: row.get(col) for col in resolved_info_cols}
        summary_row["支持直拆"] = bool(rebuildable_years)
        summary_row["支持规则"] = f"CYT{int(cyt)}" if pd.notna(cyt) and int(cyt) in supported_cyt else pd.NA
        summary_row["完整披露年度数"] = len(complete_years)
        summary_row["完整披露年度"] = ",".join(map(str, complete_years)) if complete_years else ""
        summary_row["可重建年度数"] = len(rebuildable_years)
        summary_row["可重建年度"] = ",".join(map(str, rebuildable_years)) if rebuildable_years else ""
        summary_rows.append(summary_row)

    return pd.DataFrame(summary_rows)


def identify_direct_disclosure_candidates(
    input_cumulative: str | Path,
    sheet_name: str,
    info_cols: list[str] | None = None,
    supported_cyt: tuple[int, ...] = DEFAULT_SUPPORTED_CYT,
    codes: str | list[str] | tuple[str, ...] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    df_cumulative = load_direct_disclosure_input(input_cumulative, sheet_name=sheet_name)
    return identify_direct_disclosure_candidates_from_frame(
        df_cumulative=df_cumulative,
        info_cols=info_cols,
        supported_cyt=supported_cyt,
        codes=codes,
        start_year=start_year,
        end_year=end_year,
    )


def _sort_quarter_columns(columns: list[str]) -> list[str]:
    parsed = []
    for col in columns:
        match = QUARTER_PATTERN.fullmatch(str(col))
        if match:
            parsed.append((int(match.group(1)), int(match.group(2)), str(col)))
    parsed.sort()
    return [col for _, _, col in parsed]


def _build_empty_quarterly_frame(
    df_cumulative: pd.DataFrame,
    info_cols: list[str],
    quarter_columns: list[str],
) -> pd.DataFrame:
    df_info = df_cumulative[info_cols].copy()
    df_quarters = pd.DataFrame(index=df_cumulative.index, columns=quarter_columns)
    return pd.concat([df_info, df_quarters], axis=1)


def _safe_equal(left: object, right: object, tolerance: float = VALIDATION_TOLERANCE) -> object:
    if pd.isna(left) or pd.isna(right):
        return pd.NA
    return abs(float(left) - float(right)) <= tolerance


def _rebuild_cyt3_year(row: pd.Series, report_year: int) -> tuple[dict[str, object], dict[str, object]] | None:
    q1_report = row.get(f"{report_year}-03-31")
    h1_report = row.get(f"{report_year}-06-30")
    q3_report = row.get(f"{report_year}-09-30")
    fy_report = row.get(f"{report_year}-12-31")

    base_year = report_year - 1
    q2_name = f"{base_year}Q2"
    q3_name = f"{base_year}Q3"
    q4_name = f"{base_year}Q4"
    next_q1_name = f"{report_year}Q1"

    rebuilt: dict[str, object] = {}
    q2_value = pd.NA
    q3_value = pd.NA
    q4_value = pd.NA
    next_q1_value = pd.NA

    if _is_effective_value(q1_report):
        q2_value = q1_report
        rebuilt[q2_name] = q2_value
    if _is_effective_value(q1_report) and _is_effective_value(h1_report):
        q3_value = h1_report - q1_report
        rebuilt[q3_name] = q3_value
    if _is_effective_value(h1_report) and _is_effective_value(q3_report):
        q4_value = q3_report - h1_report
        rebuilt[q4_name] = q4_value
    if _is_effective_value(q3_report) and _is_effective_value(fy_report):
        next_q1_value = fy_report - q3_report
        rebuilt[next_q1_name] = next_q1_value

    if not rebuilt:
        return None

    validation = {
        "报告年度": report_year,
        "规则": "CYT3",
        q2_name: q2_value,
        q3_name: q3_value,
        q4_name: q4_value,
        next_q1_name: next_q1_value,
        "校验_Q2=03-31": _safe_equal(q2_value, q1_report),
        "校验_Q2+Q3=06-30": _safe_equal(q2_value + q3_value, h1_report),
        "校验_Q2+Q3+Q4=09-30": _safe_equal(q2_value + q3_value + q4_value, q3_report),
        "校验_Q2+Q3+Q4+Q1=12-31": _safe_equal(q2_value + q3_value + q4_value + next_q1_value, fy_report),
    }
    return rebuilt, validation


def rebuild_quarters_from_direct_reports_from_frame(
    df_cumulative: pd.DataFrame,
    info_cols: list[str] | None = None,
    supported_cyt: tuple[int, ...] = DEFAULT_SUPPORTED_CYT,
    codes: str | list[str] | tuple[str, ...] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    code_col: str = "代码",
    cyt_col: str = "是否日历年",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df_standardized = _normalize_report_date_columns(df_cumulative.copy())
    resolved_info_cols = _resolve_info_columns(df_standardized, info_cols=info_cols)
    allowed_codes = _parse_codes(codes)
    report_years = _resolve_report_years(df_standardized)

    if start_year is not None:
        report_years = [year for year in report_years if year >= start_year]
    if end_year is not None:
        report_years = [year for year in report_years if year <= end_year]

    quarter_names = set()
    for report_year in report_years:
        quarter_names.update(
            {
                f"{report_year - 1}Q2",
                f"{report_year - 1}Q3",
                f"{report_year - 1}Q4",
                f"{report_year}Q1",
            }
        )
    sorted_quarters = _sort_quarter_columns(list(quarter_names))
    df_quarterly = _build_empty_quarterly_frame(df_standardized, resolved_info_cols, sorted_quarters)

    validation_rows: list[dict[str, object]] = []
    candidate_summary = identify_direct_disclosure_candidates_from_frame(
        df_standardized,
        info_cols=resolved_info_cols,
        supported_cyt=supported_cyt,
        codes=allowed_codes,
        start_year=start_year,
        end_year=end_year,
    )

    for idx, row in df_standardized.iterrows():
        code = row.get(code_col)
        cyt = row.get(cyt_col)

        if allowed_codes and code not in allowed_codes:
            continue
        if pd.isna(cyt) or int(cyt) not in supported_cyt:
            continue

        if int(cyt) == 3:
            for report_year in report_years:
                rebuilt_result = _rebuild_cyt3_year(row, report_year)
                if rebuilt_result is None:
                    continue

                rebuilt_values, validation = rebuilt_result
                for quarter_col, quarter_value in rebuilt_values.items():
                    df_quarterly.at[idx, quarter_col] = quarter_value

                validation_row = {col: row.get(col) for col in resolved_info_cols}
                validation_row.update(validation)
                validation_rows.append(validation_row)

    quarter_cols_with_values = [
        col for col in sorted_quarters if col in df_quarterly.columns and df_quarterly[col].notna().any()
    ]
    df_quarterly = df_quarterly[resolved_info_cols + quarter_cols_with_values]
    df_quarterly = df_quarterly[df_quarterly[quarter_cols_with_values].notna().any(axis=1)] if quarter_cols_with_values else df_quarterly.iloc[0:0]

    df_validation = pd.DataFrame(validation_rows)
    return df_quarterly.reset_index(drop=True), df_validation.reset_index(drop=True), candidate_summary.reset_index(drop=True)


def rebuild_quarters_from_direct_reports(
    input_cumulative: str | Path,
    sheet_name: str,
    info_cols: list[str] | None = None,
    supported_cyt: tuple[int, ...] = DEFAULT_SUPPORTED_CYT,
    codes: str | list[str] | tuple[str, ...] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df_cumulative = load_direct_disclosure_input(input_cumulative, sheet_name=sheet_name)
    return rebuild_quarters_from_direct_reports_from_frame(
        df_cumulative=df_cumulative,
        info_cols=info_cols,
        supported_cyt=supported_cyt,
        codes=codes,
        start_year=start_year,
        end_year=end_year,
    )
