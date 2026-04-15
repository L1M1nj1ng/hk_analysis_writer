from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


DEFAULT_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]
QUARTER_PATTERN = re.compile(r"^\d{4}Q[1-4]$")


def _resolve_quarter_columns(df: pd.DataFrame) -> list[str]:
    return [
        col
        for col in df.columns
        if isinstance(col, str) and QUARTER_PATTERN.fullmatch(col)
    ]


def _resolve_info_columns(df: pd.DataFrame) -> list[str]:
    return [col for col in DEFAULT_INFO_COLUMNS if col in df.columns]


def _infer_reason(
    row: pd.Series,
    a_share_quarterly_df: pd.DataFrame | None,
) -> str:
    if a_share_quarterly_df is None or "二级行业" not in row:
        return "needs_halfyear_bypass"

    industry = str(row["二级行业"])
    industry_rows = a_share_quarterly_df[a_share_quarterly_df["二级行业"].astype(str) == industry]
    if industry_rows.empty:
        return "industry_missing_in_ashare"

    a_share_quarter_cols = _resolve_quarter_columns(a_share_quarterly_df)
    if not a_share_quarter_cols:
        return "industry_has_no_ashare_metric_data"

    industry_non_na = industry_rows[a_share_quarter_cols].notna().any(axis=1)
    if not industry_non_na.any():
        return "industry_has_no_ashare_metric_data"

    return "needs_halfyear_bypass"


def calculate_missing_cases_from_frame(
    df_quarterly: pd.DataFrame,
    metric_name: str,
    a_share_quarterly_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    quarter_cols = _resolve_quarter_columns(df_quarterly)
    if not quarter_cols:
        raise ValueError("未识别到季度列，无法判断哪些公司完全没拆出来。")

    if "是否日历年" not in df_quarterly.columns:
        raise ValueError("输入季度结果缺少 必需列: 是否日历年")

    all_missing_mask = df_quarterly[quarter_cols].isna().all(axis=1)
    cyt1_mask = df_quarterly["是否日历年"] == 1
    target_mask = all_missing_mask & cyt1_mask

    info_cols = _resolve_info_columns(df_quarterly)
    df_missing = df_quarterly.loc[target_mask, info_cols].copy()
    df_missing["指标"] = metric_name
    df_missing["missing_type"] = "all_quarters_missing"
    df_missing["reason"] = df_missing.apply(
        lambda row: _infer_reason(row, a_share_quarterly_df),
        axis=1,
    )
    return df_missing.reset_index(drop=True)


def calculate_missing_cases(
    input_quarterly_output: str | Path,
    metric_name: str,
    input_a_share_quarterly: str | Path | None = None,
    sheet_name: str | None = None,
) -> pd.DataFrame:
    df_quarterly = pd.read_excel(input_quarterly_output)

    a_share_quarterly_df = None
    if input_a_share_quarterly:
        if not sheet_name:
            raise ValueError("提供 A股季度历史文件时，sheet_name 不能为空。")
        a_share_quarterly_df = pd.read_excel(input_a_share_quarterly, sheet_name=sheet_name)

    return calculate_missing_cases_from_frame(
        df_quarterly=df_quarterly,
        metric_name=metric_name,
        a_share_quarterly_df=a_share_quarterly_df,
    )


def write_missing_cases_output(
    df_missing_cases: pd.DataFrame,
    output_path: str | Path,
) -> str:
    output_path = Path(output_path)
    df_missing_cases.to_excel(output_path, index=False)
    return str(output_path)
