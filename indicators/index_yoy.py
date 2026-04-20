from __future__ import annotations

from pathlib import Path
import re

import pandas as pd

from direct_disclosure.quarterly_from_reports import (
    _is_effective_value,
    rebuild_quarters_from_direct_reports_from_frame,
)
from indicators.halfyear import calculate_flow_halfyear_from_frame
from indicators.yoy import compute_halfyear_yoy_total


INDEX_DIMENSION = "指数"
INDEX_SHEETS = ("HSI", "HSTECH")
REQUIRED_CONSTITUENT_COLUMNS = ("代码", "简称")
REQUIRED_RAW_METRIC_SHEETS = ("营业收入", "归母净利润")
YEAR_TYPE_SHEET = "缺失日历年类型"
STANDARD_INFO_COLUMNS = ["代码", "证券", "二级行业", "一级行业", "风格", "是否日历年"]
HALFYEAR_PATTERN = re.compile(r"^\d{4}H[12]$")
REPORT_PATTERN = re.compile(r"^\d{4}-(03-31|06-30|09-30|12-31)$")
QUARTER_PATTERN = re.compile(r"^\d{4}Q[1-4]$")


def _normalize_code(value: object) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _normalize_name(value: object) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _normalize_report_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map: dict[object, str] = {}
    for col in df.columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")
    return df.rename(columns=rename_map)


def _normalize_halfyear_columns(df: pd.DataFrame) -> list[str]:
    halfyear_cols = [str(col) for col in df.columns if isinstance(col, str) and HALFYEAR_PATTERN.fullmatch(str(col))]
    halfyear_cols.sort(key=lambda item: (int(item[:4]), item[-1]))
    return halfyear_cols


def _normalize_quarter_columns(df: pd.DataFrame) -> list[str]:
    quarter_cols = [str(col) for col in df.columns if isinstance(col, str) and QUARTER_PATTERN.fullmatch(str(col))]
    quarter_cols.sort(key=lambda item: (int(item[:4]), int(item[-1])))
    return quarter_cols


def _resolve_report_years(df: pd.DataFrame) -> list[int]:
    years = sorted({int(str(col)[:4]) for col in df.columns if isinstance(col, str) and REPORT_PATTERN.fullmatch(str(col))})
    return years


def _resolve_company_codes(df_halfyear: pd.DataFrame) -> set[str]:
    if "代码" not in df_halfyear.columns:
        raise ValueError("半年频个股表缺少 `代码` 列")
    return set(df_halfyear["代码"].map(_normalize_code))


def _prepare_standard_info_frame(df: pd.DataFrame) -> pd.DataFrame:
    result = pd.DataFrame(index=df.index)
    result["代码"] = df["代码"].map(_normalize_code)
    result["证券"] = df["证券"].map(_normalize_name)
    result["二级行业"] = df.get("二级行业", pd.Series(pd.NA, index=df.index))
    result["一级行业"] = df.get("一级行业", pd.Series(pd.NA, index=df.index))
    result["风格"] = df.get("风格", pd.Series(pd.NA, index=df.index))
    result["是否日历年"] = pd.to_numeric(df["是否日历年"], errors="coerce")
    return result


