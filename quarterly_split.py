import pandas as pd
from datetime import datetime


REQUIRED_QUARTERLY_COLUMNS = ["二级行业"]
REQUIRED_CUMULATIVE_COLUMNS = ["代码", "二级行业", "是否日历年"]
OPTIONAL_CUMULATIVE_COLUMNS = ["证券", "一级行业", "风格"]
FINAL_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]
SUPPORTED_CALENDAR_TYPES = {1, 2, 3, 4}
SUPPORTED_FALLBACK_MODES = {"previous_year_ratio", "equal_split"}


def _get_date_column_mapping(columns):
    mapping = {}
    for col in columns:
        col_str = str(col)
        parsed = pd.to_datetime(col_str, errors="coerce")
        if pd.notna(parsed):
            mapping[col] = parsed.strftime("%Y-%m-%d")
    return mapping


def _normalize_date_cols(df, start_col_idx=None):
    df = df.copy()
    df.columns = df.columns.astype(str)
    candidate_cols = df.columns[start_col_idx:] if start_col_idx is not None else df.columns
    column_mapping = _get_date_column_mapping(candidate_cols)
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


def _series_has_nonzero_effective_values(series):
    numeric = pd.to_numeric(series, errors="coerce")
    return bool((numeric.notna() & (numeric != 0)).any())


def _column_has_nonzero_effective_values(df, column_name):
    return column_name in df.columns and _series_has_nonzero_effective_values(df[column_name])


def _append_unique(target, seen, items):
    for item in items:
        if item not in seen:
            target.append(item)
            seen.add(item)


def _prepare_cumulative_subset(df_cumulative, calendar_type):
    df_subset = df_cumulative[df_cumulative["是否日历年"] == calendar_type].copy()
    return _normalize_date_cols(df_subset)


def _finalize_weights(weights):
    if weights.index.name != "二级行业":
        weights = weights.rename_axis("二级行业")
    return weights.reset_index()


def _merge_weights(df_cumulative_subset, weights):
    return df_cumulative_subset.merge(weights, on="二级行业", how="left")


def _set_weight_pair(weights, output_a, output_b, numerator_a, numerator_b):
    total = numerator_a + numerator_b
    valid_total = total.where(total.notna() & (total != 0), pd.NA)
    weights[output_a] = numerator_a / valid_total
    weights[output_b] = numerator_b / valid_total


def _shift_date_label(date_label, years_back=1):
    try:
        shifted = pd.to_datetime(date_label) - pd.DateOffset(years=years_back)
    except (OverflowError, ValueError, pd.errors.OutOfBoundsDatetime):
        return None
    return shifted.strftime("%Y-%m-%d")


def _get_available_quarterly_dates(df_quarterly):
    dates = []
    for col in df_quarterly.columns:
        parsed = pd.to_datetime(str(col), errors="coerce")
        if pd.notna(parsed) and _column_has_nonzero_effective_values(df_quarterly, col):
            dates.append(parsed)
    return sorted(dates)


def _is_backend_gap(primary_col_a, primary_col_b, available_dates):
    if not available_dates:
        return False
    max_available = available_dates[-1]
    parsed_a = pd.to_datetime(primary_col_a, errors="coerce")
    parsed_b = pd.to_datetime(primary_col_b, errors="coerce")
    if pd.isna(parsed_a) or pd.isna(parsed_b):
        return False
    return parsed_a > max_available or parsed_b > max_available


def _resolve_previous_year_pair_columns(df_quarterly, primary_col_a, primary_col_b):
    candidate_a = primary_col_a
    candidate_b = primary_col_b
    while True:
        if (
            _column_has_nonzero_effective_values(df_quarterly, candidate_a)
            and _column_has_nonzero_effective_values(df_quarterly, candidate_b)
        ):
            return candidate_a, candidate_b

        next_candidate_a = _shift_date_label(candidate_a, years_back=1)
        next_candidate_b = _shift_date_label(candidate_b, years_back=1)
        if next_candidate_a is None or next_candidate_b is None:
            return None, None
        if next_candidate_a == candidate_a or next_candidate_b == candidate_b:
            return None, None
        if (
            pd.to_datetime(next_candidate_a) >= pd.to_datetime(candidate_a)
            or pd.to_datetime(next_candidate_b) >= pd.to_datetime(candidate_b)
        ):
            return None, None
        candidate_a = next_candidate_a
        candidate_b = next_candidate_b


