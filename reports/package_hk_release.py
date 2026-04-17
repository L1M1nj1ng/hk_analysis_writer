from __future__ import annotations

import argparse
import shutil
from pathlib import Path


DATA_ROOT_DEFAULT = Path("/Users/administrator/Documents/博士后/研究所/20260414")
SOURCE_DIR = DATA_ROOT_DEFAULT / "研报初稿"
TARGET_DIR = DATA_ROOT_DEFAULT / "研报发布版"


def latest_report_stem(source_dir: Path) -> str:
    candidates = sorted(source_dir.glob("*_终稿.md"))
    if not candidates:
        raise FileNotFoundError(f"No final markdown report found in {source_dir}")
    return candidates[-1].stem


def write_manifest(target_dir: Path, stem: str) -> Path:
    manifest_path = target_dir / "文件说明.md"
    manifest = f"""# 文件说明

本目录为港股财报研究报告的发布版交付包，仅保留终稿、核心图表、数据附表与验收结果。

## 目录内容

- `{stem}.md`：终稿 Markdown 版本
- `{stem}.docx`：可编辑 Word 版本
- `{stem}.pdf`：可分享 PDF 版本
- `figures/`：10 张核心图表
- `data/`：正文对应附表数据
- `验收/`：验收报告与问题清单

## 使用说明

- 对外或内部传阅优先使用 PDF
- 需要人工修改时使用 DOCX
- 需要追溯图表或附表口径时查看 `figures/` 与 `data/`
- 需要确认当前版本状态时查看 `验收/`

## 说明

- 原始工作目录仍保留在 `研报初稿/`
- 本目录为整理后的发布版，不包含初稿与缓存文件
"""
    manifest_path.write_text(manifest, encoding="utf-8")
    return manifest_path


def copy_release(source_dir: Path, target_dir: Path) -> dict[str, str]:
    stem = latest_report_stem(source_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    for suffix in [".md", ".docx", ".pdf"]:
        src = source_dir / f"{stem}{suffix}"
        if src.exists():
            shutil.copy2(src, target_dir / src.name)

    summary_candidates = sorted(source_dir.glob("*_摘要.json"))
    if summary_candidates:
        shutil.copy2(summary_candidates[-1], target_dir / summary_candidates[-1].name)

    for folder_name in ["figures", "data", "验收"]:
        src_dir = source_dir / folder_name
        if src_dir.exists():
            shutil.copytree(src_dir, target_dir / folder_name, dirs_exist_ok=True)

    manifest_path = write_manifest(target_dir, stem)
    return {
        "target_dir": str(target_dir),
        "manifest_path": str(manifest_path),
        "report_stem": stem,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="将研报初稿目录整理为发布版交付包。")
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=SOURCE_DIR,
        help="研报初稿目录，默认使用当前数据根目录下的“研报初稿”。",
    )
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=TARGET_DIR,
        help="研报发布版输出目录，默认使用当前数据根目录下的“研报发布版”。",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    result = copy_release(args.source_dir, args.target_dir)
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
