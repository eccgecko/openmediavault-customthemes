import glob
import importlib.machinery
import importlib.util
import os
import re
import unittest

from sandbox import REPO

loader = importlib.machinery.SourceFileLoader(
    "enhanced", os.path.join(REPO, "usr/sbin/patchomv-customthemes-enhanced"))
spec = importlib.util.spec_from_loader("enhanced", loader)
enhanced = importlib.util.module_from_spec(spec)
loader.exec_module(enhanced)

FACTOR = {"deep": 0.3734, "deeper": 0.2722}
# Bright colours in OMV 8.7.1's stylesheet, widget configs and component styles.
INVENTORY = ["#5dacdf", "#ff3b30", "#f8d400", "#4cd964", "#f9ab00", "#3b95cf", "#a8dab5", "#46a35e",
             "#f78f00", "#33ff33", "#bd362f", "#2f96b4", "#f89406", "#ff9d00", "#bc5090", "#51a351",
             "#4b9bd7", "#f5c300", "#f6c900", "#0054aa", "#1b7bba"]
NOT_BRIGHT = ["#ffffff", "#e0e0e0", "#303e48", "#222e36", "#161f26", "#29363f", "#cee6f5", "#fdf2b3",
              "#ffc4c1", "#cadfed", "#f1e9b6", "#f2c3c2", "#4d2e25", "#486781", "#6f7149", "#714b55",
              "#cfc1b7", "rgba(0,0,0,.87)", "#0000001a", "#ffffff1f"]


def hsl(hex6):
    """HSL of #rrggbb as (degrees, 0-1, 0-1), written out independently of the module."""
    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    light, d = (mx + mn) / 2, mx - mn
    if d == 0:
        return 0.0, 0.0, light
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60, d / (1 - abs(2 * light - 1)), light


def gen(css, level="deep", components=()):
    return enhanced.generate(level, [css], list(components))[0]


class ColourRule(unittest.TestCase):
    """Design §5.2: bright = S >= 30% and 30% <= L <= 80%; keep hue, S = 100%,
    L x 0.3734 (Deep) or x 0.2722 (Deeper); #5dacdf pinned; alpha kept."""

    def test_primary_is_pinned(self):
        for level, want in (("deep", "#004976"), ("deeper", "#003556")):
            self.assertEqual(enhanced.map_colour("#5dacdf", level), want)
            self.assertEqual(enhanced.map_colour("#5DACDF", level), want)

    def test_alpha_is_kept(self):
        self.assertEqual(enhanced.map_colour("#5dacdf4d", "deep"), "#0049764d")
        self.assertEqual(enhanced.map_colour("rgba(93,172,223,.2)", "deep"), "rgba(0,73,118,.2)")
        self.assertEqual(enhanced.map_colour("rgb(93 172 223 / 50%)", "deep"), "rgba(0,73,118,50%)")

    def test_custom_colour_expressions_count_as_primary(self):
        m = enhanced.map_colour
        self.assertEqual(m("hsl(var(--hue) var(--sat) var(--light))", "deep"), "#004976")
        self.assertEqual(m("hsl(var(--hue) var(--sat) var(--lighth) / .30)", "deep"), "rgba(0,73,118,.30)")
        self.assertEqual(m("hsl(var(--hue) 30 var(--light))", "deeper"), "#003556")

    def test_hand_computed_examples(self):
        for colour, level, want in (("#f8d400", "deep", "#5d4f00"), ("#ff9d00", "deep", "#5f3b00"),
                                    ("#a8dab5", "deep", "#009025"), ("#ff3b30", "deep", "#710600"),
                                    ("#ff3b30", "deeper", "#520400"), ("#3b95cf", "deep", "#003c63")):
            self.assertEqual(enhanced.map_colour(colour, level), want, (colour, level))

    def test_every_inventory_colour_follows_the_rule(self):
        for level, factor in FACTOR.items():
            for colour in INVENTORY[1:]:
                out = enhanced.map_colour(colour, level)
                (h0, _, l0), (h1, s1, l1) = hsl(colour), hsl(out)
                with self.subTest(colour=colour, level=level, out=out):
                    self.assertAlmostEqual(l1, l0 * factor, delta=0.6 / 255)
                    self.assertAlmostEqual(s1, 1.0, delta=0.02)
                    self.assertAlmostEqual((h1 - h0 + 180) % 360 - 180, 0, delta=1.5)

    def test_whites_greys_slate_pastels_and_dark_colours_untouched(self):
        for colour in NOT_BRIGHT:
            with self.subTest(colour=colour):
                self.assertIsNone(enhanced.map_colour(colour, "deep"))


