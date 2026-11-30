#!/usr/bin/env python3
"""Replica test: the plugin's real packages installed over one another with real dpkg.

Each sequence starts from a throwaway root, which bubblewrap makes / so the maintainer
scripts' absolute paths land in it. A stand-in openmediavault package carries OMV's real
settings tools and web root, copied from an OMV box by fetch-omv.sh: the shell helper
functions, omv-confdbadm and the openmediavault Python package, whose loader refuses a
stored setting the data model lacks. omv-salt, sudo and logger are stand-ins (standin/):
`omv-salt deploy run` loads the settings with OMV's loader, renders the installed states
with Jinja and carries out the four state functions they use. apt is emulated: the dpkg
commands apt runs, then its DPkg::Post-Invoke hooks as configured when the run started,
only if dpkg succeeded. Not covered: salt itself, apt itself and OMV's trigger actions.

The tools are linked into each root from their nix store paths, so run it in a nix shell:

  tests/replica/fetch-omv.sh <omv host> <omv copy>
  nix shell --impure --expr 'let p = (builtins.getFlake "nixpkgs").legacyPackages.${builtins.currentSystem};
    in [ (p.python3.withPackages (ps: [ ps.lxml ps.packaging ps.natsort ps.jinja2 ps.pyyaml ]))
         p.dpkg p.xmlstarlet p.dash p.bash p.coreutils p.findutils p.gnused p.gnugrep p.mawk
         p.diffutils p.gnutar p.bubblewrap ]' \\
    --command python3 -I tests/replica/replica.py --omv <omv copy> --fork <fork .deb> \\
      --upstream <upstream .deb> [--control <older fork .deb>] [sequence ...]

--upstream is the release the box runs. The replica derives two more packages by changing
only the version: upstream raised by one (a future upstream release) and the fork with
".replica1" appended (a later fork build). --control is a fork build without the cleanup
for versions that lack Enhanced Dark Mode (bbe3238 or older); its sequences must fail.
"""
import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = "openmediavault-customthemes"
CSS_TAG = '<!--patchomv--><link rel="stylesheet" href="/theme.css">'
JS_TAG = '<!--patchomv--><script src="/theme.js"></script>'
WALLPAPERS = ("login", "standby", "shutdown")
ORIGINAL_IMAGE = "OMV's original {}.jpg\n"
ABSENT = "(absent)"
DPKG = "dpkg --force-bad-path"  # skips only dpkg's check that PATH holds ldconfig and start-stop-daemon
ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
       "PYTHONPATH": "/usr/lib/python3/dist-packages",  # where Debian's python3 looks by default
       "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8", "HOME": "/root", "TERM": "dumb"}
# Programs linked into each root by name, and the command whose store path each comes from.
LINKS = {"sh": "dash", "dash": "dash", "bash": "bash", "awk": "mawk", "mawk": "mawk", "sed": "sed",
         "grep": "grep", "find": "find", "xargs": "xargs", "cmp": "cmp", "diff": "diff", "tar": "tar",
         "xmlstarlet": "xmlstarlet", "python3": "python3"}
MODULES = ("lxml", "packaging", "natsort", "jinja2", "yaml")  # OMV's loader and the omv-salt stand-in
# Directories OMV (or apt) owns on a real system, so dpkg never removes them with the plugin.
OWNED_DIRS = ("usr/share/openmediavault/datamodels", "usr/share/openmediavault/confdb/create.d",
              "usr/share/openmediavault/confdb/migrations.d", "srv/salt/omv/deploy",
              "usr/share/openmediavault/engined/rpc", "usr/share/openmediavault/engined/module",
              "usr/share/openmediavault/workbench/component.d",
              "usr/share/openmediavault/workbench/navigation.d",
              "usr/share/openmediavault/workbench/route.d", "usr/share/doc", "etc/apt/apt.conf.d")
