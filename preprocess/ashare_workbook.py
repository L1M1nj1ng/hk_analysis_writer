from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd


DEFAULT_FLOW_SHEETS = ("营业收入", "归母净利润", "营业成本")
CYT_VALUES = (1, 2, 3, 4)
REPORT_DATE_PATTERN = ("%Y-06-30", "%Y-12-31")
RAW_FEATURE_SHEET = "【表】"
RAW_METRIC_SPECS = {
    "营业收入": {
        "raw_sheet_name": "单季营业收入",
        "repair_misaligned_q4": False,
    },
    "归母净利润": {
        "raw_sheet_name": "单季归母净利润",
        "repair_misaligned_q4": True,
    },
    "营业成本": {
        "raw_sheet_name": "单季营业成本",
        "repair_misaligned_q4": False,
    },
}


@dataclass
class SupportIssue:
    metric: str
    cyt: int
    blocked_report_period: str
    hk_effective_count: int
    required_ashare_dates: list[str]
    missing_ashare_dates: list[str]
    blocked_quarters: list[str]


@dataclass
class SupportSummary:
    metric: str
    ashare_date_range: tuple[str | None, str | None]
    hk_report_range: tuple[str | None, str | None]
    check_scope: str
    cyt_status: dict[int, dict[str, object]]


@dataclass
class ASharePreprocessResult:
    filtered_workbook_path: str
    workbook_sheets: list[str]
    sheet_row_counts: dict[str, int]
    source_mode: str
    support_check_passed: bool
    support_check_summary: list[SupportSummary]
    support_check_issues: list[SupportIssue]
    next_action_options: list[str]


def _normalize_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map: dict[object, str] = {}
    for col in df.columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")
    return df.rename(columns=rename_map)


def _normalize_date_columns_preserve_duplicates(columns: Iterable[object]) -> list[str]:
    normalized: list[str] = []
    seen: dict[str, int] = {}
    for col in columns:
        if isinstance(col, pd.Timestamp):
            label = col.strftime("%Y-%m-%d")
        else:
            label = str(col)
            parsed = pd.to_datetime(label, errors="coerce")
            if not pd.isna(parsed):
                label = parsed.strftime("%Y-%m-%d")

        seen[label] = seen.get(label, 0) + 1
        if seen[label] > 1:
            label = f"{label}__dup{seen[label] - 1}"
        normalized.append(label)
    return normalized


def _sort_date_columns(columns: Iterable[str]) -> list[str]:
    parsed_columns: list[tuple[pd.Timestamp, str]] = []
    for col in columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if pd.isna(parsed):
            continue
        parsed_columns.append((parsed, str(col)))
    parsed_columns.sort(key=lambda item: item[0])
    return [col for _, col in parsed_columns]


def _validate_ashare_sheet(df: pd.DataFrame, sheet_name: str) -> None:
    if "二级行业" not in df.columns:
        raise ValueError(f"A股 sheet 缺少二级行业列: {sheet_name}")


def _repair_profit_q4_misalignment(columns: list[str]) -> list[str]:
    repaired = list(columns)
    if "2024-12-31" in repaired and "2024-12-31__dup1" in repaired and "2023-12-31" not in repaired:
        first_idx = repaired.index("2024-12-31")
        dup_idx = repaired.index("2024-12-31__dup1")
        repaired[first_idx] = "2023-12-31"
        repaired[dup_idx] = "2024-12-31"
    return repaired


