from __future__ import annotations

import os
import sys

from .cache_ops import clear_target, get_cache_targets
from .cli import print_plan
from .network_ops import (
    build_dns_flush_command,
    build_interfaces_command,
    build_renew_command,
    format_command,
    normalized_platform,
    run_command,
)


def _confirm(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N]: ").strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def _apply_network_action(label: str, command: list[str]) -> int:
    if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() != 0:
        command = ["sudo", *command]

    print(f"PREVIEW {label}: {format_command(command)}")
    if not _confirm("Run this command now?"):
        print("Cancelled.")
        return 0
    return run_command(command, apply=True, label=label)


def _renew_network(os_name: str) -> int:
    if os_name == "linux":
        interface = input("Interface name (for example enp1s0): ").strip()
        if not interface:
            print("An interface name is required on Linux.")
            return 2
    else:
        interface = input("Windows adapter name (blank means all adapters): ").strip() or None

    try:
        command = build_renew_command(os_name, interface)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}")
        return 2
    return _apply_network_action("DHCP renewal", command)


def _flush_dns(os_name: str) -> int:
    try:
        command = build_dns_flush_command(os_name)
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}")
        return 2
    return _apply_network_action("DNS cache flush", command)


def _clear_cache() -> int:
    try:
        targets = get_cache_targets()
    except (RuntimeError, ValueError) as error:
        print(f"ERROR: {error}")
        return 2

    for target in targets:
        if not clear_target(target, apply=False):
            return 1
    if not _confirm("Remove the previewed cache contents?"):
        print("Cancelled.")
        return 0

    successful = True
    for target in targets:
        if not clear_target(target, apply=True):
            successful = False
    return 0 if successful else 1


def main() -> int:
    try:
        os_name = normalized_platform()
    except RuntimeError as error:
        print(f"ERROR: {error}")
        return 2

    print("Device Maintenance - local network and cache tools")
    if os_name == "linux":
        print("Network actions use sudo when needed; cache cleanup stays under your user account.")
    else:
        print("If a network action is denied, close this window and run the launcher as Administrator.")

    while True:
        print("\n1) Show network interfaces")
        print("2) Renew a DHCP lease")
        print("3) Flush DNS cache")
        print("4) Clear selected user caches")
        print("5) Show action limits")
        print("0) Exit")
        try:
            choice = input("Choose an action: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

        if choice == "0":
            return 0
        if choice == "1":
            run_command(build_interfaces_command(os_name), apply=True, label="Interfaces")
        elif choice == "2":
            _renew_network(os_name)
        elif choice == "3":
            _flush_dns(os_name)
        elif choice == "4":
            _clear_cache()
        elif choice == "5":
            print_plan()
        else:
            print("Choose one of the listed numbers.")


if __name__ == "__main__":
    raise SystemExit(main())