OMV_POSTINST = """#!/bin/sh
set -e
case "$1" in
  configure)
    if [ ! -e /etc/openmediavault/config.xml ]; then
      mkdir -p /etc/openmediavault
      printf '%s\\n' '<?xml version="1.0" encoding="UTF-8"?>' '<config>' '  <version>8.0</version>' \\
        '  <system>' '  </system>' '</config>' >/etc/openmediavault/config.xml
    fi
    ;;
  triggered)
    echo "openmediavault postinst triggered: $2" >>/log
    ;;
esac
exit 0
"""


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def read(path):
    with open(path) as f:
        return f.read()


def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def version_of(deb):
    return run("dpkg-deb", "--field", deb, "Version").strip()


def raised(version):
    """8.3.2-1 -> 8.3.3-1: the last number of the upstream part plus one."""
    m = re.match(r"^(.*?)(\d+)(-[^-]*)?$", version)
    return f"{m[1]}{int(m[2]) + 1}{m[3] or ''}"


def repack(src, deb, version):
    """src's package with only its version changed."""
    stage = deb[:-len(".deb")]
    shutil.rmtree(stage, ignore_errors=True)
    run("dpkg-deb", "--raw-extract", src, stage)
    control = os.path.join(stage, "DEBIAN/control")
    write(control, re.sub(r"^Version: .*$", "Version: " + version, read(control), flags=re.M))
    run("dpkg-deb", "--root-owner-group", "--build", stage, deb)


def build_omv(copy, deb):
    """The stand-in openmediavault package. Returns OMV's index.html without the plugin's lines."""
    stage = deb[:-len(".deb")]
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(copy, stage, ignore=shutil.ignore_patterns("omv-version"))
    www = os.path.join(stage, "var/www/openmediavault")
    pristine = read(os.path.join(www, "index.html")).replace(CSS_TAG, "").replace(JS_TAG, "")
    write(os.path.join(www, "index.html"), pristine)
    for img in WALLPAPERS:
        write(os.path.join(www, f"assets/images/{img}.jpg"), ORIGINAL_IMAGE.format(img))
    shutil.copy(os.path.join(HERE, "standin/omv-salt"), os.path.join(stage, "usr/sbin/omv-salt"))
    for d in OWNED_DIRS:
        os.makedirs(os.path.join(stage, d), exist_ok=True)
    write(os.path.join(stage, "DEBIAN/control"),
          f"Package: openmediavault\nVersion: {read(os.path.join(copy, 'omv-version')).strip()}\n"
          "Architecture: all\nMaintainer: Replica <replica@example.invalid>\n"
          "Description: replica of openmediavault\n Real settings tools; omv-salt is a stand-in.\n")
    write(os.path.join(stage, "DEBIAN/triggers"), "interest update-workbench\ninterest restart-engined\n")
    write(os.path.join(stage, "DEBIAN/postinst"), OMV_POSTINST, 0o755)
    for dirpath, _, filenames in os.walk(stage):
        os.chmod(dirpath, 0o755)
        for f in filenames:
            p = os.path.join(dirpath, f)
            os.chmod(p, 0o755 if os.stat(p).st_mode & 0o100 else 0o644)
    run("dpkg-deb", "--root-owner-group", "--build", stage, deb)
    return pristine


