from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .network_ops import normalized_platform


@dataclass(frozen=True)
class NetworkAdapter:
    name: str
    state: str
    ipv4: tuple[str, ...] = ()
    ipv6: tuple[str, ...] = ()
    gateways: tuple[str, ...] = ()
    dns_servers: tuple[str, ...] = ()


def _strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,) if value else ()
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value if item)
    return (str(value),) if value else ()


def parse_windows_network_status(json_utf8_base64: str) -> tuple[NetworkAdapter, ...]:
    try:
        decoded = base64.b64decode(json_utf8_base64, validate=True).decode("utf-8")
        rows = json.loads(decoded)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Windows returned an invalid network status response.") from error
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        raise ValueError("Windows returned an unexpected network status response.")
    adapters = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        adapters.append(
            NetworkAdapter(
                name=str(row["name"]),
                state=str(row.get("state") or "Unknown"),
                ipv4=_strings(row.get("ipv4")),
                ipv6=_strings(row.get("ipv6")),
                gateways=_strings(row.get("gateways")),
                dns_servers=_strings(row.get("dns")),
            )
        )
    return tuple(sorted(adapters, key=lambda adapter: adapter.name.casefold()))


def parse_linux_network_status(
    addresses_json: str,
    routes_json: str,
    resolv_conf: str,
    dns_by_interface: dict[str, tuple[str, ...]] | None = None,
) -> tuple[NetworkAdapter, ...]:
    try:
        addresses = json.loads(addresses_json)
        routes = json.loads(routes_json)
    except json.JSONDecodeError as error:
        raise ValueError("iproute2 returned invalid JSON network status.") from error
    if not isinstance(addresses, list) or not isinstance(routes, list):
        raise ValueError("iproute2 returned an unexpected network status response.")

    gateways: dict[str, list[str]] = {}
    default_devices: set[str] = set()
    for route in routes:
        if not isinstance(route, dict):
            continue
        device = route.get("dev")
        gateway = route.get("gateway")
        if device and route.get("dst") in (None, "default"):
            default_devices.add(str(device))
        if device and gateway:
            gateways.setdefault(str(device), []).append(str(gateway))

    dns_servers: list[str] = []
    for line in resolv_conf.splitlines():
        match = re.match(r"^\s*nameserver\s+(\S+)", line, re.IGNORECASE)
        if match:
            dns_servers.append(match.group(1))

    adapters: list[NetworkAdapter] = []
    for entry in addresses:
        if not isinstance(entry, dict) or not entry.get("ifname"):
            continue
        name = str(entry["ifname"])
        ip_info = entry.get("addr_info") or []
        v4: list[str] = []
        v6: list[str] = []
        for info in ip_info:
            if not isinstance(info, dict) or not info.get("local"):
                continue
            address = str(info["local"])
            if info.get("family") == "inet":
                v4.append(address)
            elif info.get("family") == "inet6":
                v6.append(address)
        adapters.append(
            NetworkAdapter(
                name=name,
                state=str(entry.get("operstate") or "Unknown"),
                ipv4=tuple(v4),
                ipv6=tuple(v6),
                gateways=tuple(gateways.get(name, ())),
                dns_servers=(dns_by_interface or {}).get(name)
                or ((dns_by_interface or {}).get("") if name in default_devices else ())
                or (tuple(dns_servers) if name in default_devices else ()),
            )
        )
    return tuple(sorted(adapters, key=lambda adapter: adapter.name.casefold()))


def parse_resolvectl_dns(output: str) -> dict[str, tuple[str, ...]]:
    result: dict[str, list[str]] = {}
    current = ""
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.casefold().startswith("global:"):
            current = ""
            values = line.split(":", 1)[1].split()
            if values:
                result.setdefault(current, []).extend(values)
            continue
        link_match = re.match(r"^Link\s+\d+\s+\(([^)]+)\)", line)
        if link_match:
            current = link_match.group(1)
            values = line.split(":", 1)[1].split() if ":" in line else []
            if values:
                result.setdefault(current, []).extend(values)
            continue
        if line.casefold().startswith("dns servers:"):
            values = line.split(":", 1)[1].split()
            if values:
                result.setdefault(current, []).extend(values)
    return {name: tuple(dict.fromkeys(values)) for name, values in result.items()}


def build_status_command(platform_name: str | None = None) -> list[str]:
    os_name = normalized_platform(platform_name)
    if os_name == "windows":
        script = r"""
$ErrorActionPreference = 'Stop'
$states = @{}
Get-NetAdapter -IncludeHidden | ForEach-Object { $states[[string]$_.ifIndex] = [string]$_.Status }
$rows = @(Get-NetIPConfiguration -All | ForEach-Object {
  $index = [string]$_.InterfaceIndex
  [pscustomobject]@{
    name = [string]$_.InterfaceAlias
    state = if ($states.ContainsKey($index)) { $states[$index] } else { 'Unknown' }
    ipv4 = @($_.IPv4Address | ForEach-Object { [string]$_.IPAddress })
    ipv6 = @($_.IPv6Address | ForEach-Object { [string]$_.IPAddress })
    gateways = @(($_.IPv4DefaultGateway + $_.IPv6DefaultGateway) | ForEach-Object { [string]$_.NextHop })
    dns = @($_.DNSServer.ServerAddresses | ForEach-Object { [string]$_ })
  }
})
$json = ConvertTo-Json -InputObject $rows -Depth 4 -Compress
[Console]::Write([Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($json)))
"""
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]

    ip = shutil.which("ip")
    if not ip:
        raise FileNotFoundError("iproute2 was not found; network status is unavailable.")
    return [ip, "-j", "address", "show"]


def collect_network_status(platform_name: str | None = None) -> tuple[NetworkAdapter, ...]:
    os_name = normalized_platform(platform_name)
    command = build_status_command(os_name)
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=15)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() if error.stderr else str(error)
        raise RuntimeError(f"Could not read network status: {detail}") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Reading network status timed out.") from error
    except OSError as error:
        raise RuntimeError(f"Could not read network status: {error}") from error

    if os_name == "windows":
        return parse_windows_network_status(result.stdout.strip())

    ip = command[0]
    try:
        routes = subprocess.run(
            [ip, "-j", "route", "show", "default"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        routes_v6 = subprocess.run(
            [ip, "-j", "-6", "route", "show", "default"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        resolv_conf = Path("/etc/resolv.conf").read_text(encoding="utf-8", errors="replace")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        raise RuntimeError(f"Could not read gateway/DNS status: {error}") from error
    try:
        all_routes = json.loads(routes.stdout) + json.loads(routes_v6.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("iproute2 returned invalid JSON routing status.") from error
    dns_by_interface: dict[str, tuple[str, ...]] = {}
    resolver = shutil.which("resolvectl")
    if resolver:
        try:
            resolver_result = subprocess.run(
                [resolver, "dns"], check=False, capture_output=True, text=True, timeout=15
            )
            if resolver_result.returncode == 0:
                parsed_dns = parse_resolvectl_dns(resolver_result.stdout)
                dns_by_interface = parsed_dns
        except (OSError, subprocess.TimeoutExpired):
            pass
    return parse_linux_network_status(result.stdout, json.dumps(all_routes), resolv_conf, dns_by_interface)
