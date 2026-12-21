from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable


@dataclass(frozen=True)
class CacheTarget:
    key: str
    path: Path
    description: str


def get_cache_targets(
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
    home: Path | None = None,
) -> list[CacheTarget]:
    """Return the small, explicit set of user cache paths supported by this tool."""
    platform_name = platform_name or sys.platform
    environ = os.environ if environ is None else environ

    if platform_name.startswith("win"):
        local_app_data = environ.get("LOCALAPPDATA")
        if not local_app_data:
            raise RuntimeError("LOCALAPPDATA is not set; cannot locate Windows user caches.")

        base = Path(local_app_data)
        if not base.is_absolute():
            raise RuntimeError("LOCALAPPDATA must be an absolute path.")
        return [
            CacheTarget("direct3d", base / "D3DSCache", "Windows Direct3D shader cache"),
        ]

    if platform_name.startswith("linux"):
        user_home = Path.home() if home is None else home
        return [CacheTarget("user-cache", user_home / ".cache", "Linux per-user application cache")]

    raise RuntimeError(f"Unsupported operating system: {platform_name}. Use Linux or Windows.")


def _is_linklike(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", None)
    return path.is_symlink() or (callable(is_junction) and is_junction())


def clear_target(target: CacheTarget, apply: bool, output: Callable[[str], None] = print) -> bool:
    """Preview or remove the immediate contents of one allowlisted cache directory.

    The root directory itself is retained. Links and mount points are skipped so
    cleanup does not follow a cache entry into unrelated user data.
    """
    path = target.path
    if _is_linklike(path):
        output(f"SKIP {target.key}: cache path is a link: {path}")
        return True
    if not path.exists():
        output(f"SKIP {target.key}: path does not exist: {path}")
        return True
    if not path.is_dir():
        output(f"SKIP {target.key}: path is not a directory: {path}")
        return True

    try:
        children = list(path.iterdir())
    except OSError as error:
        output(f"ERROR {target.key}: cannot inspect {path}: {error}")
        return False

    if not apply:
        output(f"PREVIEW {target.key}: would remove {len(children)} top-level item(s) under {path}")
        return True

    failures = 0
    removed = 0
    for child in children:
        try:
            if _is_linklike(child):
                child.unlink()
            elif child.is_dir():
                if os.path.ismount(child):
                    output(f"SKIP {target.key}: mount point: {child}")
                    continue
                shutil.rmtree(child)
            else:
                child.unlink()
            removed += 1
        except OSError as error:
            failures += 1
            output(f"ERROR {target.key}: could not remove {child}: {error}")

    if failures:
        output(f"DONE {target.key}: cleanup finished with {failures} error(s)")
        return False
    output(f"DONE {target.key}: removed {removed} top-level item(s); kept {path}")
    return True
