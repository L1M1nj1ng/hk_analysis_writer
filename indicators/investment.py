from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


DEFAULT_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]
YEAR_PATTERN = re.compile(r"^\d{4}$")
QUARTER_Q4_PATTERN = re.compile(r"^(\d{4})Q4$")


def _resolve_info_columns(df: pd.DataFrame, info_cols: list[str] | None = None) -> list[str]:
    candidates = info_cols or DEFAULT_INFO_COLUMNS
    return [col for col in candidates if col in df.columns]


def _sort_year_columns(columns: list[str]) -> list[str]:
    years = []
    for col in columns:
        if YEAR_PATTERN.fullmatch(str(col)):
            years.append(str(col))
    return sorted(set(years))


def _year_columns(df: pd.DataFrame) -> list[str]:
    return _sort_year_columns([str(col) for col in df.columns])


def _standardize_date_columns(df: pd.DataFrame, info_cols: list[str]) -> pd.DataFrame:
    df_standardized = df.copy()
    rename_map = {}
    for col in df_standardized.columns:
        if col in info_cols:
            continue
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")
    return df_standardized.rename(columns=rename_map)


def build_capex_yearly_from_quarterly(
    df_capex_quarterly: pd.DataFrame,
    info_cols: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    resolved_info_cols = _resolve_info_columns(df_capex_quarterly, info_cols=info_cols)
    df_yearly = df_capex_quarterly[resolved_info_cols].copy()

    q4_years = []
    for col in df_capex_quarterly.columns:
        match = QUARTER_Q4_PATTERN.fullmatch(str(col))
        if match:
            q4_years.append(int(match.group(1)))

    for year in sorted(q4_years):
        if start_year is not None and year < start_year:
            continue
        if end_year is not None and year > end_year:
            continue
        df_yearly[str(year)] = df_capex_quarterly[f"{year}Q4"]

    return df_yearly


def build_cwip_yearly_from_frame(
    df_cwip_raw: pd.DataFrame,
    info_cols: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    resolved_info_cols = _resolve_info_columns(df_cwip_raw, info_cols=info_cols)
    df_standardized = _standardize_date_columns(df_cwip_raw, resolved_info_cols)

    df_yearly = df_standardized[resolved_info_cols].copy()
    year_end_cols = []
    for col in df_standardized.columns:
        if not isinstance(col, str):
            continue
        if len(col) == 10 and col.endswith("-12-31"):
            year = int(col[:4])
            if start_year is not None and year < start_year:
                continue
            if end_year is not None and year > end_year:
                continue
            year_end_cols.append((year, col))

    for year, col in sorted(year_end_cols):
        df_yearly[str(year)] = df_standardized[col]

    return df_yearly


def build_cwip_yearly(
    input_workbook: str | Path,
    sheet_name: str = "在建工程",
    info_cols: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> pd.DataFrame:
    df_cwip_raw = pd.read_excel(input_workbook, sheet_name=sheet_name)
    return build_cwip_yearly_from_frame(
        df_cwip_raw=df_cwip_raw,
        info_cols=info_cols,
        start_year=start_year,
        end_year=end_year,
    )


def _coalesce_pair(df: pd.DataFrame, column: str) -> pd.Series:
    left = df[f"{column}_left"] if f"{column}_left" in df.columns else pd.Series(pd.NA, index=df.index)
    right = df[f"{column}_right"] if f"{column}_right" in df.columns else pd.Series(pd.NA, index=df.index)
    if column in df.columns:
        return df[column]
    return left.combine_first(right)


def build_investment_proxy_yearly(
    df_capex_yearly: pd.DataFrame,
    df_cwip_yearly: pd.DataFrame,
    info_cols: list[str] | None = None,
) -> pd.DataFrame:
    resolved_info_cols = list(dict.fromkeys((_resolve_info_columns(df_capex_yearly, info_cols=info_cols) + _resolve_info_columns(df_cwip_yearly, info_cols=info_cols))))
    year_cols = _sort_year_columns(_year_columns(df_capex_yearly) + _year_columns(df_cwip_yearly))

    merged = df_capex_yearly.merge(df_cwip_yearly, on="代码", how="outer", suffixes=("_left", "_right"))
    df_proxy = pd.DataFrame({"代码": merged["代码"]})

    for col in resolved_info_cols:
        if col == "代码":
            continue
        df_proxy[col] = _coalesce_pair(merged, col)

    for year in year_cols:
        left = merged[f"{year}_left"] if f"{year}_left" in merged.columns else pd.Series(pd.NA, index=merged.index)
        right = merged[f"{year}_right"] if f"{year}_right" in merged.columns else pd.Series(pd.NA, index=merged.index)
        combined = left.fillna(0) + right.fillna(0)
        combined[(left.isna()) & (right.isna())] = pd.NA
        df_proxy[year] = combined

    return df_proxy[["代码"] + [col for col in resolved_info_cols if col != "代码"] + year_cols]


def invalidate_sparse_years(
    df_yearly: pd.DataFrame,
    min_nonzero_count: int = 10,
    info_cols: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, int]]]:
    resolved_info_cols = _resolve_info_columns(df_yearly, info_cols=info_cols)
    year_cols = _year_columns(df_yearly)
    df_filtered = df_yearly.copy()
    stats: dict[str, dict[str, int]] = {}

    for year in year_cols:
        series = pd.to_numeric(df_filtered[year], errors="coerce")
        non_na_count = int(series.notna().sum())
        nonzero_count = int(((series != 0) & series.notna()).sum())
        invalid = nonzero_count < min_nonzero_count
        stats[year] = {
            "non_na_count": non_na_count,
            "nonzero_count": nonzero_count,
            "invalidated": int(invalid),
        }
        if invalid:
            df_filtered[year] = pd.NA

    ordered_cols = resolved_info_cols + [col for col in year_cols if col not in resolved_info_cols]
    return df_filtered[ordered_cols], stats


def compute_yearly_yoy_by_group(
    df_yearly: pd.DataFrame,
    group_col: str,
    year_cols: list[str] | None = None,
) -> pd.DataFrame:
    year_cols = year_cols or _year_columns(df_yearly)
    result = pd.DataFrame(index=pd.Index(df_yearly[group_col].dropna().unique(), name=group_col))

    for idx in range(1, len(year_cols)):
        curr = year_cols[idx]
        prev = year_cols[idx - 1]
        temp = pd.DataFrame(
            {
                group_col: df_yearly[group_col],
                "curr": df_yearly[curr],
                "prev": df_yearly[prev],
            }
        )
        temp_valid = temp[temp["curr"].notna() & temp["prev"].notna() & (temp["prev"] != 0)]
        if temp_valid.empty:
            result[curr] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["curr", "prev"]].sum(min_count=1)
        yoy = (grouped["curr"] - grouped["prev"]) / grouped["prev"]
        result[curr] = yoy.where(grouped["prev"] != 0, pd.NA)

    return result.reset_index()


