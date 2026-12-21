import unittest
from unittest.mock import patch

from device_maintenance import interactive


class InteractiveTests(unittest.TestCase):
    @patch("device_maintenance.interactive.run_command")
    @patch("device_maintenance.interactive._confirm", return_value=False)
    @patch("device_maintenance.interactive.format_command", return_value="networkctl renew enp1s0")
    def test_network_action_cancel_does_not_run_command(
        self, _format_command: object, _confirm: object, run_command: object
    ) -> None:
        with patch("device_maintenance.interactive.sys.platform", "linux"), patch(
            "device_maintenance.interactive.os.geteuid", return_value=1000
        ):
            result = interactive._apply_network_action("DHCP renewal", ["networkctl", "renew", "enp1s0"])
        self.assertEqual(result, 0)
        run_command.assert_not_called()  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