class Classification(unittest.TestCase):
    """Design D1/§5.3: only fills are darkened."""

    def test_fills(self):
        for prop in ("background", "background-color", "background-image", "--mat-background-color-body",
                     "--mdc-filled-button-container-color", "--toggle-fill", "--chip-bg"):
            self.assertTrue(enhanced.is_fill(prop), prop)

    def test_foreground(self):
        for prop in ("color", "border-color", "border-left", "caret-color", "stroke", "scrollbar-color",
                     "--scrollbar-thumb-color", "--mat-primary-color-text", "outline-color"):
            self.assertFalse(enhanced.is_fill(prop), prop)


class Overrides(unittest.TestCase):

    def test_dark_rule_keeps_its_selector(self):
        self.assertEqual(gen(".omv-dark-theme .a{background-color:#5dacdf;color:#fff;border-color:#5dacdf}"),
                         ".omv-dark-theme .a{background-color:#004976;border-color:#004976}\n")

    def test_accent_lines_darken(self):
        """The user's decision of 2026-11-29, kept after the trial renders on 2026-11-30:
        accent lines (the sidebar's active-item bar, hover bars, radio rings) follow the rule."""
        self.assertEqual(gen(".omv-dark-theme .mat-list-item.active{border-left:3px solid #5dacdf}"),
                         ".omv-dark-theme .mat-list-item.active{border-left:3px solid #004976}\n")

    def test_text_and_icons_keep_their_colour(self):
        """The user's decision of 2026-11-30: darkened text and icons were too hard to read."""
        self.assertEqual(gen(".omv-color-success{color:#4cd964}"
                             ".omv-dark-theme{--mat-primary-color-text:#5dacdf}"), "")

    def test_a_toolbar_fields_underline_darkens_but_the_toolbar_text_does_not(self):
        """Material draws a toolbar field's underline (the table search field's) in the
        toolbar's text colour, currentColor. The line darkens; the text keeps its colour."""
        self.assertEqual(gen(".omv-dark-theme .mat-toolbar{color:#5dacdf}"
                             ".omv-dark-theme .mat-toolbar .mat-form-field-underline,"
                             ".omv-dark-theme .mat-toolbar .mat-form-field-ripple{background-color:currentColor}"),
                         ".omv-dark-theme .mat-toolbar .mat-form-field-underline,"
                         ".omv-dark-theme .mat-toolbar .mat-form-field-ripple{background-color:#004976}\n")

    def test_scrollbars_spinners_and_carets_keep_their_colour(self):
        self.assertEqual(gen(".omv-dark-theme .a{caret-color:#5dacdf;stroke:#5dacdf;"
                             "--scrollbar-thumb-color:#5dacdf;scrollbar-color:#5dacdf transparent}"), "")

    def test_the_image_loading_spinner_keeps_its_colour(self):
        """OMV draws the spinner shown while performance graphs load (img.loading) with
        borders. Spinners keep their colour (design D1; the user's decision of 2026-11-29)."""
        self.assertEqual(gen("img.loading{border-top:1.1em solid whitesmoke;border-left:1.1em solid #5dacdf}"), "")

    def test_light_rule_is_scoped_to_dark_mode(self):
        """Scoped with :where(), which adds no specificity: the override ties with the rule it
        replaces and wins by coming later, so a dark rule that beats that rule still wins."""
        self.assertEqual(gen(".a .b{background:#ff3b30}"), ":where(.omv-dark-theme) .a .b{background:#710600}\n")
        self.assertEqual(gen(":root{--x-background:#5dacdf}"), ":where(.omv-dark-theme){--x-background:#004976}\n")
        self.assertEqual(gen("html{background:#5dacdf}"), ":where(.omv-dark-theme){background:#004976}\n")
        self.assertEqual(gen("body .a{background:#5dacdf}"), "body:where(.omv-dark-theme) .a{background:#004976}\n")

    def test_light_rule_with_a_dark_counterpart_is_left_to_it(self):
        """OMV's light :root sets the body to #5dacdf; dark mode sets it to slate."""
        self.assertEqual(gen(":root{--mat-background-color-body:#5dacdf}"
                             ".omv-dark-theme{--mat-background-color-body:#303e48}"), "")
        self.assertEqual(gen(".a,.omv-dark-theme .a{background-color:#5dacdf}"),
                         ".omv-dark-theme .a{background-color:#004976}\n")

    def test_selectors_with_the_same_override_share_a_rule(self):
        self.assertEqual(gen(".omv-dark-theme .a,.omv-dark-theme .b{background:#5dacdf}"),
                         ".omv-dark-theme .a,.omv-dark-theme .b{background:#004976}\n")

    def test_importance_follows_the_source(self):
        """A blanket !important would beat more specific state rules, such as
        .omv-dark-theme .mat-flat-button.mat-primary.mat-button-disabled."""
        self.assertEqual(gen(".omv-dark-theme .a{background:#5dacdf!important}"),
                         ".omv-dark-theme .a{background:#004976 !important}\n")

    def test_only_the_effective_fill_of_a_rule_counts(self):
        """The last background declaration in a rule wins; an earlier bright one is moot."""
        self.assertEqual(gen(".omv-dark-theme .a{background-color:#5dacdf;background-color:#ff3b30}"),
                         ".omv-dark-theme .a{background-color:#710600}\n")
        self.assertEqual(gen(".omv-dark-theme .a{background:#5dacdf;background-color:#fff}"), "")

    def test_overrides_stay_inside_their_at_rule(self):
        self.assertEqual(gen("@media (max-width:599px){@supports (display:grid){.a{background:#5dacdf}}}"),
                         "@media (max-width:599px){@supports (display:grid){:where(.omv-dark-theme) .a{background:#004976}}}\n")

    def test_keyframes_font_faces_strings_and_comments(self):
        self.assertEqual(gen('@keyframes k{0%{background:#5dacdf}}@font-face{src:url(a.woff)}'
                             '/* .a{background:#5dacdf} */.b{content:"}{";background:#5dacdf}'),
                         ':where(.omv-dark-theme) .b{background:#004976}\n')

    def test_url_with_semicolon_is_not_split(self):
        self.assertEqual(gen(".a{background:url(data:image/png;base64,AAAA) #ff3b30}"),
                         ":where(.omv-dark-theme) .a{background:url(data:image/png;base64,AAAA) #710600}\n")

    def test_hybrid_darkens_the_top_bar_deeper(self):
        css = ".omv-dark-theme .mat-toolbar.mat-primary{background:#5dacdf}.omv-dark-theme .b{background:#5dacdf}"
        self.assertEqual(gen(css, "hybrid"), ".omv-dark-theme .mat-toolbar.mat-primary{background:#003556}\n"
                                             ".omv-dark-theme .b{background:#004976}\n")

    def test_hybrid_counts_the_login_and_standby_bars_as_top_bars(self):
        """Those pages have their own translucent .topbar instead of the workbench toolbar."""
        self.assertEqual(gen(".omv-dark-theme omv-login-page .topbar{background-color:#1b7bba8a}", "hybrid"),
                         ".omv-dark-theme omv-login-page .topbar{background-color:#00233a8a}\n")
        self.assertEqual(gen("", "hybrid", [("omv-standby", "[_nghost-%COMP%] .topbar[_ngcontent-%COMP%]"
                                                            "{background-color:#1b7bba8a}")]),
                         "html :where(.omv-dark-theme) :is(omv-standby):not([data-ct]) .topbar:not([data-ct]){background-color:#00233a8a}\n")

    def test_custom_colour_input_maps_to_the_primary_target(self):
        self.assertEqual(gen(".omv-dark-theme .a{background:hsl(var(--hue) var(--sat) var(--light) / .30)}", "deeper"),
                         ".omv-dark-theme .a{background:rgba(0,53,86,.30)}\n")


