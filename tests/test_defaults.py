import json
import os
import unittest

from sandbox import REPO, Root, needs_bwrap

CONF = "usr/share/openmediavault/confdb/create.d/conf.system.customthemes.sh"
DATAMODEL = "usr/share/openmediavault/datamodels/conf.system.customthemes.json"
MIGRATION = "usr/share/openmediavault/confdb/migrations.d/conf.system.customthemes_8.3.2.1.sh"
HELPERS = """
omv_config_exists() { return 1; }
omv_config_add_node() { :; }
omv_config_add_key() { echo "$2=$3" >> /log; }
"""


class DefaultImageFolder(unittest.TestCase):
    """F1: with Custom Wallpapers enabled and the folder left at its default, salt
    copies login/standby/shutdown.jpg from it, so it must be the folder the package ships."""

    def assertShipsDefaultImages(self, folder):
        for name in ("login.jpg", "standby.jpg", "shutdown.jpg"):
            self.assertTrue(os.path.isfile(os.path.join(REPO, folder.lstrip("/"), name)),
                            f"{name} is not shipped in {folder}")

    @needs_bwrap
    def test_fresh_install_config(self):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions", HELPERS)
        root.install(CONF)
        result = root.run("/" + CONF)
        self.assertEqual(result.returncode, 0, result.stderr)
        keys = dict(line.split("=", 1) for line in root.read("/log").splitlines())
        self.assertShipsDefaultImages(keys["imagefolder"])

    def test_datamodel_default(self):
        with open(os.path.join(REPO, DATAMODEL)) as f:
            folder = json.load(f)["properties"]["imagefolder"]["default"]
        self.assertShipsDefaultImages(folder)

    def migrate(self, stored):
        root = Root(self)
        root.write("/usr/share/openmediavault/scripts/helper-functions", f"""
omv_config_exists() {{ return 0; }}
omv_config_get() {{ echo "{stored}"; }}
omv_config_update() {{ echo "$1=$2" >> /log; }}
""")
        root.stub("omv-salt", ":")
        root.install(MIGRATION)
        result = root.run("/" + MIGRATION)
        self.assertEqual(result.returncode, 0, result.stderr)
        return dict(line.split("=", 1) for line in root.read("/log").splitlines())

    @needs_bwrap
    def test_upgrade_repairs_stored_default(self):
        """Installs made fresh by 8.3.0-8.3.2 stored the removed default/ folder."""
        updates = self.migrate("/usr/share/openmediavault/customthemes/default/")
        self.assertShipsDefaultImages(updates["/config/system/customthemes/imagefolder"])

    @needs_bwrap
    def test_upgrade_keeps_user_folder(self):
        self.assertEqual(self.migrate("/srv/dev-disk-by-uuid-1/wallpapers/"), {})


if __name__ == "__main__":
    unittest.main()
