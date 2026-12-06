from __future__ import annotations

import platform
import shutil
import subprocess
import glob
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel


ToolCategory = Literal[
    "compilation",
    "building",
    "documentation",
    "runtime_testing",
]


class ToolSpec(NamedTuple):
    name: str
    category: ToolCategory
    command: str
    version_args: tuple[str, ...] = ("--version",)


DEFAULT_CATALOG_PATH = Path(__file__).with_name("tool_catalog.json")


def _load_catalog() -> tuple[tuple[str, ...], tuple[ToolSpec, ...]]:
    catalog_path = Path(
        os.environ.get("BUILDCTRL_TOOL_CATALOG", DEFAULT_CATALOG_PATH)
    )
    with catalog_path.open(encoding="utf-8") as catalog_file:
        catalog = json.load(catalog_file)

    specs = tuple(
        ToolSpec(
            item["name"],
            item["category"],
            item["command"],
            tuple(item.get("version_args", ["--version"])),
        )
        for item in catalog["tools"]
    )
    return tuple(catalog.get("search_roots", ())), specs


class ToolStatus(BaseModel):
    name: str
    command: str
    available: bool
    path: str | None
    version: str | None
    error: str | None


class ToolCategories(BaseModel):
    compilation: list[ToolStatus]
    building: list[ToolStatus]
    documentation: list[ToolStatus]
    runtime_testing: list[ToolStatus]


class ToolSnapshot(BaseModel):
    generated_at: datetime
    hostname: str
    platform: str
    architecture: str
    tools: ToolCategories


def _read_version(spec: ToolSpec, executable: str) -> tuple[str | None, str | None]:
    try:
        result = subprocess.run(
            (executable, *spec.version_args),
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        return None, "Version check timed out"
    except OSError as exc:
        return None, f"Could not run version check: {exc}"

    output = (result.stdout or result.stderr).strip()
    if not output:
        return None, f"Version command exited with status {result.returncode}"

    return output.splitlines()[0], None if result.returncode == 0 else (
        f"Version command exited with status {result.returncode}"
    )


def _search_path(patterns: tuple[str, ...]) -> str:
    paths = list(filter(None, os.environ["PATH"].split(os.pathsep)))
    for pattern in patterns:
        paths.extend(glob.glob(pattern))
    paths.extend(
        filter(
            None,
            os.environ.get("BUILDCTRL_TOOL_SEARCH_PATH", "").split(os.pathsep),
        )
    )
    return os.pathsep.join(dict.fromkeys(paths))


def _inspect_tool(spec: ToolSpec, search_path: str) -> ToolStatus:
    executable = shutil.which(spec.command, path=search_path)
    if executable is None:
        return ToolStatus(
            name=spec.name,
            command=spec.command,
            available=False,
            path=None,
            version=None,
            error="Executable not found in configured search paths",
        )

    version, error = _read_version(spec, executable)
    return ToolStatus(
        name=spec.name,
        command=spec.command,
        available=True,
        path=executable,
        version=version,
        error=error,
    )


def get_tool_snapshot() -> ToolSnapshot:
    search_roots, tool_specs = _load_catalog()
    search_path = _search_path(search_roots)
    statuses = [_inspect_tool(spec, search_path) for spec in tool_specs]
    categories = {
        category: [
            status
            for spec, status in zip(tool_specs, statuses)
            if spec.category == category
        ]
        for category in (
            "compilation",
            "building",
            "documentation",
            "runtime_testing",
        )
    }

    return ToolSnapshot(
        generated_at=datetime.now(timezone.utc),
        hostname=platform.node(),
        platform=platform.platform(),
        architecture=platform.machine(),
        tools=ToolCategories(**categories),
    )
