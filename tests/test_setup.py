import json
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ado_hierarchy_mcp import cli, config, setup


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for var in ("ADO_ORG_URL", "ADO_PAT", config.CONFIG_ENV):
        monkeypatch.delenv(var, raising=False)
    return home


def make_skills(root: Path, text="v1"):
    for name in setup.SKILL_NAMES:
        (root / name).mkdir(parents=True)
        (root / name / "SKILL.md").write_text(f"{name} {text}")
    return root


# ---- config -------------------------------------------------------------

def test_config_file_is_used_when_env_is_empty(isolated_home):
    path = config.default_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"org_url": "https://dev.azure.com/o", "pat": "tok"}))
    assert config.load() == ("https://dev.azure.com/o", "tok")


def test_env_wins_over_file(isolated_home, monkeypatch):
    path = config.default_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"org_url": "https://file", "pat": "file-token"}))
    monkeypatch.setenv("ADO_ORG_URL", "https://env")
    monkeypatch.setenv("ADO_PAT", "env-token")
    assert config.load() == ("https://env", "env-token")


def test_missing_everything_returns_none(isolated_home):
    assert config.load() == (None, None)


def test_config_path_can_be_overridden(isolated_home, monkeypatch, tmp_path):
    other = tmp_path / "elsewhere.json"
    other.write_text(json.dumps({"org_url": "https://x", "pat": "p"}))
    monkeypatch.setenv(config.CONFIG_ENV, str(other))
    assert config.load() == ("https://x", "p")


# ---- skills -------------------------------------------------------------

def test_install_copies_missing_skills(tmp_path):
    src = make_skills(tmp_path / "src")
    dest = tmp_path / "dest"
    changed = setup.install_skills(src, dest, ask=lambda _: "n", out=lambda _: None)
    assert sorted(changed) == sorted(setup.SKILL_NAMES)
    assert (dest / "orchestrate_epic" / "SKILL.md").read_text() == "orchestrate_epic v1"


def test_identical_skills_are_left_alone(tmp_path):
    src = make_skills(tmp_path / "src")
    dest = tmp_path / "dest"
    setup.install_skills(src, dest, ask=lambda _: "n", out=lambda _: None)
    asked = []
    changed = setup.install_skills(src, dest, ask=lambda q: asked.append(q) or "y", out=lambda _: None)
    assert changed == [] and asked == []


def test_changed_skill_is_replaced_only_after_yes_and_backed_up(tmp_path):
    src = make_skills(tmp_path / "src", "v1")
    dest = tmp_path / "dest"
    setup.install_skills(src, dest, ask=lambda _: "n", out=lambda _: None)
    (src / "orchestrate_epic" / "SKILL.md").write_text("orchestrate_epic v2")

    assert setup.install_skills(src, dest, ask=lambda _: "n", out=lambda _: None) == []
    assert (dest / "orchestrate_epic" / "SKILL.md").read_text() == "orchestrate_epic v1"

    assert setup.install_skills(src, dest, ask=lambda _: "y", out=lambda _: None) == ["orchestrate_epic"]
    assert (dest / "orchestrate_epic" / "SKILL.md").read_text() == "orchestrate_epic v2"
    backups = list(dest.glob("orchestrate_epic.bak-*"))
    assert len(backups) == 1 and (backups[0] / "SKILL.md").read_text() == "orchestrate_epic v1"


def test_compiled_files_are_not_copied_and_do_not_count_as_a_difference(tmp_path):
    src = make_skills(tmp_path / "src")
    (src / "duplicate-checks" / "__pycache__").mkdir()
    (src / "duplicate-checks" / "__pycache__" / "x.cpython-312.pyc").write_bytes(b"\0")
    dest = tmp_path / "dest"
    setup.install_skills(src, dest, ask=lambda _: "n", out=lambda _: None)
    assert not (dest / "duplicate-checks" / "__pycache__").exists()

    # a compiled leftover in the installed copy must not trigger a "differs" prompt
    (dest / "duplicate-checks" / "__pycache__").mkdir()
    asked = []
    changed = setup.install_skills(src, dest, ask=lambda q: asked.append(q) or "y", out=lambda _: None)
    assert changed == [] and asked == []