def _coalesce_duplicate_rows(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    merged_rows: list[dict[str, object]] = []
    for code, group in df.groupby("代码", dropna=False):
        merged: dict[str, object] = {"代码": code}
        for col in df.columns:
            if col == "代码":
                continue
            series = group[col]
            non_null = series[series.notna()]
            merged[col] = non_null.iloc[0] if not non_null.empty else pd.NA
        merged_rows.append(merged)
    return pd.DataFrame(merged_rows)


def load_index_constituents(
    input_workbook: str | Path,
    exclude_codes: list[str] | tuple[str, ...] | set[str] | None = None,
) -> dict[str, pd.DataFrame]:
    excluded = {_normalize_code(code) for code in (exclude_codes or [])}
    constituents: dict[str, pd.DataFrame] = {}
    for sheet_name in INDEX_SHEETS:
        df = pd.read_excel(input_workbook, sheet_name=sheet_name)
        missing = [col for col in REQUIRED_CONSTITUENT_COLUMNS if col not in df.columns]
        if missing:
            raise ValueError(f"{sheet_name} 缺少必需列: {missing}")
        df = df[list(REQUIRED_CONSTITUENT_COLUMNS)].copy()
        df["代码"] = df["代码"].map(_normalize_code)
        df["简称"] = df["简称"].map(_normalize_name)
        df = df[(df["代码"] != "") & (~df["代码"].isin(excluded))]
        df = df.drop_duplicates(subset=["代码"]).reset_index(drop=True)
        constituents[sheet_name] = df
    return constituents


def build_index_match_check(
    constituents: dict[str, pd.DataFrame],
    df_revenue_halfyear: pd.DataFrame,
    df_profit_halfyear: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    revenue_codes = _resolve_company_codes(df_revenue_halfyear)
    profit_codes = _resolve_company_codes(df_profit_halfyear)

    summary_rows: list[dict] = []
    missing_rows: list[dict] = []

    for index_name, df_constituents in constituents.items():
        missing_count = 0
        for row in df_constituents.to_dict(orient="records"):
            code = row["代码"]
            in_revenue = code in revenue_codes
            in_profit = code in profit_codes
            if in_revenue and in_profit:
                continue

            missing_count += 1
            if not in_revenue and not in_profit:
                missing_location = "两者都缺失"
            elif not in_revenue:
                missing_location = "收入个股表缺失"
            else:
                missing_location = "利润个股表缺失"

            missing_rows.append(
                {
                    "指数名称": index_name,
                    "代码": code,
                    "简称": row["简称"],
                    "缺失位置": missing_location,
                }
            )

        total_count = len(df_constituents)
        matched_count = total_count - missing_count
        summary_rows.append(
            {
                "指数名称": index_name,
                "名单总数": total_count,
                "已匹配数": matched_count,
                "未匹配数": missing_count,
                "是否允许继续计算": "是" if missing_count == 0 else "否",
            }
        )

    return pd.DataFrame(summary_rows), pd.DataFrame(missing_rows)


def write_index_match_check_workbook(
    df_summary: pd.DataFrame,
    df_missing: pd.DataFrame,
    output_path: str | Path,
) -> str:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_summary.to_excel(writer, sheet_name="匹配摘要", index=False)
        if df_missing.empty:
            empty_missing = pd.DataFrame(columns=["指数名称", "代码", "简称", "缺失位置"])
            empty_missing.to_excel(writer, sheet_name="未匹配名单", index=False)
        else:
            df_missing.to_excel(writer, sheet_name="未匹配名单", index=False)
    return str(output)


def _build_single_index_yoy_row(
    df_halfyear: pd.DataFrame,
    index_name: str,
    constituent_codes: set[str],
) -> pd.DataFrame:
    df_filtered = df_halfyear[df_halfyear["代码"].map(_normalize_code).isin(constituent_codes)].copy()
    yoy_total = compute_halfyear_yoy_total(df_filtered, label=index_name)
    yoy_total.insert(0, "维度类型", INDEX_DIMENSION)
    return yoy_total


def build_index_yoy_report(
    df_halfyear: pd.DataFrame,
    constituents: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    rows = []
    for index_name in INDEX_SHEETS:
        df_constituents = constituents[index_name]
        constituent_codes = set(df_constituents["代码"].map(_normalize_code))
        rows.append(_build_single_index_yoy_row(df_halfyear, index_name, constituent_codes))
    return pd.concat(rows, axis=0, ignore_index=True)


def write_index_yoy_workbook(
    df_revenue_yoy: pd.DataFrame,
    df_profit_yoy: pd.DataFrame,
    output_path: str | Path,
) -> str:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_revenue_yoy.to_excel(writer, sheet_name="半年营业收入同比", index=False)
        df_profit_yoy.to_excel(writer, sheet_name="半年归母净利润同比", index=False)
    return str(output)


def _assert_raw_structure(path: str | Path) -> None:
    workbook = Path(path)
    sheets = set(pd.ExcelFile(workbook).sheet_names)
    missing_sheets = [sheet for sheet in (*REQUIRED_RAW_METRIC_SHEETS, YEAR_TYPE_SHEET) if sheet not in sheets]
    if missing_sheets:
        raise ValueError(f"{workbook.name} 缺少必需 sheet: {missing_sheets}")


def _extract_year_type_frame(path: str | Path) -> pd.DataFrame:
    _assert_raw_structure(path)
    df = pd.read_excel(path, sheet_name=YEAR_TYPE_SHEET).copy()
    df = df.rename(columns={df.columns[0]: "代码", df.columns[1]: "证券"})
    if "日历年类型" in df.columns:
        df = df.rename(columns={"日历年类型": "是否日历年"})
    elif "日历年" in df.columns:
        df = df.rename(columns={"日历年": "是否日历年"})
    if "是否日历年" not in df.columns:
        raise ValueError(f"{Path(path).name}.{YEAR_TYPE_SHEET} 缺少日历年类型列")
    df = df[["代码", "证券", "是否日历年"]].copy()
    df["代码"] = df["代码"].map(_normalize_code)
    df["证券"] = df["证券"].map(_normalize_name)
    df["是否日历年"] = pd.to_numeric(df["是否日历年"], errors="coerce")
    return df[df["代码"] != ""].reset_index(drop=True)


def _extract_metric_frame(path: str | Path, metric_sheet: str) -> pd.DataFrame:
    _assert_raw_structure(path)
    df = pd.read_excel(path, sheet_name=metric_sheet).copy()
    df = df.rename(columns={df.columns[0]: "代码", df.columns[1]: "证券"})
    df = _normalize_report_date_columns(df)
    df["代码"] = df["代码"].map(_normalize_code)
    df["证券"] = df["证券"].map(_normalize_name)
    return df[df["代码"] != ""].reset_index(drop=True)


def load_index_raw_inputs(
    input_hsi_raw_workbook: str | Path | None,
    input_hstech_raw_workbook: str | Path | None,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    year_type_frames: list[pd.DataFrame] = []
    metric_frames: dict[str, list[pd.DataFrame]] = {sheet: [] for sheet in REQUIRED_RAW_METRIC_SHEETS}

    for path in [input_hsi_raw_workbook, input_hstech_raw_workbook]:
        if path in (None, ""):
            continue
        year_type_frames.append(_extract_year_type_frame(path))
        for metric_sheet in REQUIRED_RAW_METRIC_SHEETS:
            metric_frames[metric_sheet].append(_extract_metric_frame(path, metric_sheet))

    if not year_type_frames:
        empty_year_type = pd.DataFrame(columns=["代码", "证券", "是否日历年"])
        empty_metrics = {sheet: pd.DataFrame(columns=["代码", "证券"]) for sheet in REQUIRED_RAW_METRIC_SHEETS}
        return empty_year_type, empty_metrics

    df_year_type = _coalesce_duplicate_rows(pd.concat(year_type_frames, axis=0, ignore_index=True))
    merged_metrics = {
        sheet: _coalesce_duplicate_rows(pd.concat(frames, axis=0, ignore_index=True))
        for sheet, frames in metric_frames.items()
        if frames
    }
    return df_year_type, merged_metrics


def _build_missing_index_map(df_missing: pd.DataFrame) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    for row in df_missing.to_dict(orient="records"):
        mapping.setdefault(row["代码"], set()).add(row["指数名称"])
    return mapping


def _detect_effective_suffix(row: pd.Series, suffix: str) -> bool:
    for col, value in row.items():
        if isinstance(col, str) and col.endswith(suffix) and _is_effective_value(value):
            return True
    return False


def build_index_routing_check(
    df_missing: pd.DataFrame,
    df_year_type: pd.DataFrame,
    revenue_raw: pd.DataFrame,
    profit_raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    missing_map = _build_missing_index_map(df_missing)
    raw_codes = set(df_year_type["代码"].map(_normalize_code))
    revenue_codes = set(revenue_raw.get("代码", pd.Series(dtype=object)).map(_normalize_code)) if not revenue_raw.empty else set()
    profit_codes = set(profit_raw.get("代码", pd.Series(dtype=object)).map(_normalize_code)) if not profit_raw.empty else set()

    revenue_lookup = revenue_raw.set_index("代码") if not revenue_raw.empty else pd.DataFrame()
    profit_lookup = profit_raw.set_index("代码") if not profit_raw.empty else pd.DataFrame()
    year_type_lookup = df_year_type.set_index("代码") if not df_year_type.empty else pd.DataFrame()

    rows: list[dict[str, object]] = []
    for code in sorted(missing_map):
        source_indices = ",".join(sorted(missing_map[code]))
        name = ""
        cyt = pd.NA
        has_effective_03 = False
        has_effective_09 = False
        to_direct = False
        to_normal = False
        note = ""

        in_year_type = code in raw_codes
        in_revenue = code in revenue_codes
        in_profit = code in profit_codes

        if in_year_type:
            year_type_row = year_type_lookup.loc[code]
            if isinstance(year_type_row, pd.DataFrame):
                year_type_row = year_type_row.iloc[0]
            name = _normalize_name(year_type_row.get("证券"))
            cyt = pd.to_numeric(year_type_row.get("是否日历年"), errors="coerce")
        else:
            note = "原始数据缺少日历年类型"

        revenue_row = revenue_lookup.loc[code] if in_revenue else None
        if isinstance(revenue_row, pd.DataFrame):
            revenue_row = revenue_row.iloc[0]
        profit_row = profit_lookup.loc[code] if in_profit else None
        if isinstance(profit_row, pd.DataFrame):
            profit_row = profit_row.iloc[0]

        if not name and revenue_row is not None:
            name = _normalize_name(revenue_row.get("证券"))
        if not name and profit_row is not None:
            name = _normalize_name(profit_row.get("证券"))

        has_effective_03 = any(
            row is not None and _detect_effective_suffix(row, "03-31")
            for row in [revenue_row, profit_row]
        )
        has_effective_09 = any(
            row is not None and _detect_effective_suffix(row, "09-30")
            for row in [revenue_row, profit_row]
        )

        if not in_revenue or not in_profit:
            if not note:
                if not in_revenue and not in_profit:
                    note = "原始收入与利润数据均缺失"
                elif not in_revenue:
                    note = "原始收入数据缺失"
                else:
                    note = "原始利润数据缺失"
        elif pd.isna(cyt):
            if not note:
                note = "无法识别日历年类型"
        else:
            has_seasonal_reports = has_effective_03 or has_effective_09
            cyt_int = int(cyt)
            if has_seasonal_reports:
                if cyt_int in (1, 3):
                    to_direct = True
                    note = f"存在有效季报，按 CYT{cyt_int} direct 处理"
                else:
                    note = f"存在季报，但当前未实现 CYT{cyt_int} 的 direct 规则"
            else:
                if cyt_int == 1:
                    to_normal = True
                    note = "无有效季报，按 CYT1 直接补半年频"
                else:
                    note = f"CYT{cyt_int} 无有效季报，当前未实现普通补处理"

        rows.append(
            {
                "代码": code,
                "证券": name,
                "来源指数": source_indices,
                "是否日历年": cyt,
                "是否有有效03-31": has_effective_03,
                "是否有有效09-30": has_effective_09,
                "是否进入direct": to_direct,
                "是否进入普通补处理": to_normal,
                "备注": note,
            }
        )

    df_route = pd.DataFrame(rows)
    if df_route.empty:
        df_summary = pd.DataFrame(
            [{"缺失成分股数": 0, "direct数": 0, "普通补处理数": 0, "阻塞数": 0, "是否允许继续补处理": "是"}]
        )
    else:
        blocked_count = len(df_route) - int(df_route["是否进入direct"].sum()) - int(df_route["是否进入普通补处理"].sum())
        df_summary = pd.DataFrame(
            [
                {
                    "缺失成分股数": len(df_route),
                    "direct数": int(df_route["是否进入direct"].sum()),
                    "普通补处理数": int(df_route["是否进入普通补处理"].sum()),
                    "阻塞数": blocked_count,
                    "是否允许继续补处理": "是" if blocked_count == 0 else "否",
                }
            ]
        )
    return df_summary, df_route


def write_index_routing_check_workbook(
    df_summary: pd.DataFrame,
    df_route: pd.DataFrame,
    output_path: str | Path,
) -> str:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_summary.to_excel(writer, sheet_name="摘要", index=False)
        if df_route.empty:
            empty_route = pd.DataFrame(
                columns=[
                    "代码",
                    "证券",
                    "来源指数",
                    "是否日历年",
                    "是否有有效03-31",
                    "是否有有效09-30",
                    "是否进入direct",
                    "是否进入普通补处理",
                    "备注",
                ]
            )
            empty_route.to_excel(writer, sheet_name="路由检查", index=False)
        else:
            df_route.to_excel(writer, sheet_name="路由检查", index=False)
    return str(output)


def _build_direct_input_frame(
    df_metric_raw: pd.DataFrame,
    df_route: pd.DataFrame,
) -> pd.DataFrame:
    direct_codes = set(df_route.loc[df_route["是否进入direct"], "代码"].map(_normalize_code))
    if not direct_codes:
        return pd.DataFrame(columns=["代码", "证券", "是否日历年"])

    df_metric = df_metric_raw[df_metric_raw["代码"].map(_normalize_code).isin(direct_codes)].copy()
    if df_metric.empty:
        return pd.DataFrame(columns=["代码", "证券", "是否日历年"])

    df_meta = df_route[["代码", "是否日历年"]].copy()
    df_metric = df_metric.merge(df_meta, on="代码", how="left")
    for col in ["二级行业", "一级行业", "风格"]:
        if col not in df_metric.columns:
            df_metric[col] = pd.NA
    ordered_cols = STANDARD_INFO_COLUMNS + [col for col in df_metric.columns if col not in STANDARD_INFO_COLUMNS]
    return df_metric[ordered_cols].copy()


def _build_empty_quarterly_frame(df_input: pd.DataFrame, quarter_columns: list[str]) -> pd.DataFrame:
    df_quarters = pd.DataFrame(index=df_input.index, columns=quarter_columns)
    return pd.concat([df_input[STANDARD_INFO_COLUMNS].copy(), df_quarters], axis=1)


def _rebuild_cyt1_year(row: pd.Series, report_year: int) -> dict[str, object]:
    q1_report = row.get(f"{report_year}-03-31")
    h1_report = row.get(f"{report_year}-06-30")
    q3_report = row.get(f"{report_year}-09-30")
    fy_report = row.get(f"{report_year}-12-31")

    rebuilt: dict[str, object] = {}
    if _is_effective_value(q1_report):
        rebuilt[f"{report_year}Q1"] = q1_report
    if _is_effective_value(q1_report) and _is_effective_value(h1_report):
        rebuilt[f"{report_year}Q2"] = h1_report - q1_report
    if _is_effective_value(h1_report) and _is_effective_value(q3_report):
        rebuilt[f"{report_year}Q3"] = q3_report - h1_report
    if _is_effective_value(q3_report) and _is_effective_value(fy_report):
        rebuilt[f"{report_year}Q4"] = fy_report - q3_report
    return rebuilt


def _build_cyt1_direct_quarterly(df_input: pd.DataFrame) -> pd.DataFrame:
    if df_input.empty:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)

    years = _resolve_report_years(df_input)
    quarter_columns = [f"{year}Q{quarter}" for year in years for quarter in range(1, 5)]
    df_quarterly = _build_empty_quarterly_frame(df_input, quarter_columns)

    for idx, row in df_input.iterrows():
        for year in years:
            rebuilt = _rebuild_cyt1_year(row, year)
            for quarter_col, value in rebuilt.items():
                df_quarterly.at[idx, quarter_col] = value

    keep_cols = list(STANDARD_INFO_COLUMNS)
    for col in _normalize_quarter_columns(df_quarterly):
        numeric = pd.to_numeric(df_quarterly[col], errors="coerce")
        if ((numeric.notna()) & (numeric.abs() > 1e-8)).any():
            keep_cols.append(col)
    return df_quarterly[keep_cols].copy()


def _build_direct_halfyear(df_metric_raw: pd.DataFrame, df_route: pd.DataFrame) -> pd.DataFrame:
    df_direct_input = _build_direct_input_frame(df_metric_raw, df_route)
    if df_direct_input.empty:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)

    quarter_frames: list[pd.DataFrame] = []

    df_cyt1 = df_direct_input[pd.to_numeric(df_direct_input["是否日历年"], errors="coerce") == 1].copy()
    if not df_cyt1.empty:
        quarter_frames.append(_build_cyt1_direct_quarterly(df_cyt1))

    df_cyt3 = df_direct_input[pd.to_numeric(df_direct_input["是否日历年"], errors="coerce") == 3].copy()
    if not df_cyt3.empty:
        df_quarterly_cyt3, _, _ = rebuild_quarters_from_direct_reports_from_frame(
            df_cyt3,
            info_cols=STANDARD_INFO_COLUMNS,
            supported_cyt=(3,),
        )
        quarter_frames.append(df_quarterly_cyt3)

    if not quarter_frames:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)

    all_quarters = []
    for frame in quarter_frames:
        all_quarters.extend(_normalize_quarter_columns(frame))
    ordered_cols = list(STANDARD_INFO_COLUMNS)
    for col in sorted(set(all_quarters), key=lambda item: (int(item[:4]), int(item[-1]))):
        ordered_cols.append(col)

    df_quarterly = pd.concat(
        [frame.reindex(columns=ordered_cols) for frame in quarter_frames],
        axis=0,
        ignore_index=True,
    )
    return calculate_flow_halfyear_from_frame(df_quarterly, info_cols=STANDARD_INFO_COLUMNS)


def _build_normal_halfyear(df_metric_raw: pd.DataFrame, df_route: pd.DataFrame) -> pd.DataFrame:
    normal_codes = set(df_route.loc[df_route["是否进入普通补处理"], "代码"].map(_normalize_code))
    if not normal_codes:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)

    df_metric = df_metric_raw[df_metric_raw["代码"].map(_normalize_code).isin(normal_codes)].copy()
    if df_metric.empty:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)

    df_meta = df_route[["代码", "是否日历年"]].copy()
    df_metric = df_metric.merge(df_meta, on="代码", how="left")
    df_info = _prepare_standard_info_frame(df_metric)
    df_halfyear = df_info.copy()

    report_cols = [col for col in df_metric.columns if isinstance(col, str) and re.fullmatch(r"\d{4}-(03-31|06-30|09-30|12-31)", col)]
    years = sorted({int(col[:4]) for col in report_cols})
    for year in years:
        h1_source = f"{year}-06-30"
        h2_source = f"{year}-12-31"
        if h1_source in df_metric.columns:
            df_halfyear[f"{year}H1"] = pd.to_numeric(df_metric[h1_source], errors="coerce")
        if h2_source in df_metric.columns:
            df_halfyear[f"{year}H2"] = pd.to_numeric(df_metric[h2_source], errors="coerce")

    keep_cols = list(STANDARD_INFO_COLUMNS)
    for col in _normalize_halfyear_columns(df_halfyear):
        numeric = pd.to_numeric(df_halfyear[col], errors="coerce")
        if ((numeric.notna()) & (numeric.abs() > 1e-8)).any():
            keep_cols.append(col)
    return df_halfyear[keep_cols].copy()


