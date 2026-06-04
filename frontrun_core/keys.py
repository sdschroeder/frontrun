#!/usr/bin/env python3
"""frontrun_core.keys -- the ONE place Frontrun discovers API credentials.

Every part of the kit (run.py, the collectors, the embeddings recall-net, the
polarity guard) imports from here so there is exactly one discovery policy.

Discovery order is fully public and documented (no hidden machine-specific
paths):

  1. the real process environment (os.environ) -- always wins
  2. the repo-local ``.env`` at the repo root. This is the documented public
     path: ``cp .env.example .env`` and paste your keys right there.
  3. an optional file named by the ``$FRONTRUN_SECRETS`` env var -- the opt-in
     way to point at a shared / external secrets file living outside the repo.

The parser is export-prefix-aware (``export KEY=value``) and quote-aware
(single or double quotes around the value). It never prints secret values.

Typical use:

    from frontrun_core import keys
    keys.load_env()                      # populate os.environ from files (once)
    api_key = keys.get_key("OPENAI_API_KEY")

``get_key`` calls ``load_env`` implicitly, so a single call is enough.
"""
from __future__ import annotations

import os

# Repo root is the parent of this package directory.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _candidate_files() -> list[str]:
    """Ordered list of secrets files to scan.

    The real process environment is handled separately (it always wins); this is
    only the file search order:
      1. the repo-local ``.env`` (``cp .env.example .env``)
      2. the file named by ``$FRONTRUN_SECRETS`` -- the documented opt-in for
         pointing at a shared / external secrets file outside the repo.

    No machine-specific or maintainer-only paths are baked in; point
    ``$FRONTRUN_SECRETS`` at any external file you want included.
    """
    files: list[str] = [os.path.join(REPO_ROOT, ".env")]
    override = os.environ.get("FRONTRUN_SECRETS", "")
    if override:
        files.append(override)
    return files


def _parse_env_file(path: str) -> dict:
    """Parse a shell-ish KEY=VALUE file into a dict. Never raises.

    Export-prefix-aware (``export KEY=value``) and quote-aware (one layer of
    matching single or double quotes around the value is stripped). Comments and
    blank lines are ignored.
    """
    out: dict = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                if "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                if not key or any(c.isspace() for c in key):
                    continue
                val = val.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                    val = val[1:-1]
                out[key] = val
    except OSError:
        pass
    return out


def load_env() -> list[str]:
    """Load the candidate secrets files into ``os.environ`` (public first).

    Real process env always wins: a key already present in ``os.environ`` is
    never overwritten. Returns the list of key NAMES that were newly loaded
    (names only -- never values). Safe to call repeatedly.
    """
    loaded: list[str] = []
    for path in _candidate_files():
        if not path or not os.path.isfile(path):
            continue
        for key, val in _parse_env_file(path).items():
            if key and key not in os.environ:
                os.environ[key] = val
                loaded.append(key)
    return loaded


def get_key(name: str, *aliases: str) -> str | None:
    """Return the first non-empty value for ``name`` (or any alias).

    Checks the real environment first, then loads the candidate files (public
    first) and checks again. Never prints the value. Returns ``None`` if no
    candidate carries a non-empty value.
    """
    names = (name, *aliases)
    for n in names:
        v = os.environ.get(n)
        if v and v.strip():
            return v.strip()
    load_env()
    for n in names:
        v = os.environ.get(n)
        if v and v.strip():
            return v.strip()
    return None


def get_credentials(login_names, password_names) -> tuple[str, str]:
    """Return a (login, password) pair for paired creds like DataForSEO.

    ``login_names`` / ``password_names`` are iterables of acceptable env-var
    names (checked in order). Returns ("", "") if either side is missing.
    """
    login = get_key(*login_names) or ""
    password = get_key(*password_names) or ""
    return login, password