class ReadabilityGuard(unittest.TestCase):
    """Design §5.3: text declared for a darkened fill must reach 4.5:1, else white."""

    def test_dark_text_on_a_darkened_fill_turns_white(self):
        out, report = enhanced.generate("deep", [".omv-dark-theme .a{background-color:#f8d400;color:#4d2e25}"], [])
        self.assertEqual(out, ".omv-dark-theme .a{background-color:#5d4f00;color:#fff}\n")
        self.assertEqual([fix[0] for fix in report.text_fixed], [".omv-dark-theme .a"])
        self.assertEqual(report.below, [])

    def test_readable_text_is_left_alone(self):
        self.assertEqual(gen(".omv-dark-theme .a{background:#5dacdf;color:#fff}"),
                         ".omv-dark-theme .a{background:#004976}\n")

    def test_dark_mode_text_colour_is_the_one_checked(self):
        """The light rule's black text is overridden by the dark rule's white."""
        self.assertEqual(gen(".a{background:#ff3b30;color:#000}.omv-dark-theme .a{color:#fff}"),
                         ":where(.omv-dark-theme) .a{background:#710600}\n")

    def test_shortfall_even_with_white_is_reported(self):
        """Pale green #a8dab5 becomes #009025 at Deep, where white reaches only 4.2:1."""
        out, report = enhanced.generate("deep", [".omv-dark-theme .a{background:#a8dab5;color:#808080}"], [])
        self.assertEqual(out, ".omv-dark-theme .a{background:#009025;color:#fff}\n")
        self.assertEqual(report.below, [(".omv-dark-theme .a", "#009025", 4.2)])