def _set_equal_weight_pair(weights, output_a, output_b):
    weights[output_a] = 0.5
    weights[output_b] = 0.5


def _na_series(index):
    return pd.Series(pd.NA, index=index)


def _get_nonzero_history_mask(df_quarterly):
    cached = df_quarterly.attrs.get("_nonzero_history_mask")
    if cached is not None and cached.index.equals(df_quarterly.index):
        return cached

    numeric = df_quarterly.apply(pd.to_numeric, errors="coerce")
    mask = (numeric.notna() & (numeric != 0)).any(axis=1)
    df_quarterly.attrs["_nonzero_history_mask"] = mask
    return mask


def _build_weight_pair_series(
    df_quarterly,
    primary_col_a,
    primary_col_b,
    fallback_mode,
):
    def _normalize_pair(series_a, series_b):
        total = series_a + series_b
        valid_total = total.where(total.notna() & (total != 0), pd.NA)
        return series_a / valid_total, series_b / valid_total

    if (
        _column_has_nonzero_effective_values(df_quarterly, primary_col_a)
        and _column_has_nonzero_effective_values(df_quarterly, primary_col_b)
    ):
        return _normalize_pair(df_quarterly[primary_col_a], df_quarterly[primary_col_b])

    available_dates = _get_available_quarterly_dates(df_quarterly)
    if not _is_backend_gap(primary_col_a, primary_col_b, available_dates):
        return _na_series(df_quarterly.index), _na_series(df_quarterly.index)

    if fallback_mode == "equal_split":
        history_mask = _get_nonzero_history_mask(df_quarterly)
        half = pd.Series(pd.NA, index=df_quarterly.index, dtype="object")
        half.loc[history_mask] = 0.5
        return half, half.copy()

    resolved_col_a, resolved_col_b = _resolve_previous_year_pair_columns(
        df_quarterly,
        primary_col_a,
        primary_col_b,
    )
    if resolved_col_a is None or resolved_col_b is None:
        return _na_series(df_quarterly.index), _na_series(df_quarterly.index)

    return _normalize_pair(df_quarterly[resolved_col_a], df_quarterly[resolved_col_b])


def _set_weight_pair_with_fallback(
    weights,
    output_a,
    output_b,
    df_quarterly,
    primary_col_a,
    primary_col_b,
    fallback_mode,
):
    if (
        _column_has_nonzero_effective_values(df_quarterly, primary_col_a)
        and _column_has_nonzero_effective_values(df_quarterly, primary_col_b)
    ):
        _set_weight_pair(
            weights,
            output_a,
            output_b,
            df_quarterly[primary_col_a],
            df_quarterly[primary_col_b],
        )
        return

    available_dates = _get_available_quarterly_dates(df_quarterly)
    if not _is_backend_gap(primary_col_a, primary_col_b, available_dates):
        return

    if fallback_mode == "equal_split":
        history_mask = _get_nonzero_history_mask(df_quarterly)
        weights[output_a] = pd.Series(pd.NA, index=df_quarterly.index, dtype="object")
        weights[output_b] = pd.Series(pd.NA, index=df_quarterly.index, dtype="object")
        weights.loc[history_mask, output_a] = 0.5
        weights.loc[history_mask, output_b] = 0.5
        return

    resolved_col_a, resolved_col_b = _resolve_previous_year_pair_columns(
        df_quarterly,
        primary_col_a,
        primary_col_b,
    )
    if resolved_col_a is None or resolved_col_b is None:
        return
    _set_weight_pair(
        weights,
        output_a,
        output_b,
        df_quarterly[resolved_col_a],
        df_quarterly[resolved_col_b],
    )


def _split_from_total(df, total_col, weight_col_a, weight_col_b, output_a, output_b):
    if (
        _column_has_nonzero_effective_values(df, total_col)
        and weight_col_a in df.columns
        and weight_col_b in df.columns
    ):
        df[output_a] = df[total_col] * df[weight_col_a]
        df[output_b] = df[total_col] * df[weight_col_b]
    else:
        df[output_a] = pd.NA
        df[output_b] = pd.NA