def make_root(path, debs):
    shutil.rmtree(path, ignore_errors=True)
    for d in ("usr/bin", "usr/sbin", "usr/lib", "etc/dpkg/dpkg.cfg.d", "var/lib/dpkg/info",
              "var/lib/dpkg/updates", "var/lib/dpkg/triggers", "var/lib/dpkg/alternatives",
              "var/log", "root", "tmp", "pkgs"):
        os.makedirs(os.path.join(path, d))
    for link, target in (("bin", "usr/bin"), ("sbin", "usr/sbin"), ("lib", "usr/lib")):
        os.symlink(target, os.path.join(path, link))  # merged /usr, as on Debian 13
    for f in ("var/lib/dpkg/status", "var/lib/dpkg/available", "log"):
        write(os.path.join(path, f), "")
    write(os.path.join(path, "etc/passwd"), "root:x:0:0:root:/root:/bin/sh\n")
    write(os.path.join(path, "etc/group"), "root:x:0:\n")
    bindir = os.path.join(path, "usr/bin")
    for prog, cmd in LINKS.items():
        os.symlink(shutil.which(cmd), os.path.join(bindir, prog))
    for anchor in ("ls", "dpkg"):  # every other program of coreutils and of dpkg
        d = os.path.dirname(shutil.which(anchor))
        for prog in os.listdir(d):
            if not os.path.lexists(os.path.join(bindir, prog)):
                os.symlink(os.path.join(d, prog), os.path.join(bindir, prog))
    for stub in ("sudo", "logger"):
        shutil.copy(os.path.join(HERE, "standin", stub), bindir)
    for key, deb in debs.items():
        try:
            os.link(deb, os.path.join(path, "pkgs", key + ".deb"))
        except OSError:
            shutil.copy(deb, os.path.join(path, "pkgs", key + ".deb"))


def sandbox(root, script):
    cmd = ["bwrap", "--bind", root, "/", "--ro-bind", "/nix", "/nix", "--dev", "/dev",
           "--proc", "/proc", "--tmpfs", "/tmp", "--unshare-all", "--unshare-user", "--uid", "0",
           "--gid", "0", "--die-with-parent", "--chdir", "/", "--clearenv"]
    for k, v in ENV.items():
        cmd += ["--setenv", k, v]
    return subprocess.run(cmd + ["/bin/sh", "-c", script], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True)


def post_invoke(root):
    cmds = []
    d = os.path.join(root, "etc/apt/apt.conf.d")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        for block in re.findall(r"DPkg::Post-Invoke\s*\{(.*?)\}\s*;", read(os.path.join(d, f)), re.S | re.I):
            cmds += re.findall(r'"([^"]*)"', block)
    return cmds


def apt(root, dpkg_script):
    """apt reads its hooks when it starts, runs dpkg, then the Post-Invoke hooks if dpkg succeeded."""
    hooks = post_invoke(root)
    r = sandbox(root, dpkg_script)
    out = f"$ {dpkg_script}\n{r.stdout}{r.stderr}"
    if r.returncode == 0:
        for hook in hooks:
            h = sandbox(root, hook)
            out += f"[apt Post-Invoke] {hook} -> exit {h.returncode}\n{h.stdout}{h.stderr}"
    return r.returncode, out


def act(root, action):
    kind = action[0]
    if kind == "install":
        return apt(root, f"{DPKG} --no-triggers --unpack --auto-deconfigure /pkgs/{action[1]}.deb"
                         f" && {DPKG} --configure --pending")
    if kind in ("remove", "purge"):
        return apt(root, f"{DPKG} --{kind} {PKG}")
    if kind == "apt-run":  # an apt run that changes nothing of the plugin
        return apt(root, "true")
    if kind == "ui":  # the web UI: Save writes the settings, Apply deploys
        r = sandbox(root, action[1])
        return r.returncode, f"$ {action[1]}\n{r.stdout}{r.stderr}"
    raise ValueError(action)


def dpkg_status(root):
    pkgs, cur = {}, {}
    for line in read(os.path.join(root, "var/lib/dpkg/status")).splitlines() + [""]:
        if not line:
            if "Package" in cur:
                pkgs[cur["Package"]] = cur
            cur = {}
        elif not line[0].isspace() and ":" in line:
            k, v = line.split(":", 1)
            cur[k] = v.strip()
    return pkgs