class Marks(unittest.TestCase):
    """The user's decision of 2026-11-29: OMV's dark theme draws checkbox and menu ticks
    in slate #415061 for contrast on the bright fills; once those are darkened the ticks
    become invisible (1.02:1 at Deep), so they turn white. No other slate changes."""

    def test_ticks_turn_white(self):
        css = (".omv-dark-theme .mat-checkbox-checkmark{fill:#415061}"
               ".omv-dark-theme .mat-checkbox-checkmark-path{stroke:#415061!important}"
               ".omv-dark-theme .mat-checkbox-mixedmark{background-color:#415061}"
               ".omv-dark-theme .mat-pseudo-checkbox:after{color:#415061}")
        self.assertEqual(gen(css), ".omv-dark-theme .mat-checkbox-checkmark{fill:#fff}\n"
                                   ".omv-dark-theme .mat-checkbox-checkmark-path{stroke:#fff !important}\n"
                                   ".omv-dark-theme .mat-checkbox-mixedmark{background-color:#fff}\n"
                                   ".omv-dark-theme .mat-pseudo-checkbox:after{color:#fff}\n")

    def test_other_slate_is_untouched(self):
        self.assertEqual(gen(".omv-dark-theme .mat-app-background{background-color:#415061;color:#fff}"
                             ".omv-dark-theme .mat-drawer-container{background-color:#415061}"), "")


