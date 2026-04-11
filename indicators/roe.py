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


def _align_equity_profit(
    df_equity: pd.DataFrame,
    df_profit: pd.DataFrame,
    equity_cols: list[str],
    profit_cols: list[str],
) -> pd.DataFrame:
    left_cols = ["代码"] + [col for col in equity_cols if col in df_equity.columns and col != "代码"]
    right_cols = ["代码"] + [col for col in profit_cols if col in df_profit.columns and col != "代码"]
    return df_equity[left_cols].copy().merge(
        df_profit[right_cols].copy(),
        on="代码",
        how="inner",
        suffixes=("_equity", "_profit"),
    )


def _ratio_from_grouped(grouped: pd.DataFrame, numerator_col: str, denominator_col: str) -> pd.Series:
    numerator = grouped[numerator_col].astype(float)
    denominator = grouped[denominator_col].astype(float)
    ratio = numerator / denominator
    return ratio.where(denominator != 0, pd.NA)


def _rename_if_present(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    existing = {old: new for old, new in mapping.items() if old in df.columns}
    if not existing:
        return df
    return df.rename(columns=existing)


def compute_halfyear_roe_by_group(
    df_profit: pd.DataFrame,
    df_equity: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_profit)
    result = pd.DataFrame(index=pd.Index(df_equity[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        temp = _align_equity_profit(
            df_equity=df_equity,
            df_profit=df_profit,
            equity_cols=[group_col, halfyear_col],
            profit_cols=[halfyear_col],
        ).rename(
            columns={
                f"{halfyear_col}_equity": "equity",
                halfyear_col: "profit",
                f"{halfyear_col}_profit": "profit",
            }
        )

        temp_valid = temp[temp["profit"].notna() & temp["equity"].notna()]
        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["profit", "equity"]].sum(min_count=1)
        result[halfyear_col] = _ratio_from_grouped(grouped, "profit", "equity")

    return result.reset_index()


def compute_halfyear_roe_total(
    df_profit: pd.DataFrame,
    df_equity: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_profit)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        temp = _align_equity_profit(
            df_equity=df_equity,
            df_profit=df_profit,
            equity_cols=[halfyear_col],
            profit_cols=[halfyear_col],
        ).rename(
            columns={
                f"{halfyear_col}_equity": "equity",
                halfyear_col: "profit",
                f"{halfyear_col}_profit": "profit",
            }
        )

        temp_valid = temp[temp["profit"].notna() & temp["equity"].notna()]
        if temp_valid.empty:
            result[halfyear_col] = pd.NA
            continue

        total_profit = temp_valid["profit"].sum(min_count=1)
        total_equity = temp_valid["equity"].sum(min_count=1)
        result[halfyear_col] = pd.NA if total_equity == 0 else total_profit / total_equity

    return result


def compute_ttm_roe_by_group(
    df_profit: pd.DataFrame,
    df_equity: pd.DataFrame,
    group_col: str,
    halfyear_cols: list[str] | None = None,
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_profit)
    result = pd.DataFrame(index=pd.Index(df_equity[group_col].dropna().unique(), name=group_col))

    for halfyear_col in halfyear_cols:
        match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
        if not match:
            result[halfyear_col] = pd.NA
            continue

        prev_same_half = _resolve_previous_same_half(halfyear_col)
        if prev_same_half is None or prev_same_half not in df_equity.columns:
            result[halfyear_col] = pd.NA
            continue

        if match.group(2) == "1":
            prev_h1 = _resolve_previous_h1(halfyear_col)
            prev_h2 = _resolve_previous_h2(halfyear_col)
            if prev_h1 not in df_profit.columns or prev_h2 not in df_profit.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_equity_profit(
                df_equity=df_equity,
                df_profit=df_profit,
                equity_cols=[group_col, halfyear_col, prev_same_half],
                profit_cols=[halfyear_col, prev_h1, prev_h2],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_equity": "equity_end",
                    halfyear_col: "equity_end",
                    f"{prev_same_half}_equity": "equity_start",
                    prev_same_half: "equity_start",
                    f"{halfyear_col}_profit": "profit_curr_h1",
                    halfyear_col: "profit_curr_h1",
                    f"{prev_h1}_profit": "profit_prev_h1",
                    prev_h1: "profit_prev_h1",
                    f"{prev_h2}_profit": "profit_prev_h2",
                    prev_h2: "profit_prev_h2",
                },
            )

            temp_valid = temp[
                temp["equity_start"].notna()
                & temp["equity_end"].notna()
                & temp["profit_curr_h1"].notna()
                & temp["profit_prev_h1"].notna()
                & temp["profit_prev_h2"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            temp_valid["profit_ttm"] = (
                temp_valid["profit_curr_h1"] + temp_valid["profit_prev_h2"] - temp_valid["profit_prev_h1"]
            )
        else:
            if halfyear_col not in df_equity.columns or halfyear_col not in df_profit.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_equity_profit(
                df_equity=df_equity,
                df_profit=df_profit,
                equity_cols=[group_col, halfyear_col, prev_same_half],
                profit_cols=[halfyear_col],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_equity": "equity_end",
                    halfyear_col: "equity_end",
                    f"{prev_same_half}_equity": "equity_start",
                    prev_same_half: "equity_start",
                    f"{halfyear_col}_profit": "profit_ttm",
                    halfyear_col: "profit_ttm",
                },
            )

            temp_valid = temp[
                temp["equity_start"].notna()
                & temp["equity_end"].notna()
                & temp["profit_ttm"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

        grouped = temp_valid.groupby(group_col, dropna=False)[["profit_ttm", "equity_start", "equity_end"]].sum(min_count=1)
        grouped["avg_equity"] = (grouped["equity_start"] + grouped["equity_end"]) / 2
        result[halfyear_col] = _ratio_from_grouped(grouped, "profit_ttm", "avg_equity")

    return result.reset_index()


def compute_ttm_roe_total(
    df_profit: pd.DataFrame,
    df_equity: pd.DataFrame,
    halfyear_cols: list[str] | None = None,
    label: str = "总体",
) -> pd.DataFrame:
    halfyear_cols = halfyear_cols or _resolve_halfyear_columns(df_profit)
    result = pd.DataFrame({"名称": [label]})

    for halfyear_col in halfyear_cols:
        match = HALFYEAR_PATTERN.fullmatch(halfyear_col)
        if not match:
            result[halfyear_col] = pd.NA
            continue

        prev_same_half = _resolve_previous_same_half(halfyear_col)
        if prev_same_half is None or prev_same_half not in df_equity.columns:
            result[halfyear_col] = pd.NA
            continue

        if match.group(2) == "1":
            prev_h1 = _resolve_previous_h1(halfyear_col)
            prev_h2 = _resolve_previous_h2(halfyear_col)
            if prev_h1 not in df_profit.columns or prev_h2 not in df_profit.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_equity_profit(
                df_equity=df_equity,
                df_profit=df_profit,
                equity_cols=[halfyear_col, prev_same_half],
                profit_cols=[halfyear_col, prev_h1, prev_h2],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_equity": "equity_end",
                    halfyear_col: "equity_end",
                    f"{prev_same_half}_equity": "equity_start",
                    prev_same_half: "equity_start",
                    f"{halfyear_col}_profit": "profit_curr_h1",
                    halfyear_col: "profit_curr_h1",
                    f"{prev_h1}_profit": "profit_prev_h1",
                    prev_h1: "profit_prev_h1",
                    f"{prev_h2}_profit": "profit_prev_h2",
                    prev_h2: "profit_prev_h2",
                },
            )

            temp_valid = temp[
                temp["equity_start"].notna()
                & temp["equity_end"].notna()
                & temp["profit_curr_h1"].notna()
                & temp["profit_prev_h1"].notna()
                & temp["profit_prev_h2"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            profit_ttm = temp_valid["profit_curr_h1"] + temp_valid["profit_prev_h2"] - temp_valid["profit_prev_h1"]
        else:
            if halfyear_col not in df_equity.columns or halfyear_col not in df_profit.columns:
                result[halfyear_col] = pd.NA
                continue

            temp = _align_equity_profit(
                df_equity=df_equity,
                df_profit=df_profit,
                equity_cols=[halfyear_col, prev_same_half],
                profit_cols=[halfyear_col],
            )
            temp = _rename_if_present(
                temp,
                {
                    f"{halfyear_col}_equity": "equity_end",
                    halfyear_col: "equity_end",
                    f"{prev_same_half}_equity": "equity_start",
                    prev_same_half: "equity_start",
                    f"{halfyear_col}_profit": "profit_ttm",
                    halfyear_col: "profit_ttm",
                },
            )

            temp_valid = temp[
                temp["equity_start"].notna()
                & temp["equity_end"].notna()
                & temp["profit_ttm"].notna()
            ].copy()
            if temp_valid.empty:
                result[halfyear_col] = pd.NA
                continue

            profit_ttm = temp_valid["profit_ttm"]

        total_profit = profit_ttm.sum(min_count=1)
        avg_equity = (temp_valid["equity_start"].sum(min_count=1) + temp_valid["equity_end"].sum(min_count=1)) / 2
        result[halfyear_col] = pd.NA if avg_equity == 0 else total_profit / avg_equity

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
    total_builder,
    grouped_builder,
    df_profit: pd.DataFrame,
    df_equity: pd.DataFrame,
    halfyear_cols: list[str],
) -> list[pd.DataFrame]:
    sections = []

    total = total_builder(df_profit, df_equity, halfyear_cols=halfyear_cols, label="总体")
    total.insert(0, "维度类型", "总体")
    sections.append(insert_dimension_header(sort_halfyear_output_columns(total), "总体"))

    if "一级行业" in df_equity.columns:
        non_fin_mask = ~df_equity["一级行业"].isin(["银行", "非银金融"])
        profit_non_fin = df_profit[df_profit["代码"].isin(df_equity.loc[non_fin_mask, "代码"])].copy()
        equity_non_fin = df_equity[non_fin_mask].copy()
        non_fin = total_builder(profit_non_fin, equity_non_fin, halfyear_cols=halfyear_cols, label="非金融")
        non_fin.insert(0, "维度类型", "非金融")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(non_fin), "非金融"))

        lvl1 = grouped_builder(df_profit, df_equity, "一级行业", halfyear_cols=halfyear_cols)
        lvl1 = lvl1.rename(columns={"一级行业": "名称"})
        lvl1.insert(0, "维度类型", "一级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl1), "一级行业"))

    if "风格" in df_equity.columns:
        style = grouped_builder(df_profit, df_equity, "风格", halfyear_cols=halfyear_cols)
        style = style.rename(columns={"风格": "名称"})
        style.insert(0, "维度类型", "风格")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(style), "风格"))

    if "二级行业" in df_equity.columns:
        lvl2 = grouped_builder(df_profit, df_equity, "二级行业", halfyear_cols=halfyear_cols)
        lvl2 = lvl2.rename(columns={"二级行业": "名称"})
        lvl2.insert(0, "维度类型", "二级行业")
        sections.append(insert_dimension_header(sort_halfyear_output_columns(lvl2), "二级行业"))

    return sections


def build_halfyear_roe_report(
    df_profit_halfyear: pd.DataFrame,
    df_equity_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_profit_halfyear)
    sections = _build_sections(
        total_builder=compute_halfyear_roe_total,
        grouped_builder=compute_halfyear_roe_by_group,
        df_profit=df_profit_halfyear,
        df_equity=df_equity_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)


def build_ttm_roe_report(
    df_profit_halfyear: pd.DataFrame,
    df_equity_halfyear: pd.DataFrame,
) -> pd.DataFrame:
    halfyear_cols = _resolve_halfyear_columns(df_profit_halfyear)
    sections = _build_sections(
        total_builder=compute_ttm_roe_total,
        grouped_builder=compute_ttm_roe_by_group,
        df_profit=df_profit_halfyear,
        df_equity=df_equity_halfyear,
        halfyear_cols=halfyear_cols,
    )
    return pd.concat(sections, axis=0, ignore_index=True)
