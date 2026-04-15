from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from stock.stock_quarterly import load_stock_input


HALFYEAR_PATTERN = re.compile(r"^(\d{4})H([12])$")
DEFAULT_INFO_COLUMNS = ["代码", "证券", "二级行业", "一级行业", "风格", "是否日历年"]


def _has_nonzero_effective_values(series: pd.Series, tolerance: float = 1e-8) -> bool:
    numeric = pd.to_numeric(series, errors="coerce")
    return bool(((numeric.notna()) & (numeric.abs() > tolerance)).any())


def _sort_halfyear_columns(columns: list[str]) -> list[str]:
    parsed = []
    for col in columns:
        match = HALFYEAR_PATTERN.fullmatch(str(col))
        if match:
            parsed.append((int(match.group(1)), int(match.group(2)), str(col)))
    parsed.sort()
    return [col for _, _, col in parsed]


def _resolve_halfyear_columns(df: pd.DataFrame) -> list[str]:
    return _sort_halfyear_columns([str(col) for col in df.columns if HALFYEAR_PATTERN.fullmatch(str(col))])


def _resolve_previous_same_half(halfyear_col: str) -> str | None:
    match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
    if not match:
        return None
    return f"{int(match.group(1)) - 1}H{match.group(2)}"


def _resolve_previous_h1(halfyear_col: str) -> str | None:
    match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
    if not match:
        return None
    return f"{int(match.group(1)) - 1}H1"


def _resolve_previous_h2(halfyear_col: str) -> str | None:
    match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
    if not match:
        return None
    return f"{int(match.group(1)) - 1}H2"


def _resolve_info_columns(df: pd.DataFrame, info_cols: list[str] | None = None) -> list[str]:
    candidates = info_cols or DEFAULT_INFO_COLUMNS
    return [col for col in candidates if col in df.columns]


def _standardize_asset_date_columns(df_assets: pd.DataFrame, info_cols: list[str]) -> pd.DataFrame:
    df_standardized = df_assets.copy()
    report_cols = list(df_standardized.columns[len(info_cols) :])
    rename_map = {}

    for col in report_cols:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")

    return df_standardized.rename(columns=rename_map)


