from __future__ import annotations

import re

import pandas as pd


HALFYEAR_PATTERN = re.compile(r"^(\d{4})H([12])$")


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


def _resolve_ttm_pair(halfyear_col: str) -> str | None:
    match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
    if not match:
        return None

    year = int(match.group(1))
    half = match.group(2)
    if half == "1":
        return f"{year - 1}H2"
    return f"{year}H1"


def _net_margin_from_grouped(grouped: pd.DataFrame, revenue_col: str, profit_col: str) -> pd.Series:
    revenue = grouped[revenue_col].astype(float)
    profit = grouped[profit_col].astype(float)
    margin = profit / revenue
    return margin.where(revenue != 0, pd.NA)


def _align_frames(
    df_revenue: pd.DataFrame,
    df_profit: pd.DataFrame,
    required_revenue_cols: list[str],
    required_profit_cols: list[str],
) -> pd.DataFrame:
    revenue_cols = ["代码"] + [col for col in required_revenue_cols if col in df_revenue.columns]
    profit_cols = ["代码"] + [col for col in required_profit_cols if col in df_profit.columns]

    revenue_frame = df_revenue[revenue_cols].copy()
    profit_frame = df_profit[profit_cols].copy()
    return revenue_frame.merge(profit_frame, on="代码", how="inner")