def snapshot(root, pristine):
    s = {}
    st = dpkg_status(root)
    status = st.get(PKG, {}).get("Status", "not installed")
    s["status"] = "not installed" if status.endswith("not-installed") else status
    s["version"] = st.get(PKG, {}).get("Version", "-")
    s["omv"] = st.get("openmediavault", {}).get("Status", "?")
    ct = ET.parse(os.path.join(root, "etc/openmediavault/config.xml")).getroot().find("system/customthemes")
    settings = None if ct is None else {c.tag: (c.text or "") for c in ct}
    s["settings"] = "(none)" if settings is None else "present"
    for key in ("enhanceddark", "darktheme", "removecursor"):
        s[key] = settings.get(key, ABSENT) if settings is not None else ABSENT
    if os.path.exists(os.path.join(root, "usr/share/openmediavault/datamodels/conf.system.customthemes.json")):
        r = sandbox(root, "omv-confdbadm read conf.system.customthemes")
        s["loader"] = "ok" if r.returncode == 0 else "fails"
        s["loader_out"] = (r.stdout + r.stderr).strip()
    else:
        s["loader"] = "n/a"  # no data model installed: nothing loads these settings
    www = os.path.join(root, "var/www/openmediavault")
    for f in ("theme.css", "theme.js"):
        s[f] = os.path.exists(os.path.join(www, f))
        s[f + " bytes"] = os.path.getsize(os.path.join(www, f)) if s[f] else 0
    s["stamp"] = os.path.exists(os.path.join(root, "var/lib/omv-customthemes/styles.stamp"))
    index = read(os.path.join(www, "index.html"))
    s["css_tag"], s["js_tag"] = index.count(CSS_TAG), index.count(JS_TAG)
    s["index_rest"] = "pristine" if index.replace(CSS_TAG, "").replace(JS_TAG, "") == pristine else "CHANGED"
    dpath = os.path.join(root, "var/lib/dpkg/diversions")
    div = read(dpath).splitlines() if os.path.exists(dpath) else []
    s["diversions"] = sum(1 for i in range(2, len(div), 3) if div[i] == PKG)
    login = os.path.join(www, "assets/images/login.jpg")
    s["login.jpg"] = "missing" if not os.path.exists(login) else (
        "original" if read(login) == ORIGINAL_IMAGE.format("login") else "other")
    r = sandbox(root, "dpkg --audit")
    s["audit"] = (r.stdout + r.stderr).strip() or "clean"
    return s


def upstream(version, darktheme="1"):
    return {"action": "ok", "status": "install ok installed", "version": version,
            "omv": "install ok installed", "settings": "present", "enhanceddark": ABSENT,
            "darktheme": darktheme, "removecursor": darktheme, "loader": "ok", "theme.css": True,
            "theme.js": False, "stamp": False, "css_tag": 1, "js_tag": 0, "index_rest": "pristine",
            "diversions": 3, "login.jpg": "original", "audit": "clean"}


def fork(version, level, stamp):
    e = upstream(version)
    e.update({"enhanceddark": level, "theme.js": True, "js_tag": 1, "stamp": stamp})
    return e


def removed(level=ABSENT):
    return {"action": "ok", "status": "deinstall ok config-files", "omv": "install ok installed",
            "settings": "present", "enhanceddark": level, "darktheme": "1", "loader": "n/a",
            "theme.css": False, "theme.js": False, "stamp": False, "css_tag": 0, "js_tag": 0,
            "index_rest": "pristine", "diversions": 0, "login.jpg": "original", "audit": "clean"}


def purged():
    e = removed()
    e.update({"status": "not installed", "settings": "(none)", "darktheme": ABSENT})
    return e


def half_configured(version, stale_level):
    return {"action": "fails", "status": "install ok half-configured", "version": version,
            "enhanceddark": stale_level, "loader": "fails"}


HELPERS = ". /usr/share/openmediavault/scripts/helper-functions"
USER_SETTINGS = (f"{HELPERS} && omv_config_update /config/system/customthemes/darktheme 1"
                 " && omv_config_update /config/system/customthemes/removecursor 1"
                 " && omv-salt deploy run customthemes")
PICK_DEEP = (f"{HELPERS} && omv_config_update /config/system/customthemes/enhanceddark deep"
             " && omv-salt deploy run customthemes")


