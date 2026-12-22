from __future__ import annotations

import argparse
import sys

from .cache_ops import clear_target, get_cache_targets
from .network_ops import (
    build_dns_flush_command,
    build_interfaces_command,
    build_renew_command,
    normalized_platform,
    run_command,
)
from .network_status import collect_network_status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="device-maintenance",
        description="Preview-first local network and cache maintenance for Linux and Windows.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("plan", help="explain supported actions and their limits")

    network = commands.add_parser("network", help="inspect interfaces or request a DHCP lease renewal")
    network_commands = network.add_subparsers(dest="network_command", required=True)
    network_commands.add_parser("interfaces", help="show interface names")
    network_commands.add_parser("status", help="show current IP, gateway, and DNS addresses (read-only)")
    renew = network_commands.add_parser("renew", help="preview or request a DHCP lease renewal")
    renew.add_argument("--interface", "-i", help="interface name (required on Linux; optional on Windows)")
    renew.add_argument("--apply", action="store_true", help="execute the renewal command; otherwise preview only")

    dns = commands.add_parser("dns", help="flush the operating system DNS resolver cache")
    dns_commands = dns.add_subparsers(dest="dns_command", required=True)
    flush = dns_commands.add_parser("flush", help="preview or flush the resolver cache")
    flush.add_argument("--apply", action="store_true", help="execute the flush command; otherwise preview only")

    cache = commands.add_parser("cache", help="inspect and clear selected user cache folders")
    cache_commands = cache.add_subparsers(dest="cache_command", required=True)
    clear = cache_commands.add_parser("clear", help="preview or remove contents of allowlisted cache folders")
    clear.add_argument("--apply", action="store_true", help="remove cache contents; otherwise preview only")
    return parser


def print_plan() -> None:
    print("Supported local maintenance actions:")
    print("  - Read current addresses, gateway, and DNS; monitor IP changes in the GUI.")
    print("  - Request a DHCP lease renewal for a named interface. The router may assign the same private IP again.")
    print("  - Run one confirmed network recovery: renew DHCP, then flush the system DNS cache.")
    print("  - Flush the operating system DNS resolver cache.")
    print("  - Clear only the listed per-user cache folders; the cache roots are kept.")
    print("  - Every change previews first and requires --apply.")
    print("This does not change an ISP-assigned public IP. It does not change machine identity or erase logs, browser history, cookies, or credentials.")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "plan":
        print_plan()
        return 0

    try:
        os_name = normalized_platform()
        if args.command == "network":
            if args.network_command == "status":
                adapters = collect_network_status(os_name)
                if not adapters:
                    print("No network adapters were found.")
                for adapter in adapters:
                    print(f"{adapter.name} [{adapter.state}]")
                    print(f"  IPv4: {', '.join(adapter.ipv4) or '-'}")
                    print(f"  IPv6: {', '.join(adapter.ipv6) or '-'}")
                    print(f"  Gateway: {', '.join(adapter.gateways) or '-'}")
                    print(f"  DNS: {', '.join(adapter.dns_servers) or '-'}")
                return 0
            if args.network_command == "interfaces":
                return run_command(build_interfaces_command(os_name), apply=True, label="Interfaces")
            command = build_renew_command(os_name, args.interface)
            return run_command(command, apply=args.apply, label="DHCP renewal")

        if args.command == "dns":
            command = build_dns_flush_command(os_name)
            return run_command(command, apply=args.apply, label="DNS cache flush")

        if args.command == "cache":
            targets = get_cache_targets()
            successful = True
            for target in targets:
                if not clear_target(target, apply=args.apply):
                    successful = False
            return 0 if successful else 1
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    return 2
