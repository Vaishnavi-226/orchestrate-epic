"""`orchestrate-epic setup` and `doctor`: check prerequisites, store credentials,
install the bundled Claude Code skills and register the server."""

import filecmp
import getpass
import json
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from ado_hierarchy_mcp import config

MCP_SERVER_NAME = "ado-hierarchy"
SKILL_NAMES = ("orchestrate_epic", "duplicate-checks")


def claude_skills_dir() -> Path:
    return Path.home() / ".claude" / "skills"


def bundled_skills_dir() -> Path | None:
    """Find the skills shipped with this install.

    Order: inside the installed package, next to a source checkout, then the
    Homebrew share directory that sits beside bin/.
    """
    here = Path(__file__).resolve()
    candidates = [
        here.parent / "_skills",
        here.parents[2] / "skills",
        Path(sys.executable).resolve().parent.parent / "share" / "orchestrate-epic" / "skills",
    ]
    return next((c for c in candidates if c.is_dir()), None)


_IGNORED = ["__pycache__", ".DS_Store"]  # compiled files and Finder noise are never part of a skill


def _same_tree(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=filecmp.DEFAULT_IGNORES + _IGNORED)
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    if mismatch or errors:
        return False
    return all(_same_tree(a / d, b / d) for d in cmp.common_dirs)


def install_skills(
    src_root: Path,
    dest_root: Path,
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> list[str]:
    """Copy each bundled skill into dest_root. Returns the names that were installed or updated.

    A missing skill is copied. An identical one is left alone. A different one is moved
    aside to `<name>.bak-<timestamp>` and replaced, but only if the user agrees.
    """
    changed: list[str] = []
    dest_root.mkdir(parents=True, exist_ok=True)
    for name in SKILL_NAMES:
        src = src_root / name
        if not src.is_dir():
            out(f"  skipped {name}: not found in {src_root}")
            continue
        dest = dest_root / name
        if dest.exists():
            if _same_tree(src, dest):
                out(f"  {name}: already up to date")
                continue
            answer = ask(f"  {name} already exists and differs. Replace it (the old copy is kept as a backup)? [y/N] ")
            if answer.strip().lower() != "y":
                out(f"  {name}: left unchanged")
                continue
            backup = dest_root / f"{name}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
            dest.rename(backup)
            out(f"  {name}: old copy moved to {backup.name}")
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*_IGNORED))
        out(f"  {name}: installed to {dest}")
        changed.append(name)
    return changed


def mcp_server_status(claude_path: str) -> str:
    try:
        result = subprocess.run([claude_path, "mcp", "list"], capture_output=True, text=True, timeout=30)
    except (subprocess.SubprocessError, OSError) as e:
        return f"could not check ({e})"
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith(f"{MCP_SERVER_NAME}:"):
            return line.split(" - ", 1)[-1].strip() if " - " in line else line
    return "not registered"


def run_preflight(out: Callable[[str], None] = print) -> str | None:
    """Print a diagnostic summary and return the path of the `claude` CLI, if found."""
    out("Checking prerequisites...")
    claude_path = shutil.which("claude")
    out(f"  claude CLI:   {'found at ' + claude_path if claude_path else 'NOT FOUND (required: install Claude Code first)'}")
    for tool, why in (
        ("git", "worktrees and commits"),
        ("gh", "opening the pull request"),
        ("xcodegen", "iOS projects that generate their .xcodeproj (optional)"),
    ):
        found = shutil.which(tool)
        out(f"  {tool + ' CLI:':<13} {'found at ' + found if found else 'not found (needed for ' + why + ')'}")
    out(f"  MCP server:   {mcp_server_status(claude_path) if claude_path else 'skipped (claude CLI not found)'}")

    cfg = config.config_path()
    out(f"  config file:  {'found at ' + str(cfg) if cfg.exists() else 'not found: run `orchestrate-epic setup`'}")

    dest_root = claude_skills_dir()
    for name in SKILL_NAMES:
        path = dest_root / name
        out(f"  skill {name}: {'found at ' + str(path) if path.exists() else 'not found'}")
    return claude_path


def _write_config(path: Path, ask: Callable[[str], str], ask_secret: Callable[[str], str], out: Callable[[str], None]) -> bool:
    org_url = ask("Azure DevOps org URL (e.g. https://dev.azure.com/your-org): ").strip()
    pat = ask_secret("Personal access token (scope: Work Items: Read only; input hidden): ").strip()
    if not org_url or not pat:
        out("Aborting: the org URL and the token are both required.")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"org_url": org_url, "pat": pat}, indent=2) + "\n")
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    out(f"\nWrote config to {path} (owner-only permissions).")
    return True


def server_binary() -> str:
    """Absolute path of the command Claude Code should run to start the server.

    The command that is running `setup` is used when it is a real file (this covers a
    virtual environment that is not on PATH). The path must be absolute because Claude
    Code starts the server from other directories.
    """
    invoked = Path(sys.argv[0])
    if invoked.is_file():
        return str(invoked.absolute())
    return shutil.which("orchestrate-epic") or shutil.which("ado-hierarchy-mcp") or str(invoked)


def _register_with_claude(claude_path: str, out: Callable[[str], None]) -> None:
    status = mcp_server_status(claude_path)
    if status != "not registered":
        out(f"\nMCP server already registered with Claude ({status}): skipping registration.")
        out(f"  To re-register: claude mcp remove {MCP_SERVER_NAME}, then run setup again.")
        return
    binary = server_binary()
    args = [claude_path, "mcp", "add", MCP_SERVER_NAME, "--scope", "user", "--", binary, "serve"]
    out(f"\nRegistering with Claude Code:\n  {' '.join(args)}")
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as e:
        out(f"Registration failed: {e}")
        return
    if result.returncode == 0:
        out("Registered. Restart Claude Code to pick it up.")
    else:
        out(f"Registration failed:\n{(result.stderr or result.stdout).strip()}")


def run_setup(
    ask: Callable[[str], str] = input,
    ask_secret: Callable[[str], str] = getpass.getpass,
    out: Callable[[str], None] = print,
) -> int:
    claude_path = run_preflight(out)
    if not claude_path:
        out("\nAborting: the claude CLI is required to register this server (see https://claude.com/claude-code).")
        return 1

    out("")
    path = config.config_path()
    if path.exists():
        if ask(f"Config already exists at {path}. Overwrite? [y/N] ").strip().lower() == "y":
            if not _write_config(path, ask, ask_secret, out):
                return 1
        else:
            out("Leaving the existing config untouched.")
    elif not _write_config(path, ask, ask_secret, out):
        return 1

    out("\nInstalling the Claude Code skills...")
    src = bundled_skills_dir()
    if src is None:
        out("  no bundled skills found with this install; skipping.")
    else:
        install_skills(src, claude_skills_dir(), ask=ask, out=out)

    _register_with_claude(claude_path, out)
    out("\nNext: restart Claude Code, run `claude mcp list` (ado-hierarchy should be Connected), "
        "then try /orchestrate_epic on a small epic.")
    return 0