def build_index_supplement_halfyear(
    df_metric_raw: pd.DataFrame,
    df_route: pd.DataFrame,
) -> pd.DataFrame:
    df_direct = _build_direct_halfyear(df_metric_raw, df_route)
    df_normal = _build_normal_halfyear(df_metric_raw, df_route)
    if df_direct.empty and df_normal.empty:
        return pd.DataFrame(columns=STANDARD_INFO_COLUMNS)
    if df_direct.empty:
        return df_normal
    if df_normal.empty:
        return df_direct
    union_cols = list(STANDARD_INFO_COLUMNS)
    for col in _normalize_halfyear_columns(pd.concat([df_direct, df_normal], axis=0, ignore_index=True)):
        if col not in union_cols:
            union_cols.append(col)
    return pd.concat(
        [
            df_direct.reindex(columns=union_cols),
            df_normal.reindex(columns=union_cols),
        ],
        axis=0,
        ignore_index=True,
    )


def write_halfyear_workbook(df_halfyear: pd.DataFrame, output_path: str | Path) -> str:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    df_halfyear.to_excel(output, index=False)
    return str(output)


def merge_index_halfyear_base_and_supplement(
    df_base: pd.DataFrame,
    df_supplement: pd.DataFrame,
) -> pd.DataFrame:
    if df_supplement.empty:
        return df_base.copy()

    base_codes = set(df_base["代码"].map(_normalize_code))
    df_to_append = df_supplement[~df_supplement["代码"].map(_normalize_code).isin(base_codes)].copy()
    if df_to_append.empty:
        return df_base.copy()

    union_cols = list(STANDARD_INFO_COLUMNS)
    all_halfyear_cols = _normalize_halfyear_columns(pd.concat([df_base, df_to_append], axis=0, ignore_index=True))
    union_cols.extend([col for col in all_halfyear_cols if col not in union_cols])
    return pd.concat(
        [
            df_base.reindex(columns=union_cols),
            df_to_append.reindex(columns=union_cols),
        ],
        axis=0,
        ignore_index=True,
    )
