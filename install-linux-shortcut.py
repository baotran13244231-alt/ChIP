from __future__ import annotations

import os
from pathlib import Path


def quote_exec_argument(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace(chr(96), "\\" + chr(96))
        .replace("%", "%%")
    )
    return f'"{escaped}"'


def main() -> int:
    repo_root = Path(__file__).resolve().parent
    launcher = repo_root / "launch-linux.sh"
    if not launcher.is_file():
        print(f"Launcher not found: {launcher}")
        return 1
    launcher.chmod(launcher.stat().st_mode | 0o111)

    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    applications = data_home / "applications"
    applications.mkdir(parents=True, exist_ok=True)
    desktop_file = applications / "device-maintenance.desktop"
    desktop_file.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Version=1.0",
                "Name=Device Maintenance",
                "Comment=Preview and run local network and cache maintenance",
                f"Exec={quote_exec_argument(str(launcher))}",
                "Terminal=false",
                "Categories=Utility;System;",
                "",
            ]
        ),
        encoding="utf-8",
    )
    desktop_file.chmod(0o755)
    print(f"Installed launcher: {desktop_file}")
    print("Open Device Maintenance from your desktop app menu.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
