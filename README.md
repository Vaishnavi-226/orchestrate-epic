# ado-hierarchy-mcp

A small, **read-only** [MCP](https://modelcontextprotocol.io/) server for Azure DevOps that reads work items and walks their parent/child hierarchy (Epic > Feature > PBI). It also ships two Claude Code skills, `orchestrate_epic` and `duplicate-checks`, and a `setup` command that installs everything in one go.

It never writes to Azure DevOps.

## What is in this repo

```
src/ado_hierarchy_mcp/
├── cli.py      # `serve` (default), `setup`, `doctor`
├── setup.py    # preflight, credentials wizard, skill install, registration with Claude Code
├── config.py   # reads the config file or environment variables
├── client.py   # Azure DevOps SDK calls
└── server.py   # MCP tool definitions
skills/
├── orchestrate_epic/   # implements an epic's PBIs in parallel, one commit per PBI, one PR
└── duplicate-checks/   # optional local duplication pre-check (needs python3)
scripts/pyinstaller_entry.py        # entry point for the standalone binary
packaging/homebrew/                 # formula template for a Homebrew tap (not released yet)
.github/workflows/release.yml       # on a `v*` tag: tests, builds the binary, creates a GitHub release
config.example.json
tests/
```

## Tools

| Tool | What it returns |
|---|---|
| `get_work_item(work_item_id)` | id, type, title, state, effort, description (HTML), acceptance criteria, tags, `parent_id`, `child_ids`, and `links` (hyperlinks such as design/Confluence URLs, plus related item IDs) |
| `list_child_work_items(work_item_id, include_tasks=false)` | Direct children: id, type, title, state, effort |
| `get_work_item_tree(work_item_id, max_depth=3, include_tasks=false)` | The item with all descendants nested under `children` |

## Installation

### From source (works today)

Requires Python 3.10+ and the `claude` CLI.

```sh
git clone git@github.com:Vaishnavi-226/ado-hierarchy-mcp.git
cd ado-hierarchy-mcp
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ado-hierarchy-mcp setup
```

### Homebrew (planned)

The repo contains a release workflow and a formula template, but no release or tap has been published yet. Once they are, installing will be:

```sh
brew tap <owner>/ado-hierarchy-mcp <tap repo URL>
brew install ado-hierarchy-mcp
ado-hierarchy-mcp setup
```

## Configuration

Run this once after installing:

```sh
ado-hierarchy-mcp setup
```

It does four things in order:

1. **Preflight:** checks for the `claude`, `git`, `gh` and `xcodegen` CLIs, whether this server is already registered and connected, whether a config file exists, and whether the two skills are installed. `claude` is the only mandatory one.
2. **Credentials:** asks for your Azure DevOps org URL and a personal access token (input hidden) and writes them to `~/.config/ado-hierarchy-mcp/config.json` with owner-only permissions. The token needs the **Work Items: Read** scope only.
3. **Skills:** copies `orchestrate_epic` and `duplicate-checks` into `~/.claude/skills`. An identical copy is left alone. A different copy is replaced only if you say yes, and the old one is kept as `<name>.bak-<timestamp>`.
4. **Registration:** runs `claude mcp add ado-hierarchy --scope user -- <binary> serve` for you (skipped if it is already registered). No token is passed on the command line, so none ends up in `~/.claude.json`.

Restart Claude Code afterwards.

`ado-hierarchy-mcp doctor` runs only the preflight, to diagnose a broken setup without changing anything.

### Settings

The config file is JSON (see `config.example.json`):

| Key | Required | Description |
|---|---|---|
| `org_url` | yes | e.g. `https://dev.azure.com/your-org` |
| `pat` | yes | Personal access token with the Work Items: Read scope |

The file is read from `~/.config/ado-hierarchy-mcp/config.json`, or from the path in `ADO_HIERARCHY_MCP_CONFIG`. The environment variables `ADO_ORG_URL` and `ADO_PAT`, if both are set, take precedence, so registrations made before `setup` existed keep working. The file holds the token in plain text: keep it out of version control and rotate the token if it is shared.

Optional environment variables for non-default process templates: `ADO_EFFORT_FIELD`, `ADO_ACCEPTANCE_CRITERIA_FIELD`, `ADO_TASK_TYPE`.

### Commands

| Command | What it does |
|---|---|
| `ado-hierarchy-mcp` or `ado-hierarchy-mcp serve` | Runs the MCP server (the default, so existing registrations are unchanged) |
| `ado-hierarchy-mcp setup` | Preflight, credentials, skills, registration |
| `ado-hierarchy-mcp doctor` | Preflight only |

### Registering by hand

If you prefer not to use `setup`:

```sh
claude mcp add ado-hierarchy -s user \
  -e ADO_ORG_URL=https://dev.azure.com/<your-org> \
  -e ADO_PAT=<your-token> \
  -- /absolute/path/to/.venv/bin/ado-hierarchy-mcp serve
```

`-e` values are stored in plain text in `~/.claude.json`. Undo with `claude mcp remove ado-hierarchy`.

## Verify the setup in Claude Code

1. Restart Claude Code so the new session picks up the registration.
2. Run `claude mcp list`. You should see `ado-hierarchy: … - ✔ Connected`.
3. In Claude Code, ask: "List the child work items of work item <id>." You should get ids, types, titles and states.
4. Try `/orchestrate_epic <epic id>` on a small epic. See `skills/orchestrate_epic/SKILL.md` for the flags (`--plan`, `--duplicates`, `--concurrency N`).

## Test the server without Claude

```sh
npx @modelcontextprotocol/inspector /absolute/path/to/.venv/bin/ado-hierarchy-mcp
```

Run the unit tests with `.venv/bin/pip install -e ".[dev]" && .venv/bin/python -m pytest`.

## Releasing

Pushing a tag such as `v0.2.0` runs the release workflow: it runs the tests, builds a standalone macOS arm64 binary with PyInstaller, packages it together with the `skills/` folder, and creates a GitHub release. The job summary prints the `url`, `sha256` and `version` to paste into the Homebrew formula (template in `packaging/homebrew/`), which belongs in a separate tap repository. If this repository stays private, Homebrew needs an authenticated download strategy for the release asset: this has not been set up.

## How it works

`client.py` calls the Azure DevOps work item API. A work item's children are its `System.LinkTypes.Hierarchy-Forward` relations and its parent is the `Hierarchy-Reverse` one. `server.py` registers each function as an MCP tool with `@mcp.tool()`. The type hints become the argument schema, and the docstring becomes the description Claude reads.
