# orchestrate-epic

A Claude Code skill that implements an epic's work items (PBIs) **in parallel**: one background worker per PBI, each in its own git worktree. You get one integration branch with **one commit per PBI** and one combined pull request.

```
/orchestrate_epic <epic-id>
```

## What you get

- **`orchestrate_epic`**: the skill.
- **`duplicate-checks`**: an optional local check for likely Sonar duplication before the PR.
- **A read-only Azure DevOps server**: the skill needs it to read an epic and list its child PBIs. It never writes to Azure DevOps.

One command installs all three.

## Requirements

| Tool | Needed for |
|---|---|
| Python 3.10 or newer | The server, `setup` and the duplication check |
| `claude` CLI (Claude Code) | Running the skills and registering the server |
| `git` | Worktrees, commits and cherry-picks |
| `gh` CLI, authenticated | The PR template and opening the PR |
| Your project's build tools | Building and testing each PBI, for example Xcode for iOS or Gradle and the Android SDK for Android |
| Azure DevOps token, scope **Work Items: Read** only | Reading the epic and its PBIs |

**Python packages** (installed automatically): `mcp` 2.3.0 (2 or newer is required), `azure-devops` 7.1.0b4 (a pre-release build), `msrest` 0.7.1. `pytest` 9.2.0 is for the tests only. The versions are the ones the tests ran with.

## Install

You need access to this repository.

```sh
git clone git@github.com:Vaishnavi-226/orchestrate-epic.git
cd orchestrate-epic
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/orchestrate-epic setup
```

If `python3 --version` shows something older than 3.10, use a newer interpreter, for example `python3.12 -m venv .venv`.

`setup` checks your tools, asks for your Azure DevOps org URL and token, installs the two skills into `~/.claude/skills`, and registers the server with Claude Code. Then restart Claude Code and run `claude mcp list`: `ado-hierarchy` should show `✔ Connected`.

## Usage

```
/orchestrate_epic <epic-id> [--plan] [--duplicates | --no-duplicates] [--concurrency N]
```

| Flag | Effect |
|---|---|
| none | Default flow. Asks whether to run the duplication check. |
| `--plan` | Plans every PBI first, writes the plans to one file, and waits for your approval before any code is written. |
| `--duplicates` / `--no-duplicates` | Run or skip the duplication check without asking. |
| `--concurrency N` | Number of parallel workers (default 3). |

Start with a small epic of two or three independent PBIs.

> **Note:** keep the computer from sleeping during a run. A sleeping machine pauses builds and workers and expires the prompt cache.

## More

- [How a run works](docs/how-it-works.md): the steps, what to expect, known limitations.
- [Setup and configuration](docs/setup-and-config.md): what `setup` does, the config file, registering by hand, troubleshooting.
- [Development](docs/development.md): the server's tools, repository layout, tests, releasing.

## Status

Beta, tested on iOS only.
