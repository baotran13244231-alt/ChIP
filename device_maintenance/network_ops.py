from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from collections.abc import Sequence


def normalized_platform(platform_name: str | None = None) -> str:
    name = (platform_name or sys.platform).lower()
    if name.startswith("win"):
        return "windows"
    if name.startswith("linux"):
        return "linux"
    raise RuntimeError(f"Unsupported operating system: {name}. Use Linux or Windows.")


def build_renew_command(platform_name: str, interface: str | None = None) -> list[str]:
    os_name = normalized_platform(platform_name)
    if os_name == "windows":
        command = ["ipconfig", "/renew"]
        if interface:
            command.append(interface)
        return command

    if not interface:
        raise ValueError("Linux requires --interface so the DHCP lease target is explicit.")
    networkctl = shutil.which("networkctl")
    if not networkctl:
        raise FileNotFoundError("networkctl was not found; DHCP renewal through systemd-networkd is unavailable.")
    return [networkctl, "renew", interface]


def build_dns_flush_command(platform_name: str) -> list[str]:
    os_name = normalized_platform(platform_name)
    if os_name == "windows":
        return ["ipconfig", "/flushdns"]

    for resolver_tool in ("resolvectl", "systemd-resolve"):
        executable = shutil.which(resolver_tool)
        if executable:
            return [executable, "--flush-caches"]
    raise FileNotFoundError("Neither resolvectl nor systemd-resolve was found; this Linux system has no supported resolver command.")


def build_interfaces_command(platform_name: str) -> list[str]:
    os_name = normalized_platform(platform_name)
    if os_name == "windows":
        return ["netsh", "interface", "show", "interface"]
    return ["ip", "-brief", "link", "show"]


def build_repair_command(platform_name: str, interface: str | None) -> list[str]:
    """Build one confirmed command to renew DHCP, then flush the local DNS cache."""
    if not interface:
        raise ValueError("Choose a network interface before running network recovery.")
    os_name = normalized_platform(platform_name)
    if os_name == "windows" and any(char in interface for char in "*?\r\n\x00"):
        raise ValueError("Use an exact Windows adapter name without wildcards or control characters.")
    renew = build_renew_command(os_name, interface)
    flush = build_dns_flush_command(os_name)
    if os_name == "linux":
        import shlex

        sequence = " && ".join(shlex.join(command) for command in (renew, flush))
        return ["sh", "-c", sequence]

    import base64
    import json

    adapter_json = json.dumps(interface, ensure_ascii=True).replace("'", "''")
    script = (
        f"$adapter = ConvertFrom-Json -InputObject '{adapter_json}'; "
        '& "$env:SystemRoot\\System32\\ipconfig.exe" /renew $adapter; '
        'if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; '
        '& "$env:SystemRoot\\System32\\ipconfig.exe" /flushdns; exit $LASTEXITCODE'
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]


def format_command(command: Sequence[str]) -> str:
    if platform.system().lower().startswith("win"):
        return subprocess.list2cmdline(list(command))
    import shlex

    return shlex.join(command)


def run_command(command: Sequence[str], apply: bool, label: str) -> int:
    print(f"{label}: {format_command(command)}")
    if not apply:
        print("PREVIEW only. Add --apply to run this command.")
        return 0

    try:
        result = subprocess.run(list(command), check=False)
    except OSError as error:
        print(f"ERROR: {error}")
        return 1
    if result.returncode != 0:
        print(f"ERROR: command exited with status {result.returncode}. Run with the required administrator/root privileges.")
    return result.returncode