def build_asset_halfyear_from_frame(
    df_assets: pd.DataFrame,
    info_cols: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    resolved_info_cols = _resolve_info_columns(df_assets, info_cols=info_cols)
    df_standardized = _standardize_asset_date_columns(df_assets, resolved_info_cols)

    detected_years = sorted(
        {
            int(str(col)[:4])
            for col in df_standardized.columns
            if isinstance(col, str) and len(col) >= 10 and str(col)[4:5] == "-" and str(col)[7:8] == "-"
        }
    )
    if start_year is not None:
        detected_years = [year for year in detected_years if year >= start_year]
    if end_year is not None:
        detected_years = [year for year in detected_years if year <= end_year]

    df_halfyear = df_standardized[resolved_info_cols].copy()
    for year in detected_years:
        h1_col = f"{year}H1"
        h2_col = f"{year}H2"
        col_0630 = f"{year}-06-30"
        col_1231 = f"{year}-12-31"
        df_halfyear[h1_col] = df_standardized[col_0630] if col_0630 in df_standardized.columns else pd.NA
        df_halfyear[h2_col] = df_standardized[col_1231] if col_1231 in df_standardized.columns else pd.NA

    keep_cols = list(resolved_info_cols)
    for col in _resolve_halfyear_columns(df_halfyear):
        if _has_nonzero_effective_values(df_halfyear[col]):
            keep_cols.append(col)
    return df_halfyear[keep_cols].copy()


def build_asset_halfyear(
    input_assets: str | Path,
    sheet_name: str = "总资产",
    info_cols: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    df_assets = load_stock_input(input_assets, sheet_name=sheet_name)
    return build_asset_halfyear_from_frame(
        df_assets=df_assets,
        info_cols=info_cols,
        start_year=start_year,
        end_year=end_year,
    )


def _align_revenue_assets(
    df_revenue: pd.DataFrame,
    df_assets: pd.DataFrame,
    revenue_cols: list[str],
    asset_cols: list[str],
) -> pd.DataFrame:
    left_cols = ["代码"] + [col for col in revenue_cols if col in df_revenue.columns and col != "代码"]
    right_cols = ["代码"] + [col for col in asset_cols if col in df_assets.columns and col != "代码"]
    return df_revenue[left_cols].copy().merge(
        df_assets[right_cols].copy(),
        on="代码",
        how="inner",
        suffixes=("_revenue", "_asset"),
    )


def _rename_if_present(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    existing = {old: new for old, new in mapping.items() if old in df.columns}
    if not existing:
        return df
    return df.rename(columns=existing)


def _ratio_from_grouped(grouped: pd.DataFrame, numerator_col: str, denominator_col: str) -> pd.Series:
    numerator = grouped[numerator_col].astype(float)
    denominator = grouped[denominator_col].astype(float)
    ratio = numerator / denominator
    return ratio.where(denominator != 0, pd.NA)


def compute_ttm_asset_turnover_by_group(
    df_revenue_halfyear: pd.DataFrame,
    df_assets_halfyear: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue_halfyear)
    result = pd.DataFrame(index=pd.Index(df_assets_halfyear[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
        if not match:
            result[halfyear_col] = pd.NA
            continue

        prev_same_half = _resolve_previous_same_half(halfyear_col)
        if prev_same_half is None or prev_same_half not in df_assets_halfyear.columns:
            result[halfyear_col] = pd.NA
            continue

        if match.group(2) == "1":
            prev_h1 = _resolve_previous_h1(halfyear_col)
            prev_h2 = _resolve_previous_h2(halfyear_col)
            if prev_h1 not in df_revenue_halfyear.columns or prev_h2 not in df_revenue_halfyear.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_revenue_assets(
                df_revenue=df_revenue_halfyear,
                df_assets=df_assets_halfyear,
                revenue_cols=[group_col, halfyear_col, prev_h2, prev_h1],
                asset_cols=[halfyear_col, prev_same_half],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_revenue": "revenue_curr_h1",
                    halfyear_col: "revenue_curr_h1",
                    f"{prev_h2}_revenue": "revenue_prev_h2",
                    prev_h2: "revenue_prev_h2",
                    f"{prev_h1}_revenue": "revenue_prev_h1",
                    prev_h1: "revenue_prev_h1",
                    f"{halfyear_col}_asset": "asset_end",
                    f"{prev_same_half}_asset": "asset_start",
                    halfyear_col: "asset_end",
                    prev_same_half: "asset_start",
                },
            )

            temp_valid = temp[
                temp["revenue_curr_h1"].notna()
                & temp["revenue_prev_h2"].notna()
                & temp["revenue_prev_h1"].notna()
                & temp["asset_start"].notna()
                & temp["asset_end"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            temp_valid["revenue_ttm"] = (
                temp_valid["revenue_curr_h1"] + temp_valid["revenue_prev_h2"] - temp_valid["revenue_prev_h1"]
            )
        else:
            if halfyear_col not in df_revenue_halfyear.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_revenue_assets(
                df_revenue=df_revenue_halfyear,
                df_assets=df_assets_halfyear,
                revenue_cols=[group_col, halfyear_col],
                asset_cols=[halfyear_col, prev_same_half],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_revenue": "revenue_ttm",
                    halfyear_col: "revenue_ttm",
                    f"{halfyear_col}_asset": "asset_end",
                    f"{prev_same_half}_asset": "asset_start",
                    halfyear_col: "asset_end",
                    prev_same_half: "asset_start",
                },
            )

            temp_valid = temp[
                temp["revenue_ttm"].notna()
                & temp["asset_start"].notna()
                & temp["asset_end"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["revenue_ttm", "asset_start", "asset_end"]].sum(min_count=1)
        grouped["avg_assets"] = (grouped["asset_start"] + grouped["asset_end"]) / 2
        result[halfyear_col] = _ratio_from_grouped(grouped, "revenue_ttm", "avg_assets")

    return result.reset_index()


def compute_ttm_asset_turnover_total(
    df_revenue_halfyear: pd.DataFrame,
    df_assets_halfyear: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue_halfyear)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
        if not match:
            result[halfyear_col] = pd.NA
            continue

        prev_same_half = _resolve_previous_same_half(halfyear_col)
        if prev_same_half is None or prev_same_half not in df_assets_halfyear.columns:
            result[halfyear_col] = pd.NA
            continue

        if match.group(2) == "1":
            prev_h1 = _resolve_previous_h1(halfyear_col)
            prev_h2 = _resolve_previous_h2(halfyear_col)
            if prev_h1 not in df_revenue_halfyear.columns or prev_h2 not in df_revenue_halfyear.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_revenue_assets(
                df_revenue=df_revenue_halfyear,
                df_assets=df_assets_halfyear,
                revenue_cols=[halfyear_col, prev_h2, prev_h1],
                asset_cols=[halfyear_col, prev_same_half],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_revenue": "revenue_curr_h1",
                    halfyear_col: "revenue_curr_h1",
                    f"{prev_h2}_revenue": "revenue_prev_h2",
                    prev_h2: "revenue_prev_h2",
                    f"{prev_h1}_revenue": "revenue_prev_h1",
                    prev_h1: "revenue_prev_h1",
                    f"{halfyear_col}_asset": "asset_end",
                    f"{prev_same_half}_asset": "asset_start",
                    halfyear_col: "asset_end",
                    prev_same_half: "asset_start",
                },
            )

            temp_valid = temp[
                temp["revenue_curr_h1"].notna()
                & temp["revenue_prev_h2"].notna()
                & temp["revenue_prev_h1"].notna()
                & temp["asset_start"].notna()
                & temp["asset_end"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            revenue_ttm = (
                temp_valid["revenue_curr_h1"] + temp_valid["revenue_prev_h2"] - temp_valid["revenue_prev_h1"]
            )
        else:
            if halfyear_col not in df_revenue_halfyear.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_revenue_assets(
                df_revenue=df_revenue_halfyear,
                df_assets=df_assets_halfyear,
                revenue_cols=[halfyear_col],
                asset_cols=[halfyear_col, prev_same_half],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_revenue": "revenue_ttm",
                    halfyear_col: "revenue_ttm",
                    f"{halfyear_col}_asset": "asset_end",
                    f"{prev_same_half}_asset": "asset_start",
                    halfyear_col: "asset_end",
                    prev_same_half: "asset_start",
                },
            )

            temp_valid = temp[
                temp["revenue_ttm"].notna()
                & temp["asset_start"].notna()
                & temp["asset_end"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            revenue_ttm = temp_valid["revenue_ttm"]

        total_revenue = revenue_ttm.sum(min_count=1)
        avg_assets = (temp_valid["asset_start"].sum(min_count=1) + temp_valid["asset_end"].sum(min_count=1)) / 2
        result[halfyear_col] = pd.NA if avg_assets == 0 else total_revenue / avg_assets

    return result


def sort_halfyear_output_columns(df: pd.DataFrame) -> pd.DataFrame:
    fixed_cols = [col for col in ["维度类型", "名称"] if col in df.columns]
    halfyear_cols = _resolve_halfyear_columns(df)
    return df[fixed_cols + halfyear_cols]


def insert_dimension_header(df: pd.DataFrame, dimension_name: str) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df)
    result = df.copy()
    result.index = result.index + 1
    result.loc[0, "维度类型"] = dimension_name
    result.loc[0, "名称"] = ""
    for col in halfyear_cols:
        result.loc[0, col] = pd.NA
    return result.sort_index().reset_index(drop=True)


def _build_sections(
    df_revenue_halfyear: pd.DataFrame,
    df_assets_halfyear: pd.DataFrame,
    halfyear_cols: list[str],
) -> list[pd.DataFrame]:
    sections = []

    total = compute_ttm_asset_turnover_total(df_revenue_halfyear, df_assets_halfyear, halfyear_cols=halfyear_cols, label="总体")
    total.insert(0, "维度类型", "总体")
    sections.append(insert_dimension_header(sort_halfyear_output_columns(total), "总体"))

    if "一级行业" in df_assets_halfyear.columns:
        non_fin_mask = ~df_assets_halfyear["一级行业"].isin(["银行", "非银金融"])
        codes = df_assets_halfyear.loc[non_fin_mask, "代码"]
        revenue_non_fin = df_revenue_halfyear[df_revenue_halfyear["代码"].isin(codes)].copy()
        assets_non_fin = df_assets_halfyear[non_fin_mask].copy()
        non_fin = compute_ttm_asset_turnover_total(revenue_non_fin, assets_non_fin, halfyear_cols=halfyear_cols, label="非金融")
        non_fin.insert(0, "维度类型", "非金融")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(non_fin), "非金融"))

        lvl1 = compute_ttm_asset_turnover_by_group(df_revenue_halfyear, df_assets_halfyear, "一级行业", halfyear_cols=halfyear_cols)
        lvl1 = lvl1.rename(columns={"一级行业": "名称"})
        lvl1.insert(0, "维度类型", "一级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl1), "一级行业"))

    if "风格" in df_assets_halfyear.columns:
        style = compute_ttm_asset_turnover_by_group(df_revenue_halfyear, df_assets_halfyear, "风格", halfyear_cols=halfyear_cols)
        style = style.rename(columns={"风格": "名称"})
        style.insert(0, "维度类型", "风格")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(style), "风格"))

    if "二级行业" in df_assets_halfyear.columns:
        lvl2 = compute_ttm_asset_turnover_by_group(df_revenue_halfyear, df_assets_halfyear, "二级行业", halfyear_cols=halfyear_cols)
        lvl2 = lvl2.rename(columns={"二级行业": "名称"})
        lvl2.insert(0, "维度类型", "二级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl2), "二级行业"))

    return sections


def build_ttm_asset_turnover_report(
    df_revenue_halfyear: pd.DataFrame,
    df_assets_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_revenue_halfyear)
    sections = _build_sections(df_revenue_halfyear, df_assets_halfyear, halfyear_cols)
    return pd.concat(sections, axis=0, ignore_index=True)
