import shutil
import unittest

from sandbox import Root, needs_bwrap

STYLES = ".a{color:#5dacdf}.b{background:rgba(93,172,223,.2)}.c{border-color:#5dacdf33}.d{color:red}"
EXPECTED = (".a{color:hsl(var(--hue) var(--sat) var(--light))}"
            ".b{background:hsl(var(--hue) var(--sat) var(--light) / .2)}"
            ".c{border-color:hsl(var(--hue) var(--sat) var(--light) / 0.20)}")
COLORS = "/var/lib/omv-customthemes/styles-colors.css"


@needs_bwrap
class CustomColorExtraction(unittest.TestCase):
    """Custom Color copies every rule that uses OMV's primary colour #5dacdf, in any
    form, with that colour replaced by the custom hue."""

    def extract(self, awk=None, previous=None):
        root = Root(self)
        if awk:
            root.tool("awk", awk)
        root.write("/var/www/openmediavault/styles.0123.css", STYLES)
        if previous:  # what an earlier version left behind for the same stylesheet
            root.write("/var/lib/omv-customthemes/styles-base.css", STYLES)
            root.write(COLORS, previous)
        root.install("usr/sbin/patchomv-customthemes-colors")
        result = root.run("/usr/sbin/patchomv-customthemes-colors")
        self.assertEqual(result.returncode, 0, result.stderr)
        return root.read(COLORS)

    def test_hex_hex_alpha_and_rgba_forms(self):
        for awk in ("mawk", "gawk"):
            if shutil.which(awk):
                with self.subTest(awk=awk):
                    self.assertEqual(self.extract(awk), EXPECTED)

    def test_plugin_upgrade_rederives_from_unchanged_stylesheet(self):
        """The script used to skip work while OMV's stylesheet was unchanged, so CSS
        derived by an older extractor survived plugin upgrades."""
        self.assertEqual(self.extract(previous=".a{color:hsl(var(--hue) var(--sat) var(--light))}"), EXPECTED)


if __name__ == "__main__":
    unittest.main()