def _split_from_diff(df, full_col, base_col, weight_col_a, weight_col_b, output_a, output_b):
    if (
        _column_has_nonzero_effective_values(df, full_col)
        and _column_has_nonzero_effective_values(df, base_col)
        and weight_col_a in df.columns
        and weight_col_b in df.columns
    ):
        diff = df[full_col] - df[base_col]
        df[output_a] = diff * df[weight_col_a]
        df[output_b] = diff * df[weight_col_b]
    else:
        df[output_a] = pd.NA
        df[output_b] = pd.NA


def _build_split_from_total_series(df, total_col, weight_col_a, weight_col_b):
    if (
        _column_has_nonzero_effective_values(df, total_col)
        and weight_col_a in df.columns
        and weight_col_b in df.columns
    ):
        return df[total_col] * df[weight_col_a], df[total_col] * df[weight_col_b]
    return _na_series(df.index), _na_series(df.index)


def _build_split_from_diff_series(df, full_col, base_col, weight_col_a, weight_col_b):
    if (
        _column_has_nonzero_effective_values(df, full_col)
        and _column_has_nonzero_effective_values(df, base_col)
        and weight_col_a in df.columns
        and weight_col_b in df.columns
    ):
        diff = df[full_col] - df[base_col]
        return diff * df[weight_col_a], diff * df[weight_col_b]
    return _na_series(df.index), _na_series(df.index)


def _build_output_columns(df_cumulative_subset, h1_quarters_fn, fy_quarters_fn):
    h1_years = {
        year for year in _years_with_suffix(df_cumulative_subset, "-06-30")
        if _column_has_nonzero_effective_values(df_cumulative_subset, f"{year}-06-30")
    }
    fy_years = {
        year for year in _years_with_suffix(df_cumulative_subset, "-12-31")
        if _column_has_nonzero_effective_values(df_cumulative_subset, f"{year}-12-31")
    }
    report_years = sorted(h1_years | fy_years)

    info_cols = ["代码"] + [col for col in OPTIONAL_CUMULATIVE_COLUMNS if col in df_cumulative_subset.columns] + ["二级行业", "是否日历年"]
    cols_to_display = list(dict.fromkeys(info_cols))
    seen = set(cols_to_display)
    for year in report_years:
        if year in h1_years:
            _append_unique(cols_to_display, seen, h1_quarters_fn(year))
        if year in fy_years:
            _append_unique(cols_to_display, seen, fy_quarters_fn(year))

    return cols_to_display


def _validate_required_columns(df, required_columns, dataset_name):
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        missing_str = ", ".join(missing)
        raise ValueError(f"{dataset_name} 缺少必需列: {missing_str}")


def _prepare_final_frame_for_concat(df):
    keep_cols = []
    for col in df.columns:
        if col in FINAL_INFO_COLUMNS:
            keep_cols.append(col)
            continue
        if not df[col].isna().all():
            keep_cols.append(col)
    return df[keep_cols].copy()


def _validate_calendar_types(df):
    invalid_types = sorted(
        {
            value for value in df["是否日历年"].dropna().unique()
            if value not in SUPPORTED_CALENDAR_TYPES
        }
    )
    if invalid_types:
        invalid_str = ", ".join(str(value) for value in invalid_types)
        raise ValueError(f"发现不支持的 是否日历年 取值: {invalid_str}")


def _load_input_frames(input_quarterly, input_cumulative, sheet_name):
    try:
        df_quarterly = pd.read_excel(input_quarterly, sheet_name=sheet_name)
    except ValueError as exc:
        raise ValueError(f"输入1未找到 sheet: {sheet_name}") from exc

    try:
        df_cumulative = pd.read_excel(input_cumulative, sheet_name=sheet_name)
    except ValueError as exc:
        raise ValueError(f"输入2未找到 sheet: {sheet_name}") from exc

    _validate_required_columns(df_quarterly, REQUIRED_QUARTERLY_COLUMNS, "输入1(A股行业历史数据)")
    _validate_required_columns(df_cumulative, REQUIRED_CUMULATIVE_COLUMNS, "输入2(港股累计值数据)")
    _validate_calendar_types(df_cumulative)

    return df_quarterly, df_cumulative


def _resolve_year_range(df_cumulative, start_year, end_year):
    df_cumulative_norm = _normalize_date_cols(df_cumulative)
    h1_years_all = _years_with_suffix(df_cumulative_norm, "-06-30")
    fy_years_all = _years_with_suffix(df_cumulative_norm, "-12-31")
    report_years_all = sorted(h1_years_all | fy_years_all)

    if start_year is None:
        start_year = (min(report_years_all) - 1) if report_years_all else 2009
    if end_year is None:
        end_year = max(report_years_all) if report_years_all else 2025
    if start_year > end_year:
        raise ValueError(f"start_year({start_year}) 不能大于 end_year({end_year})")

    return range(start_year, end_year + 1)