def sequences(v, with_control):
    """(name, title, is a control, [(step, action, expected state)])"""
    def prefix(build):
        return [
            (f"apt install upstream {v['upstream']} (fresh)", ("install", "upstream"), upstream(v["upstream"], darktheme="0")),
            ("turn on the dark tweak and cursor fix, Save + Apply", ("ui", USER_SETTINGS), upstream(v["upstream"])),
            (f"apt install {v[build]}", ("install", build), fork(v[build], "off", stamp=False)),
            ("pick level 'deep', Save + Apply", ("ui", PICK_DEEP), fork(v[build], "deep", stamp=False)),
            ("another apt run that changes nothing of the plugin", ("apt-run",), fork(v[build], "deep", stamp=True)),
        ]
    seqs = [
        ("S1", "the fork, a future upstream release over it, then back", False, prefix("fork") + [
            (f"apt install {v['bumped']} (a future upstream release)", ("install", "bumped"), upstream(v["bumped"])),
            ("apt install --allow-downgrades the fork again", ("install", "fork"), fork(v["fork"], ABSENT, stamp=False)),
            ("apt remove the fork (its setting is absent by now)", ("remove",), removed()),
            (f"apt install upstream {v['upstream']}", ("install", "upstream"), upstream(v["upstream"])),
        ]),
        ("S2", "downgrade straight to upstream", False, prefix("fork") + [
            (f"apt install --allow-downgrades upstream {v['upstream']}", ("install", "upstream"), upstream(v["upstream"])),
        ]),
        ("S3", "remove the fork, then install upstream", False, prefix("fork") + [
            ("apt remove the fork", ("remove",), removed()),
            (f"apt install upstream {v['upstream']}", ("install", "upstream"), upstream(v["upstream"])),
        ]),
        ("S4", "purge the fork, then install upstream", False, prefix("fork") + [
            ("apt purge the fork", ("purge",), purged()),
            (f"apt install upstream {v['upstream']}", ("install", "upstream"), upstream(v["upstream"], darktheme="0")),
        ]),
        ("S5", "a later fork build over the fork keeps everything", False, prefix("fork") + [
            (f"apt install {v['nextfork']} (a later fork build)", ("install", "nextfork"),
             fork(v["nextfork"], "deep", stamp=True)),
        ]),
    ]
    if with_control:
        seqs += [
            ("C1", "control: S1's upgrade from the control build", True, prefix("control") + [
                (f"apt install {v['bumped']}", ("install", "bumped"), half_configured(v["bumped"], "deep")),
            ]),
            ("C2", "control: S2's downgrade from the control build", True, prefix("control") + [
                (f"apt install --allow-downgrades upstream {v['upstream']}", ("install", "upstream"),
                 half_configured(v["upstream"], "deep")),
            ]),
            ("C3", "control: S3's remove + install from the control build", True, prefix("control") + [
                ("apt remove the control build", ("remove",), removed(level="deep")),
                (f"apt install upstream {v['upstream']}", ("install", "upstream"), half_configured(v["upstream"], "deep")),
            ]),
        ]
    return seqs


def brief(s):
    return (f"{s['status']} {s['version']} | enhanceddark={s['enhanceddark']} darktheme={s['darktheme']}"
            f" removecursor={s['removecursor']} | loader {s['loader']}"
            f" | theme.css {s['theme.css bytes'] if s['theme.css'] else 'no'}"
            f" theme.js {s['theme.js bytes'] if s['theme.js'] else 'no'} stamp {'yes' if s['stamp'] else 'no'}"
            f" | lines css {s['css_tag']} js {s['js_tag']} | diversions {s['diversions']}"
            f" | login.jpg {s['login.jpg']} | audit {'clean' if s['audit'] == 'clean' else 'NOT clean'}")


