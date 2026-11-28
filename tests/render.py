"""Test utility: render the plugin's salt states as salt would, with OMV's config stubbed."""
import json
import os
import unittest

from sandbox import REPO

try:
    import jinja2
    import yaml
except ImportError:
    jinja2 = None
needs_jinja = unittest.skipUnless(jinja2, "needs jinja2 and PyYAML")
STATES = "srv/salt/omv/deploy/customthemes"


def render(path, **context):
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    env.filters["to_bool"] = lambda v: v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
    env.filters["path_join"] = lambda base, *parts: os.path.join(base, *parts)
    env.filters["json"] = json.dumps
    with open(os.path.join(REPO, path)) as f:
        return env.from_string(f.read()).render(**context)


def render_sls(name, config):
    """Return {state id: (function, {option: value})} for one state file."""
    text = render(os.path.join(STATES, name), salt={"omv_conf.get": lambda _id: config},
                  tpldir=os.path.relpath(STATES, "srv/salt"))
    states = {}
    for sid, body in (yaml.safe_load(text) or {}).items():
        (fun, options), = body.items()
        states[sid] = (fun, {k: v for item in options for k, v in item.items()})
    return states
