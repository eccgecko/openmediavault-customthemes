import unittest

from sandbox import Root, needs_bwrap

INDEX = "/var/www/openmediavault/index.html"
LINK = '<!--patchomv--><link rel="stylesheet" href="/theme.css">'
SCRIPT = '<!--patchomv--><script src="/theme.js"></script>'


@needs_bwrap
class PatchIndex(unittest.TestCase):
    """Design §5.5: OMV's index.html loads theme.css and theme.js from <head>, so the
    canvas hook is in place before Angular's bundles run; each tag is added once."""

    def patch(self, index):
        root = Root(self)
        root.stub("sudo", 'exec "$@"')
        root.install("usr/sbin/patchomv-customthemes")
        root.write(INDEX, index)
        result = root.run("/usr/sbin/patchomv-customthemes")
        self.assertEqual(result.returncode, 0, result.stderr)
        return root.read(INDEX)

    def test_fresh_index(self):
        self.assertEqual(self.patch("<head><title>x</title></head><body></body>"),
                         f"<head><title>x</title>{LINK}{SCRIPT}</head><body></body>")

    def test_index_patched_by_8_3_2_gains_the_script(self):
        self.assertEqual(self.patch(f"<head>{LINK}</head>"), f"<head>{LINK}{SCRIPT}</head>")

    def test_patched_index_is_left_alone(self):
        self.assertEqual(self.patch(f"<head>{LINK}{SCRIPT}</head>"), f"<head>{LINK}{SCRIPT}</head>")


if __name__ == "__main__":
    unittest.main()
