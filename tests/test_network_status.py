import base64
import json
import unittest
from unittest.mock import patch

from device_maintenance.network_ops import build_repair_command
from device_maintenance.network_status import (
    parse_linux_network_status,
    parse_resolvectl_dns,
    parse_windows_network_status,
)


class NetworkStatusTests(unittest.TestCase):
    def test_linux_status_parser_keeps_addresses_gateways_and_dns(self) -> None:
        adapters = parse_linux_network_status(
            json.dumps([
                {"ifname": "wlan0", "operstate": "UP", "addr_info": [
                    {"family": "inet", "local": "192.168.1.9"},
                    {"family": "inet6", "local": "fe80::1"},
                ]},
            ]),
            json.dumps([{"dst": "default", "gateway": "192.168.1.1", "dev": "wlan0"}]),
            "nameserver 1.1.1.1\n",
        )
        self.assertEqual(adapters[0].name, "wlan0")
        self.assertEqual(adapters[0].ipv4, ("192.168.1.9",))
        self.assertEqual(adapters[0].gateways, ("192.168.1.1",))
        self.assertEqual(adapters[0].dns_servers, ("1.1.1.1",))

    def test_windows_status_parser_accepts_single_json_object(self) -> None:
        payload = base64.b64encode(json.dumps({
            "name": "Wi-Fi", "state": "Up", "ipv4": ["10.0.0.4"],
            "ipv6": [], "gateways": ["10.0.0.1"], "dns": ["1.1.1.1"],
        }).encode()).decode()
        adapters = parse_windows_network_status(payload)
        self.assertEqual(adapters[0].name, "Wi-Fi")
        self.assertEqual(adapters[0].gateways, ("10.0.0.1",))

    def test_linux_status_falls_back_to_dns_on_default_route_only(self) -> None:
        adapters = parse_linux_network_status(
            json.dumps([
                {"ifname": "eth0", "operstate": "UP", "addr_info": []},
                {"ifname": "tun0", "operstate": "UP", "addr_info": []},
            ]),
            json.dumps([{"dst": "default", "gateway": "192.168.1.1", "dev": "eth0"}]),
            "nameserver 127.0.0.53\n",
        )
        self.assertEqual(adapters[0].dns_servers, ("127.0.0.53",))
        self.assertEqual(adapters[1].dns_servers, ())

    def test_resolvectl_parser_keeps_per_link_dns(self) -> None:
        parsed = parse_resolvectl_dns(
            "Global: 1.1.1.1\n"
            "Link 2 (eth0): 192.168.1.1 8.8.8.8\n"
        )
        self.assertEqual(parsed[""], ("1.1.1.1",))
        self.assertEqual(parsed["eth0"], ("192.168.1.1", "8.8.8.8"))

    def test_linux_status_prefers_per_link_dns(self) -> None:
        adapters = parse_linux_network_status(
            json.dumps([{"ifname": "eth0", "operstate": "UP", "addr_info": []}]),
            json.dumps([{"dst": "default", "gateway": "192.168.1.1", "dev": "eth0"}]),
            "nameserver 127.0.0.53\n",
            {"": ("1.1.1.1",), "eth0": ("192.168.1.1",)},
        )
        self.assertEqual(adapters[0].dns_servers, ("192.168.1.1",))

    @patch("device_maintenance.network_ops.shutil.which", side_effect=lambda name: "/usr/bin/networkctl" if name == "networkctl" else "/usr/bin/resolvectl")
    def test_repair_command_has_both_steps(self, _which: object) -> None:
        command = build_repair_command("linux", "enp1s0")
        self.assertEqual(command[:2], ["sh", "-c"])
        self.assertIn("networkctl renew enp1s0", command[2])
        self.assertIn("resolvectl --flush-caches", command[2])

    def test_windows_repair_rejects_wildcard_adapter(self) -> None:
        with self.assertRaises(ValueError):
            build_repair_command("windows", "Wi-*")


if __name__ == "__main__":
    unittest.main()