def compute_halfyear_net_margin_by_group(
    df_revenue: pd.DataFrame,
    df_profit: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame(index=pd.Index(df_revenue[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        temp = _align_frames(
            df_revenue=df_revenue,
            df_profit=df_profit,
            required_revenue_cols=[group_col, halfyear_col],
            required_profit_cols=[halfyear_col],
        ).rename(columns={halfyear_col: "revenue", f"{halfyear_col}_y": "profit"})

        if halfyear_col in temp.columns and "revenue" not in temp.columns:
            temp = temp.rename(columns={halfyear_col: "revenue"})
        if f"{halfyear_col}_x" in temp.columns:
            temp = temp.rename(columns={f"{halfyear_col}_x": "revenue"})
        if f"{halfyear_col}_y" in temp.columns:
            temp = temp.rename(columns={f"{halfyear_col}_y": "profit"})

        temp_valid = temp[temp["revenue"].notna() & temp["profit"].notna()]

        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["revenue", "profit"]].sum(min_count=1)
        result[halfyear_col] = _net_margin_from_grouped(grouped, "revenue", "profit")

    return result.reset_index()


def compute_halfyear_net_margin_total(
    df_revenue: pd.DataFrame,
    df_profit: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        temp = _align_frames(
            df_revenue=df_revenue,
            df_profit=df_profit,
            required_revenue_cols=[halfyear_col],
            required_profit_cols=[halfyear_col],
        ).rename(columns={halfyear_col: "revenue", f"{halfyear_col}_y": "profit"})

        if halfyear_col in temp.columns and "revenue" not in temp.columns:
            temp = temp.rename(columns={halfyear_col: "revenue"})
        if f"{halfyear_col}_x" in temp.columns:
            temp = temp.rename(columns={f"{halfyear_col}_x": "revenue"})
        if f"{halfyear_col}_y" in temp.columns:
            temp = temp.rename(columns={f"{halfyear_col}_y": "profit"})

        temp_valid = temp[temp["revenue"].notna() & temp["profit"].notna()]
        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        sum_revenue = temp_valid["revenue"].sum(min_count=1)
        sum_profit = temp_valid["profit"].sum(min_count=1)
        result[halfyear_col] = pd.NA if sum_revenue == 0 else sum_profit / sum_revenue

    return result


def compute_ttm_net_margin_by_group(
    df_revenue: pd.DataFrame,
    df_profit: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame(index=pd.Index(df_revenue[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        prev_halfyear_col = _resolve_ttm_pair(halfyear_col)
        if prev_halfyear_col is None or prev_halfyear_col not in df_revenue.columns or prev_halfyear_col not in df_profit.columns:
            result[halfyear_col] = pd.NA
            continue

        temp = _align_frames(
            df_revenue=df_revenue,
            df_profit=df_profit,
            required_revenue_cols=[group_col, halfyear_col, prev_halfyear_col],
            required_profit_cols=[halfyear_col, prev_halfyear_col],
        )
        temp = temp.rename(
            columns={
                f"{halfyear_col}_x": "revenue_curr",
                f"{prev_halfyear_col}_x": "revenue_prev",
                f"{halfyear_col}_y": "profit_curr",
                f"{prev_halfyear_col}_y": "profit_prev",
            }
        )

        temp_valid = temp[
            temp["revenue_curr"].notna()
            & temp["revenue_prev"].notna()
            & temp["profit_curr"].notna()
            & temp["profit_prev"].notna()
        ]
        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[
            ["revenue_curr", "revenue_prev", "profit_curr", "profit_prev"]
        ].sum(min_count=1)
        grouped["revenue_ttm"] = grouped["revenue_curr"] + grouped["revenue_prev"]
        grouped["profit_ttm"] = grouped["profit_curr"] + grouped["profit_prev"]
        result[halfyear_col] = _net_margin_from_grouped(grouped, "revenue_ttm", "profit_ttm")

    return result.reset_index()


def compute_ttm_net_margin_total(
    df_revenue: pd.DataFrame,
    df_profit: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_revenue)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        prev_halfyear_col = _resolve_ttm_pair(halfyear_col)
        if prev_halfyear_col is None or prev_halfyear_col not in df_revenue.columns or prev_halfyear_col not in df_profit.columns:
            result[halfyear_col] = pd.NA
            continue

        temp = _align_frames(
            df_revenue=df_revenue,
            df_profit=df_profit,
            required_revenue_cols=[halfyear_col, prev_halfyear_col],
            required_profit_cols=[halfyear_col, prev_halfyear_col],
        ).rename(
            columns={
                f"{halfyear_col}_x": "revenue_curr",
                f"{prev_halfyear_col}_x": "revenue_prev",
                f"{halfyear_col}_y": "profit_curr",
                f"{prev_halfyear_col}_y": "profit_prev",
            }
        )

        temp_valid = temp[
            temp["revenue_curr"].notna()
            & temp["revenue_prev"].notna()
            & temp["profit_curr"].notna()
            & temp["profit_prev"].notna()
        ]
        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        sum_revenue = temp_valid["revenue_curr"].sum(min_count=1) + temp_valid["revenue_prev"].sum(min_count=1)
        sum_profit = temp_valid["profit_curr"].sum(min_count=1) + temp_valid["profit_prev"].sum(min_count=1)
        result[halfyear_col] = pd.NA if sum_revenue == 0 else sum_profit / sum_revenue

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
    df_profit: pd.DataFrame,
    halfyear_cols: list[str],
) -> list[pd.DataFrame]:
    sections = []

    total = total_builder(df_revenue, df_profit, halfyear_cols=halfyear_cols, label="总体")
    total.insert(0, "维度类型", "总体")
    sections.append(insert_dimension_header(sort_halfyear_output_columns(total), "总体"))

    if "一级行业" in df_revenue.columns:
        non_fin_mask = ~df_revenue["一级行业"].isin(["银行", "非银金融"])
        revenue_non_fin = df_revenue[non_fin_mask].copy()
        profit_non_fin = df_profit[non_fin_mask].copy()
        non_fin = total_builder(revenue_non_fin, profit_non_fin, halfyear_cols=halfyear_cols, label="非金融")
        non_fin.insert(0, "维度类型", "非金融")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(non_fin), "非金融"))

        lvl1 = grouped_builder(df_revenue, df_profit, "一级行业", halfyear_cols=halfyear_cols)
        lvl1 = lvl1.rename(columns={"一级行业": "名称"})
        lvl1.insert(0, "维度类型", "一级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl1), "一级行业"))

    if "风格" in df_revenue.columns:
        style = grouped_builder(df_revenue, df_profit, "风格", halfyear_cols=halfyear_cols)
        style = style.rename(columns={"风格": "名称"})
        style.insert(0, "维度类型", "风格")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(style), "风格"))

    if "二级行业" in df_revenue.columns:
        lvl2 = grouped_builder(df_revenue, df_profit, "二级行业", halfyear_cols=halfyear_cols)
        lvl2 = lvl2.rename(columns={"二级行业": "名称"})
        lvl2.insert(0, "维度类型", "二级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl2), "二级行业"))

    return sections


def build_halfyear_net_margin_report(
    df_revenue_halfyear: pd.DataFrame,
    df_profit_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_revenue_halfyear)
    sections = _build_margin_sections(
        total_builder=compute_halfyear_net_margin_total,
        grouped_builder=compute_halfyear_net_margin_by_group,
        df_revenue=df_revenue_halfyear,
        df_profit=df_profit_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)


def build_ttm_net_margin_report(
    df_revenue_halfyear: pd.DataFrame,
    df_profit_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_revenue_halfyear)
    sections = _build_margin_sections(
        total_builder=compute_ttm_net_margin_total,
        grouped_builder=compute_ttm_net_margin_by_group,
        df_revenue=df_revenue_halfyear,
        df_profit=df_profit_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)
