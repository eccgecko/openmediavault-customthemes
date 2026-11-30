import json
import os
import unittest

from sandbox import REPO, Root, needs_bwrap, needs_dpkg_divert

INDEX = "/var/www/openmediavault/index.html"
DATAMODEL = "/usr/share/openmediavault/datamodels/conf.system.customthemes.json"
# What deploys and the apt hook write.
GENERATED = ["/var/www/openmediavault/theme.css", "/var/www/openmediavault/theme.js",
             "/var/lib/omv-customthemes/styles.stamp"]
# Enhanced Dark Mode's share of them.
ENHANCED = ["/var/www/openmediavault/theme.js", "/var/lib/omv-customthemes/styles.stamp"]
DELETE_SETTING = "omv_config_delete /config/system/customthemes/enhanceddark\n"
IMAGES = "/var/www/openmediavault/assets/images"
WALLPAPERS = ("login", "standby", "shutdown")
OMV_INDEX = "<!DOCTYPE html><html><head><title>openmediavault</title></head><body></body></html>\n"


def installed(testcase):
    """A root with the theme applied, its generated files present and OMV's tools stubbed."""
    root = Root(testcase)
    root.write("/usr/share/openmediavault/scripts/helper-functions",
               'omv_config_delete() { echo "omv_config_delete $*" >> /log; }\n')
    for cmd in ("dpkg-trigger", "dpkg-divert"):
        root.stub(cmd)
    root.stub("sudo", 'exec "$@"')
    root.install("usr/sbin/patchomv-customthemes")
    root.install("debian/postrm", "/postrm")
    root.write(INDEX, OMV_INDEX)
    result = root.run("/usr/sbin/patchomv-customthemes")
    testcase.assertEqual(result.returncode, 0, result.stderr)
    testcase.assertNotEqual(root.read(INDEX), OMV_INDEX, "the patch did not apply")
    for path in GENERATED:
        root.write(path, "generated\n")
    return root


def datamodel(enhanced):
    """The plugin's data model as this version ships it, or without Enhanced Dark Mode (as upstream's)."""
    with open(os.path.join(REPO, DATAMODEL.lstrip("/"))) as f:
        model = json.load(f)
    if not enhanced:
        del model["properties"]["enhanceddark"]
    return json.dumps(model, indent=2)


@needs_bwrap
class Uninstall(unittest.TestCase):
    """F2: after removal, nothing of the theme may still apply to OMV's web UI."""

    def assertRemoved(self, action):
        root = installed(self)
        result = root.run("/postrm", action)
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in GENERATED:
            self.assertFalse(root.exists(path), path)
        self.assertEqual(root.read(INDEX), OMV_INDEX)

    def test_remove(self):
        self.assertRemoved("remove")

    def test_purge(self):
        self.assertRemoved("purge")

    def test_remove_drops_the_enhanced_dark_mode_setting(self):
        """A plain remove keeps the settings. While they hold enhanceddark, a package without it
        (upstream's) cannot load them: OMV asserts that every stored key is in its data model."""
        root = installed(self)
        result = root.run("/postrm", "remove")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(DELETE_SETTING, root.read("/log"))

    def test_purge_after_openmediavault_is_gone(self):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions", "omv_config_delete() { :; }\n")
        for cmd in ("dpkg-trigger", "dpkg-divert"):
            root.stub(cmd)
        root.install("debian/postrm", "/postrm")
        result = root.run("/postrm", "purge")
        self.assertEqual(result.returncode, 0, result.stderr)


@needs_bwrap
class ReplacedByAnotherVersion(unittest.TestCase):
    """dpkg runs the old postrm with "upgrade" after unpacking the incoming version, for a
    downgrade too (deb-postrm(5)). If that version lacks Enhanced Dark Mode, as upstream's
    does, older or newer, the setting would stop it configuring, and nothing of it removes
    theme.js, its tag or the stamp."""

    def replaced_by(self, enhanced, version):
        root = installed(self)
        root.write(DATAMODEL, datamodel(enhanced))
        before = root.read(INDEX)
        result = root.run("/postrm", "upgrade", version)
        self.assertEqual(result.returncode, 0, result.stderr)
        return root, before

    def test_a_version_without_enhanced_dark_mode_gets_none_of_it(self):
        root, _ = self.replaced_by(enhanced=False, version="8.3.2-1")
        self.assertIn(DELETE_SETTING, root.read("/log"))
        for path in ENHANCED:
            self.assertFalse(root.exists(path), path)
        # theme.css and its tag stay: the incoming postinst rebuilds the file and keeps the tag.
        self.assertTrue(root.exists("/var/www/openmediavault/theme.css"))
        index = root.read(INDEX)
        self.assertIn('<!--patchomv--><link rel="stylesheet" href="/theme.css">', index)
        self.assertNotIn('src="/theme.js"', index)

    def test_a_version_with_enhanced_dark_mode_keeps_it(self):
        root, before = self.replaced_by(enhanced=True, version="8.3.2-1+git20261201.0000000")
        self.assertNotIn("omv_config_delete", root.read("/log"))
        for path in GENERATED:
            self.assertTrue(root.exists(path), path)
        self.assertEqual(root.read(INDEX), before)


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
