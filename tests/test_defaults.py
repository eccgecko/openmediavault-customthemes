import json
import os
import unittest

from sandbox import REPO, Root, needs_bwrap

CONF = "usr/share/openmediavault/confdb/create.d/conf.system.customthemes.sh"
DATAMODEL = "usr/share/openmediavault/datamodels/conf.system.customthemes.json"
MIGRATION = "usr/share/openmediavault/confdb/migrations.d/conf.system.customthemes_8.3.2.1.sh"
XPATH = "/config/system/customthemes"
HELPERS = """
omv_config_exists() { return 1; }
omv_config_add_node() { :; }
omv_config_add_key() { echo "$2=$3" >> /log; }
"""


def fresh_install(testcase):
    """Run create.d as for a first install; return the keys it adds."""
    root = Root(testcase)
    root.write("/usr/share/openmediavault/scripts/helper-functions", HELPERS)
    root.install(CONF)
    result = root.run("/" + CONF)
    testcase.assertEqual(result.returncode, 0, result.stderr)
    return dict(line.split("=", 1) for line in root.read("/log").splitlines())


def migrate(testcase, keys, imagefolder="/usr/share/openmediavault/customthemes/"):
    """Run the 8.3.2.1 migration on a config holding `keys`; return what it did."""
    root = Root(testcase)
    root.write("/keys", "".join(f"{XPATH}/{k}\n" for k in keys))
    root.write("/usr/share/openmediavault/scripts/helper-functions", f"""
omv_config_exists() {{ grep -qx "$1" /keys; }}
omv_config_get() {{ echo "{imagefolder}"; }}
omv_config_update() {{ echo "update $1=$2" >> /log; }}
omv_config_add_key() {{ echo "add $1/$2=$3" >> /log; }}
""")
    root.stub("omv-salt")
    root.install(MIGRATION)
    result = root.run("/" + MIGRATION)
    testcase.assertEqual(result.returncode, 0, result.stderr)
    return root.read("/log").splitlines()


class DefaultImageFolder(unittest.TestCase):
    """F1: with Custom Wallpapers enabled and the folder left at its default, salt
    copies login/standby/shutdown.jpg from it, so it must be the folder the package ships."""

    def assertShipsDefaultImages(self, folder):
        for name in ("login.jpg", "standby.jpg", "shutdown.jpg"):
            self.assertTrue(os.path.isfile(os.path.join(REPO, folder.lstrip("/"), name)),
                            f"{name} is not shipped in {folder}")

    @needs_bwrap
    def test_fresh_install_config(self):
        self.assertShipsDefaultImages(fresh_install(self)["imagefolder"])

    def test_datamodel_default(self):
        with open(os.path.join(REPO, DATAMODEL)) as f:
            folder = json.load(f)["properties"]["imagefolder"]["default"]
        self.assertShipsDefaultImages(folder)

    @needs_bwrap
    def test_upgrade_repairs_stored_default(self):
        """Installs made fresh by 8.3.0-8.3.2 stored the removed default/ folder."""
        log = migrate(self, ["imagefolder", "enhanceddark"], "/usr/share/openmediavault/customthemes/default/")
        updates = [line.split("=", 1)[1] for line in log if line.startswith(f"update {XPATH}/imagefolder=")]
        self.assertEqual(len(updates), 1, log)
        self.assertShipsDefaultImages(updates[0])

    @needs_bwrap
    def test_upgrade_keeps_user_folder(self):
        log = migrate(self, ["imagefolder", "enhanceddark"], "/srv/dev-disk-by-uuid-1/wallpapers/")
        self.assertEqual([line for line in log if line.startswith("update")], [])


@needs_bwrap
class EnhancedDarkSetting(unittest.TestCase):
    """Design §5.1: the enhanceddark setting starts at off, also for upgrades from 8.3.2."""

    def test_fresh_install(self):
        self.assertEqual(fresh_install(self)["enhanceddark"], "off")

    def test_upgrade_adds_it(self):
        log = migrate(self, ["imagefolder"])
        self.assertIn(f"add {XPATH}/enhanceddark=off", log)
        self.assertIn("omv-salt stage run --quiet prepare", log)

    def test_upgrade_keeps_a_chosen_level(self):
        log = migrate(self, ["imagefolder", "enhanceddark"])
        self.assertEqual([line for line in log if line.startswith("add")], [])


if __name__ == "__main__":
    unittest.main()