class ComponentStyles(unittest.TestCase):
    """Angular component styles live in OMV's JS bundles and are injected after theme.css.
    Their overrides keep the source's importance and are one notch more specific than the
    source: Angular's scoping attributes become the component's tag plus :not([data-ct])
    (same specificity, always true), and a leading html adds the notch. A dark rule that
    beats the component rule today keeps beating it."""

    JS = ('a.ɵcmp=e.Xpm({type:A,selectors:[["omv-x"]],styles:[".card.alert-error[_ngcontent-%COMP%]'
          '{color:#fff;background-color:#ff3b30}","[_nghost-%COMP%]   .topbar[_ngcontent-%COMP%]'
          '{content:\\"x\\";background-color:#1b7bba8a}",".nav[_ngcontent-%COMP%]{border-left:3px solid #5dacdf}"]});'
          'b.ɵcmp=e.Xpm({type:B,selectors:[["omv-dashboard-widget-y"]],template:function(t,n){},styles:['
          '"[_nghost-%COMP%]{background:#5dacdf}",".item[_ngcontent-%COMP%]{border-left-color:#4cd964}"]});'
          'c.ɵcmp=e.Xpm({type:C,selectors:[["omv-z"]],styles:["omv-z .global{background:#5dacdf}"]})')

    def test_extraction_pairs_each_style_with_its_component(self):
        self.assertEqual(enhanced.component_styles(self.JS), [
            ("omv-x", ".card.alert-error[_ngcontent-%COMP%]{color:#fff;background-color:#ff3b30}"),
            ("omv-x", '[_nghost-%COMP%]   .topbar[_ngcontent-%COMP%]{content:"x";background-color:#1b7bba8a}'),
            ("omv-x", ".nav[_ngcontent-%COMP%]{border-left:3px solid #5dacdf}"),
            ("omv-dashboard-widget-y", "[_nghost-%COMP%]{background:#5dacdf}"),
            ("omv-dashboard-widget-y", ".item[_ngcontent-%COMP%]{border-left-color:#4cd964}"),
            ("omv-z", "omv-z .global{background:#5dacdf}")])

    def test_overrides_are_scoped_to_their_component(self):
        self.assertEqual(gen("", components=enhanced.component_styles(self.JS)),
                         "html :where(.omv-dark-theme) omv-x .card.alert-error:not([data-ct]){background-color:#710600}\n"
                         "html :where(.omv-dark-theme) :is(omv-x):not([data-ct]) .topbar:not([data-ct]){background-color:#0030508a}\n"
                         "html :where(.omv-dark-theme) omv-x .nav:not([data-ct]){border-left:3px solid #004976}\n"
                         "html :where(.omv-dark-theme) :is(omv-dashboard-widget-y):not([data-ct]){background:#004976}\n"
                         "html :where(.omv-dark-theme) omv-dashboard-widget-y .item:not([data-ct]){border-left-color:#006d13}\n"
                         "html :where(.omv-dark-theme) omv-z .global{background:#004976}\n")

    def test_overrides_keep_the_source_importance(self):
        out = gen("", components=[("omv-datatable", "omv-datatable .row.active:hover{background-color:#f5c300!important}")])
        self.assertEqual(out, "html :where(.omv-dark-theme) omv-datatable .row.active:hover{background-color:#5b4900 !important}\n")

    def test_a_dark_rule_that_wins_today_keeps_winning(self):
        """OMV's login bar is a mat-toolbar: in dark mode Material's .omv-dark-theme .mat-toolbar
        (0,2,0) beats the component's omv-login-page .topbar (0,1,1), so the bar is slate. The
        override, (0,1,2) and not !important, must lose to that rule as the source does."""
        out = gen("", components=[("omv-login-page", "omv-login-page .topbar{background-color:#1b7bba8a}")])
        self.assertEqual(out, "html :where(.omv-dark-theme) omv-login-page .topbar{background-color:#0030508a}\n")

    def test_widget_stripes_and_other_borders_darken(self):
        out = gen("", components=enhanced.component_styles(self.JS))
        self.assertIn("omv-dashboard-widget-y .item:not([data-ct]){border-left-color:#006d13", out)
        self.assertIn("omv-x .nav:not([data-ct]){border-left:3px solid #004976", out)


