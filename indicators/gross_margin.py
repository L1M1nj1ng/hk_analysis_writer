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


def _resolve_ttm_pair(halfyear_col: str) -> str | None:
    match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
    if not match:
        return None

    year = int(match.group(1))
    half = match.group(2)
    if half == "1":
        return f"{year - 1}H2"
    return f"{year}H1"


def _gross_margin_from_grouped(grouped: pd.DataFrame, revenue_col: str, cost_col: str) -> pd.Series:
    revenue = grouped[revenue_col].astype(float)
    cost = grouped[cost_col].astype(float)
    margin = (revenue - cost) / revenue
    return margin.where(revenue != 0, pd.NA)


def compute_halfyear_gross_margin_by_group(
    df_revenue: pd.DataFrame,
    df_cost: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame(index=pd.Index(df_revenue[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        temp = pd.DataFrame(
            {
                group_col: df_revenue[group_col],
                "revenue": df_revenue[halfyear_col],
                "cost": df_cost[halfyear_col],
            }
        )
        temp_valid = temp[temp["revenue"].notna() & temp["cost"].notna()]

        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["revenue", "cost"]].sum(min_count=1)
        result[halfyear_col] = _gross_margin_from_grouped(grouped, "revenue", "cost")

    return result.reset_index()


def compute_halfyear_gross_margin_total(
    df_revenue: pd.DataFrame,
    df_cost: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        temp = pd.DataFrame({"revenue": df_revenue[halfyear_col], "cost": df_cost[halfyear_col]})
        temp_valid = temp[temp["revenue"].notna() & temp["cost"].notna()]

        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        sum_revenue = temp_valid["revenue"].sum(min_count=1)
        sum_cost = temp_valid["cost"].sum(min_count=1)
        result[halfyear_col] = pd.NA if sum_revenue == 0 else (sum_revenue - sum_cost) / sum_revenue

    return result


def compute_ttm_gross_margin_by_group(
    df_revenue: pd.DataFrame,
    df_cost: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame(index=pd.Index(df_revenue[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        prev_halfyear_col = _resolve_ttm_pair(halfyear_col)
        if prev_halfyear_col is None or prev_halfyear_col not in df_revenue.columns or prev_halfyear_col not in df_cost.columns:
            result[halfyear_col] = pd.NA
            continue

        temp = pd.DataFrame(
            {
                group_col: df_revenue[group_col],
                "revenue_curr": df_revenue[halfyear_col],
                "revenue_prev": df_revenue[prev_halfyear_col],
                "cost_curr": df_cost[halfyear_col],
                "cost_prev": df_cost[prev_halfyear_col],
            }
        )
        temp_valid = temp[
            temp["revenue_curr"].notna()
            & temp["revenue_prev"].notna()
            & temp["cost_curr"].notna()
            & temp["cost_prev"].notna()
        ]

        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[
            ["revenue_curr", "revenue_prev", "cost_curr", "cost_prev"]
        ].sum(min_count=1)
        grouped["revenue_ttm"] = grouped["revenue_curr"] + grouped["revenue_prev"]
        grouped["cost_ttm"] = grouped["cost_curr"] + grouped["cost_prev"]
        result[halfyear_col] = _gross_margin_from_grouped(grouped, "revenue_ttm", "cost_ttm")

    return result.reset_index()


def compute_ttm_gross_margin_total(
    df_revenue: pd.DataFrame,
    df_cost: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        prev_halfyear_col = _resolve_ttm_pair(halfyear_col)
        if prev_halfyear_col is None or prev_halfyear_col not in df_revenue.columns or prev_halfyear_col not in df_cost.columns:
            result[halfyear_col] = pd.NA
            continue

        temp = pd.DataFrame(
            {
                "revenue_curr": df_revenue[halfyear_col],
                "revenue_prev": df_revenue[prev_halfyear_col],
                "cost_curr": df_cost[halfyear_col],
                "cost_prev": df_cost[prev_halfyear_col],
            }
        )
        temp_valid = temp[
            temp["revenue_curr"].notna()
            & temp["revenue_prev"].notna()
            & temp["cost_curr"].notna()
            & temp["cost_prev"].notna()
        ]

        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        sum_revenue = temp_valid["revenue_curr"].sum(min_count=1) + temp_valid["revenue_prev"].sum(min_count=1)
        sum_cost = temp_valid["cost_curr"].sum(min_count=1) + temp_valid["cost_prev"].sum(min_count=1)
        result[halfyear_col] = pd.NA if sum_revenue == 0 else (sum_revenue - sum_cost) / sum_revenue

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


def _build_margin_sections(
    total_builder,
    grouped_builder,
    df_revenue: pd.DataFrame,
    df_cost: pd.DataFrame,
    halfyear_cols: list[str],
) -> list[pd.DataFrame]:
    sections = []

    total = total_builder(df_revenue, df_cost, halfyear_cols=halfyear_cols, label="总体")
    total.insert(0, "维度类型", "总体")
    sections.append(insert_dimension_header(sort_halfyear_output_columns(total), "总体"))

    if "一级行业" in df_revenue.columns:
        non_fin_mask = ~df_revenue["一级行业"].isin(["银行", "非银金融"])
        revenue_non_fin = df_revenue[non_fin_mask].copy()
        cost_non_fin = df_cost[non_fin_mask].copy()
        non_fin = total_builder(revenue_non_fin, cost_non_fin, halfyear_cols=halfyear_cols, label="非金融")
        non_fin.insert(0, "维度类型", "非金融")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(non_fin), "非金融"))

        lvl1 = grouped_builder(df_revenue, df_cost, "一级行业", halfyear_cols=halfyear_cols)
        lvl1 = lvl1.rename(columns={"一级行业": "名称"})
        lvl1.insert(0, "维度类型", "一级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl1), "一级行业"))

    if "风格" in df_revenue.columns:
        style = grouped_builder(df_revenue, df_cost, "风格", halfyear_cols=halfyear_cols)
        style = style.rename(columns={"风格": "名称"})
        style.insert(0, "维度类型", "风格")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(style), "风格"))

    if "二级行业" in df_revenue.columns:
        lvl2 = grouped_builder(df_revenue, df_cost, "二级行业", halfyear_cols=halfyear_cols)
        lvl2 = lvl2.rename(columns={"二级行业": "名称"})
        lvl2.insert(0, "维度类型", "二级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl2), "二级行业"))

    return sections


def build_halfyear_gross_margin_report(
    df_revenue_halfyear: pd.DataFrame,
    df_cost_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_revenue_halfyear)
    sections = _build_margin_sections(
        total_builder=compute_halfyear_gross_margin_total,
        grouped_builder=compute_halfyear_gross_margin_by_group,
        df_revenue=df_revenue_halfyear,
        df_cost=df_cost_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)


def build_ttm_gross_margin_report(
    df_revenue_halfyear: pd.DataFrame,
    df_cost_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_revenue_halfyear)
    sections = _build_margin_sections(
        total_builder=compute_ttm_gross_margin_total,
        grouped_builder=compute_ttm_gross_margin_by_group,
        df_revenue=df_revenue_halfyear,
        df_cost=df_cost_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)