def _apply_timestamp_to_output_path(output_path):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if output_path.endswith(".xlsx"):
        return output_path.replace(".xlsx", f"_{ts}.xlsx")
    return f"{output_path}_{ts}"


def write_quarterly_split_output(df_final_all, output_path, use_timestamp=True):
    if not output_path:
        raise ValueError("output_path 不能为空")

    final_output_path = output_path
    if use_timestamp:
        final_output_path = _apply_timestamp_to_output_path(output_path)

    df_final_all.to_excel(final_output_path, index=False)
    return final_output_path


def calculate_quarterly_split(
    input_quarterly,
    input_cumulative,
    sheet_name,
    start_year=None,
    end_year=None,
    fallback_mode="previous_year_ratio",
):
    """
    Calculate quarterly split results and return the final DataFrame.
    This function does not write any file.
    """
    df_quarterly, df_cumulative = _load_input_frames(
        input_quarterly=input_quarterly,
        input_cumulative=input_cumulative,
        sheet_name=sheet_name,
    )
    if fallback_mode not in SUPPORTED_FALLBACK_MODES:
        supported = ", ".join(sorted(SUPPORTED_FALLBACK_MODES))
        raise ValueError(f"不支持的 fallback_mode: {fallback_mode}，可选值为: {supported}")

    # === 1) Load quarterly history (用于权重构造) ===
    df_quarterly = _normalize_date_cols(df_quarterly)
    df_quarterly.set_index("二级行业", inplace=True)

    # === 2) Load cumulative data (待拆分) ===
    years = _resolve_year_range(df_cumulative, start_year=start_year, end_year=end_year)

    # === 3) 是否日历年 = 1 ===
    df_cumulative_1 = _prepare_cumulative_subset(df_cumulative, calendar_type=1)

    weights_1_data = {}
    for year in years:
        # Q1 + Q2 拆分（from 06-30）
        q1_weights, q2_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year}-03-31",
            primary_col_b=f"{year}-06-30",
            fallback_mode=fallback_mode,
        )
        weights_1_data[f"{year}-06-30-Q1"] = q1_weights
        weights_1_data[f"{year}-06-30-Q2"] = q2_weights

        # Q3 + Q4 拆分（from 12-31）
        q3_weights, q4_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year}-09-30",
            primary_col_b=f"{year}-12-31",
            fallback_mode=fallback_mode,
        )
        weights_1_data[f"{year}-12-31-Q3"] = q3_weights
        weights_1_data[f"{year}-12-31-Q4"] = q4_weights

    weights_1 = pd.DataFrame(weights_1_data, index=df_quarterly.index)
    weights_1 = _finalize_weights(weights_1)
    df_cumulative_1 = _merge_weights(df_cumulative_1, weights_1)

    split_1_data = {}
    for year in years:
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"
        q4_name = f"{year}Q4"

        # 拆半年报
        split_1_data[q1_name], split_1_data[q2_name] = _build_split_from_total_series(
            df_cumulative_1,
            f"{year}-06-30",
            f"{year}-06-30-Q1",
            f"{year}-06-30-Q2",
        )

        # 拆年报（年报与半年报差值拆出 Q3/Q4）
        split_1_data[q3_name], split_1_data[q4_name] = _build_split_from_diff_series(
            df_cumulative_1,
            f"{year}-12-31",
            f"{year}-06-30",
            f"{year}-12-31-Q3",
            f"{year}-12-31-Q4",
        )

    if split_1_data:
        df_cumulative_1 = pd.concat(
            [df_cumulative_1, pd.DataFrame(split_1_data, index=df_cumulative_1.index)],
            axis=1,
        )

    # === 3.1) 输出列（按可用累计列动态截断） ===
    cols_to_display_1 = _build_output_columns(
        df_cumulative_1,
        h1_quarters_fn=lambda year: [f"{year}Q1", f"{year}Q2"],
        fy_quarters_fn=lambda year: [f"{year}Q3", f"{year}Q4"],
    )
    df_final1 = df_cumulative_1[cols_to_display_1]

    # === 4) 是否日历年 = 3 ===
    weights_3_data = {}
    for year in years:
        q2_weights, q3_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year-1}-06-30",
            primary_col_b=f"{year-1}-09-30",
            fallback_mode=fallback_mode,
        )
        weights_3_data[f"{year}-06-30-Q2"] = q2_weights
        weights_3_data[f"{year}-06-30-Q3"] = q3_weights

        q4_weights, q1_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year-1}-12-31",
            primary_col_b=f"{year}-03-31",
            fallback_mode=fallback_mode,
        )
        weights_3_data[f"{year}-12-31-Q4"] = q4_weights
        weights_3_data[f"{year}-12-31-Q1"] = q1_weights

    weights_3 = pd.DataFrame(weights_3_data, index=df_quarterly.index)
    weights_3 = _finalize_weights(weights_3)
    df_cumulative_3 = _prepare_cumulative_subset(df_cumulative, calendar_type=3)
    df_cumulative_3 = _merge_weights(df_cumulative_3, weights_3)

    split_3_data = {}
    for year in years:
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"
        q4_name = f"{year}Q4"
        q1_name = f"{year+1}Q1"

        col_h1 = f"{year+1}-06-30"
        w_q2 = f"{year}-06-30-Q2"
        w_q3 = f"{year}-06-30-Q3"

        split_3_data[q2_name], split_3_data[q3_name] = _build_split_from_total_series(
            df_cumulative_3, col_h1, w_q2, w_q3
        )

        col_y = f"{year+1}-12-31"
        col_mid = f"{year+1}-06-30"
        w_q4 = f"{year}-12-31-Q4"
        w_q1 = f"{year}-12-31-Q1"

        split_3_data[q4_name], split_3_data[q1_name] = _build_split_from_diff_series(
            df_cumulative_3, col_y, col_mid, w_q4, w_q1
        )

    if split_3_data:
        df_cumulative_3 = pd.concat(
            [df_cumulative_3, pd.DataFrame(split_3_data, index=df_cumulative_3.index)],
            axis=1,
        )

    cols_to_display_3 = _build_output_columns(
        df_cumulative_3,
        h1_quarters_fn=lambda year: [f"{year-1}Q2", f"{year-1}Q3"],
        fy_quarters_fn=lambda year: [f"{year-1}Q2", f"{year-1}Q3", f"{year-1}Q4", f"{year}Q1"],
    )
    df_final3 = df_cumulative_3[cols_to_display_3]

    # === 5) 是否日历年 = 4 ===
    weights_4_data = {}
    for year in years:
        q4_weights, q1_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year-1}-12-31",
            primary_col_b=f"{year}-03-31",
            fallback_mode=fallback_mode,
        )
        weights_4_data[f"{year}-06-30-Q4"] = q4_weights
        weights_4_data[f"{year}-06-30-Q1"] = q1_weights

        q2_weights, q3_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year}-06-30",
            primary_col_b=f"{year}-09-30",
            fallback_mode=fallback_mode,
        )
        weights_4_data[f"{year}-12-31-Q2"] = q2_weights
        weights_4_data[f"{year}-12-31-Q3"] = q3_weights

    weights_4 = pd.DataFrame(weights_4_data, index=df_quarterly.index)
    weights_4 = _finalize_weights(weights_4)
    df_cumulative_4 = _prepare_cumulative_subset(df_cumulative, calendar_type=4)
    df_cumulative_4 = _merge_weights(df_cumulative_4, weights_4)

    split_4_data = {}
    for year in years:
        q4_name = f"{year-1}Q4"
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"
        q3_name = f"{year}Q3"

        col_h1 = f"{year}-06-30"
        w_q4 = f"{year}-06-30-Q4"
        w_q1 = f"{year}-06-30-Q1"

        split_4_data[q4_name], split_4_data[q1_name] = _build_split_from_total_series(
            df_cumulative_4, col_h1, w_q4, w_q1
        )

        col_y = f"{year}-12-31"
        w_q2 = f"{year}-12-31-Q2"
        w_q3 = f"{year}-12-31-Q3"

        split_4_data[q2_name], split_4_data[q3_name] = _build_split_from_diff_series(
            df_cumulative_4, col_y, col_h1, w_q2, w_q3
        )

    if split_4_data:
        df_cumulative_4 = pd.concat(
            [df_cumulative_4, pd.DataFrame(split_4_data, index=df_cumulative_4.index)],
            axis=1,
        )

    cols_to_display_4 = _build_output_columns(
        df_cumulative_4,
        h1_quarters_fn=lambda year: [f"{year-1}Q4", f"{year}Q1"],
        fy_quarters_fn=lambda year: [f"{year-1}Q4", f"{year}Q1", f"{year}Q2", f"{year}Q3"],
    )
    df_final4 = df_cumulative_4[cols_to_display_4]

    # === 6) 是否日历年 = 2 ===
    weights_2_data = {}
    for year in years:
        q3_weights, q4_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year-1}-09-30",
            primary_col_b=f"{year-1}-12-31",
            fallback_mode=fallback_mode,
        )
        weights_2_data[f"{year}-06-30-Q3"] = q3_weights
        weights_2_data[f"{year}-06-30-Q4"] = q4_weights

        q1_weights, q2_weights = _build_weight_pair_series(
            df_quarterly,
            primary_col_a=f"{year}-03-31",
            primary_col_b=f"{year}-06-30",
            fallback_mode=fallback_mode,
        )
        weights_2_data[f"{year}-12-31-Q1"] = q1_weights
        weights_2_data[f"{year}-12-31-Q2"] = q2_weights

    weights_2 = pd.DataFrame(weights_2_data, index=df_quarterly.index)
    weights_2 = _finalize_weights(weights_2)
    df_cumulative_2 = _prepare_cumulative_subset(df_cumulative, calendar_type=2)
    df_cumulative_2 = _merge_weights(df_cumulative_2, weights_2)

    split_2_data = {}
    for year in years:
        q3_name = f"{year-1}Q3"
        q4_name = f"{year-1}Q4"
        q1_name = f"{year}Q1"
        q2_name = f"{year}Q2"

        col_h1 = f"{year}-06-30"
        w_q3 = f"{year}-06-30-Q3"
        w_q4 = f"{year}-06-30-Q4"

        split_2_data[q3_name], split_2_data[q4_name] = _build_split_from_total_series(
            df_cumulative_2, col_h1, w_q3, w_q4
        )

        col_y = f"{year}-12-31"
        w_q1 = f"{year}-12-31-Q1"
        w_q2 = f"{year}-12-31-Q2"

        split_2_data[q1_name], split_2_data[q2_name] = _build_split_from_diff_series(
            df_cumulative_2, col_y, col_h1, w_q1, w_q2
        )

    if split_2_data:
        df_cumulative_2 = pd.concat(
            [df_cumulative_2, pd.DataFrame(split_2_data, index=df_cumulative_2.index)],
            axis=1,
        )

    cols_to_display_2 = _build_output_columns(
        df_cumulative_2,
        h1_quarters_fn=lambda year: [f"{year-1}Q3", f"{year-1}Q4"],
        fy_quarters_fn=lambda year: [f"{year-1}Q3", f"{year-1}Q4", f"{year}Q1", f"{year}Q2"],
    )
    df_final2 = df_cumulative_2[cols_to_display_2]

    # === 7) 合并输出 ===
    prepared_frames = [
        _prepare_final_frame_for_concat(df)
        for df in [df_final1, df_final2, df_final3, df_final4]
        if not df.empty
    ]
    if not prepared_frames:
        prepared_frames = [_prepare_final_frame_for_concat(df) for df in [df_final1, df_final2, df_final3, df_final4]]
    df_final_all = pd.concat(prepared_frames, axis=0, ignore_index=True)
    return df_final_all


def run_quarterly_split(
    input_quarterly,
    input_cumulative,
    sheet_name,
    output_path=None,
    start_year=None,
    end_year=None,
    use_timestamp=True,
    fallback_mode="previous_year_ratio",
):
    """
    Split cumulative data into quarterly values based on historical quarterly weights.
    Returns the final DataFrame and optionally writes to output_path.
    """
    df_final_all = calculate_quarterly_split(
        input_quarterly=input_quarterly,
        input_cumulative=input_cumulative,
        sheet_name=sheet_name,
        start_year=start_year,
        end_year=end_year,
        fallback_mode=fallback_mode,
    )

    if output_path:
        write_quarterly_split_output(
            df_final_all=df_final_all,
            output_path=output_path,
            use_timestamp=use_timestamp,
        )

    return df_final_all
