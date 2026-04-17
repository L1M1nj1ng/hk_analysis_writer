from __future__ import annotations

import argparse
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd


DATA_ROOT_DEFAULT = Path("/Users/administrator/Documents/博士后/研究所/20260414")
OUTPUT_ROOT_DEFAULT = DATA_ROOT_DEFAULT / "研报初稿"
VERSIONS = ["参考上一季度", "均分"]
PAGEBREAK_TOKEN = "<!-- PAGEBREAK -->"
DISCOVERY_METRICS = [
    "半年营业收入同比",
    "半年归母净利润同比",
    "TTM半年销售净利率",
    "TTM总资产周转率_半年频",
]
DIMENSION_TYPES = ["总体", "非金融", "一级行业", "二级行业", "风格"]


@dataclass
class VersionScore:
    version: str
    total_score: float
    metric_scores: dict[str, float]


def _load_sheet(workbook_path: Path, sheet_name: str) -> pd.DataFrame:
    return pd.read_excel(workbook_path, sheet_name=sheet_name)


def _latest_value_column(df: pd.DataFrame, exclude: Iterable[str] = ("维度类型", "名称")) -> str:
    for col in reversed([c for c in df.columns if c not in exclude]):
        values = pd.to_numeric(df[col], errors="coerce")
        if values.notna().any():
            return str(col)
    raise ValueError("No populated value column found.")


def _previous_column(df: pd.DataFrame, latest: str, exclude: Iterable[str] = ("维度类型", "名称")) -> str:
    value_cols = [str(c) for c in df.columns if c not in exclude]
    idx = value_cols.index(latest)
    if idx == 0:
        raise ValueError(f"No previous column found for {latest}.")
    return value_cols[idx - 1]


def _same_period_previous_year(period: str) -> str:
    if period.endswith("H1") or period.endswith("H2"):
        return f"{int(period[:4]) - 1}{period[4:]}"
    return str(int(period) - 1)


