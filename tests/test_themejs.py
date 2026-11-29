import json
import os
import shutil
import subprocess
import tempfile
import unittest

from render import needs_jinja, render
from test_enhanced import INVENTORY, enhanced

NODE = shutil.which("node")
TEMPLATE = "srv/salt/omv/deploy/customthemes/files/var-www-openmediavault-theme-js.j2"
# A canvas 2D context whose fillStyle/strokeStyle store what they are given, a body
# whose dark-theme class can be toggled, and canvases inside or outside a chart widget.
HARNESS = r"""
const fs = require('fs');
const cases = JSON.parse(process.argv[3]);
class Ctx { constructor(canvas) { this.canvas = canvas; } }
for (const p of ['fillStyle', 'strokeStyle'])
  Object.defineProperty(Ctx.prototype, p, { configurable: true, enumerable: true,
    get() { return this['_' + p]; }, set(v) { this['_' + p] = v; } });
globalThis.CanvasRenderingContext2D = Ctx;
let dark = false;
globalThis.document = { documentElement: {}, body: { classList: { contains: c => dark && c === 'omv-dark-theme' } },
  querySelectorAll: () => [] };
globalThis.MutationObserver = class { observe() {} };
(0, eval)(fs.readFileSync(process.argv[2], 'utf8'));
console.log(JSON.stringify(cases.map(([prop, value, isDark, inChart]) => {
  dark = isDark;
  const ctx = new Ctx({ closest: s => (inChart && s === 'omv-dashboard-widget-chart') ? {} : null });
  ctx[prop] = value;
  return ctx[prop];
})));
"""


# OMV's advanced chart widgets label their segments in HTML: one item per segment, its
# left border set to the segment colour by [ngStyle]. Fake just enough DOM for that.
LEGEND_HARNESS = r"""
const fs = require('fs');
const [colours, steps] = [JSON.parse(process.argv[3]), JSON.parse(process.argv[4])];
class Ctx {}
for (const p of ['fillStyle', 'strokeStyle'])
  Object.defineProperty(Ctx.prototype, p, { configurable: true, enumerable: true, get() {}, set(v) {} });
globalThis.CanvasRenderingContext2D = Ctx;
let dark = false, changed;
const items = colours.map(c => ({ style: { borderLeftColor: c }, dataset: {} }));
globalThis.document = { documentElement: {}, body: { classList: { contains: c => dark && c === 'omv-dark-theme' } },
  querySelectorAll: s => s === 'omv-dashboard-widget-chart .advanced-label .item' ? items : [] };
globalThis.MutationObserver = class { constructor(cb) { this.cb = cb; } observe() { changed = this.cb; } };
(0, eval)(fs.readFileSync(process.argv[2], 'utf8'));
console.log(JSON.stringify(steps.map(isDark => { dark = isDark; changed([]); return items.map(i => i.style.borderLeftColor); })));
"""


@needs_jinja
@unittest.skipUnless(NODE, "needs node")
class ChartLegends(unittest.TestCase):
    """A legend must match its chart: the legend items' colours follow the canvas
    mapping in dark mode and return to the originals in light mode."""

    def test_legend_follows_the_chart_and_the_theme(self):
        colours = ["rgb(255, 157, 0)", "rgb(93, 172, 223)", "rgb(224, 224, 224)"]
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "theme.js"), "w") as f:
                f.write(render(TEMPLATE, level="deep"))
            with open(os.path.join(d, "legend.js"), "w") as f:
                f.write(LEGEND_HARNESS)
            result = subprocess.run([NODE, "legend.js", "theme.js", json.dumps(colours), json.dumps([True, False, True])],
                                    cwd=d, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        dark = ["#5f3b00", "#004976", "rgb(224, 224, 224)"]
        self.assertEqual(json.loads(result.stdout), [dark, colours, dark])


@needs_jinja
@unittest.skipUnless(NODE, "needs node")
class ThemeJs(unittest.TestCase):
    """Design §5.4: chart canvases cannot be reached by CSS, so theme.js maps the colours
    Chart.js draws with, in dark mode and only inside dashboard chart widgets."""

    def draw(self, level, cases):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "theme.js"), "w") as f:
                f.write(render(TEMPLATE, level=level))
            with open(os.path.join(d, "harness.js"), "w") as f:
                f.write(HARNESS)
            result = subprocess.run([NODE, "harness.js", "theme.js", json.dumps(cases)],
                                    cwd=d, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def test_dark_mode_chart_colours(self):
        cases = [("fillStyle", c, True, True) for c in
                 ("#5dacdf", "#ff3b30", "rgba(93, 172, 223, 0.5)", "#e0e0e0", "#0000001a", "#303e48")]
        self.assertEqual(self.draw("deep", cases + [("strokeStyle", "#5dacdf", True, True)]),
                         ["#004976", "#710600", "rgba(0,73,118,0.5)", "#e0e0e0", "#0000001a", "#303e48", "#004976"])

    def test_light_mode_other_canvases_and_gradients_untouched(self):
        cases = [("fillStyle", "#5dacdf", False, True), ("fillStyle", "#5dacdf", True, False),
                 ("fillStyle", {"gradient": True}, True, True)]
        self.assertEqual(self.draw("deep", cases), ["#5dacdf", "#5dacdf", {"gradient": True}])

    def test_levels(self):
        self.assertEqual(self.draw("deeper", [("fillStyle", "#5dacdf", True, True), ("fillStyle", "#ff3b30", True, True)]),
                         ["#003556", "#520400"])
        self.assertEqual(self.draw("hybrid", [("fillStyle", "#5dacdf", True, True)]), ["#004976"])  # charts use Deep
        self.assertEqual(self.draw("off", [("fillStyle", "#5dacdf", True, True)]), ["#5dacdf"])

    def test_same_rule_as_the_css_generator(self):
        for level in ("deep", "deeper"):
            with self.subTest(level=level):
                self.assertEqual(self.draw(level, [("fillStyle", c, True, True) for c in INVENTORY]),
                                 [enhanced.map_colour(c, level) for c in INVENTORY])


if __name__ == "__main__":
    unittest.main()
