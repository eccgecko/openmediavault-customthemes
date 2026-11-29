import os
import unittest

from render import STATES, needs_jinja, render_sls
from sandbox import REPO

CONFIG = {"imagefolder": "/usr/share/openmediavault/customthemes/", "loginimage": "login.jpg",
          "standbyimage": "standby.jpg", "shutdownimage": "shutdown.jpg", "lighttheme": True,
          "darktheme": True, "removecursor": True, "customcolor": False, "hue": 200,
          "wallpapers": False, "enhanceddark": "off"}
VAR = "/var/lib/omv-customthemes"


@needs_jinja
class States(unittest.TestCase):

    def states(self, **config):
        return render_sls("27enhanced.sls", dict(CONFIG, **config))

    def test_every_state_renders_for_every_level(self):
        names = sorted(n for n in os.listdir(os.path.join(REPO, STATES)) if n[0].isdigit())
        for level in ("off", "deep", "deeper", "hybrid"):
            for customcolor in (False, True):
                for name in names:
                    with self.subTest(name=name, level=level, customcolor=customcolor):
                        render_sls(name, dict(CONFIG, enhanceddark=level, customcolor=customcolor))

    def test_off_writes_an_empty_theme_js_only(self):
        """The <script src="/theme.js"> tag stays in index.html, so the file must exist."""
        states = self.states()
        self.assertEqual(list(states), ["customthemes_enhanced_js"])
        fun, opts = states["customthemes_enhanced_js"]
        self.assertEqual((fun, opts["name"], opts["context"]),
                         ("file.managed", "/var/www/openmediavault/theme.js", {"level": "off"}))

    def test_a_level_appends_the_generated_css_after_custom_color(self):
        states = self.states(enhanceddark="hybrid")
        self.assertEqual(states["customthemes_enhanced_js"][1]["context"], {"level": "hybrid"})
        fun, opts = states["customthemes_append_enhanced"]
        self.assertEqual((fun, opts["name"]), ("cmd.run", "patchomv-customthemes-enhanced hybrid"
                                                          " >> /var/www/openmediavault/theme.css"))
        self.assertIn({"file": "customthemes_colors"}, opts["require"])

    def test_custom_color_css_is_an_input(self):
        opts = self.states(enhanceddark="deep", customcolor=True)["customthemes_append_enhanced"][1]
        self.assertIn(f"patchomv-customthemes-enhanced deep /usr/share/omv-customthemes/colors.css "
                      f"{VAR}/styles-colors.css >> ", opts["name"])
        self.assertIn({"file": "customthemes_append_extra_styles"}, opts["require"])


if __name__ == "__main__":
    unittest.main()