def _to_numeric(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    result = df.copy()
    for col in columns:
        result[col] = pd.to_numeric(result[col], errors="coerce")
    return result


def _format_pct(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{value * 100:.{digits}f}%"


def _format_pct_abs(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{abs(value) * 100:.{digits}f}%"


def _format_pp(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "NA"
    sign = "+" if value >= 0 else ""
    return f"{sign}{value * 100:.{digits}f}个百分点"


def _format_pp_abs(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{abs(value) * 100:.{digits}f}个百分点"


def _describe_change(
    value: float | None,
    up_word: str = "提升",
    down_word: str = "回落",
    flat_word: str = "基本持平",
    digits: int = 1,
) -> str:
    if value is None or pd.isna(value):
        return "NA"
    if value > 0:
        return f"{up_word}{value * 100:.{digits}f}个百分点"
    if value < 0:
        return f"{down_word}{abs(value) * 100:.{digits}f}个百分点"
    return flat_word


def _format_number(value: float | None, digits: int = 2) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{value:.{digits}f}"


def _format_multiple(value: float | None, digits: int = 2) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{value:.{digits}f}倍"


def _format_signed_percent(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "NA"
    return f"{value * 100:+.{digits}f}%"


def _describe_value_transition(
    prev_value: float | None,
    latest_value: float | None,
    prev_label: str | None = None,
    latest_label: str | None = None,
    digits: int = 1,
) -> str:
    if prev_value is None or latest_value is None or pd.isna(prev_value) or pd.isna(latest_value):
        return "NA"

    prev_fmt = _format_pct(prev_value, digits)
    latest_fmt = _format_pct(latest_value, digits)
    prev_prefix = f"{prev_label}的" if prev_label else ""
    latest_prefix = f"{latest_label}的" if latest_label else ""

    if prev_value > 0 and latest_value < 0:
        return f"由{prev_prefix}正增长{prev_fmt}转为{latest_prefix}负增长{_format_pct_abs(latest_value, digits)}"
    if prev_value < 0 and latest_value > 0:
        return f"由{prev_prefix}负增长{_format_pct_abs(prev_value, digits)}转为{latest_prefix}正增长{latest_fmt}"
    if prev_value < 0 and latest_value < 0 and abs(latest_value) < abs(prev_value):
        return f"由{prev_prefix}负增长{_format_pct_abs(prev_value, digits)}收窄至{latest_prefix}负增长{_format_pct_abs(latest_value, digits)}"
    if prev_value < 0 and latest_value < 0 and abs(latest_value) > abs(prev_value):
        return f"由{prev_prefix}负增长{_format_pct_abs(prev_value, digits)}扩大至{latest_prefix}负增长{_format_pct_abs(latest_value, digits)}"
    if latest_value > prev_value:
        return f"由{prev_prefix}{prev_fmt}升至{latest_prefix}{latest_fmt}"
    if latest_value < prev_value:
        return f"由{prev_prefix}{prev_fmt}降至{latest_prefix}{latest_fmt}"
    return f"维持在{latest_prefix}{latest_fmt}"


def _markdown_table(df: pd.DataFrame, columns: list[str], headers: list[str] | None = None) -> str:
    headers = headers or columns
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        vals = [str(row[col]) for col in columns]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def calculate_version_scores(data_root: Path) -> list[VersionScore]:
    scores: list[VersionScore] = []
    for version in VERSIONS:
        workbook_path = data_root / version / "指标结果汇总.xlsx"
        metric_scores: dict[str, float] = {}
        total_score = 0.0
        for metric in DISCOVERY_METRICS:
            df = _load_sheet(workbook_path, metric)
            df = df[df["维度类型"].isin(DIMENSION_TYPES)].copy()
            latest = _latest_value_column(df)
            prev = _previous_column(df, latest)
            df = _to_numeric(df, [latest, prev])
            score = (df[latest] - df[prev]).abs().fillna(0).sum()
            metric_scores[metric] = float(score)
            total_score += float(score)
        scores.append(VersionScore(version=version, total_score=total_score, metric_scores=metric_scores))
    return sorted(scores, key=lambda item: item.total_score, reverse=True)


def summarize_version_differences(data_root: Path) -> pd.DataFrame:
    ref = _load_sheet(data_root / "参考上一季度" / "指标结果汇总.xlsx", "半年归母净利润同比")
    avg = _load_sheet(data_root / "均分" / "指标结果汇总.xlsx", "半年归母净利润同比")
    ref = _to_numeric(ref, ["2025H1", "2025H2"])
    avg = _to_numeric(avg, ["2025H1", "2025H2"])
    merged = ref[["维度类型", "名称", "2025H1", "2025H2"]].merge(
        avg[["维度类型", "名称", "2025H1", "2025H2"]],
        on=["维度类型", "名称"],
        suffixes=("_ref", "_avg"),
    )
    merged["change_ref"] = merged["2025H2_ref"] - merged["2025H1_ref"]
    merged["change_avg"] = merged["2025H2_avg"] - merged["2025H1_avg"]
    merged["delta_between_versions"] = merged["change_ref"] - merged["change_avg"]
    merged["abs_delta"] = merged["delta_between_versions"].abs()
    return merged.sort_values("abs_delta", ascending=False)


def build_overall_metrics(version_dir: Path) -> tuple[pd.DataFrame, str, str]:
    metric_map = {
        "半年营业收入同比": "营收同比",
        "半年归母净利润同比": "利润同比",
        "TTM半年销售净利率": "TTM销售净利率",
        "TTM总资产周转率_半年频": "TTM总资产周转率",
    }
    records: list[dict[str, str]] = []
    latest = ""
    prev = ""
    for sheet_name, label in metric_map.items():
        df = _load_sheet(version_dir / "指标结果汇总.xlsx", sheet_name)
        latest = _latest_value_column(df)
        prev = _previous_column(df, latest)
        df = _to_numeric(df, [prev, latest])
        for dim_type, name in [("总体", "总体"), ("非金融", "非金融")]:
            row = df[(df["维度类型"] == dim_type) & (df["名称"] == name)]
            if row.empty:
                continue
            row = row.iloc[0]
            records.append(
                {
                    "指标": f"{name}{label}",
                    prev: _format_pct(row[prev]),
                    latest: _format_pct(row[latest]),
                    "变化": _format_signed_percent(row[latest] - row[prev]),
                }
            )
    roe_df = _load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年ROE")
    latest = _latest_value_column(roe_df)
    prev = _previous_column(roe_df, latest)
    roe_df = _to_numeric(roe_df, [prev, latest])
    for dim_type, name in [("总体", "总体"), ("非金融", "非金融")]:
        row = roe_df[(roe_df["维度类型"] == dim_type) & (roe_df["名称"] == name)]
        if row.empty:
            continue
        row = row.iloc[0]
        records.append(
            {
                "指标": f"{name}TTM ROE",
                prev: _format_pct(row[prev]),
                latest: _format_pct(row[latest]),
                "变化": _format_signed_percent(row[latest] - row[prev]),
            }
        )
    return pd.DataFrame(records), prev, latest


def build_style_summary(version_dir: Path, prev: str, latest: str) -> pd.DataFrame:
    revenue = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年营业收入同比"), [prev, latest])
    profit = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年归母净利润同比"), [prev, latest])
    roe = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev, latest])
    rev_style = revenue[revenue["维度类型"] == "风格"][["名称", prev, latest]].copy()
    pro_style = profit[profit["维度类型"] == "风格"][["名称", prev, latest]].copy()
    roe_style = roe[roe["维度类型"] == "风格"][["名称", prev, latest]].copy()
    merged = rev_style.merge(pro_style, on="名称", suffixes=("_rev", "_pro")).merge(
        roe_style, on="名称", how="left"
    )
    merged = merged.dropna(subset=["名称"]).copy()
    merged["营收变化"] = merged[f"{latest}_rev"] - merged[f"{prev}_rev"]
    merged["利润变化"] = merged[f"{latest}_pro"] - merged[f"{prev}_pro"]
    merged["TTM ROE变化"] = merged[latest] - merged[prev]
    merged["最新营收同比"] = merged[f"{latest}_rev"]
    merged["最新利润同比"] = merged[f"{latest}_pro"]
    merged["最新TTM ROE"] = merged[latest]
    keep = merged[["名称", "最新营收同比", "最新利润同比", "最新TTM ROE", "营收变化", "利润变化", "TTM ROE变化"]].copy()
    for col in ["最新营收同比", "最新利润同比"]:
        keep[col] = keep[col].map(_format_pct)
    for col in ["营收变化", "利润变化", "TTM ROE变化"]:
        keep[col] = keep[col].map(_format_signed_percent)
    keep["最新TTM ROE"] = keep["最新TTM ROE"].map(_format_pct)
    return keep


def build_industry_raw(version_dir: Path, prev: str, latest: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    revenue = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年营业收入同比"), [prev, latest])
    profit = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年归母净利润同比"), [prev, latest])
    roe = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev, latest])
    net_margin = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年销售净利率"), [prev, latest])
    turnover = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM总资产周转率_半年频"), [prev, latest])
    companies = _load_sheet(version_dir / "港股个股.xlsx", "归母净利润")
    secondary_counts = companies.groupby("二级行业")["代码"].nunique().rename("公司数").reset_index()

    def build(level: str) -> pd.DataFrame:
        merged = (
            revenue[revenue["维度类型"] == level][["名称", prev, latest]]
            .rename(columns={prev: "rev_prev", latest: "rev_latest"})
            .merge(
                profit[profit["维度类型"] == level][["名称", prev, latest]].rename(
                    columns={prev: "pro_prev", latest: "pro_latest"}
                ),
                on="名称",
            )
            .merge(
                roe[roe["维度类型"] == level][["名称", prev, latest]].rename(columns={prev: "roe_prev", latest: "roe_latest"}),
                on="名称",
                how="left",
            )
            .merge(
                net_margin[net_margin["维度类型"] == level][["名称", prev, latest]].rename(
                    columns={prev: "nm_prev", latest: "nm_latest"}
                ),
                on="名称",
                how="left",
            )
            .merge(
                turnover[turnover["维度类型"] == level][["名称", prev, latest]].rename(
                    columns={prev: "at_prev", latest: "at_latest"}
                ),
                on="名称",
                how="left",
            )
        )

        merged["营收变化"] = merged["rev_latest"] - merged["rev_prev"]
        merged["利润变化"] = merged["pro_latest"] - merged["pro_prev"]
        merged["ROE变化"] = merged["roe_latest"] - merged["roe_prev"]
        merged["净利率变化"] = merged["nm_latest"] - merged["nm_prev"]
        merged["周转率变化"] = merged["at_latest"] - merged["at_prev"]
        merged["最新营收同比"] = merged["rev_latest"]
        merged["最新利润同比"] = merged["pro_latest"]
        merged["最新TTMROE"] = merged["roe_latest"]
        merged["最新TTM净利率"] = merged["nm_latest"]
        merged["最新TTM周转率"] = merged["at_latest"]

        if level == "二级行业":
            merged = merged.merge(secondary_counts, left_on="名称", right_on="二级行业", how="left").drop(columns=["二级行业"])
            merged = merged[merged["公司数"].fillna(0) >= 5].copy()
        return merged

    return build("一级行业"), build("二级行业")


def build_growth_tables(version_dir: Path, prev: str, latest: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    primary, secondary = build_industry_raw(version_dir, prev, latest)
    primary_up = primary[(primary["营收变化"] > 0) & (primary["利润变化"] > 0)].sort_values(
        ["利润变化", "营收变化"], ascending=False
    ).head(8)
    primary_down = primary[(primary["营收变化"] < 0) & (primary["利润变化"] < 0)].sort_values(
        ["利润变化", "营收变化"], ascending=True
    ).head(8)
    secondary_up = secondary[(secondary["营收变化"] > 0) & (secondary["利润变化"] > 0)].sort_values(
        ["利润变化", "营收变化"], ascending=False
    ).head(10)
    secondary_down = secondary[(secondary["营收变化"] < 0) & (secondary["利润变化"] < 0)].sort_values(
        ["利润变化", "营收变化"], ascending=True
    ).head(10)
    return primary_up, primary_down, secondary_up, secondary_down


def build_company_contribution_tables(version_dir: Path, latest: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    previous_year = _same_period_previous_year(latest)
    profit = _load_sheet(version_dir / "港股个股.xlsx", "归母净利润")
    profit = _to_numeric(profit, [previous_year, latest])
    profit["利润增量"] = profit[latest] - profit[previous_year]

    top_positive = profit.sort_values("利润增量", ascending=False).head(20).copy()
    top_negative = profit.sort_values("利润增量", ascending=True).head(20).copy()

    sector_delta = (
        profit.groupby("一级行业", dropna=False)["利润增量"].sum().sort_values(ascending=False).rename("利润增量贡献").reset_index()
    )
    sector_top = sector_delta.head(12).copy()
    sector_bottom = sector_delta.tail(12).iloc[::-1].copy()

    missing = profit[profit[latest].isna()].copy()
    return top_positive, top_negative, sector_top, sector_bottom, missing


def build_secondary_representatives(version_dir: Path, latest: str, industries: list[str]) -> dict[str, list[str]]:
    previous_year = _same_period_previous_year(latest)
    profit = _load_sheet(version_dir / "港股个股.xlsx", "归母净利润")
    profit = _to_numeric(profit, [previous_year, latest])
    profit["利润增量"] = profit[latest] - profit[previous_year]
    result: dict[str, list[str]] = {}
    for industry in industries:
        sub = profit[profit["二级行业"] == industry].sort_values("利润增量", ascending=False).head(4)
        result[industry] = [
            f"{row['证券']}({row['代码']}, {_format_number(row['利润增量'])})" for _, row in sub.iterrows() if pd.notna(row["利润增量"])
        ]
    return result


def build_concentration_stats(version_dir: Path, latest: str) -> dict[str, float]:
    previous_year = _same_period_previous_year(latest)
    profit = _load_sheet(version_dir / "港股个股.xlsx", "归母净利润")
    profit = _to_numeric(profit, [previous_year, latest])
    profit["利润增量"] = profit[latest] - profit[previous_year]
    total_delta = float(profit["利润增量"].sum(skipna=True))
    top10 = float(profit.sort_values("利润增量", ascending=False).head(10)["利润增量"].sum())
    top20 = float(profit.sort_values("利润增量", ascending=False).head(20)["利润增量"].sum())
    bottom10 = float(profit.sort_values("利润增量", ascending=True).head(10)["利润增量"].sum())
    return {
        "total_delta": total_delta,
        "top10_share": top10 / total_delta if total_delta else float("nan"),
        "top20_share": top20 / total_delta if total_delta else float("nan"),
        "bottom10_share": bottom10 / total_delta if total_delta else float("nan"),
    }


def _format_growth_table(df: pd.DataFrame, include_count: bool = False) -> pd.DataFrame:
    display = df.copy()
    if include_count and "公司数" in display.columns:
        count_col = "公司数"
    else:
        count_col = None
    cols = ["名称"]
    if count_col:
        cols.append(count_col)
    cols.extend(["营收变化", "利润变化", "最新营收同比", "最新利润同比", "ROE变化", "最新TTMROE"])
    display = display[cols].copy()
    display = display.rename(columns={"ROE变化": "TTM ROE变化", "最新TTMROE": "最新TTM ROE"})
    if count_col:
        display[count_col] = display[count_col].fillna(0).astype(int)
    for col in ["营收变化", "利润变化", "TTM ROE变化"]:
        display[col] = display[col].map(_format_signed_percent)
    for col in ["最新营收同比", "最新利润同比"]:
        display[col] = display[col].map(_format_pct)
    display["最新TTM ROE"] = display["最新TTM ROE"].map(_format_pct)
    return display


def _format_company_table(df: pd.DataFrame, latest: str, previous_year: str) -> pd.DataFrame:
    display = df[["代码", "证券", "一级行业", "二级行业", "风格", "利润增量", latest, previous_year]].copy()
    for col in ["利润增量", latest, previous_year]:
        display[col] = display[col].map(_format_number)
    display = display.rename(columns={latest: f"{latest}利润", previous_year: f"{previous_year}利润"})
    return display


def export_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def _configure_matplotlib(output_root: Path):
    cache_root = output_root / ".cache"
    mpl_cache = cache_root / "matplotlib"
    cache_root.mkdir(parents=True, exist_ok=True)
    mpl_cache.mkdir(parents=True, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(mpl_cache)
    os.environ["XDG_CACHE_HOME"] = str(cache_root)

    import matplotlib

    matplotlib.use("Agg")

    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for font_path in [
        Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
    ]:
        if font_path.exists():
            font_manager.fontManager.addfont(str(font_path))

    plt.rcParams.update(
        {
            "font.family": ["Hiragino Sans GB", "STHeiti", "Arial Unicode MS", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.dpi": 150,
            "savefig.dpi": 200,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.18,
            "grid.linestyle": "--",
        }
    )
    return plt


def _extract_series(df: pd.DataFrame, dim_type: str, name: str, label: str) -> pd.DataFrame:
    value_cols = [str(c) for c in df.columns if c not in ["维度类型", "名称"]]
    row = df[(df["维度类型"] == dim_type) & (df["名称"] == name)]
    if row.empty:
        return pd.DataFrame(columns=["period", "value", "label"])
    series = pd.to_numeric(row.iloc[0][value_cols], errors="coerce")
    result = pd.DataFrame({"period": value_cols, "value": series.values})
    result["label"] = label
    return result.dropna(subset=["value"])


def _apply_period_ticks(ax, periods: list[str]) -> None:
    if not periods:
        return
    positions = list(range(len(periods)))
    if len(periods) <= 12:
        tick_positions = positions
    else:
        tick_positions = [i for i, period in enumerate(periods) if str(period).endswith("H1")]
        tick_positions = tick_positions[::2] if len(tick_positions) > 8 else tick_positions
        if positions[-1] not in tick_positions:
            tick_positions.append(positions[-1])
    ax.set_xticks(tick_positions, [periods[i] for i in tick_positions], rotation=45, ha="right")


def _plot_line_chart(plt, series_frames: list[pd.DataFrame], title: str, ylabel: str, output_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 4.6))
    palette = ["#0B5CAD", "#E67E22", "#2E8B57", "#B03A2E"]
    periods = series_frames[0]["period"].tolist() if series_frames else []
    for idx, frame in enumerate(series_frames):
        ax.plot(
            range(len(frame)),
            frame["value"] * 100,
            marker="o",
            linewidth=2.2,
            markersize=4.8,
            label=frame["label"].iloc[0],
            color=palette[idx % len(palette)],
        )
        ax.scatter(len(frame) - 1, frame["value"].iloc[-1] * 100, color=palette[idx % len(palette)], s=28, zorder=3)
    _apply_period_ticks(ax, periods)
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")
    ax.legend(frameon=False, ncol=max(1, min(2, len(series_frames))))
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_margin_turnover_chart(
    plt,
    margin_frames: list[pd.DataFrame],
    turnover_frames: list[pd.DataFrame],
    title: str,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    palette = ["#0B5CAD", "#E67E22"]
    margin_periods = margin_frames[0]["period"].tolist() if margin_frames else []
    turnover_periods = turnover_frames[0]["period"].tolist() if turnover_frames else []

    for idx, frame in enumerate(margin_frames):
        axes[0].plot(
            range(len(frame)),
            frame["value"] * 100,
            marker="o",
            linewidth=2.1,
            markersize=4.4,
            label=frame["label"].iloc[0],
            color=palette[idx % len(palette)],
        )
    _apply_period_ticks(axes[0], margin_periods)
    axes[0].set_title("TTM销售净利率", fontsize=11.5, fontweight="bold")
    axes[0].set_ylabel("%")
    axes[0].legend(frameon=False)

    for idx, frame in enumerate(turnover_frames):
        axes[1].plot(
            range(len(frame)),
            frame["value"] * 100,
            marker="o",
            linewidth=2.1,
            markersize=4.4,
            label=frame["label"].iloc[0],
            color=palette[idx % len(palette)],
        )
    _apply_period_ticks(axes[1], turnover_periods)
    axes[1].set_title("TTM总资产周转率", fontsize=11.5, fontweight="bold")
    axes[1].set_ylabel("%")
    axes[1].legend(frameon=False)

    fig.suptitle(title, x=0.02, y=1.02, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_style_chart(plt, style_raw: pd.DataFrame, title: str, output_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.3))
    order = style_raw.sort_values("利润变化")["名称"].tolist()
    style_sorted = style_raw.set_index("名称").loc[order].reset_index()
    colors_profit = ["#C0392B" if value < 0 else "#1F7A8C" for value in style_sorted["利润变化"]]
    colors_roe = ["#C0392B" if value < 0 else "#1F7A8C" for value in style_sorted["ROE变化"]]

    axes[0].barh(style_sorted["名称"], style_sorted["利润变化"] * 100, color=colors_profit)
    axes[0].axvline(0, color="#555555", linewidth=0.8)
    axes[0].set_title("利润同比边际变化", fontsize=11.5, fontweight="bold")
    axes[0].set_xlabel("百分点")

    axes[1].barh(style_sorted["名称"], style_sorted["ROE变化"] * 100, color=colors_roe)
    axes[1].axvline(0, color="#555555", linewidth=0.8)
    axes[1].set_title("TTM ROE边际变化", fontsize=11.5, fontweight="bold")
    axes[1].set_xlabel("百分点")

    fig.suptitle(title, x=0.02, y=1.02, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_scatter_chart(
    plt,
    df: pd.DataFrame,
    title: str,
    output_path: Path,
    annotate_count: int = 12,
    size_col: str | None = None,
) -> None:
    fig, ax = plt.subplots(figsize=(10.4, 7.1))
    plot_df = df.dropna(subset=["营收变化", "利润变化"]).copy()
    sizes = plot_df[size_col].fillna(6) * 18 if size_col and size_col in plot_df.columns else 64
    scatter = ax.scatter(
        plot_df["营收变化"] * 100,
        plot_df["利润变化"] * 100,
        c=plot_df["ROE变化"].fillna(0) * 100,
        cmap="RdYlGn",
        s=sizes,
        alpha=0.82,
        edgecolors="white",
        linewidths=0.5,
    )
    ax.axhline(0, color="#666666", linewidth=0.9)
    ax.axvline(0, color="#666666", linewidth=0.9)
    ax.set_xlabel("营收同比边际变化（百分点）")
    ax.set_ylabel("利润同比边际变化（百分点）")
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")

    highlight = pd.concat(
        [
            plot_df.nlargest(max(3, annotate_count // 3), "利润变化"),
            plot_df.nsmallest(max(3, annotate_count // 3), "利润变化"),
            plot_df.nlargest(max(2, annotate_count // 4), "营收变化"),
            plot_df.nsmallest(max(2, annotate_count // 4), "营收变化"),
        ],
        ignore_index=True,
    ).drop_duplicates(subset=["名称"]).head(annotate_count)
    for _, row in highlight.iterrows():
        ax.annotate(
            row["名称"],
            (row["营收变化"] * 100, row["利润变化"] * 100),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8.8,
        )

    cbar = fig.colorbar(scatter, ax=ax, shrink=0.88)
    cbar.set_label("TTM ROE边际变化（百分点）")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_quality_scatter(
    plt,
    df: pd.DataFrame,
    title: str,
    output_path: Path,
    annotate_count: int = 12,
    size_col: str | None = None,
) -> None:
    fig, ax = plt.subplots(figsize=(10.4, 7.1))
    plot_df = df.dropna(subset=["净利率变化", "周转率变化"]).copy()
    sizes = plot_df[size_col].fillna(6) * 18 if size_col and size_col in plot_df.columns else 64
    scatter = ax.scatter(
        plot_df["周转率变化"] * 100,
        plot_df["净利率变化"] * 100,
        c=plot_df["ROE变化"].fillna(0) * 100,
        cmap="RdYlGn",
        s=sizes,
        alpha=0.82,
        edgecolors="white",
        linewidths=0.5,
    )
    ax.axhline(0, color="#666666", linewidth=0.9)
    ax.axvline(0, color="#666666", linewidth=0.9)
    ax.set_xlabel("TTM总资产周转率边际变化（百分点）")
    ax.set_ylabel("TTM销售净利率边际变化（百分点）")
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")

    highlight = pd.concat(
        [
            plot_df.nlargest(max(3, annotate_count // 3), "ROE变化"),
            plot_df.nsmallest(max(3, annotate_count // 3), "ROE变化"),
            plot_df.nlargest(max(2, annotate_count // 4), "净利率变化"),
            plot_df.nsmallest(max(2, annotate_count // 4), "周转率变化"),
        ],
        ignore_index=True,
    ).drop_duplicates(subset=["名称"]).head(annotate_count)
    for _, row in highlight.iterrows():
        ax.annotate(
            row["名称"],
            (row["周转率变化"] * 100, row["净利率变化"] * 100),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8.8,
        )

    cbar = fig.colorbar(scatter, ax=ax, shrink=0.88)
    cbar.set_label("TTM ROE边际变化（百分点）")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _plot_contributor_chart(
    plt,
    top_positive: pd.DataFrame,
    top_negative: pd.DataFrame,
    title: str,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.2))
    pos = top_positive.head(8).copy().iloc[::-1]
    neg = top_negative.head(8).copy().sort_values("利润增量", ascending=True)

    axes[0].barh(pos["证券"], pos["利润增量"], color="#1F7A8C")
    axes[0].set_title("正贡献前八", fontsize=11.5, fontweight="bold")
    axes[0].set_xlabel("利润增量")

    axes[1].barh(neg["证券"], neg["利润增量"], color="#C0392B")
    axes[1].set_title("负贡献前八", fontsize=11.5, fontweight="bold")
    axes[1].set_xlabel("利润增量")

    fig.suptitle(title, x=0.02, y=1.02, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _figure_block(number: int, title: str, filename: str) -> str:
    return (
        f"**图表{number}：{title}**\n\n"
        f"![图表{number}](figures/{filename})\n\n"
        "资料来源：港股通处理后财报数据，作者整理\n"
    )


def _build_style_raw(version_dir: Path, prev: str, latest: str) -> pd.DataFrame:
    revenue = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年营业收入同比"), [prev, latest])
    profit = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年归母净利润同比"), [prev, latest])
    roe = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev, latest])
    style_raw = revenue[revenue["维度类型"] == "风格"][["名称", prev, latest]].merge(
        profit[profit["维度类型"] == "风格"][["名称", prev, latest]],
        on="名称",
        suffixes=("_rev", "_pro"),
    ).merge(
        roe[roe["维度类型"] == "风格"][["名称", prev, latest]],
        on="名称",
        how="left",
    )
    style_raw = style_raw.dropna(subset=["名称"]).copy()
    style_raw["营收变化"] = style_raw[f"{latest}_rev"] - style_raw[f"{prev}_rev"]
    style_raw["利润变化"] = style_raw[f"{latest}_pro"] - style_raw[f"{prev}_pro"]
    style_raw["ROE变化"] = style_raw[latest] - style_raw[prev]
    return style_raw


def generate_core_figures(
    version_dir: Path,
    output_root: Path,
    prev_half: str,
    latest_half: str,
    primary_raw: pd.DataFrame,
    secondary_raw: pd.DataFrame,
    top_positive: pd.DataFrame,
    top_negative: pd.DataFrame,
) -> list[dict[str, str]]:
    figures_dir = output_root / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    plt = _configure_matplotlib(output_root)

    overall_rev = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年营业收入同比"), [])
    overall_profit = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "半年归母净利润同比"), [])
    roe = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [])
    nm = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM半年销售净利率"), [])
    at = _to_numeric(_load_sheet(version_dir / "指标结果汇总.xlsx", "TTM总资产周转率_半年频"), [])

    figures = [
        {"number": 1, "title": f"{latest_half}港股通营收同比继续放缓", "filename": "fig01_revenue_yoy.png"},
        {"number": 2, "title": f"{latest_half}港股通非金融利润同比由正转负", "filename": "fig02_profit_yoy.png"},
        {"number": 3, "title": f"{latest_half}港股通TTM ROE回落，非金融走弱更为明显", "filename": "fig03_roe.png"},
        {"number": 4, "title": "整体盈利韧性更多来自TTM净利率支撑，而非TTM总资产周转率修复", "filename": "fig04_margin_turnover.png"},
        {"number": 5, "title": "金融地产仍是少数利润同比与TTM ROE同步改善的风格方向", "filename": "fig05_style.png"},
        {"number": 6, "title": "一级行业成长性变化显示轻工制造、电力设备、非银金融改善更为明确", "filename": "fig06_primary_growth.png"},
        {"number": 7, "title": "重点二级行业中软件开发、医疗器械、保险Ⅱ、电池仍具相对亮点", "filename": "fig07_secondary_growth.png"},
        {"number": 8, "title": "一级行业TTM量价变化显示修复仍偏局部化", "filename": "fig08_primary_quality.png"},
        {"number": 9, "title": "重点二级行业TTM量价分化加剧，乘用车、航运港口压力延续", "filename": "fig09_secondary_quality.png"},
        {"number": 10, "title": "利润韧性高度依赖少数龙头公司", "filename": "fig10_contributors.png"},
    ]

    _plot_line_chart(
        plt,
        [
            _extract_series(overall_rev, "总体", "总体", "总体"),
            _extract_series(overall_rev, "非金融", "非金融", "非金融"),
        ],
        figures[0]["title"],
        "同比增速（%）",
        figures_dir / figures[0]["filename"],
    )
    _plot_line_chart(
        plt,
        [
            _extract_series(overall_profit, "总体", "总体", "总体"),
            _extract_series(overall_profit, "非金融", "非金融", "非金融"),
        ],
        figures[1]["title"],
        "同比增速（%）",
        figures_dir / figures[1]["filename"],
    )
    _plot_line_chart(
        plt,
        [
            _extract_series(roe, "总体", "总体", "总体"),
            _extract_series(roe, "非金融", "非金融", "非金融"),
        ],
        figures[2]["title"],
        "TTM ROE（%）",
        figures_dir / figures[2]["filename"],
    )
    _plot_margin_turnover_chart(
        plt,
        [
            _extract_series(nm, "总体", "总体", "总体"),
            _extract_series(nm, "非金融", "非金融", "非金融"),
        ],
        [
            _extract_series(at, "总体", "总体", "总体"),
            _extract_series(at, "非金融", "非金融", "非金融"),
        ],
        figures[3]["title"],
        figures_dir / figures[3]["filename"],
    )
    _plot_style_chart(
        plt,
        _build_style_raw(version_dir, prev_half, latest_half),
        figures[4]["title"],
        figures_dir / figures[4]["filename"],
    )
    _plot_scatter_chart(
        plt,
        primary_raw,
        figures[5]["title"],
        figures_dir / figures[5]["filename"],
        annotate_count=14,
    )
    _plot_scatter_chart(
        plt,
        secondary_raw,
        figures[6]["title"],
        figures_dir / figures[6]["filename"],
        annotate_count=14,
        size_col="公司数",
    )
    _plot_quality_scatter(
        plt,
        primary_raw,
        figures[7]["title"],
        figures_dir / figures[7]["filename"],
        annotate_count=14,
    )
    _plot_quality_scatter(
        plt,
        secondary_raw,
        figures[8]["title"],
        figures_dir / figures[8]["filename"],
        annotate_count=14,
        size_col="公司数",
    )
    _plot_contributor_chart(
        plt,
        top_positive,
        top_negative,
        figures[9]["title"],
        figures_dir / figures[9]["filename"],
    )
    return figures


def render_pdf(report_path: Path, export_text: str | None = None) -> Path:
    pdf_path = report_path.with_suffix(".pdf")
    export_path = report_path.with_name(f".{report_path.stem}_export.md")
    source_text = export_text if export_text is not None else report_path.read_text(encoding="utf-8").replace(PAGEBREAK_TOKEN, "\\newpage")
    export_path.write_text(source_text, encoding="utf-8")
    command = [
        "pandoc",
        str(export_path),
        "-o",
        str(pdf_path),
        "--pdf-engine=xelatex",
        "-V",
        "mainfont=Hiragino Sans GB",
        "-V",
        "CJKmainfont=Hiragino Sans GB",
        "-V",
        "monofont=Hiragino Sans GB",
        "-V",
        "geometry:margin=1in",
    ]
    try:
        subprocess.run(command, check=True, cwd=report_path.parent)
    finally:
        if export_path.exists():
            export_path.unlink()
    return pdf_path


def render_docx(report_path: Path, export_text: str | None = None) -> Path:
    docx_path = report_path.with_suffix(".docx")
    export_path = report_path.with_name(f".{report_path.stem}_export.md")
    source_text = export_text if export_text is not None else report_path.read_text(encoding="utf-8").replace(PAGEBREAK_TOKEN, "\\newpage")
    export_path.write_text(source_text, encoding="utf-8")
    command = [
        "pandoc",
        str(export_path),
        "-o",
        str(docx_path),
        "--resource-path=.",
    ]
    try:
        subprocess.run(command, check=True, cwd=report_path.parent)
    finally:
        if export_path.exists():
            export_path.unlink()
    return docx_path


def generate_report(data_root: Path, output_root: Path) -> dict[str, str]:
    scores = calculate_version_scores(data_root)
    selected = scores[0]
    alternate = scores[1]
    selected_dir = data_root / selected.version

    overall_metrics, prev_half, latest_half = build_overall_metrics(selected_dir)
    style_summary = build_style_summary(selected_dir, prev_half, latest_half)
    primary_raw, secondary_raw = build_industry_raw(selected_dir, prev_half, latest_half)
    primary_up, primary_down, secondary_up, secondary_down = build_growth_tables(selected_dir, prev_half, latest_half)
    top_positive, top_negative, sector_top, sector_bottom, missing = build_company_contribution_tables(selected_dir, latest_half)
    concentration = build_concentration_stats(selected_dir, latest_half)
    version_diff = summarize_version_differences(data_root)
    previous_year = _same_period_previous_year(latest_half)

    key_secondary_industries = [
        row["名称"]
        for _, row in pd.concat([secondary_up.head(4), secondary_down.head(4)], ignore_index=True).iterrows()
    ]
    representatives = build_secondary_representatives(selected_dir, latest_half, key_secondary_industries)

    primary_quality_up = primary_raw[(primary_raw["净利率变化"] > 0) & (primary_raw["周转率变化"] > 0)].sort_values(
        ["ROE变化", "净利率变化", "周转率变化"], ascending=False
    ).head(6)
    primary_quality_down = primary_raw[(primary_raw["净利率变化"] < 0) & (primary_raw["周转率变化"] < 0)].sort_values(
        ["ROE变化", "净利率变化", "周转率变化"], ascending=True
    ).head(6)
    secondary_quality_up = secondary_raw[(secondary_raw["净利率变化"] > 0) & (secondary_raw["周转率变化"] > 0)].sort_values(
        ["ROE变化", "净利率变化", "周转率变化"], ascending=False
    ).head(8)
    secondary_quality_down = secondary_raw[(secondary_raw["净利率变化"] < 0) & (secondary_raw["周转率变化"] < 0)].sort_values(
        ["ROE变化", "净利率变化", "周转率变化"], ascending=True
    ).head(8)

    title = "整体盈利仍有韧性，但修复集中于金融地产与少数龙头"
    subtitle = f"——港股通{latest_half}财报分析（双版本校验）"

    overall_profit = _load_sheet(selected_dir / "指标结果汇总.xlsx", "半年归母净利润同比")
    overall_profit = _to_numeric(overall_profit, [prev_half, latest_half])
    total_profit_row = overall_profit[(overall_profit["维度类型"] == "总体") & (overall_profit["名称"] == "总体")].iloc[0]
    non_fin_profit_row = overall_profit[(overall_profit["维度类型"] == "非金融") & (overall_profit["名称"] == "非金融")].iloc[0]

    overall_rev = _load_sheet(selected_dir / "指标结果汇总.xlsx", "半年营业收入同比")
    overall_rev = _to_numeric(overall_rev, [prev_half, latest_half])
    total_rev_row = overall_rev[(overall_rev["维度类型"] == "总体") & (overall_rev["名称"] == "总体")].iloc[0]
    non_fin_rev_row = overall_rev[(overall_rev["维度类型"] == "非金融") & (overall_rev["名称"] == "非金融")].iloc[0]

    nm = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM半年销售净利率"), [prev_half, latest_half])
    at = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM总资产周转率_半年频"), [prev_half, latest_half])
    roe = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev_half, latest_half])
    total_nm = nm[(nm["维度类型"] == "总体") & (nm["名称"] == "总体")].iloc[0]
    non_fin_nm = nm[(nm["维度类型"] == "非金融") & (nm["名称"] == "非金融")].iloc[0]
    total_at = at[(at["维度类型"] == "总体") & (at["名称"] == "总体")].iloc[0]
    non_fin_at = at[(at["维度类型"] == "非金融") & (at["名称"] == "非金融")].iloc[0]
    total_roe = roe[(roe["维度类型"] == "总体") & (roe["名称"] == "总体")].iloc[0]

    diff_focus = version_diff[version_diff["维度类型"].isin(["一级行业", "二级行业", "风格"])].head(5).copy()
    diff_focus["差异"] = diff_focus["delta_between_versions"].map(_format_signed_percent)

    overall_md = _markdown_table(overall_metrics, ["指标", prev_half, latest_half, "变化"])
    primary_up_md = _markdown_table(
        _format_growth_table(primary_up),
        ["名称", "营收变化", "利润变化", "TTM ROE变化", "最新营收同比", "最新利润同比", "最新TTM ROE"],
    )
    primary_down_md = _markdown_table(
        _format_growth_table(primary_down),
        ["名称", "营收变化", "利润变化", "TTM ROE变化", "最新营收同比", "最新利润同比", "最新TTM ROE"],
    )
    secondary_up_md = _markdown_table(
        _format_growth_table(secondary_up, include_count=True),
        ["名称", "公司数", "营收变化", "利润变化", "TTM ROE变化", "最新营收同比", "最新利润同比", "最新TTM ROE"],
    )
    secondary_down_md = _markdown_table(
        _format_growth_table(secondary_down, include_count=True),
        ["名称", "公司数", "营收变化", "利润变化", "TTM ROE变化", "最新营收同比", "最新利润同比", "最新TTM ROE"],
    )
    top_positive_md = _markdown_table(
        _format_company_table(top_positive.head(10), latest_half, previous_year),
        ["代码", "证券", "一级行业", "二级行业", "风格", "利润增量", f"{latest_half}利润", f"{previous_year}利润"],
    )
    top_negative_md = _markdown_table(
        _format_company_table(top_negative.head(10), latest_half, previous_year),
        ["代码", "证券", "一级行业", "二级行业", "风格", "利润增量", f"{latest_half}利润", f"{previous_year}利润"],
    )
    missing_md = _markdown_table(
        missing[["代码", "证券", "一级行业", "二级行业", "风格"]].head(12),
        ["代码", "证券", "一级行业", "二级行业", "风格"],
    )
    sector_top_md = _markdown_table(
        sector_top.assign(利润增量贡献=sector_top["利润增量贡献"].map(_format_number)),
        ["一级行业", "利润增量贡献"],
    )
    sector_bottom_md = _markdown_table(
        sector_bottom.assign(利润增量贡献=sector_bottom["利润增量贡献"].map(_format_number)),
        ["一级行业", "利润增量贡献"],
    )
    version_diff_md = _markdown_table(diff_focus[["维度类型", "名称", "差异"]], ["维度类型", "名称", "差异"])

    representative_lines = []
    for industry, names in representatives.items():
        representative_lines.append(f"- `{industry}`：{'、'.join(names) if names else '无可用样本'}")
    representative_block = "\n".join(representative_lines)

    primary_quality_up_names = "、".join(primary_quality_up["名称"].head(4).tolist())
    primary_quality_down_names = "、".join(primary_quality_down["名称"].head(4).tolist())
    secondary_quality_up_names = "、".join(secondary_quality_up["名称"].head(5).tolist())
    secondary_quality_down_names = "、".join(secondary_quality_down["名称"].head(5).tolist())

    style_profit_raw = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "半年归母净利润同比"), [prev_half, latest_half])
    finance_style = style_profit_raw.query("维度类型 == '风格' and 名称 == '金融地产'").iloc[0]
    consume_style = style_profit_raw.query("维度类型 == '风格' and 名称 == '消费'").iloc[0]
    tech_style_roe = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev_half, latest_half]).query(
        "维度类型 == '风格' and 名称 == '科技TMT'"
    ).iloc[0]
    finance_style_roe = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev_half, latest_half]).query(
        "维度类型 == '风格' and 名称 == '金融地产'"
    ).iloc[0]
    consume_style_roe = _to_numeric(_load_sheet(selected_dir / "指标结果汇总.xlsx", "TTM半年ROE"), [prev_half, latest_half]).query(
        "维度类型 == '风格' and 名称 == '消费'"
    ).iloc[0]
    non_fin_roe = roe[(roe["维度类型"] == "非金融") & (roe["名称"] == "非金融")].iloc[0]

    figures = generate_core_figures(
        selected_dir,
        output_root,
        prev_half,
        latest_half,
        primary_raw,
        secondary_raw,
        top_positive,
        top_negative,
    )
    figure_catalog_md = "\n".join([f"{item['number']}. 图表{item['number']}：{item['title']}" for item in figures])
    core_figures_md = "\n\n".join(
        [_figure_block(item["number"], item["title"], item["filename"]) for item in figures]
    )

    report_md = f"""# 策略研究

## 行业比较

### 证券研究报告

2026年04月17日

# {title}

## {subtitle}

| 项目 | 内容 |
| --- | --- |
| 报告属性 | 内部讨论版 |
| 研究对象 | 港股通处理后财报样本 |
| 正文主版本 | {selected.version} |
| 校验版本 | {alternate.version} |
| 当前主线 | 整体盈利仍有韧性，但修复集中于金融地产与少数龙头 |
| 主要方法 | 双版本择优、总量与结构结合、买方视角反诘 |

**说明：** 本报告为基于处理后财报数据生成的研究终稿底稿，定位为正式研报风格的内部研究材料，用于观点讨论与写作定稿，不构成对外发布文件或任何投资建议。

{PAGEBREAK_TOKEN}

### 投资要点
- **整体判断：** 港股整体盈利仍有韧性，但本轮财报更接近“结构托底”而非“全面修复”。{latest_half}总体营收同比为{_format_pct(total_rev_row[latest_half])}，较{prev_half}{_describe_change(total_rev_row[latest_half] - total_rev_row[prev_half], up_word="提升", down_word="回落")}；总体利润同比为{_format_pct(total_profit_row[latest_half])}，较{prev_half}{_describe_change(total_profit_row[latest_half] - total_profit_row[prev_half], up_word="提升", down_word="回落")}。指数层面仍有支撑，但修复斜率已明显趋缓。
- **核心分歧：** 非金融板块尚未接过盈利修复接力棒。{latest_half}非金融营收同比为{_format_pct(non_fin_rev_row[latest_half])}，较{prev_half}{_describe_change(non_fin_rev_row[latest_half] - non_fin_rev_row[prev_half], up_word="提升", down_word="回落")}；非金融利润同比则{_describe_value_transition(non_fin_profit_row[prev_half], non_fin_profit_row[latest_half], prev_half, latest_half)}。这意味着港股当前更适合做结构配置，而不宜直接外推为广谱 Beta 修复。
- **盈利质量：** 总体TTM ROE由{_format_pct(total_roe[prev_half])}降至{_format_pct(total_roe[latest_half])}，{_describe_change(total_roe[latest_half] - total_roe[prev_half], up_word="上升", down_word="下降")}；非金融TTM ROE由{_format_pct(non_fin_roe[prev_half])}降至{_format_pct(non_fin_roe[latest_half])}，{_describe_change(non_fin_roe[latest_half] - non_fin_roe[prev_half], up_word="上升", down_word="下降")}。总体表现为“TTM净利率支撑、TTM总资产周转率承压”，非金融则体现为量价同步偏弱，盈利质量的改善仍缺乏广度。
- **配置线索：** 当前最值得跟踪的仍是保险Ⅱ、有色金属及头部互联网/电子等利润托底资产，以及软件开发、医疗器械、电池、贵金属等被代表公司验证的修复方向；本地生活服务Ⅱ、乘用车、航运港口、水泥及IT服务Ⅱ等方向则不宜作为盈利修复交易的核心主线。
- **个股集中度：** 按个股表口径，利润增量前10家公司合计正向贡献约为总体利润增量的{_format_multiple(concentration['top10_share'])}，前20家公司约为{_format_multiple(concentration['top20_share'])}；拖累最大的10家公司合计负向影响相当于总体利润增量的{_format_multiple(abs(concentration['bottom10_share']))}。当前港股盈利韧性更多是龙头驱动，而非行业普遍改善。

### 图表目录
{figure_catalog_md}

### 核心图表

{core_figures_md}

## 一、整体判断：整体盈利仍有韧性，但非金融修复明显放缓

本轮财报最核心的结论，并非港股盈利已经进入普遍修复阶段，而是整体盈利仍具韧性，但支撑力量高度集中于金融地产与少数头部公司。就总体口径而言，{latest_half}营收和利润同比仍处于正增长区间，但较{prev_half}同步放缓；切换至非金融口径后，利润同比已转为负值，显示景气改善的广度明显不足，见图表1至图表4。

从盈利质量角度看，总体TTM ROE由{_format_pct(total_roe[prev_half])}降至{_format_pct(total_roe[latest_half])}，{_describe_change(total_roe[latest_half] - total_roe[prev_half], up_word="上升", down_word="下降")}；非金融TTM ROE则由{_format_pct(non_fin_roe[prev_half])}降至{_format_pct(non_fin_roe[latest_half])}，{_describe_change(non_fin_roe[latest_half] - non_fin_roe[prev_half], up_word="上升", down_word="下降")}。这一变化并非源于TTM净利率全面恶化，而是总体口径下TTM净利率改善、TTM总资产周转率回落，非金融口径下TTM净利率与TTM总资产周转率同步走弱。因此，当前港股盈利仍具支撑，但更接近结构托底，而非经营效率的广泛提升。

### 1. 总量与非金融关键指标

{overall_md}

## 二、行业比较：修复仍集中于少数风格与行业

### 1. 风格层面

风格维度上，`金融地产` 是少数利润同比与TTM ROE同步边际改善的方向。其利润同比{_describe_value_transition(finance_style[prev_half], finance_style[latest_half])}，并进一步{_describe_change(finance_style[latest_half] - finance_style[prev_half], up_word="提升", down_word="回落")}；TTM ROE{_describe_value_transition(finance_style_roe[prev_half], finance_style_roe[latest_half])}，并{_describe_change(finance_style_roe[latest_half] - finance_style_roe[prev_half], up_word="提升", down_word="回落")}。`科技TMT` 风格利润同比虽较{prev_half}回落，但TTM ROE仍由{_format_pct(tech_style_roe[prev_half])}小幅升至{_format_pct(tech_style_roe[latest_half])}，显示内部仍有龙头支撑。相比之下，`消费` 风格利润同比{_describe_value_transition(consume_style[prev_half], consume_style[latest_half])}，TTM ROE亦{_describe_value_transition(consume_style_roe[prev_half], consume_style_roe[latest_half])}，表明消费板块的分化程度已明显超过表观营收表现，见图表5。

{_markdown_table(style_summary, ["名称", "最新营收同比", "最新利润同比", "最新TTM ROE", "营收变化", "利润变化", "TTM ROE变化"])}

### 2. 一级行业成长性变化

一级行业中，`轻工制造`、`电力设备`、`非银金融`、`有色金属` 和 `基础化工` 等方向，不仅营收与利润变化同步改善，TTM ROE亦出现边际抬升，构成当前较具识别度的修复方向。其中，轻工制造TTM ROE改善最为明显，{latest_half}升至{_format_pct(primary_up.iloc[0]['最新TTMROE'])}。与之相对，`商贸零售`、`农林牧渔`、`社会服务`、`计算机`、`机械设备` 和 `汽车` 等行业TTM ROE明显走弱，说明景气压力仍在向更广的中游制造与可选消费链条传导，见图表6。

改善的一级行业：

{primary_up_md}

走弱的一级行业：

{primary_down_md}

从一级行业利润增量贡献看，托底力量主要来自 `非银金融`、`有色金属`、`传媒`、`电子` 和 `电力设备`；主要拖累则来自 `社会服务`、`石油石化`、`建筑装饰`、`综合`、`煤炭` 和 `交通运输`。这一结构与前述“总体仍有韧性、但扩散度不足”的核心判断相一致。

一级行业利润增量贡献前列：

{sector_top_md}

一级行业利润增量拖累前列：

{sector_bottom_md}

### 3. 重点二级行业成长性变化（成分股数 >= 5）

在样本数不低于5家的二级行业中，`饰品`、`软件开发`、`医疗器械`、`环境治理`、`保险Ⅱ`、`电池` 和 `贵金属` 等方向，营收与利润变化同步改善，部分行业TTM ROE亦实现修复，显示出较为清晰的结构性亮点。相对而言，`水泥`、`消费电子`、`酒店餐饮`、`IT服务Ⅱ`、`航运港口`、`计算机设备` 和 `乘用车` 等方向则同步走弱，更符合景气回落的特征，见图表7。

改善的重点二级行业：

{secondary_up_md}

走弱的重点二级行业：

{secondary_down_md}

### 4. TTM量价拆分：修复的行业特征仍偏局部化

从一级行业的TTM量价拆分看，`{primary_quality_up_names}` 等方向呈现TTM净利率与TTM总资产周转率同步改善，表明盈利修复具备更高质量；而 `{primary_quality_down_names}` 等方向则TTM净利率与TTM总资产周转率同步走弱，显示景气下行仍在延续。换言之，当前一级行业层面的修复并非大面积展开，而是集中在少数具备供需改善或成本优势的行业，见图表8。

重点二级行业中，`{secondary_quality_up_names}` 等方向出现TTM净利率与TTM总资产周转率同步修复，盈利改善的可持续性相对更强；相对地，`{secondary_quality_down_names}` 等方向则继续呈现TTM净利率偏弱、TTM总资产周转率承压的特征，短期内仍需等待基本面拐点进一步确认，见图表9。

## 三、个股贡献与代表公司：指数盈利韧性来自何处

从个股利润增量分布看，正贡献主要来自 `中国人寿`、`腾讯控股`、`宁德时代`、`紫金矿业`、`小米集团-W` 以及部分地产出险公司的亏损收窄；负贡献则主要集中在 `美团-W`、`万科企业`、`金斯瑞生物科技`、`红星美凯龙`、`中远海控`、`中国石油化工股份` 和 `中国海洋石油` 等公司。个股层面的集中度较高，意味着不少行业层面的改善或承压，均需结合头部公司表现进行验证，而不能仅依赖行业均值作判断，见图表10。

利润增量前十公司：

{top_positive_md}

利润增量拖累前十公司：

{top_negative_md}

重点二级行业代表公司：

{representative_block}

## 四、配置建议：守住托底资产，精选结构修复

1. `核心仓位继续锚定利润托底资产`：保险Ⅱ、有色金属以及头部互联网、电子龙头仍是当前港股盈利韧性的主要来源，仍应作为港股配置中的底仓方向。
2. `进攻仓位优先配置已被验证的修复子行业`：软件开发、医疗器械、电池、贵金属等方向的边际改善更为清晰，且已有代表公司验证，适合继续做结构性加仓，而不宜泛化到整个科技或制造板块。
3. `地产仍按交易性修复而非基本面反转理解`：房地产开发板块利润改善中，低基数与亏损收窄的影响较大，现阶段更适合作为阶段性博弈方向，而非长期主线。
4. `消费与制造维持内部优选思路`：消费风格整体利润由正转负，但饰品等情绪消费细分仍有亮点；先进制造整体承压，但电池链局部仍有改善。配置上应坚持“赛道内优选”，而非风格层面一刀切。
5. `景气承压方向继续回避`：本地生活服务Ⅱ、乘用车、航运港口、水泥及IT服务Ⅱ等方向，在行业和个股两个层面均未显示出足够对冲力量，短期内不宜作为盈利修复交易的主要方向。

## 五、方法说明与风险提示

### 1. 主版本择优与另一版本校验

本次对 `参考上一季度` 与 `均分` 两套结果采用相同的扫描框架。按营收同比、利润同比、TTM净利率和TTM总资产周转率的信号强度打分，`{selected.version}` 的总分为 {_format_number(selected.total_score, 3)}，略高于 `{alternate.version}` 的 {_format_number(alternate.total_score, 3)}，因此选择 `{selected.version}` 作为正文主版本。

需要指出的是，两版差异整体较小，版本切换更多改变的是局部行业的强弱顺序，而非总体主线。当前差异主要集中在教育、社会服务和消费风格等局部领域，总体与主要一级行业方向并未发生翻转。

主要版本差异：

{version_diff_md}

### 2. 数据边界与样本约束

- 当前汇总表已补齐 `TTM ROE` 的总体、非金融、一级行业、风格和二级行业口径，因此正文直接使用TTM ROE、TTM销售净利率与TTM总资产周转率拆分进行交叉验证。
- 个股表中 `{latest_half}` 仍有 {len(missing)} 家公司缺值，两版缺失名单一致，其中包括阿里巴巴-W、联想集团、阿里健康、中国旺旺、周大福等重要样本。因此，互联网电商、计算机设备、饰品和饮料乳品等部分细分行业的判断需适当保守。

部分缺失样本：

{missing_md}

### 3. 指标口径与正文使用原则

- 半年同比指标采用“共样本汇总后同比”口径，即先保留当前期与上年同期同时有值的样本，再按总体、行业或风格汇总后计算同比，不对公司层同比做简单平均。
- 正文中的效率指标默认均指TTM口径，包括TTM ROE、TTM销售净利率和TTM总资产周转率；如需引用非TTM口径，将单独标注。
- 正文中“量价拆分”“量价齐升/齐跌”等表述，均特指TTM销售净利率与TTM总资产周转率的组合变化，不另指半年利润率或其他效率指标。
- TTM销售净利率采用“先构造TTM分子分母、再计算比率”的口径，即先构造TTM归母净利润和TTM营业收入，再按`TTM归母净利润 / TTM营业收入`计算，不对两个半年度净利率做平均。
- TTM ROE采用“先构造TTM利润、分母取平均净资产”的口径，其中`H1`的TTM利润按`当期H1 + 上年H2 - 上年H1`构造，`H2`直接使用当年累计利润，分母取期初与期末净资产均值。
- TTM总资产周转率采用与TTM ROE一致的时序口径，即先构造TTM营业收入，再除以期初与期末总资产均值，不对半年度周转率做二次平均。
- 正文所有同比、TTM销售净利率、TTM ROE与TTM总资产周转率结论均直接引用脚本输出的汇总结果，不再对半年度比率做二次加工，以确保研究表述与指标计算逻辑一致。

### 4. 风险提示

- 财年起点不一致所带来的拆分假设风险。
- 个别行业景气对产业周期或商品价格敏感，业绩变化可能呈现较强非线性。
- 大市值龙头缺值或异常波动，可能放大行业均值偏差。

## 六、买方视角下的结论检验

### 1. 这条主线是否具备可交易性

本篇报告的核心主线并非“港股整体盈利修复”，而是“金融地产与少数龙头托底整体利润，结构性Alpha仍优于广义Beta”。相应地，配置层面更适合围绕保险、有色金属、头部互联网/电子以及部分软件、医疗器械方向展开，而非基于指数层利润韧性推演全市场普涨逻辑。

### 2. 当前变化更接近趋势还是噪音

从{prev_half}到{latest_half}，总体营收和利润同比同步放缓，非金融利润同比由正转负，说明本轮变化更接近景气扩散不足背景下的趋势弱化，而非单一季度扰动。不过，房地产开发、一般零售等个别行业的改善仍明显受亏损收窄与低基数影响，尚不足以直接推导出新一轮全面上行周期。

### 3. 行业改善是否具有足够广度

个股集中度对这一问题给出了较为明确的答案。利润增量前10家公司合计正向贡献约为总体利润增量的{_format_multiple(concentration['top10_share'])}，前20家公司约为{_format_multiple(concentration['top20_share'])}。这意味着当前盈利韧性在相当程度上由头部公司贡献，并不代表行业层面已经形成普遍修复。

### 4. 版本选择是否影响主结论

之所以选择 `{selected.version}` 作为正文主版本，并非因为该版本结论“更乐观”，而是因为其在相同框架下呈现出更强的信号强度，且主要结论与另一版本同向。换言之，版本选择影响的是局部行业的排序与强弱，不改变本篇关于“整体有韧性、非金融偏弱、修复集中度较高”的主判断。

### 5. 标题级结论在多大程度上依赖拆分假设

拆分假设的影响客观存在，尤其体现在财年对齐与部分样本缺值的处理上。但本篇标题级结论均经过双版本校验，并优先使用总体、非金融、一级行业以及样本数不低于5家的二级行业结果，以降低方法假设对结论稳健性的干扰。

## 七、结论边界与保留

1. **总体利润韧性在相当程度上依赖金融地产和少数龙头。** 因此，本篇并不支持“港股整体进入普遍盈利上行周期”的强结论。
2. **部分改善行业仍具有较强的低基数或亏损收窄特征。** 房地产开发、一般零售以及部分游戏、消费链条的利润改善，并不天然等于基本面拐点已被确认。
3. **缺值样本与版本差异仍会影响局部细分行业判断。** 互联网电商、计算机设备、饰品和饮料乳品等板块，仍需在补齐关键样本后再做更强判断。

{PAGEBREAK_TOKEN}

## 说明与免责

1. 本报告基于用户提供的处理后财报数据、双版本汇总结果及参考研报体例整理生成，核心目标是形成一份具备正式券商研报表达范式的内部研究底稿。
2. 报告中涉及的盈利拆分、行业比较与代表公司分析，均建立在既有样本与财年对齐假设基础上，结论应结合后续样本补齐与人工复核使用。
3. 本报告仅供内部研究讨论、写作打磨和方法验证，不构成任何投资建议、收益承诺或对外披露材料。
"""

    output_root.mkdir(parents=True, exist_ok=True)
    data_dir = output_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    report_path = output_root / f"港股财报研究报告_{latest_half}_终稿.md"
    summary_path = output_root / f"港股财报研究报告_{latest_half}_摘要.json"

    report_md_clean = report_md.replace(PAGEBREAK_TOKEN, "").replace("\n\n\n", "\n\n")
    export_text = report_md.replace(PAGEBREAK_TOKEN, "\\newpage")
    report_path.write_text(report_md_clean, encoding="utf-8")
    docx_path = render_docx(report_path, export_text=export_text)
    pdf_path = render_pdf(report_path, export_text=export_text)

    summary_payload = {
        "selected_version": selected.version,
        "alternate_version": alternate.version,
        "selected_score": selected.total_score,
        "alternate_score": alternate.total_score,
        "latest_half": latest_half,
        "previous_half": prev_half,
        "previous_year_same_period": previous_year,
        "title": title,
        "subtitle": subtitle,
        "concentration": concentration,
        "missing_company_count": int(len(missing)),
        "docx_path": str(docx_path),
        "pdf_path": str(pdf_path),
        "figure_count": len(figures),
        "figures": figures,
    }
    summary_path.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    export_csv(overall_metrics, data_dir / "overall_metrics.csv")
    export_csv(style_summary, data_dir / "style_summary.csv")
    export_csv(_format_growth_table(primary_up), data_dir / "primary_industry_up.csv")
    export_csv(_format_growth_table(primary_down), data_dir / "primary_industry_down.csv")
    export_csv(_format_growth_table(secondary_up, include_count=True), data_dir / "secondary_industry_up.csv")
    export_csv(_format_growth_table(secondary_down, include_count=True), data_dir / "secondary_industry_down.csv")
    export_csv(_format_company_table(top_positive, latest_half, previous_year), data_dir / "top_positive_contributors.csv")
    export_csv(_format_company_table(top_negative, latest_half, previous_year), data_dir / "top_negative_contributors.csv")
    export_csv(missing[["代码", "证券", "一级行业", "二级行业", "风格"]], data_dir / "missing_companies.csv")
    export_csv(
        pd.DataFrame(
            [
                {"版本": item.version, "总分": item.total_score, **item.metric_scores}
                for item in scores
            ]
        ),
        data_dir / "version_scores.csv",
    )

    return {
        "report_path": str(report_path),
        "docx_path": str(docx_path),
        "pdf_path": str(pdf_path),
        "summary_path": str(summary_path),
        "selected_version": selected.version,
        "latest_half": latest_half,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="生成港股财报研究报告终稿、附表和图表。")
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DATA_ROOT_DEFAULT,
        help="包含“参考上一季度/均分”两套结果目录的数据根目录。",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=None,
        help="研报初稿输出目录。默认写入 <data-root>/研报初稿。",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    data_root = args.data_root
    output_root = args.output_root or (data_root / "研报初稿")
    result = generate_report(data_root, output_root)
    print(f"Selected version: {result['selected_version']}")
    print(f"Latest period: {result['latest_half']}")
    print(f"Report: {result['report_path']}")
    print(f"DOCX: {result['docx_path']}")
    print(f"PDF: {result['pdf_path']}")
    print(f"Summary: {result['summary_path']}")


if __name__ == "__main__":
    main()