def _build_industry_frame_from_raw_metric_workbook(
    input_workbook: str | Path,
    metric: str,
) -> pd.DataFrame:
    if metric not in RAW_METRIC_SPECS:
        raise ValueError(f"尚未支持从原始单指标 workbook 聚合该指标: {metric}")

    spec = RAW_METRIC_SPECS[metric]
    workbook = pd.ExcelFile(input_workbook)
    raw_sheet_name = str(spec["raw_sheet_name"])
    missing_sheets = [sheet for sheet in (raw_sheet_name, RAW_FEATURE_SHEET) if sheet not in workbook.sheet_names]
    if missing_sheets:
        raise ValueError(f"原始A股 workbook 缺少必需 sheet: {missing_sheets}")

    df_value = pd.read_excel(input_workbook, sheet_name=raw_sheet_name, header=[1])
    df_features = pd.read_excel(input_workbook, sheet_name=RAW_FEATURE_SHEET, header=[1])

    df_value.columns = _normalize_date_columns_preserve_duplicates(df_value.columns)
    if bool(spec["repair_misaligned_q4"]):
        df_value.columns = _repair_profit_q4_misalignment(list(df_value.columns))

    if "证券代码" not in df_value.columns:
        raise ValueError(f"原始A股数值表缺少证券代码列: {raw_sheet_name}")

    df_value["证券代码"] = df_value["证券代码"].astype(str)
    date_cols = _sort_date_columns(
        [
            col
            for col in df_value.columns
            if str(col)[:4].isdigit() and "__dup" not in str(col)
        ]
    )
    df_value[date_cols] = df_value[date_cols].replace("无", pd.NA)
    df_value[date_cols] = df_value[date_cols].apply(pd.to_numeric, errors="coerce")

    if not {"证券代码", "二级行业", "板块"}.issubset(df_features.columns):
        raise ValueError(f"原始A股特征表缺少必需列: {RAW_FEATURE_SHEET}")

    df_features_filtered = df_features[["证券代码", "二级行业", "板块"]].copy()
    df_features_filtered["证券代码"] = df_features_filtered["证券代码"].astype(str)
    df_features_filtered = df_features_filtered[df_features_filtered["板块"] != "北证"]

    merged = df_value.merge(
        df_features_filtered[["证券代码", "二级行业"]],
        on="证券代码",
        how="left",
    )
    grouped = (
        merged.groupby("二级行业")[date_cols]
        .sum(min_count=1)
        .reset_index()
    )
    return grouped[["二级行业"] + date_cols].copy()


def build_filtered_ashare_frames_from_raw_metric_workbooks(
    raw_metric_workbooks: dict[str, str | Path],
    enabled_sheets: Iterable[str] = DEFAULT_FLOW_SHEETS,
) -> dict[str, pd.DataFrame]:
    enabled_set = list(enabled_sheets)
    missing_metrics = [metric for metric in enabled_set if metric not in raw_metric_workbooks]
    if missing_metrics:
        raise ValueError(f"缺少原始A股单指标 workbook 配置: {missing_metrics}")

    frames: dict[str, pd.DataFrame] = {}
    for metric in enabled_set:
        frames[metric] = _build_industry_frame_from_raw_metric_workbook(
            input_workbook=raw_metric_workbooks[metric],
            metric=metric,
        )
    return frames


def build_filtered_ashare_frames(
    input_ashare_workbook: str | Path,
    enabled_sheets: Iterable[str] = DEFAULT_FLOW_SHEETS,
) -> dict[str, pd.DataFrame]:
    workbook = pd.ExcelFile(input_ashare_workbook)
    enabled_set = list(enabled_sheets)
    frames: dict[str, pd.DataFrame] = {}
    missing_sheets = [sheet for sheet in enabled_set if sheet not in workbook.sheet_names]
    if missing_sheets:
        raise ValueError(f"A股 workbook 缺少必需 sheet: {missing_sheets}")

    for sheet_name in enabled_set:
        df = pd.read_excel(input_ashare_workbook, sheet_name=sheet_name)
        df = _normalize_date_columns(df)
        _validate_ashare_sheet(df, sheet_name)
        date_cols = _sort_date_columns([col for col in df.columns if col != "二级行业"])
        frames[sheet_name] = df[["二级行业"] + date_cols].copy()
    return frames


def write_filtered_ashare_workbook(
    workbook_frames: dict[str, pd.DataFrame],
    output_filtered_workbook: str | Path,
) -> str:
    output_path = Path(output_filtered_workbook).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path) as writer:
        for sheet_name, df in workbook_frames.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)
    return str(output_path)


def _ashare_available_dates(df_ashare: pd.DataFrame) -> list[str]:
    return _sort_date_columns([col for col in df_ashare.columns if col != "二级行业"])


def _effective_hk_report_columns(df_hk: pd.DataFrame, cyt: int) -> dict[str, int]:
    subset = df_hk.loc[df_hk["是否日历年"] == cyt]
    report_columns = _sort_date_columns(
        [col for col in df_hk.columns if col not in {"代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"}]
    )
    effective: dict[str, int] = {}
    for col in report_columns:
        series = subset[col]
        non_zero_count = int(series.fillna(0).ne(0).sum())
        if non_zero_count > 0:
            effective[col] = non_zero_count
    return effective


