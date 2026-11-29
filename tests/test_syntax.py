import glob
import json
import os
import shutil
import subprocess
import unittest

from render import jinja2, needs_jinja
from sandbox import REPO

PHP = shutil.which("php")


def shipped(*patterns):
    return sorted(p for pattern in patterns for p in glob.glob(os.path.join(REPO, pattern), recursive=True))


class Syntax(unittest.TestCase):
    """OMV loads these files at install or on the next page load; a syntax error in any
    of them breaks the plugin (or the whole workbench) on the box."""

    def test_json(self):
        for path in shipped("usr/share/openmediavault/datamodels/*.json"):
            with self.subTest(path=path), open(path) as f:
                json.load(f)

    @needs_jinja
    def test_yaml(self):
        import yaml
        for path in shipped("usr/share/openmediavault/workbench/**/*.yaml"):
            with self.subTest(path=path), open(path) as f:
                yaml.safe_load(f)

    @needs_jinja
    def test_workbench_texts_are_whole(self):
        """In a plain YAML scalar " #" starts a comment, which silently cuts a
        _('... #003556 ...') label short; every translatable text must be closed."""
        import yaml

        def texts(node):
            if isinstance(node, dict):
                for v in node.values():
                    yield from texts(v)
            elif isinstance(node, list):
                for v in node:
                    yield from texts(v)
            elif isinstance(node, str) and node.startswith("_("):
                yield node
        for path in shipped("usr/share/openmediavault/workbench/**/*.yaml"):
            with open(path) as f:
                for text in texts(yaml.safe_load(f)):
                    with self.subTest(path=path, text=text):
                        self.assertRegex(text, r"""^_\((['"]).*\1\)$""")

    def test_shell(self):
        scripts = shipped("debian/p*inst", "debian/p*rm", "usr/sbin/*", "usr/share/openmediavault/confdb/*/*.sh")
        for path in scripts:
            with open(path) as f:
                shell = f.readline().strip()[2:]
            if shell in ("/bin/sh", "/bin/bash"):
                with self.subTest(path=path):
                    result = subprocess.run([shutil.which("dash") or "sh" if shell == "/bin/sh" else "bash", "-n", path],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(PHP, "needs php")
    def test_php(self):
        for path in shipped("usr/share/openmediavault/engined/*/*.inc"):
            with self.subTest(path=path):
                result = subprocess.run([PHP, "-l", path], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
