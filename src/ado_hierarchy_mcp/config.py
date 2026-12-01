"""Credentials for the Azure DevOps client.

The environment variables ADO_ORG_URL and ADO_PAT win when both are set (this keeps
existing registrations working). Otherwise the values come from a JSON config file:
~/.config/orchestrate-epic/config.json, or the path in ORCHESTRATE_EPIC_CONFIG.
`orchestrate-epic setup` writes that file with owner-only permissions.
"""

import json
import os
from pathlib import Path

CONFIG_ENV = "ORCHESTRATE_EPIC_CONFIG"


def default_config_path() -> Path:
    return Path.home() / ".config" / "orchestrate-epic" / "config.json"


def config_path() -> Path:
    override = os.environ.get(CONFIG_ENV)
    return Path(override).expanduser() if override else default_config_path()


def load() -> tuple[str | None, str | None]:
    """Return (org_url, pat); either may be None when it is not configured."""
    org_url = os.environ.get("ADO_ORG_URL")
    pat = os.environ.get("ADO_PAT")
    path = config_path()
    if (not org_url or not pat) and path.exists():
        data = json.loads(path.read_text())
        org_url = org_url or data.get("org_url")
        pat = pat or data.get("pat")
    return org_url, pat
