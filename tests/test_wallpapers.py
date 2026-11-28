import unittest

from render import needs_jinja, render_sls
from sandbox import Root, needs_bwrap

CONFIG = {"imagefolder": "/srv/share/pics/", "wallpapers": True,
          "loginimage": "login.jpg", "standbyimage": "standby.jpg", "shutdownimage": "shutdown.jpg"}


@needs_jinja
class WallpaperCopy(unittest.TestCase):
    """F3: wallpapers often sit on shares with restrictive modes; nginx (www-data) must
    still be able to read the copies in /var/www/openmediavault/assets/images."""

    def test_copies_are_world_readable_root_files(self):
        for sid, (fun, opts) in render_sls("10wallpapers.sls", CONFIG).items():
            self.assertEqual(fun, "file.copy", sid)
            self.assertFalse(opts.get("preserve", False), sid)
            self.assertEqual((opts["user"], opts["group"], str(opts["mode"])), ("root", "root", "0644"), sid)

    @needs_bwrap
    def test_unreadable_copy_from_earlier_versions_is_redone(self):
        """salt skips the copy when every unless command succeeds (same content and
        mode), so a 0600 copy made by an earlier version must not count as done."""
        fun, opts = render_sls("10wallpapers.sls", CONFIG)["customthemes_apply_login_image"]
        root = Root(self)
        root.write("/srv/share/pics/login.jpg", "jpeg", 0o600)
        for mode, expect_copy in ((0o600, True), (0o644, False)):
            root.write("/var/www/openmediavault/assets/images/login.jpg", "jpeg", mode)
            runs = [root.run("sh", "-c", cmd).returncode != 0 for cmd in opts["unless"]]
            self.assertEqual(any(runs), expect_copy, f"target mode {mode:o}")


if __name__ == "__main__":
    unittest.main()