def _required_ashare_dates_for_report(cyt: int, report_period: str) -> list[str]:
    report_ts = pd.to_datetime(report_period)
    year = int(report_ts.strftime("%Y"))
    suffix = report_ts.strftime("%m-%d")

    if cyt == 1 and suffix == "06-30":
        return [f"{year}-03-31", f"{year}-06-30"]
    if cyt == 1 and suffix == "12-31":
        return [f"{year}-09-30", f"{year}-12-31"]
    if cyt == 2 and suffix == "06-30":
        return [f"{year-1}-09-30", f"{year-1}-12-31"]
    if cyt == 2 and suffix == "12-31":
        return [f"{year}-03-31", f"{year}-06-30"]
    if cyt == 3 and suffix == "06-30":
        return [f"{year-1}-06-30", f"{year-1}-09-30"]
    if cyt == 3 and suffix == "12-31":
        return [f"{year-1}-12-31", f"{year}-03-31"]
    if cyt == 4 and suffix == "06-30":
        return [f"{year-1}-12-31", f"{year}-03-31"]
    if cyt == 4 and suffix == "12-31":
        return [f"{year}-06-30", f"{year}-09-30"]
    return []


def _blocked_quarters_for_report(cyt: int, report_period: str) -> list[str]:
    report_ts = pd.to_datetime(report_period)
    year = int(report_ts.strftime("%Y"))
    suffix = report_ts.strftime("%m-%d")

    if cyt == 1 and suffix == "06-30":
        return [f"{year}Q1", f"{year}Q2"]
    if cyt == 1 and suffix == "12-31":
        return [f"{year}Q3", f"{year}Q4"]
    if cyt == 2 and suffix == "06-30":
        return [f"{year-1}Q3", f"{year-1}Q4"]
    if cyt == 2 and suffix == "12-31":
        return [f"{year}Q1", f"{year}Q2"]
    if cyt == 3 and suffix == "06-30":
        return [f"{year-1}Q2", f"{year-1}Q3"]
    if cyt == 3 and suffix == "12-31":
        return [f"{year-1}Q4", f"{year}Q1"]
    if cyt == 4 and suffix == "06-30":
        return [f"{year-1}Q4", f"{year}Q1"]
    if cyt == 4 and suffix == "12-31":
        return [f"{year}Q2", f"{year}Q3"]
    return []


def _date_range(values: list[str]) -> tuple[str | None, str | None]:
    if not values:
        return (None, None)
    return (values[0], values[-1])


def _split_missing_dates_by_scope(
    missing_dates: list[str],
    ashare_min_date: str | None,
    ashare_max_date: str | None,
) -> tuple[list[str], list[str]]:
    front_missing: list[str] = []
    blocking_missing: list[str] = []
    for date in missing_dates:
        if ashare_min_date is not None and date < ashare_min_date:
            front_missing.append(date)
        else:
            blocking_missing.append(date)
    if ashare_max_date is not None:
        blocking_missing = [date for date in blocking_missing if date > ashare_max_date or date >= ashare_min_date]
    return front_missing, blocking_missing


