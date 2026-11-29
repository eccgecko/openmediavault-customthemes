import os
import re
import unittest

from sandbox import REPO, Root, needs_bwrap

INDEX = "/var/www/openmediavault/index.html"
SALT = '#!/bin/sh\necho "omv-salt $*" >> /log\nexit {}\n'


def apt_hook_command():
    with open(os.path.join(REPO, "etc/apt/apt.conf.d/99patchomv-customthemes")) as f:
        return re.fullmatch(r'DPkg::Post-Invoke \{"(.*)";\};\s*', f.read()).group(1)


@needs_bwrap
class AptHook(unittest.TestCase):
    """After every dpkg run, re-add the theme to OMV's index.html (OMV upgrades replace
    it) and rebuild the theme when OMV ships a new stylesheet (F4)."""

    def setUp(self):
        self.root = Root(self)
        self.root.stub("sudo", 'exec "$@"')
        self.root.write("/usr/sbin/omv-salt", SALT.format(0), 0o755)
        for script in ("patchomv-customthemes", "patchomv-customthemes-apthook"):
            self.root.install("usr/sbin/" + script)
        self.root.write(INDEX, "<html><head></head><body></body></html>")
        self.root.write("/var/www/openmediavault/styles.1111.css", "")
        self.root.write("/var/www/openmediavault/main.1111.js", "")

    def dpkg_ran(self):
        """Run the hook as apt would; return how many times it redeployed the theme."""
        result = self.root.run("sh", "-c", apt_hook_command())
        self.assertEqual(result.returncode, 0, result.stderr)
        deploys = self.root.read("/log").splitlines().count("omv-salt deploy run --quiet customthemes")
        self.root.write("/log", "")
        return deploys

    def test_redeploys_once_per_new_stylesheet(self):
        self.assertEqual(self.dpkg_ran(), 1)  # no record of a deploy yet
        self.assertEqual(self.dpkg_ran(), 0)
        self.root.rename("/var/www/openmediavault/styles.1111.css", "/var/www/openmediavault/styles.2222.css")
        self.assertEqual(self.dpkg_ran(), 1)
        self.assertEqual(self.dpkg_ran(), 0)

    def test_redeploys_when_a_js_bundle_changes(self):
        """Enhanced Dark Mode also derives CSS from the component styles in the JS."""
        self.assertEqual(self.dpkg_ran(), 1)
        self.root.rename("/var/www/openmediavault/main.1111.js", "/var/www/openmediavault/main.2222.js")
        self.assertEqual(self.dpkg_ran(), 1)
        self.assertEqual(self.dpkg_ran(), 0)

    def test_failed_deploy_is_retried(self):
        self.root.write("/usr/sbin/omv-salt", SALT.format(1), 0o755)
        self.assertEqual(self.dpkg_ran(), 1)
        self.assertEqual(self.dpkg_ran(), 1)

    def test_replaced_index_html_is_patched(self):
        self.dpkg_ran()
        self.assertIn('href="/theme.css"', self.root.read(INDEX))


if __name__ == "__main__":
    unittest.main()
