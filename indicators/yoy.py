from __future__ import annotations

import re

import pandas as pd


HALFYEAR_PATTERN = re.compile(r"^(\d{4})H([12])$")


def _sort_halfyear_columns(columns: list[str]) -> list[str]:
    parsed = []
    for col in columns:
        match = HALFYEAR_PATTERN.fullmatch(str(col))
        if match:
            year = int(match.group(1))
            half = int(match.group(2))
            parsed.append((year, half, str(col)))
    parsed.sort()
    return [col for _, _, col in parsed]


def _resolve_halfyear_columns(df: pd.DataFrame) -> list[str]:
    return _sort_halfyear_columns([str(col) for col in df.columns if HALFYEAR_PATTERN.fullmatch(str(col))])


def _iter_yoy_pairs(halfyear_cols: list[str]) -> list[tuple[str, str]]:
    return [(halfyear_cols[idx], halfyear_cols[idx - 2]) for idx in range(2, len(halfyear_cols))]


def compute_halfyear_yoy_by_group(
    df: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    """
    Compute halfyear YoY on a common-available-sample basis.

    For each current/previous pair, keep rows where both periods are available,
    then aggregate by group before calculating YoY.
    """
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df)

    result = pd.DataFrame(index=pd.Index(df[group_col].dropna().unique(), name=group_col))

    for curr, prev in _iter_yoy_pairs(halfyear_cols):
        temp = df[[group_col, curr, prev]].copy()
        temp_valid = temp[temp[curr].notna() & temp[prev].notna()]

        if temp_valid.empty:
            result[curr] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[[curr, prev]].sum(min_count=1)
        grouped[curr] = grouped[curr].astype(float)
        grouped[prev] = grouped[prev].astype(float)

        yoy = (grouped[curr] - grouped[prev]) / grouped[prev]
        yoy = yoy.where(grouped[prev] != 0, pd.NA)
        result[curr] = yoy

    return result.reset_index()


def compute_halfyear_yoy_total(
    df: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    """Compute total halfyear YoY using only rows where both periods are available."""
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df)
    result = pd.DataFrame({"名称": [label]})

    for curr, prev in _iter_yoy_pairs(halfyear_cols):
        temp = df[[curr, prev]].copy()
        temp_valid = temp[temp[curr].notna() & temp[prev].notna()]

        if temp_valid.empty:
            result[curr] = pd.NA
            continue

        sum_curr = temp_valid[curr].sum(min_count=1)
        sum_prev = temp_valid[prev].sum(min_count=1)
        result[curr] = pd.NA if sum_prev == 0 else (sum_curr - sum_prev) / sum_prev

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


def build_halfyear_yoy_report(df_halfyear: pd.DataFrame) -> pd.DataFrame:
    """
    Build the same five-section YoY report used in the original notebooks.

    Sections:
    - 总体
    - 非金融
    - 风格
    - 一级行业
    - 二级行业
    """
    halfyear_cols = _resolve_halfyear_columns(df_halfyear)

    report_sections = []

    yoy_total = compute_halfyear_yoy_total(df_halfyear, halfyear_cols=halfyear_cols, label="总体")
    yoy_total.insert(0, "维度类型", "总体")
    report_sections.append(insert_dimension_header(sort_halfyear_output_columns(yoy_total), "总体"))

    if "一级行业" in df_halfyear.columns:
        non_fin_mask = ~df_halfyear["一级行业"].isin(["银行", "非银金融"])
        df_non_fin = df_halfyear[non_fin_mask].copy()
        yoy_non_fin = compute_halfyear_yoy_total(df_non_fin, halfyear_cols=halfyear_cols, label="非金融")
        yoy_non_fin.insert(0, "维度类型", "非金融")
        report_sections.append(insert_dimension_header(sort_halfyear_output_columns(yoy_non_fin), "非金融"))

        yoy_lvl1 = compute_halfyear_yoy_by_group(df_halfyear, "一级行业", halfyear_cols=halfyear_cols)
        yoy_lvl1 = yoy_lvl1.rename(columns={"一级行业": "名称"})
        yoy_lvl1.insert(0, "维度类型", "一级行业")
        report_sections.append(insert_dimension_header(sort_halfyear_output_columns(yoy_lvl1), "一级行业"))

    if "风格" in df_halfyear.columns:
        yoy_style = compute_halfyear_yoy_by_group(df_halfyear, "风格", halfyear_cols=halfyear_cols)
        yoy_style = yoy_style.rename(columns={"风格": "名称"})
        yoy_style.insert(0, "维度类型", "风格")
        report_sections.append(insert_dimension_header(sort_halfyear_output_columns(yoy_style), "风格"))

    if "二级行业" in df_halfyear.columns:
        yoy_lvl2 = compute_halfyear_yoy_by_group(df_halfyear, "二级行业", halfyear_cols=halfyear_cols)
        yoy_lvl2 = yoy_lvl2.rename(columns={"二级行业": "名称"})
        yoy_lvl2.insert(0, "维度类型", "二级行业")
        report_sections.append(insert_dimension_header(sort_halfyear_output_columns(yoy_lvl2), "二级行业"))

    return pd.concat(report_sections, axis=0, ignore_index=True)
