from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path


def _strip_comment_keys(value):
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if isinstance(key, str) and key.startswith("_"):
                continue
            cleaned[key] = _strip_comment_keys(item)
        return cleaned
    if isinstance(value, list):
        return [_strip_comment_keys(item) for item in value]
    return value


def load_project_config(config_path: str | Path) -> dict:
    path = Path(config_path)
    with path.open("r", encoding="utf-8") as handle:
        config = _strip_comment_keys(json.load(handle))
    config["__config_dir"] = str(path.resolve().parent)
    return config


def _deep_merge(base: dict, override: dict) -> dict:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _resolve_base_path(config: dict) -> Path:
    globals_config = config.get("globals", {})
    config_dir = Path(config.get("__config_dir", "."))
    output_root = globals_config.get("output_root")
    if output_root:
        output_root_path = Path(output_root).expanduser()
        if not output_root_path.is_absolute():
            output_root_path = (config_dir / output_root_path).resolve()
        return output_root_path
    return config_dir


def _resolve_relative_paths(config: dict, task_options: dict) -> dict:
    resolved = deepcopy(task_options)
    base_path = _resolve_base_path(config)

    for key, value in list(task_options.items()):
        if not key.endswith("_relative") or value in (None, ""):
            continue
        resolved_key = key.removesuffix("_relative")
        if resolved_key in resolved and resolved[resolved_key] not in (None, ""):
            continue
        resolved[resolved_key] = str((base_path / str(value)).resolve())

    return resolved


def _inject_shared_inputs(config: dict, task_options: dict) -> dict:
    resolved = deepcopy(task_options)
    stock_section = config.get("stock", {})
    stock_input = stock_section.get("input_stock")

    if stock_input not in (None, ""):
        if resolved.get("input_stock") in (None, ""):
            resolved["input_stock"] = stock_input
        if resolved.get("input_workbook") in (None, ""):
            resolved["input_workbook"] = stock_input

    return resolved


def resolve_task_config(config: dict, section_name: str, task_name: str | None = None) -> tuple[str, dict]:
    if section_name not in config:
        raise ValueError(f"配置中缺少 section: {section_name}")

    section = config[section_name]
    if not isinstance(section, dict):
        raise ValueError(f"配置 section 必须是对象: {section_name}")

    tasks = section.get("tasks")
    if not isinstance(tasks, dict) or not tasks:
        raise ValueError(f"配置 section 缺少 tasks: {section_name}")

    if task_name is None:
        if len(tasks) == 1:
            task_name = next(iter(tasks))
        else:
            raise ValueError(f"{section_name} 包含多个任务，请显式指定 task")

    if task_name not in tasks:
        raise ValueError(f"{section_name} 中不存在任务: {task_name}")

    defaults = {key: value for key, value in section.items() if key != "tasks"}
    task_config = tasks[task_name]
    if not isinstance(task_config, dict):
        raise ValueError(f"{section_name}.{task_name} 必须是对象")

    merged = _deep_merge(defaults, task_config)
    merged = _inject_shared_inputs(config, merged)
    return task_name, _resolve_relative_paths(config, merged)


def iter_section_tasks(config: dict, section_name: str) -> list[tuple[str, dict]]:
    if section_name not in config:
        return []

    section = config[section_name]
    if not isinstance(section, dict):
        return []

    tasks = section.get("tasks")
    if not isinstance(tasks, dict):
        return []

    defaults = {key: value for key, value in section.items() if key != "tasks"}
    resolved_tasks = []
    for task_name, task_config in tasks.items():
        if not isinstance(task_config, dict):
            continue
        merged = _deep_merge(defaults, task_config)
        merged = _inject_shared_inputs(config, merged)
        resolved_tasks.append((task_name, _resolve_relative_paths(config, merged)))
    return resolved_tasks


def ensure_parent_dir(path: str | Path) -> None:
    Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
