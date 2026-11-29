import unittest

from sandbox import Root, needs_bwrap

INDEX = "/var/www/openmediavault/index.html"
# What deploys and the apt hook write.
GENERATED = ["/var/www/openmediavault/theme.css", "/var/www/openmediavault/theme.js",
             "/var/lib/omv-customthemes/styles.stamp"]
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
        for path in GENERATED:
            root.write(path, "generated\n")
        return root

    def assertRemoved(self, action):
        root = self.installed()
        result = root.run("/postrm", action)
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in GENERATED:
            self.assertFalse(root.exists(path), path)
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


if __name__ == "__main__":
    unittest.main()