def test_bundled_skills_found_in_source_checkout():
    found = setup.bundled_skills_dir()
    assert found is not None and (found / "orchestrate_epic" / "SKILL.md").exists()


# ---- claude registration / status --------------------------------------

def fake_run(stdout="", returncode=0, stderr=""):
    return lambda *a, **k: SimpleNamespace(stdout=stdout, returncode=returncode, stderr=stderr)


def test_status_parsing(monkeypatch):
    listing = (
        "Checking MCP server health…\n\n"
        "other: /bin/other serve - ✔ Connected\n"
        "ado-hierarchy: /x/.venv/bin/ado-hierarchy-mcp  - ✔ Connected\n"
    )
    monkeypatch.setattr(subprocess, "run", fake_run(listing))
    assert setup.mcp_server_status("claude") == "✔ Connected"


def test_status_not_registered(monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_run("other: /bin/other - ✔ Connected\n"))
    assert setup.mcp_server_status("claude") == "not registered"


def test_register_runs_claude_mcp_add_without_secrets(monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout="", returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    setup._register_with_claude("claude", out=lambda _: None)
    add = [c for c in calls if c[1:3] == ["mcp", "add"]]
    assert len(add) == 1
    assert add[0][:5] == ["claude", "mcp", "add", "ado-hierarchy", "--scope"]
    assert add[0][-1] == "serve"
    assert "-e" not in add[0]


def test_registered_command_is_an_absolute_path(monkeypatch, tmp_path):
    script = tmp_path / "bin" / "orchestrate-epic"
    script.parent.mkdir()
    script.write_text("#!/bin/sh\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["bin/orchestrate-epic", "setup"])  # relative, as typed from a venv
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout="", returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    setup._register_with_claude("claude", out=lambda _: None)
    registered = [c for c in calls if c[1:3] == ["mcp", "add"]][0][-2]
    assert Path(registered).is_absolute()
    assert Path(registered).samefile(script)


# ---- the whole setup, non-interactive -----------------------------------

def test_setup_writes_private_config_installs_skills_and_registers(isolated_home, monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout="", returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(setup.shutil, "which", lambda name: f"/usr/bin/{name}")
    answers = iter(["https://dev.azure.com/o"])
    messages = []

    rc = setup.run_setup(ask=lambda _: next(answers), ask_secret=lambda _: "secret-token", out=messages.append)

    assert rc == 0
    cfg = config.default_config_path()
    assert json.loads(cfg.read_text()) == {"org_url": "https://dev.azure.com/o", "pat": "secret-token"}
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
    assert (setup.claude_skills_dir() / "orchestrate_epic" / "SKILL.md").exists()
    assert any(c[1:3] == ["mcp", "add"] for c in calls)
    assert not any("secret-token" in m for m in messages)


def test_setup_stops_without_claude(isolated_home, monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    assert setup.run_setup(ask=lambda _: "", ask_secret=lambda _: "", out=lambda _: None) == 1
    assert not config.default_config_path().exists()


def test_setup_aborts_when_token_is_empty(isolated_home, monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_run(""))
    monkeypatch.setattr(setup.shutil, "which", lambda name: f"/usr/bin/{name}")
    rc = setup.run_setup(ask=lambda _: "https://dev.azure.com/o", ask_secret=lambda _: "", out=lambda _: None)
    assert rc == 1 and not config.default_config_path().exists()


# ---- command line --------------------------------------------------------

def test_unknown_command_prints_usage(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["orchestrate-epic", "bogus"])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 2
    assert "usage" in capsys.readouterr().err