def run_sequence(root, steps, pristine):
    transcript, logpos, ok = [], 0, True
    for i, (label, action, expect) in enumerate(steps, 1):
        rc, out = act(root, action)
        s = snapshot(root, pristine)
        s["action"] = "ok" if rc == 0 else "fails"
        log = read(os.path.join(root, "log"))
        transcript.append(f"--- step {i}: {label}\n{out}--- /log:\n{log[logpos:]}"
                          f"--- loader: {s.get('loader_out', 'n/a')}\n")
        logpos = len(log)
        bad = [f"{k}: expected {v!r}, got {s.get(k)!r}" for k, v in expect.items() if s.get(k) != v]
        ok = ok and not bad
        note = " (action failed, as expected)" if rc and not bad else ""
        print(f"{i}. {label}: {'as expected' if not bad else 'NOT AS EXPECTED'}{note}")
        print(f"   {brief(s)}")
        for b in bad:
            print(f"   ! {b}")
        if rc or bad:
            tail = [line for line in out.splitlines() if line.strip()][-12:]
            print("   output (last lines):\n" + "\n".join("     " + line for line in tail))
            if s.get("loader") == "fails":
                print(f"   loader says: {s['loader_out'].splitlines()[-1]}")
    return ok, "".join(transcript)


def main():
    ap = argparse.ArgumentParser(description="Install the plugin's packages over one another in a replica.")
    ap.add_argument("--omv", required=True, help="folder made by fetch-omv.sh")
    ap.add_argument("--fork", required=True, help="the fork's package")
    ap.add_argument("--upstream", required=True, help="upstream's package: the release the box runs")
    ap.add_argument("--control", help="a fork build without the cleanup; its sequences must fail")
    ap.add_argument("--work", help="folder for roots, packages and transcripts (default: a new temporary one)")
    ap.add_argument("only", nargs="*", metavar="sequence", help="run only these, e.g. S1 C1")
    args = ap.parse_args()
    missing = [c for c in [*LINKS.values(), "ls", "dpkg", "dpkg-deb", "bwrap"] if not shutil.which(c)]
    missing += [m for m in MODULES if importlib.util.find_spec(m) is None]
    if missing:
        sys.exit("missing: " + " ".join(missing) + " (see the nix shell line in this file's docstring)")

    work = os.path.abspath(args.work or tempfile.mkdtemp(prefix="customthemes-replica-"))
    build = os.path.join(work, "build")
    os.makedirs(build, exist_ok=True)
    debs = {"fork": args.fork, "upstream": args.upstream}
    if args.control:
        debs["control"] = args.control
    v = {key: version_of(deb) for key, deb in debs.items()}
    v["bumped"], v["nextfork"] = raised(v["upstream"]), v["fork"] + ".replica1"
    for key, src in (("bumped", args.upstream), ("nextfork", args.fork)):
        debs[key] = os.path.join(build, f"{PKG}_{v[key]}_all.deb")
        repack(src, debs[key], v[key])
    debs["omv"] = os.path.join(build, "openmediavault_all.deb")
    pristine = build_omv(args.omv, debs["omv"])

    results = []
    for name, title, control, steps in sequences(v, bool(args.control)):
        if args.only and name not in args.only:
            continue
        root = os.path.join(work, "roots", name)
        make_root(root, debs)
        r = sandbox(root, f"{DPKG} --install /pkgs/omv.deb")
        if r.returncode:
            sys.exit(f"{name}: installing the stand-in openmediavault failed:\n{r.stdout}{r.stderr}")
        write(os.path.join(root, "log"), "")
        print(f"\n=== {name}: {title}")
        ok, transcript = run_sequence(root, steps, pristine)
        write(os.path.join(work, "roots", name + ".transcript"), transcript)
        results.append((name, title, control, ok))
    print("\n=== summary")
    for name, title, control, ok in results:
        verdict = ("failed as expected" if ok else "DID NOT FAIL AS EXPECTED") if control else ("pass" if ok else "FAIL")
        print(f"{name}: {verdict} ({title})")
    print(f"transcripts: {os.path.join(work, 'roots')}/<sequence>.transcript")
    return 0 if all(ok for *_, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
