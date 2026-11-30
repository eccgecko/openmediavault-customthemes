"""Test utility: run the plugin's shell scripts against a throwaway root (bubblewrap)."""
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BWRAP = shutil.which("bwrap")
needs_bwrap = unittest.skipUnless(BWRAP, "needs bubblewrap (bwrap)")
needs_dpkg_divert = unittest.skipUnless(shutil.which("dpkg-divert"), "needs dpkg-divert (dpkg)")
HOST_DIRS = ("/nix", "/run", "/usr/bin", "/lib", "/lib64", "/usr/lib", "/etc")


class Root:
    """A temporary directory that scripts see as /. Host tool directories are bound
    read-only; /bin/sh is dash and awk is mawk when installed, as on a stock Debian."""

    def __init__(self, testcase):
        self.path = tempfile.mkdtemp(prefix="customthemes-test-")
        testcase.addCleanup(shutil.rmtree, self.path)
        self.write("/log", "")
        os.makedirs(self._host("/bin"))
        os.makedirs(self._host("/stub"))
        sh = shutil.which("dash") or "/bin/sh"
        os.symlink(os.path.realpath(sh), self._host("/bin/sh"))
        os.symlink(os.path.realpath(shutil.which("bash")), self._host("/bin/bash"))
        if shutil.which("mawk"):
            self.tool("awk", "mawk")

    def _host(self, path):
        return os.path.join(self.path, path.lstrip("/"))

    def tool(self, name, cmd):
        """Make `name` run the host's `cmd`, e.g. awk as gawk."""
        link = self._host("/stub/" + name)
        if os.path.lexists(link):
            os.remove(link)
        os.symlink(os.path.realpath(shutil.which(cmd)), link)

    def rename(self, old, new):
        os.rename(self._host(old), self._host(new))

    def write(self, path, text, mode=0o644):
        host = self._host(path)
        os.makedirs(os.path.dirname(host), exist_ok=True)
        with open(host, "w") as f:
            f.write(text)
        os.chmod(host, mode)

    def install(self, repo_path, dest=None):
        """Copy a repository file to the same path (or dest) in the root, executable."""
        with open(os.path.join(REPO, repo_path)) as f:
            self.write(dest or "/" + repo_path, f.read(), 0o755)

    def stub(self, name, body='echo "$(basename "$0") $*" >> /log'):
        """Put a fake command first on PATH; by default it logs its arguments."""
        self.write("/stub/" + name, "#!/bin/sh\n" + body + "\n", 0o755)

    def read(self, path):
        with open(self._host(path)) as f:
            return f.read()

    def exists(self, path):
        return os.path.lexists(self._host(path))

    def run(self, *argv):
        binds = []
        for d in HOST_DIRS:
            if os.path.isdir(d):
                binds += ["--ro-bind", d, d]
        path = "/stub:/usr/sbin:/usr/bin:/sbin:/bin:" + os.environ["PATH"]
        cmd = [BWRAP, "--bind", self.path, "/", *binds, "--dev", "/dev", "--proc", "/proc",
               "--tmpfs", "/tmp", "--chdir", "/", "--clearenv", "--setenv", "PATH", path, *argv]
        return subprocess.run(cmd, capture_output=True, text=True)
