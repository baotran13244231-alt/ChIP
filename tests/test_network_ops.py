import unittest
from unittest.mock import patch

from device_maintenance.network_ops import (
    build_dns_flush_command,
    build_interfaces_command,
    build_renew_command,
)


class NetworkOpsTests(unittest.TestCase):
    def test_windows_dhcp_renew_can_target_one_adapter(self) -> None:
        self.assertEqual(build_renew_command("win32", "Wi-Fi"), ["ipconfig", "/renew", "Wi-Fi"])

    def test_linux_dhcp_renew_requires_an_explicit_interface(self) -> None:
        with self.assertRaises(ValueError):
            build_renew_command("linux")

    @patch("device_maintenance.network_ops.shutil.which", return_value="/usr/bin/networkctl")
    def test_linux_dhcp_renew_uses_networkd(self, _which: object) -> None:
        self.assertEqual(build_renew_command("linux", "enp1s0"), ["/usr/bin/networkctl", "renew", "enp1s0"])

    def test_dns_flush_commands_are_platform_specific(self) -> None:
        self.assertEqual(build_dns_flush_command("windows"), ["ipconfig", "/flushdns"])
        with patch("device_maintenance.network_ops.shutil.which", return_value="/usr/bin/resolvectl"):
            self.assertEqual(build_dns_flush_command("linux"), ["/usr/bin/resolvectl", "--flush-caches"])

    def test_interfaces_commands_are_read_only_listing_commands(self) -> None:
        self.assertEqual(build_interfaces_command("windows"), ["netsh", "interface", "show", "interface"])
        self.assertEqual(build_interfaces_command("linux"), ["ip", "-brief", "link", "show"])


if __name__ == "__main__":
    unittest.main()
