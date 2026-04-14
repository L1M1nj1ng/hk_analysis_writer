from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd


STANDARD_MAIN_SHEETS = {
    "收入": "营业收入",
    "归母净利润": "归母净利润",
    "营业成本": "营业成本",
    "股东权益(净资产)": "股东权益(净资产)",
    "总资产": "总资产",
    "资本开支": "资本开支",
    "在建工程": "在建工程",
}
DIRECT_DISCLOSURE_ALIASES = {
    "收入": "营业收入",
    "利润": "归母净利润",
    "归母净利润": "归母净利润",
    "营业成本": "营业成本",
    "总资产": "总资产",
    "净资产": "股东权益(净资产)",
    "股东权益(净资产)": "股东权益(净资产)",
    "资本开支": "资本开支",
    "在建工程": "在建工程",
    "固定资产": "固定资产",
}
STANDARD_INFO_COLUMNS = ["代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"]
DIRECT_DISCLOSURE_DEFAULT_METRICS = ("营业收入", "归母净利润", "营业成本")


@dataclass
class PreprocessResult:
    standard_workbook_path: str
    direct_disclosure_dir: str
    workbook_sheets: list[str]
    direct_disclosure_outputs: dict[str, str]
    sheet_row_counts: dict[str, int]


def _normalize_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map: dict[object, str] = {}
    for col in df.columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if not pd.isna(parsed):
            rename_map[col] = parsed.strftime("%Y-%m-%d")
    return df.rename(columns=rename_map)


def _sort_report_columns(columns: Iterable[str]) -> list[str]:
    parsed_columns: list[tuple[pd.Timestamp, str]] = []
    for col in columns:
        parsed = pd.to_datetime(col, errors="coerce")
        if pd.isna(parsed):
            continue
        parsed_columns.append((parsed, str(col)))
    parsed_columns.sort(key=lambda item: item[0])
    return [col for _, col in parsed_columns]


def _clean_code(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    return str(value).strip()


def _load_excel_workbook(path: str | Path) -> pd.ExcelFile:
    return pd.ExcelFile(path)


def load_standardized_metadata(
    input_raw_workbook: str | Path,
    metadata_sheet: str = "表",
) -> pd.DataFrame:
    df_metadata = pd.read_excel(input_raw_workbook, sheet_name=metadata_sheet)
    rename_map = {"证券代码": "代码", "证券名称": "证券"}
    df_metadata = df_metadata.rename(columns=rename_map)
    required_columns = ["代码", "证券", "一级行业", "二级行业", "风格"]
    missing = [col for col in required_columns if col not in df_metadata.columns]
    if missing:
        raise ValueError(f"元信息 sheet 缺少必需列: {missing}")

    df_metadata["代码"] = df_metadata["代码"].map(_clean_code)
    df_metadata = df_metadata[required_columns].copy()
    duplicated_codes = (
        df_metadata["代码"].dropna().duplicated(keep=False)
    )
    if duplicated_codes.any():
        duplicates = df_metadata.loc[duplicated_codes, "代码"].dropna().unique().tolist()
        raise ValueError(f"元信息 sheet 存在重复代码，无法安全合并: {duplicates[:10]}")

    return df_metadata


def _resolve_enabled_main_sheets(enabled_sheets: list[str] | None) -> dict[str, str]:
    if not enabled_sheets:
        return STANDARD_MAIN_SHEETS.copy()
    resolved = {}
    for raw_name, standard_name in STANDARD_MAIN_SHEETS.items():
        if raw_name in enabled_sheets or standard_name in enabled_sheets:
            resolved[raw_name] = standard_name
    if not resolved:
        raise ValueError("enabled_sheets 未匹配到任何主财务 sheet")
    return resolved


def build_standard_main_sheet(
    input_raw_workbook: str | Path,
    raw_sheet_name: str,
    metadata_df: pd.DataFrame,
) -> pd.DataFrame:
    df_raw = pd.read_excel(input_raw_workbook, sheet_name=raw_sheet_name)
    df_raw = _normalize_date_columns(df_raw)
    df_raw = df_raw.rename(columns={"证券代码": "代码"})
    if "代码" not in df_raw.columns or "是否日历年" not in df_raw.columns:
        raise ValueError(f"{raw_sheet_name} 缺少 代码/是否日历年 列")

    df_raw["代码"] = df_raw["代码"].map(_clean_code)
    before_rows = len(df_raw)
    df_joined = df_raw.merge(metadata_df, on="代码", how="left", validate="many_to_one")
    if len(df_joined) != before_rows:
        raise ValueError(f"{raw_sheet_name} 合并元信息后行数变化，可能发生异常扩表")

    ordered_report_columns = _sort_report_columns(
        [col for col in df_joined.columns if col not in {"代码", "证券", "一级行业", "二级行业", "风格", "是否日历年"}]
    )
    ordered_columns = STANDARD_INFO_COLUMNS + ordered_report_columns
    return df_joined[ordered_columns].copy()


def build_standard_workbook_frames(
    input_raw_workbook: str | Path,
    enabled_sheets: list[str] | None = None,
    metadata_sheet: str = "表",
) -> dict[str, pd.DataFrame]:
    metadata_df = load_standardized_metadata(input_raw_workbook, metadata_sheet=metadata_sheet)
    selected_sheets = _resolve_enabled_main_sheets(enabled_sheets)

    output_frames: dict[str, pd.DataFrame] = {
        "表": metadata_df.copy(),
    }
    for raw_sheet_name, standard_sheet_name in selected_sheets.items():
        output_frames[standard_sheet_name] = build_standard_main_sheet(
            input_raw_workbook=input_raw_workbook,
            raw_sheet_name=raw_sheet_name,
            metadata_df=metadata_df,
        )
    return output_frames


def _build_cyt_lookup_from_main_sheet(
    input_raw_workbook: str | Path,
    raw_sheet_name: str = "收入",
) -> pd.DataFrame:
    df = pd.read_excel(input_raw_workbook, sheet_name=raw_sheet_name, usecols=["证券代码", "是否日历年"])
    df = df.rename(columns={"证券代码": "代码"})
    df["代码"] = df["代码"].map(_clean_code)
    df = df.drop_duplicates(subset=["代码"])
    return df


def _normalize_direct_metric_name(value: object) -> str | None:
    if pd.isna(value):
        return None
    metric = str(value).strip()
    return DIRECT_DISCLOSURE_ALIASES.get(metric, metric)


def build_direct_disclosure_frames(
    input_raw_workbook: str | Path,
    metadata_df: pd.DataFrame,
    direct_sheet_name: str = "阿里联想季度数据",
    main_sheet_for_cyt: str = "收入",
    metrics: Iterable[str] = DIRECT_DISCLOSURE_DEFAULT_METRICS,
) -> dict[str, pd.DataFrame]:
    df_raw = pd.read_excel(input_raw_workbook, sheet_name=direct_sheet_name)
    df_raw = _normalize_date_columns(df_raw)

    if len(df_raw.columns) < 3:
        raise ValueError(f"{direct_sheet_name} 列数不足，无法识别代码/指标/报告期结构")

    rename_map = {df_raw.columns[0]: "代码", df_raw.columns[1]: "指标"}
    df_raw = df_raw.rename(columns=rename_map)
    df_raw["代码"] = df_raw["代码"].map(_clean_code)
    df_raw["指标"] = df_raw["指标"].map(_normalize_direct_metric_name).ffill()

    report_columns = _sort_report_columns(
        [col for col in df_raw.columns if col not in {"代码", "指标"}]
    )
    if not report_columns:
        raise ValueError(f"{direct_sheet_name} 未识别到季报节点列")

    df_raw = df_raw[["代码", "指标"] + report_columns].copy()
    df_raw = df_raw.dropna(subset=["代码"])
    non_empty_mask = df_raw[report_columns].notna().any(axis=1)
    df_raw = df_raw.loc[non_empty_mask].copy()

    df_cyt = _build_cyt_lookup_from_main_sheet(input_raw_workbook, raw_sheet_name=main_sheet_for_cyt)
    info_lookup = metadata_df.merge(df_cyt, on="代码", how="left", validate="one_to_one")

    requested_metrics = {DIRECT_DISCLOSURE_ALIASES.get(metric, metric) for metric in metrics}
    output_frames: dict[str, pd.DataFrame] = {}

    for metric_name in sorted(requested_metrics):
        df_metric = df_raw.loc[df_raw["指标"] == metric_name].copy()
        if df_metric.empty:
            continue

        df_metric = df_metric.drop(columns=["指标"])
        df_metric = df_metric.merge(info_lookup, on="代码", how="left", validate="many_to_one")
        ordered_columns = STANDARD_INFO_COLUMNS + report_columns
        available_columns = [col for col in ordered_columns if col in df_metric.columns]
        output_frames[metric_name] = df_metric[available_columns].copy()

    return output_frames


def write_standard_workbook(
    workbook_frames: dict[str, pd.DataFrame],
    output_standard_workbook: str | Path,
) -> str:
    output_path = Path(output_standard_workbook).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path) as writer:
        for sheet_name, df in workbook_frames.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)
    return str(output_path)