WEBROOT = os.environ.get("OMV_WEBROOT")


@unittest.skipUnless(WEBROOT, "set OMV_WEBROOT to a copy of /var/www/openmediavault (OMV 8.7.1)")
class RealStylesheet(unittest.TestCase):
    """Design §6: after the overrides, no dark-mode fill can still resolve to #5dacdf."""

    PRIMARY = re.compile(r"#5dacdf|rgba\(93,172,223,", re.I)

    @classmethod
    def setUpClass(cls):
        cls.css = open(glob.glob(os.path.join(WEBROOT, "styles.*.css"))[0]).read()
        cls.components = [s for p in sorted(glob.glob(os.path.join(WEBROOT, "*.js")))
                          for s in enhanced.component_styles(open(p, encoding="utf-8").read())]

    def primary_fills(self, css):
        """(selector, property) for every fill that shows the primary colour, by a crude
        scan. Within a rule only the last background declaration counts: OMV's table-row
        focus rule sets #5dacdf and then #4b9bd7."""
        found = set()
        for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", css):
            last = {}
            for decl in body.split(";"):
                prop, _, value = decl.partition(":")
                prop = prop.strip()
                if enhanced.is_fill(prop):
                    last["background" if prop == "background-color" else prop] = (prop, value)
            for prop, value in last.values():
                if self.PRIMARY.search(value):
                    found |= {(s.strip(), prop) for s in sel.split(",")}
        return found

    def test_every_dark_mode_primary_fill_is_overridden(self):
        source = self.primary_fills(self.css) | self.primary_fills("".join(css for _, css in self.components))
        dark_slate = {(".omv-dark-theme", "--mat-background-color-body")}  # the light :root one
        deep, deeper = r"#004976|rgba\(0,73,118,", r"#003556|rgba\(0,53,86,"
        for level, target in (("deep", deep), ("deeper", deeper), ("hybrid", deep + "|" + deeper)):
            out, _ = enhanced.generate(level, [self.css], self.components)
            self.assertIsNone(self.PRIMARY.search(out), level)
            overridden = {(s.strip(), d.split(":")[0]) for sels, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", out)
                          for s in sels.split(",") for d in body.split(";")
                          if re.search(target, d)}
            for sel, prop in source:
                dark = enhanced.dark_selector(sel)  # OMV 8.7.1's primary fills in JS are unencapsulated
                if (dark, prop) in dark_slate:
                    continue
                emitted = {(dark, prop), (enhanced.override_selector(sel, False), prop),
                           (enhanced.override_selector(sel, True), prop)}
                with self.subTest(level=level, selector=sel, prop=prop):
                    self.assertTrue(emitted & overridden, (sel, prop))

    def test_sidebar_bar_darkens_while_text_and_spinners_keep_their_colour(self):
        """The user's decisions of 2026-11-30 on OMV's own styles: the sidebar's active-item
        bar darkens; the only text colour written is white (readability guard, ticks)."""
        out, _ = enhanced.generate("deep", [self.css], self.components)
        self.assertIn("omv-navigation-bar-list-item .mat-list-item.active:not([data-ct])"
                      "{border-left:3px solid #004976}", out)
        self.assertRegex(out, r"\.omv-dark-theme \.mat-toolbar \.mat-form-field-underline[^{]*"
                              r"\{background-color:#004976\}")
        self.assertEqual({v.strip() for v in re.findall(r"(?<![-\w])color:([^;}!]+)", out)}, {"#fff"})
        self.assertNotIn("--mat-primary-color-text", out)
        self.assertNotIn("img.loading", out)


if __name__ == "__main__":
    unittest.main()
