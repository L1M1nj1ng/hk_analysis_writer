from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


QUARTER_PATTERN = re.compile(r"^(\d{4})Q([1-4])$")
DEFAULT_CODE_COLUMN = "代码"
DEFAULT_SOURCE_LABEL = "direct_disclosure"


def _parse_codes(codes: str | list[str] | tuple[str, ...] | None) -> list[str] | None:
    if codes is None:
        return None
    if isinstance(codes, str):
        return [code.strip() for code in codes.split(",") if code.strip()]
    return [str(code).strip() for code in codes if str(code).strip()]


def _resolve_quarter_columns(df: pd.DataFrame) -> list[str]:
    parsed = []
    for col in df.columns:
        match = QUARTER_PATTERN.fullmatch(str(col))
        if match:
            parsed.append((int(match.group(1)), int(match.group(2)), str(col)))
    parsed.sort()
    return [col for _, _, col in parsed]


def _normalize_code_column(df: pd.DataFrame, code_col: str) -> pd.DataFrame:
    if code_col not in df.columns:
        raise ValueError(f"缺少必需列: {code_col}")
    normalized = df.copy()
    normalized[code_col] = normalized[code_col].astype(str)
    return normalized


def _filter_codes(df: pd.DataFrame, code_col: str, codes: list[str] | None) -> pd.DataFrame:
    if not codes:
        return df
    return df[df[code_col].isin(codes)].copy()


def build_direct_override_from_frame(
    df_main_quarterly: pd.DataFrame,
    df_direct_quarterly: pd.DataFrame,
    code_col: str = DEFAULT_CODE_COLUMN,
    codes: str | list[str] | tuple[str, ...] | None = None,
    source_label: str = DEFAULT_SOURCE_LABEL,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    allowed_codes = _parse_codes(codes)

    df_main = _normalize_code_column(df_main_quarterly, code_col=code_col)
    df_direct = _normalize_code_column(df_direct_quarterly, code_col=code_col)
    df_direct = _filter_codes(df_direct, code_col=code_col, codes=allowed_codes)

    quarter_cols_main = _resolve_quarter_columns(df_main)
    quarter_cols_direct = _resolve_quarter_columns(df_direct)
    quarter_cols_common = [col for col in quarter_cols_main if col in quarter_cols_direct]

    if not quarter_cols_common:
        empty_audit = pd.DataFrame(
            columns=[code_col, "季度列", "主流程原值", "特殊结果新值", "是否发生覆盖", "覆盖来源"]
        )
        return df_main.copy(), empty_audit

    direct_lookup = df_direct.set_index(code_col)
    final_df = df_main.copy()
    audit_rows: list[dict[str, object]] = []

    for row_idx, row in final_df.iterrows():
        code = row[code_col]
        if code not in direct_lookup.index:
            continue

        direct_row = direct_lookup.loc[code]
        if isinstance(direct_row, pd.DataFrame):
            direct_row = direct_row.iloc[0]

        for quarter_col in quarter_cols_common:
            old_value = row.get(quarter_col, pd.NA)
            new_value = direct_row.get(quarter_col, pd.NA)
            should_override = pd.notna(new_value)

            if should_override:
                final_df.at[row_idx, quarter_col] = new_value

            audit_rows.append(
                {
                    code_col: code,
                    "季度列": quarter_col,
                    "主流程原值": old_value,
                    "特殊结果新值": new_value,
                    "是否发生覆盖": bool(should_override),
                    "覆盖来源": source_label,
                }
            )

    audit_df = pd.DataFrame(audit_rows)
    return final_df, audit_df


def build_direct_override(
    input_main_quarterly: str | Path,
    input_direct_quarterly: str | Path,
    code_col: str = DEFAULT_CODE_COLUMN,
    codes: str | list[str] | tuple[str, ...] | None = None,
    source_label: str = DEFAULT_SOURCE_LABEL,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_main_quarterly = pd.read_excel(input_main_quarterly)
    df_direct_quarterly = pd.read_excel(input_direct_quarterly)
    return build_direct_override_from_frame(
        df_main_quarterly=df_main_quarterly,
        df_direct_quarterly=df_direct_quarterly,
        code_col=code_col,
        codes=codes,
        source_label=source_label,
    )

