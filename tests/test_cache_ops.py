import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from device_maintenance.cache_ops import CacheTarget, clear_target, get_cache_targets


class CacheOpsTests(unittest.TestCase):
    def test_linux_target_is_scoped_to_user_cache(self) -> None:
        targets = get_cache_targets(platform_name="linux", home=Path("/home/alex"))
        self.assertEqual([(target.key, target.path) for target in targets], [("user-cache", Path("/home/alex/.cache"))])

    def test_windows_targets_are_under_local_app_data(self) -> None:
        local_app_data = Path(tempfile.gettempdir()) / "Local"
        targets = get_cache_targets(platform_name="win32", environ={"LOCALAPPDATA": str(local_app_data)})
        self.assertEqual([target.path for target in targets], [
            local_app_data / "D3DSCache",
        ])

    def test_preview_leaves_cache_contents_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "cache"
            root.mkdir()
            item = root / "entry"
            item.write_text("keep me during preview", encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertTrue(clear_target(CacheTarget("test", root, "test cache"), apply=False))
            self.assertEqual(item.read_text(encoding="utf-8"), "keep me during preview")
            self.assertIn("PREVIEW test", output.getvalue())

    def test_apply_removes_contents_but_keeps_cache_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "cache"
            root.mkdir()
            (root / "nested").mkdir()
            (root / "nested" / "entry").write_text("remove me", encoding="utf-8")
            self.assertTrue(clear_target(CacheTarget("test", root, "test cache"), apply=True))
            self.assertTrue(root.is_dir())
            self.assertEqual(list(root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
