import pandas as pd
from datetime import datetime


def _normalize_date_cols(df, start_col_idx):
    df = df.copy()
    df.columns = df.columns.astype(str)
    date_cols = df.columns[start_col_idx:]
    new_date_cols = pd.to_datetime(date_cols, errors='coerce').strftime('%Y-%m-%d')
    column_mapping = dict(zip(date_cols, new_date_cols))
    df.rename(columns=column_mapping, inplace=True)
    return df


def _years_with_suffix(df, suffix):
    years = set()
    for col in df.columns:
        if isinstance(col, str) and col.endswith(suffix):
            try:
                years.add(int(col[:4]))
            except ValueError:
                continue
    return years


def _append_unique(target, seen, items):
    for item in items:
        if item not in seen:
            target.append(item)
            seen.add(item)


def run_quarterly_split(
    input_quarterly,
    input_cumulative,
    sheet_name,
    output_path,
    start_year=None,
    end_year=None,
    use_timestamp=True,
):
    """
    Split cumulative data into quarterly values based on historical quarterly weights.
    Returns the final DataFrame and writes to output_path.
    """
    # === 1) Load quarterly history (用于权重构造) ===
    df_quarterly = pd.read_excel(input_quarterly, sheet_name=sheet_name)
    df_quarterly = _normalize_date_cols(df_quarterly, start_col_idx=1)
    df_quarterly.set_index("二级行业", inplace=True)

    # === 2) Load cumulative data (待拆分) ===
    df_cumulative = pd.read_excel(input_cumulative, sheet_name=sheet_name)

    # === 2.1) Auto-detect year range if not provided ===
    df_cumulative_norm = _normalize_date_cols(df_cumulative, start_col_idx=3)
    h1_years_all = _years_with_suffix(df_cumulative_norm, "-06-30")
    fy_years_all = _years_with_suffix(df_cumulative_norm, "-12-31")
    report_years_all = sorted(h1_years_all | fy_years_all)

    if start_year is None:
        start_year = (min(report_years_all) - 1) if report_years_all else 2009
    if end_year is None:
        end_year = (max(report_years_all)) if report_years_all else 2025

    years = range(start_year, end_year + 1)

    # === 3) 是否日历年 = 1 ===
    df_cumulative_1 = df_cumulative[df_cumulative["是否日历年"] == 1].copy()
    df_cumulative_1 = _normalize_date_cols(df_cumulative_1, start_col_idx=3)

    weights_1 = pd.DataFrame()
    for year in years:
        # Q1 + Q2 拆分（from 06-30）
        if f"{year}-03-31" in df_quarterly.columns and f"{year}-06-30" in df_quarterly.columns:
            total_h1 = df_quarterly[f"{year}-03-31"] + df_quarterly[f"{year}-06-30"]
            weights_1[f"{year}-06-30-Q1"] = df_quarterly[f"{year}-03-31"] / total_h1
            weights_1[f"{year}-06-30-Q2"] = df_quarterly[f"{year}-06-30"] / total_h1

        # Q3 + Q4 拆分（from 12-31）
        if f"{year}-09-30" in df_quarterly.columns and f"{year}-12-31" in df_quarterly.columns:
            total_h2 = df_quarterly[f"{year}-09-30"] + df_quarterly[f"{year}-12-31"]
            weights_1[f"{year}-12-31-Q3"] = df_quarterly[f"{year}-09-30"] / total_h2
            weights_1[f"{year}-12-31-Q4"] = df_quarterly[f"{year}-12-31"] / total_h2

    weights_1 = weights_1.fillna(0)
    weights_1.reset_index(inplace=True)
    df_cumulative_1 = df_cumulative_1.merge(weights_1, on="二级行业", how="left")

    for year in years:
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"
        q4_name = f"{year}Q4"

        # 拆半年报
        if (
            f"{year}-06-30" in df_cumulative_1.columns and
            f"{year}-06-30-Q1" in df_cumulative_1.columns and
            f"{year}-06-30-Q2" in df_cumulative_1.columns
        ):
            df_cumulative_1[q1_name] = df_cumulative_1[f"{year}-06-30"] * df_cumulative_1[f"{year}-06-30-Q1"]
            df_cumulative_1[q2_name] = df_cumulative_1[f"{year}-06-30"] * df_cumulative_1[f"{year}-06-30-Q2"]
        else:
            df_cumulative_1[q1_name] = pd.NA
            df_cumulative_1[q2_name] = pd.NA

        # 拆年报（年报与半年报差值拆出 Q3/Q4）
        if (
            f"{year}-12-31" in df_cumulative_1.columns and
            f"{year}-06-30" in df_cumulative_1.columns and
            f"{year}-12-31-Q3" in df_cumulative_1.columns and
            f"{year}-12-31-Q4" in df_cumulative_1.columns
        ):
            diff = df_cumulative_1[f"{year}-12-31"] - df_cumulative_1[f"{year}-06-30"]
            df_cumulative_1[q3_name] = diff * df_cumulative_1[f"{year}-12-31-Q3"]
            df_cumulative_1[q4_name] = diff * df_cumulative_1[f"{year}-12-31-Q4"]
        else:
            df_cumulative_1[q3_name] = pd.NA
            df_cumulative_1[q4_name] = pd.NA

    # === 3.1) 输出列（按可用累计列动态截断） ===
    h1_years_1 = _years_with_suffix(df_cumulative_1, "-06-30")
    fy_years_1 = _years_with_suffix(df_cumulative_1, "-12-31")
    report_years_1 = sorted(h1_years_1 | fy_years_1)

    cols_to_display_1 = ["代码", "二级行业", "是否日历年"]
    seen = set(cols_to_display_1)
    for year in report_years_1:
        if year in h1_years_1:
            _append_unique(cols_to_display_1, seen, [f"{year}Q1", f"{year}Q2"])
        if year in fy_years_1:
            _append_unique(cols_to_display_1, seen, [f"{year}Q3", f"{year}Q4"])
    df_final1 = df_cumulative_1[cols_to_display_1]

    # === 4) 是否日历年 = 3 ===
    weights_3 = pd.DataFrame()
    for year in years:
        if f"{year-1}-06-30" in df_quarterly.columns and f"{year-1}-09-30" in df_quarterly.columns:
            total_1 = df_quarterly[f"{year-1}-06-30"] + df_quarterly[f"{year-1}-09-30"]
            weights_3[f"{year}-06-30-Q2"] = df_quarterly[f"{year-1}-06-30"] / total_1
            weights_3[f"{year}-06-30-Q3"] = df_quarterly[f"{year-1}-09-30"] / total_1

        if f"{year-1}-12-31" in df_quarterly.columns and f"{year}-03-31" in df_quarterly.columns:
            total_2 = df_quarterly[f"{year-1}-12-31"] + df_quarterly[f"{year}-03-31"]
            weights_3[f"{year}-12-31-Q4"] = df_quarterly[f"{year-1}-12-31"] / total_2
            weights_3[f"{year}-12-31-Q1"] = df_quarterly[f"{year}-03-31"] / total_2

    weights_3 = weights_3.fillna(0)
    weights_3.reset_index(inplace=True)

    df_cumulative_3 = df_cumulative[df_cumulative["是否日历年"] == 3].copy()
    df_cumulative_3 = _normalize_date_cols(df_cumulative_3, start_col_idx=3)
    df_cumulative_3 = df_cumulative_3.merge(weights_3, on="二级行业", how="left")

    for year in years:
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"
        q4_name = f"{year}Q4"
        q1_name = f"{year+1}Q1"

        col_h1 = f"{year+1}-06-30"
        w_q2 = f"{year}-06-30-Q2"
        w_q3 = f"{year}-06-30-Q3"

        if col_h1 in df_cumulative_3.columns and w_q2 in df_cumulative_3.columns and w_q3 in df_cumulative_3.columns:
            df_cumulative_3[q2_name] = df_cumulative_3[col_h1] * df_cumulative_3[w_q2]
            df_cumulative_3[q3_name] = df_cumulative_3[col_h1] * df_cumulative_3[w_q3]
        else:
            df_cumulative_3[q2_name] = pd.NA
            df_cumulative_3[q3_name] = pd.NA

        col_y = f"{year+1}-12-31"
        col_mid = f"{year+1}-06-30"
        w_q4 = f"{year}-12-31-Q4"
        w_q1 = f"{year}-12-31-Q1"

        if col_y in df_cumulative_3.columns and col_mid in df_cumulative_3.columns and w_q4 in df_cumulative_3.columns and w_q1 in df_cumulative_3.columns:
            diff = df_cumulative_3[col_y] - df_cumulative_3[col_mid]
            df_cumulative_3[q4_name] = diff * df_cumulative_3[w_q4]
            df_cumulative_3[q1_name] = diff * df_cumulative_3[w_q1]
        else:
            df_cumulative_3[q4_name] = pd.NA
            df_cumulative_3[q1_name] = pd.NA

    h1_years_3 = _years_with_suffix(df_cumulative_3, "-06-30")
    fy_years_3 = _years_with_suffix(df_cumulative_3, "-12-31")
    report_years_3 = sorted(h1_years_3 | fy_years_3)

    cols_to_display_3 = ["代码", "二级行业", "是否日历年"]
    seen = set(cols_to_display_3)
    for year in report_years_3:
        if year in h1_years_3:
            _append_unique(cols_to_display_3, seen, [f"{year-1}Q2", f"{year-1}Q3"])
        if year in fy_years_3:
            _append_unique(cols_to_display_3, seen, [f"{year-1}Q2", f"{year-1}Q3", f"{year-1}Q4", f"{year}Q1"])
    df_final3 = df_cumulative_3[cols_to_display_3]

    # === 5) 是否日历年 = 4 ===
    weights_4 = pd.DataFrame()
    for year in years:
        if f"{year-1}-12-31" in df_quarterly.columns and f"{year}-03-31" in df_quarterly.columns:
            total_1 = df_quarterly[f"{year-1}-12-31"] + df_quarterly[f"{year}-03-31"]
            weights_4[f"{year}-06-30-Q4"] = df_quarterly[f"{year-1}-12-31"] / total_1
            weights_4[f"{year}-06-30-Q1"] = df_quarterly[f"{year}-03-31"] / total_1

        if f"{year}-06-30" in df_quarterly.columns and f"{year}-09-30" in df_quarterly.columns:
            total_2 = df_quarterly[f"{year}-06-30"] + df_quarterly[f"{year}-09-30"]
            weights_4[f"{year}-12-31-Q2"] = df_quarterly[f"{year}-06-30"] / total_2
            weights_4[f"{year}-12-31-Q3"] = df_quarterly[f"{year}-09-30"] / total_2

    weights_4 = weights_4.fillna(0)
    weights_4.reset_index(inplace=True)

    df_cumulative_4 = df_cumulative[df_cumulative["是否日历年"] == 4].copy()
    df_cumulative_4 = _normalize_date_cols(df_cumulative_4, start_col_idx=3)
    df_cumulative_4 = df_cumulative_4.merge(weights_4, on="二级行业", how="left")

    for year in years:
        q4_name = f"{year-1}Q4"
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"

        col_h1 = f"{year}-06-30"
        w_q4 = f"{year}-06-30-Q4"
        w_q1 = f"{year}-06-30-Q1"

        if col_h1 in df_cumulative_4.columns and w_q4 in df_cumulative_4.columns and w_q1 in df_cumulative_4.columns:
            df_cumulative_4[q4_name] = df_cumulative_4[col_h1] * df_cumulative_4[w_q4]
            df_cumulative_4[q1_name] = df_cumulative_4[col_h1] * df_cumulative_4[w_q1]
        else:
            df_cumulative_4[q4_name] = pd.NA
            df_cumulative_4[q1_name] = pd.NA

        col_y = f"{year}-12-31"
        w_q2 = f"{year}-12-31-Q2"
        w_q3 = f"{year}-12-31-Q3"

        if col_y in df_cumulative_4.columns and col_h1 in df_cumulative_4.columns and w_q2 in df_cumulative_4.columns and w_q3 in df_cumulative_4.columns:
            diff = df_cumulative_4[col_y] - df_cumulative_4[col_h1]
            df_cumulative_4[q2_name] = diff * df_cumulative_4[w_q2]
            df_cumulative_4[q3_name] = diff * df_cumulative_4[w_q3]
        else:
            df_cumulative_4[q2_name] = pd.NA
            df_cumulative_4[q3_name] = pd.NA

    h1_years_4 = _years_with_suffix(df_cumulative_4, "-06-30")
    fy_years_4 = _years_with_suffix(df_cumulative_4, "-12-31")
    report_years_4 = sorted(h1_years_4 | fy_years_4)

    cols_to_display_4 = ["代码", "二级行业", "是否日历年"]
    seen = set(cols_to_display_4)
    for year in report_years_4:
        if year in h1_years_4:
            _append_unique(cols_to_display_4, seen, [f"{year-1}Q4", f"{year}Q1"])
        if year in fy_years_4:
            _append_unique(cols_to_display_4, seen, [f"{year-1}Q4", f"{year}Q1", f"{year}Q2", f"{year}Q3"])
    df_final4 = df_cumulative_4[cols_to_display_4]

    # === 6) 是否日历年 = 2 ===
    weights_2 = pd.DataFrame()
    for year in years:
        if f"{year-1}-09-30" in df_quarterly.columns and f"{year-1}-12-31" in df_quarterly.columns:
            total_1 = df_quarterly[f"{year-1}-09-30"] + df_quarterly[f"{year-1}-12-31"]
            weights_2[f"{year}-06-30-Q3"] = df_quarterly[f"{year-1}-09-30"] / total_1
            weights_2[f"{year}-06-30-Q4"] = df_quarterly[f"{year-1}-12-31"] / total_1

        if f"{year}-03-31" in df_quarterly.columns and f"{year}-06-30" in df_quarterly.columns:
            total_2 = df_quarterly[f"{year}-03-31"] + df_quarterly[f"{year}-06-30"]
            weights_2[f"{year}-12-31-Q1"] = df_quarterly[f"{year}-03-31"] / total_2
            weights_2[f"{year}-12-31-Q2"] = df_quarterly[f"{year}-06-30"] / total_2

    weights_2 = weights_2.fillna(0)
    weights_2.reset_index(inplace=True)

    df_cumulative_2 = df_cumulative[df_cumulative["是否日历年"] == 2].copy()
    df_cumulative_2 = _normalize_date_cols(df_cumulative_2, start_col_idx=3)
    df_cumulative_2 = df_cumulative_2.merge(weights_2, on="二级行业", how="left")

    for year in years:
        q3_name = f"{year-1}Q3"
        q4_name = f"{year-1}Q4"
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"

        col_h1 = f"{year}-06-30"
        w_q3 = f"{year}-06-30-Q3"
        w_q4 = f"{year}-06-30-Q4"

        if col_h1 in df_cumulative_2.columns and w_q3 in df_cumulative_2.columns and w_q4 in df_cumulative_2.columns:
            df_cumulative_2[q3_name] = df_cumulative_2[col_h1] * df_cumulative_2[w_q3]
            df_cumulative_2[q4_name] = df_cumulative_2[col_h1] * df_cumulative_2[w_q4]
        else:
            df_cumulative_2[q3_name] = pd.NA
            df_cumulative_2[q4_name] = pd.NA

        col_y = f"{year}-12-31"
        w_q1 = f"{year}-12-31-Q1"
        w_q2 = f"{year}-12-31-Q2"

        if col_y in df_cumulative_2.columns and col_h1 in df_cumulative_2.columns and w_q1 in df_cumulative_2.columns and w_q2 in df_cumulative_2.columns:
            diff = df_cumulative_2[col_y] - df_cumulative_2[col_h1]
            df_cumulative_2[q1_name] = diff * df_cumulative_2[w_q1]
            df_cumulative_2[q2_name] = diff * df_cumulative_2[w_q2]
        else:
            df_cumulative_2[q1_name] = pd.NA
            df_cumulative_2[q2_name] = pd.NA

    h1_years_2 = _years_with_suffix(df_cumulative_2, "-06-30")
    fy_years_2 = _years_with_suffix(df_cumulative_2, "-12-31")
    report_years_2 = sorted(h1_years_2 | fy_years_2)

    cols_to_display_2 = ["代码", "二级行业", "是否日历年"]
    seen = set(cols_to_display_2)
    for year in report_years_2:
        if year in h1_years_2:
            _append_unique(cols_to_display_2, seen, [f"{year-1}Q3", f"{year-1}Q4"])
        if year in fy_years_2:
            _append_unique(cols_to_display_2, seen, [f"{year-1}Q3", f"{year-1}Q4", f"{year}Q1", f"{year}Q2"])
    df_final2 = df_cumulative_2[cols_to_display_2]

    # === 7) 合并输出 ===
    df_final_all = pd.concat([df_final1, df_final2, df_final3, df_final4], axis=0, ignore_index=True)
    if use_timestamp:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        if output_path.endswith(".xlsx"):
            output_path = output_path.replace(".xlsx", f"_{ts}.xlsx")
        else:
            output_path = f\"{output_path}_{ts}\"

    df_final_all.to_excel(output_path, index=False)
    return df_final_all
