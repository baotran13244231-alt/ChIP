#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"

python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' || { printf 'Python 3.10 or newer is required.\n' >&2; exit 1; }
python3 -c 'import tkinter' 2>/dev/null || { printf 'Tkinter is required. Install your distribution package (often python3-tk), then retry.\n' >&2; exit 1; }

build_venv="$PWD/.build-venv"
build_dir="$PWD/build/linux"
dist_dir="$PWD/dist/linux"
mkdir -p "$build_dir" "$dist_dir"
python3 -m venv "$build_venv"
"$build_venv/bin/python" -m pip install --upgrade pip pyinstaller
"$build_venv/bin/python" -m PyInstaller --noconfirm --clean --onefile --windowed --name DeviceMaintenance --workpath "$build_dir" --distpath "$dist_dir" --specpath "$build_dir" device_maintenance_app.py
printf 'Built %s\n' "$dist_dir/DeviceMaintenance"