def compute_yearly_yoy_total(
    df_yearly: pd.DataFrame,
    year_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    year_cols = year_cols or _year_columns(df_yearly)
    result = pd.DataFrame({"名称": [label]})

    for idx in range(1, len(year_cols)):
        curr = year_cols[idx]
        prev = year_cols[idx - 1]
        temp = df_yearly[[curr, prev]].copy()
        temp_valid = temp[temp[curr].notna() & temp[prev].notna() & (temp[prev] != 0)]
        if temp_valid.empty:
            result[curr] = pd.NA
            continue

        sum_curr = temp_valid[curr].sum(min_count=1)
        sum_prev = temp_valid[prev].sum(min_count=1)
        result[curr] = pd.NA if sum_prev == 0 else (sum_curr - sum_prev) / sum_prev

    return result


def sort_year_output_columns(df: pd.DataFrame) -> pd.DataFrame:
    fixed_cols = [col for col in ["维度类型", "名称"] if col in df.columns]
    year_cols = _year_columns(df)
    return df[fixed_cols + year_cols]


def insert_dimension_header(df: pd.DataFrame, dimension_name: str) -> pd.DataFrame:
    year_cols = _year_columns(df)
    result = df.copy()
    result.index = result.index + 1
    result.loc[0, "维度类型"] = dimension_name
    result.loc[0, "名称"] = ""
    for col in year_cols:
        result.loc[0, col] = pd.NA
    return result.sort_index().reset_index(drop=True)


def build_yearly_yoy_report(df_yearly: pd.DataFrame) -> pd.DataFrame:
    year_cols = _year_columns(df_yearly)
    sections = []

    total = compute_yearly_yoy_total(df_yearly, year_cols=year_cols, label="总体")
    total.insert(0, "维度类型", "总体")
    sections.append(insert_dimension_header(sort_year_output_columns(total), "总体"))

    if "一级行业" in df_yearly.columns:
        non_fin = df_yearly[~df_yearly["一级行业"].isin(["银行", "非银金融"])].copy()
        non_fin_total = compute_yearly_yoy_total(non_fin, year_cols=year_cols, label="非金融")
        non_fin_total.insert(0, "维度类型", "非金融")
        sections.append(insert_dimension_header(sort_year_output_columns(non_fin_total), "非金融"))

        lvl1 = compute_yearly_yoy_by_group(df_yearly, "一级行业", year_cols=year_cols)
        lvl1 = lvl1.rename(columns={"一级行业": "名称"})
        lvl1.insert(0, "维度类型", "一级行业")
        sections.append(insert_dimension_header(sort_year_output_columns(lvl1), "一级行业"))

    if "风格" in df_yearly.columns:
        style = compute_yearly_yoy_by_group(df_yearly, "风格", year_cols=year_cols)
        style = style.rename(columns={"风格": "名称"})
        style.insert(0, "维度类型", "风格")
        sections.append(insert_dimension_header(sort_year_output_columns(style), "风格"))

    if "二级行业" in df_yearly.columns:
        lvl2 = compute_yearly_yoy_by_group(df_yearly, "二级行业", year_cols=year_cols)
        lvl2 = lvl2.rename(columns={"二级行业": "名称"})
        lvl2.insert(0, "维度类型", "二级行业")
        sections.append(insert_dimension_header(sort_year_output_columns(lvl2), "二级行业"))

    return pd.concat(sections, axis=0, ignore_index=True)
