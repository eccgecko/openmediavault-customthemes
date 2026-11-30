import unittest

from sandbox import Root, needs_bwrap, needs_dpkg_divert

INDEX = "/var/www/openmediavault/index.html"
STAMP = "/var/lib/omv-customthemes/styles.stamp"
IMAGES = "/var/www/openmediavault/assets/images"
WALLPAPERS = ("login", "standby", "shutdown")
OMV_INDEX = "<!DOCTYPE html><html><head><title>openmediavault</title></head><body></body></html>\n"


@needs_bwrap
class Uninstall(unittest.TestCase):
    """F2: after removal, nothing of the theme may still apply to OMV's web UI."""

    def installed(self):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions",
                   'omv_config_delete() { echo "omv_config_delete $*" >> /log; }\n')
        for cmd in ("dpkg-trigger", "dpkg-divert"):
            root.stub(cmd)
        root.stub("sudo", 'exec "$@"')
        root.install("usr/sbin/patchomv-customthemes")
        root.install("debian/postrm", "/postrm")
        root.write(INDEX, OMV_INDEX)
        result = root.run("/usr/sbin/patchomv-customthemes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(root.read(INDEX), OMV_INDEX, "the patch did not apply")
        root.write("/var/www/openmediavault/theme.css", ".mat-toolbar{background:red}\n")
        root.write(STAMP, "styles.1111.css\n")
        return root

    def assertRemoved(self, action):
        root = self.installed()
        result = root.run("/postrm", action)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(root.exists("/var/www/openmediavault/theme.css"))
        self.assertFalse(root.exists(STAMP))
        self.assertEqual(root.read(INDEX), OMV_INDEX)

    def test_remove(self):
        self.assertRemoved("remove")

    def test_purge(self):
        self.assertRemoved("purge")

    def test_purge_after_openmediavault_is_gone(self):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions", "omv_config_delete() { :; }\n")
        for cmd in ("dpkg-trigger", "dpkg-divert"):
            root.stub(cmd)
        root.install("debian/postrm", "/postrm")
        result = root.run("/postrm", "purge")
        self.assertEqual(result.returncode, 0, result.stderr)


@needs_bwrap
@needs_dpkg_divert
class Purge(unittest.TestCase):
    """dpkg runs postrm remove, then postrm purge. remove puts OMV's own wallpapers back, so
    purge must leave them: without them OMV's login page has no image, and installing the
    plugin again fails copying from them."""

    def test_remove_then_purge_keeps_omvs_wallpapers(self):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions", "omv_config_delete() { :; }\n")
        root.stub("dpkg-trigger")
        root.write("/var/lib/dpkg/status", "")  # an empty dpkg database for the real dpkg-divert
        for name in WALLPAPERS:
            root.write(f"{IMAGES}/{name}.jpg", f"OMV's {name}.jpg\n")
        root.install("debian/preinst", "/preinst")
        root.install("debian/postrm", "/postrm")
        result = root.run("/preinst", "install")  # sets OMV's wallpapers aside
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in WALLPAPERS:
            root.write(f"{IMAGES}/{name}.jpg", f"the plugin's {name}.jpg\n")  # what the deploy copies in
        for action in ("remove", "purge"):
            result = root.run("/postrm", action)
            self.assertEqual(result.returncode, 0, result.stderr)
            for name in WALLPAPERS:
                path = f"{IMAGES}/{name}.jpg"
                self.assertTrue(root.exists(path), f"{path} is gone after {action}")
                self.assertEqual(root.read(path), f"OMV's {name}.jpg\n", f"{path} after {action}")


if __name__ == "__main__":
    unittest.main()