def write_direct_disclosure_frames(
    direct_frames: dict[str, pd.DataFrame],
    output_direct_disclosure_dir: str | Path,
) -> dict[str, str]:
    output_dir = Path(output_direct_disclosure_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    written_paths: dict[str, str] = {}
    for metric_name, df in direct_frames.items():
        output_path = output_dir / f"{metric_name}.xlsx"
        with pd.ExcelWriter(output_path) as writer:
            df.to_excel(writer, sheet_name=metric_name, index=False)
        written_paths[metric_name] = str(output_path)
    return written_paths


def preprocess_raw_workbook(
    input_raw_workbook: str | Path,
    output_standard_workbook: str | Path,
    output_direct_disclosure_dir: str | Path,
    enabled_sheets: list[str] | None = None,
    metadata_sheet: str = "表",
    direct_sheet_name: str = "阿里联想季度数据",
    direct_metrics: Iterable[str] = DIRECT_DISCLOSURE_DEFAULT_METRICS,
) -> PreprocessResult:
    workbook_frames = build_standard_workbook_frames(
        input_raw_workbook=input_raw_workbook,
        enabled_sheets=enabled_sheets,
        metadata_sheet=metadata_sheet,
    )
    metadata_df = workbook_frames["表"]
    direct_frames = build_direct_disclosure_frames(
        input_raw_workbook=input_raw_workbook,
        metadata_df=metadata_df,
        direct_sheet_name=direct_sheet_name,
        metrics=direct_metrics,
    )

    standard_workbook_path = write_standard_workbook(workbook_frames, output_standard_workbook)
    direct_disclosure_outputs = write_direct_disclosure_frames(direct_frames, output_direct_disclosure_dir)

    return PreprocessResult(
        standard_workbook_path=standard_workbook_path,
        direct_disclosure_dir=str(Path(output_direct_disclosure_dir).expanduser().resolve()),
        workbook_sheets=list(workbook_frames.keys()),
        direct_disclosure_outputs=direct_disclosure_outputs,
        sheet_row_counts={sheet_name: len(df) for sheet_name, df in workbook_frames.items()},
    )
