from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


HALFYEAR_PATTERN = re.compile(r"^\d{4}H[12]$")
DEFAULT_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]


def _is_effective_value(value: object, tolerance: float = 1e-8) -> bool:
    if pd.isna(value):
        return False
    try:
        return abs(float(value)) > tolerance
    except (TypeError, ValueError):
        return False


def _resolve_info_columns(df: pd.DataFrame) -> list[str]:
    return [col for col in DEFAULT_INFO_COLUMNS if col in df.columns]


def _resolve_halfyear_columns(df: pd.DataFrame) -> list[str]:
    return [
        col
        for col in df.columns
        if isinstance(col, str) and HALFYEAR_PATTERN.fullmatch(col)
    ]


def _resolve_available_years(df_halfyear: pd.DataFrame, df_standard: pd.DataFrame) -> list[int]:
    halfyear_years = {int(col[:4]) for col in _resolve_halfyear_columns(df_halfyear)}
    standard_years = {
        int(str(col)[:4])
        for col in df_standard.columns
        if isinstance(col, str) and (str(col).endswith("-06-30") or str(col).endswith("-12-31"))
    }
    return sorted(halfyear_years & standard_years)


def calculate_halfyear_override_from_frame(
    df_halfyear: pd.DataFrame,
    df_standard: pd.DataFrame,
    df_missing_cases: pd.DataFrame,
    metric_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if "代码" not in df_halfyear.columns or "代码" not in df_standard.columns or "代码" not in df_missing_cases.columns:
        raise ValueError("半年频结果、标准主表和缺失名单都必须包含 代码 列。")

    if "是否日历年" not in df_missing_cases.columns:
        raise ValueError("缺失名单缺少 是否日历年 列。")

    target_cases = df_missing_cases[
        (df_missing_cases["指标"] == metric_name)
        & (df_missing_cases["missing_type"] == "all_quarters_missing")
        & (df_missing_cases["是否日历年"] == 1)
    ].copy()

    info_cols = _resolve_info_columns(df_halfyear)
    years = _resolve_available_years(df_halfyear, df_standard)

    halfyear_indexed = df_halfyear.copy().set_index("代码", drop=False)
    standard_indexed = df_standard.copy().set_index("代码", drop=False)

    audit_rows: list[dict] = []

    for _, case_row in target_cases.iterrows():
        code = case_row["代码"]
        if code not in standard_indexed.index:
            audit_rows.append(
                {
                    "代码": code,
                    "指标": metric_name,
                    "action": "missing_in_standard_workbook",
                }
            )
            continue

        standard_row = standard_indexed.loc[code]
        if isinstance(standard_row, pd.DataFrame):
            standard_row = standard_row.iloc[0]

        if code not in halfyear_indexed.index:
            new_row = {col: pd.NA for col in halfyear_indexed.columns}
            for col in info_cols:
                if col in standard_row.index:
                    new_row[col] = standard_row[col]
            new_row["代码"] = code
            for year in years:
                h1 = f"{year}H1"
                h2 = f"{year}H2"
                src_h1 = f"{year}-06-30"
                src_h2 = f"{year}-12-31"
                if h1 in halfyear_indexed.columns:
                    source_value = standard_row.get(src_h1, pd.NA)
                    new_row[h1] = source_value if _is_effective_value(source_value) else pd.NA
                if h2 in halfyear_indexed.columns:
                    source_value = standard_row.get(src_h2, pd.NA)
                    new_row[h2] = source_value if _is_effective_value(source_value) else pd.NA
            halfyear_indexed.loc[code] = pd.Series(new_row)
            for year in years:
                for half, src in ((f"{year}H1", f"{year}-06-30"), (f"{year}H2", f"{year}-12-31")):
                    if half not in halfyear_indexed.columns:
                        continue
                    audit_rows.append(
                        {
                            "代码": code,
                            "指标": metric_name,
                            "halfyear_col": half,
                            "source_col": src,
                            "old_value": pd.NA,
                            "new_value": new_row.get(half, pd.NA),
                            "action": "append_and_fill" if pd.notna(new_row.get(half, pd.NA)) else "append_but_source_missing",
                        }
                    )
            continue

        for year in years:
            targets = [
                (f"{year}H1", f"{year}-06-30"),
                (f"{year}H2", f"{year}-12-31"),
            ]
            for halfyear_col, source_col in targets:
                if halfyear_col not in halfyear_indexed.columns:
                    continue
                old_value = halfyear_indexed.at[code, halfyear_col]
                new_value = standard_row.get(source_col, pd.NA)
                if pd.notna(old_value):
                    audit_rows.append(
                        {
                            "代码": code,
                            "指标": metric_name,
                            "halfyear_col": halfyear_col,
                            "source_col": source_col,
                            "old_value": old_value,
                            "new_value": new_value,
                            "action": "skip_existing_value",
                        }
                    )
                    continue
                if not _is_effective_value(new_value):
                    audit_rows.append(
                        {
                            "代码": code,
                            "指标": metric_name,
                            "halfyear_col": halfyear_col,
                            "source_col": source_col,
                            "old_value": old_value,
                            "new_value": new_value,
                            "action": "skip_missing_or_placeholder_source",
                        }
                    )
                    continue
                halfyear_indexed.at[code, halfyear_col] = new_value
                audit_rows.append(
                    {
                        "代码": code,
                        "指标": metric_name,
                        "halfyear_col": halfyear_col,
                        "source_col": source_col,
                        "old_value": old_value,
                        "new_value": new_value,
                        "action": "fill_from_standard_cumulative",
                    }
                )

    df_final = halfyear_indexed.reset_index(drop=True)
    df_audit = pd.DataFrame(audit_rows)
    return df_final, df_audit


def calculate_halfyear_override(
    input_halfyear: str | Path,
    input_standard_workbook: str | Path,
    input_missing_cases: str | Path,
    metric_name: str,
    sheet_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_halfyear = pd.read_excel(input_halfyear)
    df_standard = pd.read_excel(input_standard_workbook, sheet_name=sheet_name)
    df_missing_cases = pd.read_excel(input_missing_cases)
    return calculate_halfyear_override_from_frame(
        df_halfyear=df_halfyear,
        df_standard=df_standard,
        df_missing_cases=df_missing_cases,
        metric_name=metric_name,
    )


def write_halfyear_override_output(
    df_halfyear_final: pd.DataFrame,
    df_audit: pd.DataFrame,
    output_halfyear_final: str | Path,
    output_audit: str | Path,
) -> tuple[str, str]:
    output_halfyear_final = Path(output_halfyear_final)
    output_audit = Path(output_audit)
    df_halfyear_final.to_excel(output_halfyear_final, index=False)
    df_audit.to_excel(output_audit, index=False)
    return str(output_halfyear_final), str(output_audit)