def check_ashare_support_for_hk_split(
    ashare_frames: dict[str, pd.DataFrame],
    hk_standard_workbook: str | Path,
    metrics: Iterable[str] = DEFAULT_FLOW_SHEETS,
) -> tuple[list[SupportSummary], list[SupportIssue]]:
    summaries: list[SupportSummary] = []
    issues: list[SupportIssue] = []
    hk_workbook = pd.ExcelFile(hk_standard_workbook)

    for metric in metrics:
        if metric not in ashare_frames:
            raise ValueError(f"A股筛选结果缺少指标 sheet: {metric}")
        if metric not in hk_workbook.sheet_names:
            raise ValueError(f"港股标准主 workbook 缺少指标 sheet: {metric}")

        df_ashare = ashare_frames[metric]
        df_hk = pd.read_excel(hk_standard_workbook, sheet_name=metric)
        available_ashare_dates = set(_ashare_available_dates(df_ashare))
        ashare_min_date, ashare_max_date = _date_range(sorted(available_ashare_dates))

        metric_issues: list[SupportIssue] = []
        cyt_status: dict[int, dict[str, object]] = {}
        metric_effective_periods: list[str] = []

        for cyt in CYT_VALUES:
            effective_reports = _effective_hk_report_columns(df_hk, cyt)
            report_periods = list(effective_reports.keys())
            metric_effective_periods.extend(report_periods)
            supported_reports: list[str] = []
            first_issue: SupportIssue | None = None

            for report_period, effective_count in effective_reports.items():
                required_dates = _required_ashare_dates_for_report(cyt, report_period)
                missing_dates = [date for date in required_dates if date not in available_ashare_dates]
                front_missing_dates, blocking_missing_dates = _split_missing_dates_by_scope(
                    missing_dates=missing_dates,
                    ashare_min_date=ashare_min_date,
                    ashare_max_date=ashare_max_date,
                )
                if blocking_missing_dates:
                    issue = SupportIssue(
                        metric=metric,
                        cyt=cyt,
                        blocked_report_period=report_period,
                        hk_effective_count=effective_count,
                        required_ashare_dates=required_dates,
                        missing_ashare_dates=blocking_missing_dates,
                        blocked_quarters=_blocked_quarters_for_report(cyt, report_period),
                    )
                    metric_issues.append(issue)
                    if first_issue is None:
                        first_issue = issue
                else:
                    supported_reports.append(report_period)

            cyt_status[cyt] = {
                "fully_supported": first_issue is None,
                "hk_effective_report_range": _date_range(report_periods),
                "last_supported_report_period": supported_reports[-1] if supported_reports else None,
                "first_blocked_report_period": first_issue.blocked_report_period if first_issue else None,
                "first_missing_ashare_dates": first_issue.missing_ashare_dates if first_issue else [],
                "first_blocked_quarters": first_issue.blocked_quarters if first_issue else [],
                "front_gap_ignored": any(
                    _split_missing_dates_by_scope(
                        missing_dates=[date for date in _required_ashare_dates_for_report(cyt, period) if date not in available_ashare_dates],
                        ashare_min_date=ashare_min_date,
                        ashare_max_date=ashare_max_date,
                    )[0]
                    for period in report_periods
                ),
            }

        summaries.append(
            SupportSummary(
                metric=metric,
                ashare_date_range=(ashare_min_date, ashare_max_date),
                hk_report_range=_date_range(sorted(set(metric_effective_periods))),
                check_scope="仅检查后端时间范围；A股起始年份早于港股起始年份的前端缺口不计为阻塞",
                cyt_status=cyt_status,
            )
        )
        issues.extend(metric_issues)

    return summaries, issues


def _default_next_actions(has_issue: bool) -> list[str]:
    if not has_issue:
        return []
    return [
        "补更长的A股季度历史数据",
        "截断本轮港股拆分范围",
        "对受影响CYT暂不执行拆分",
        "对个别样本另走特殊处理",
    ]


def preprocess_ashare_workbook(
    input_ashare_workbook: str | Path | None,
    output_filtered_workbook: str | Path,
    input_hk_standard_workbook: str | Path,
    enabled_sheets: Iterable[str] = DEFAULT_FLOW_SHEETS,
    raw_metric_workbooks: dict[str, str | Path] | None = None,
) -> ASharePreprocessResult:
    if raw_metric_workbooks:
        workbook_frames = build_filtered_ashare_frames_from_raw_metric_workbooks(
            raw_metric_workbooks=raw_metric_workbooks,
            enabled_sheets=enabled_sheets,
        )
        source_mode = "raw_metric_workbooks"
    else:
        if input_ashare_workbook is None:
            raise ValueError("缺少 A股输入：请提供 input_ashare_workbook 或 raw_metric_workbooks")
        workbook_frames = build_filtered_ashare_frames(
            input_ashare_workbook=input_ashare_workbook,
            enabled_sheets=enabled_sheets,
        )
        source_mode = "filtered_workbook"

    summaries, issues = check_ashare_support_for_hk_split(
        ashare_frames=workbook_frames,
        hk_standard_workbook=input_hk_standard_workbook,
        metrics=enabled_sheets,
    )
    filtered_workbook_path = write_filtered_ashare_workbook(workbook_frames, output_filtered_workbook)
    return ASharePreprocessResult(
        filtered_workbook_path=filtered_workbook_path,
        workbook_sheets=list(workbook_frames.keys()),
        sheet_row_counts={sheet_name: len(df) for sheet_name, df in workbook_frames.items()},
        source_mode=source_mode,
        support_check_passed=not issues,
        support_check_summary=summaries,
        support_check_issues=issues,
        next_action_options=_default_next_actions(bool(issues)),
    )
