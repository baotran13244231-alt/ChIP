#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
exec python3 device_maintenance_app.py
