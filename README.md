# orchestrate-epic

A Claude Code skill that implements the child work items (PBIs) of an epic or feature **in parallel**. An orchestrator session collects context, answers questions and assembles the result. Background worker subagents, each in its own git worktree, implement the items. The output is one integration branch with **one commit per PBI** and one combined pull request.

```
/orchestrate_epic <epic-or-feature-id>
```

## What is in this repo

| Part | What it is |
|---|---|
| `skills/orchestrate_epic` | **The skill.** This is what you are here for. |
| `skills/duplicate-checks` | Optional companion: a local check for likely Sonar duplication before the PR (needs `python3`). |
| `src/ado_hierarchy_mcp` | **Required add-on.** A small, read-only [MCP](https://modelcontextprotocol.io/) server for Azure DevOps. The skill needs it to read an epic and list its child PBIs. It never writes to Azure DevOps. It also holds the `setup` command that installs everything. |

You install all three from this one repository with one command.

## How a run works

1. **Collect.** Reads the parent and every child, lists the design docs they link to, and builds one shared context pack and a dependency table (waves). Gaps in the PBI text are looked up in the docs or put into one question to you.
2. **Setup.** A short preflight (project generation, a working simulator id) and a few questions: base branch, integration branch name, extra design docs, and whether to run the duplication check. No baseline test run on the base branch: it is assumed green.
3. **Delegate.** The orchestrator creates one worktree per PBI from the integration tip and starts up to 3 workers in the background. Each makes exactly one commit and returns a short report with a table mapping each acceptance criterion to a test.
4. **Support.** Workers that are stuck return `BLOCKED:`. The orchestrator answers from the PBI text or the docs, or asks you once for all of them.
5. **Assemble.** Cherry-picks each commit onto the integration branch, checks every pick, optionally runs the duplication check, then runs the full test suite once. Failing tests are triaged lazily (rerun, then run on the base) before anything is blamed on a worker.
6. **Deliver.** Fills the repo's PR template, shows you the branch and description, and asks for ONE confirmation before pushing. After the PR, it cleans up only the worktrees and branches it created.

At the end it prints a **run ledger** (per PBI: start, commit, build/test time, lock waits, hands-on time, tokens, notes).

## Requirements

- Claude Code with subagent and worktree support, and its `claude` CLI.
- `git`, and the `gh` CLI authenticated (fetches the PR template and opens the PR).
- Python 3.10+ (for the server, `setup` and the duplication check).
- An Azure DevOps personal access token with the **Work Items: Read** scope only.
- For iOS repos: Xcode, `xcodegen` and an installed simulator. For other stacks, the orchestrator puts your build and test commands in the context pack (from `CLAUDE.md` or the README).
- Conventions built into the skill that another team may want to edit in `skills/orchestrate_epic/SKILL.md`: commit and PR titles of the form `AB#<id> - <title>`, and Azure Boards links.

## Install

One clone, one command. You need access to this repository.

```sh
git clone git@github.com:Vaishnavi-226/orchestrate-epic.git
cd orchestrate-epic
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/orchestrate-epic setup
```

`setup` does four things in order:

1. **Preflight:** checks for the `claude`, `git`, `gh` and `xcodegen` CLIs, whether the Azure DevOps server is already registered and connected, whether a config file exists, and whether the two skills are installed. `claude` is the only mandatory one.
2. **Credentials:** asks for your Azure DevOps org URL and token (input hidden) and writes them to `~/.config/orchestrate-epic/config.json` with owner-only permissions. The token is not put on a command line and does not end up in `~/.claude.json`.
3. **Skills:** copies `orchestrate_epic` and `duplicate-checks` into `~/.claude/skills`. An identical copy is left alone. A different copy is replaced only if you say yes, and the old one is kept as `<name>.bak-<timestamp>`.
4. **Registration:** runs `claude mcp add ado-hierarchy --scope user -- <binary> serve` for you (skipped if it is already registered).

Then restart Claude Code and verify:

1. Run `claude mcp list`. `ado-hierarchy` should show `✔ Connected`.
2. In Claude Code, ask: "List the child work items of work item `<id>`." You should get ids, types, titles and states.
3. Try `/orchestrate_epic <epic id>` on a small epic.

`orchestrate-epic doctor` runs only the preflight, to diagnose a broken setup without changing anything.

The `ado_work_item_mcp` server from the implement-work-item skill lists a work item's child **tasks**, not the PBIs under a Feature, so it is not enough on its own. You can keep both registered.

### Homebrew (planned)

The repo has a release workflow and a formula template, but no release or tap has been published yet. Once they are, installing will be `brew tap`, `brew install orchestrate-epic`, then `orchestrate-epic setup`.

## Use

```
/orchestrate_epic <epic-or-feature-id> [--plan] [--duplicates | --no-duplicates] [--concurrency N] [extra doc links or paths]
```

| Flag | Effect |
|---|---|
| none | Default flow. Asks whether to run the duplication check. |
| `--plan` | Plan gate: every PBI is planned first, plans go into one `plan.md`, and you choose to change them or continue before any code is written. |
| `--duplicates` / `--no-duplicates` | Run or skip the duplication pre-check without asking. A fix is only applied after you say yes, as one separate commit. |
| `--concurrency N` | Number of parallel workers (default 3). |

Keep the machine awake for the whole run (`caffeinate -dimsu` on macOS).

## Configuration

The config file is JSON (see `config.example.json`):

| Key | Required | Description |
|---|---|---|
| `org_url` | yes | e.g. `https://dev.azure.com/your-org` |
| `pat` | yes | Personal access token with the Work Items: Read scope |

It is read from `~/.config/orchestrate-epic/config.json`, or from the path in `ORCHESTRATE_EPIC_CONFIG`. The environment variables `ADO_ORG_URL` and `ADO_PAT`, if both are set, take precedence, so registrations made without `setup` keep working. The file holds the token in plain text: keep it out of version control and rotate the token if it is shared.

Optional environment variables for non-default process templates: `ADO_EFFORT_FIELD`, `ADO_ACCEPTANCE_CRITERIA_FIELD`, `ADO_TASK_TYPE`.

### Commands

| Command | What it does |
|---|---|
| `orchestrate-epic setup` | Preflight, credentials, skills, registration |
| `orchestrate-epic doctor` | Preflight only |
| `orchestrate-epic` or `orchestrate-epic serve` | Runs the Azure DevOps MCP server (the default, so existing registrations are unchanged) |

The old command name `ado-hierarchy-mcp` still works as an alias.

### Registering by hand

If you prefer not to use `setup`:

```sh
claude mcp add ado-hierarchy -s user \
  -e ADO_ORG_URL=https://dev.azure.com/<your-org> \
  -e ADO_PAT=<your-token> \
  -- /absolute/path/to/.venv/bin/orchestrate-epic serve
```

`-e` values are stored in plain text in `~/.claude.json`. Undo with `claude mcp remove ado-hierarchy`.

## The Azure DevOps server

| Tool | What it returns |
|---|---|
| `get_work_item(work_item_id)` | id, type, title, state, effort, description (HTML), acceptance criteria, tags, `parent_id`, `child_ids`, and `links` (hyperlinks such as design/Confluence URLs, plus related item IDs) |
| `list_child_work_items(work_item_id, include_tasks=false)` | Direct children: id, type, title, state, effort |
| `get_work_item_tree(work_item_id, max_depth=3, include_tasks=false)` | The item with all descendants nested under `children` |

`client.py` calls the Azure DevOps work item API. A work item's children are its `System.LinkTypes.Hierarchy-Forward` relations and its parent is the `Hierarchy-Reverse` one. `server.py` registers each function as an MCP tool. To try the server without Claude: `npx @modelcontextprotocol/inspector /absolute/path/to/.venv/bin/orchestrate-epic`.

## What to expect

- **Time:** in one test on a six-PBI epic, the run took about 2.5 hours to the PR confirmation. All six commits landed in about 1.5 hours.
- **Build contention:** workers share one build lock, so builds queue. In that test, more than half of the summed worker time was spent waiting for the lock. `--concurrency 2` may be about as fast.
- **Cost:** compare billed cost with `/cost`. Cache writes are expensive, so idle gaps and sleep raise the cost.
- **Dependencies limit the speedup:** chained PBIs run in later waves.
- **Duplication:** workers cannot see each other's code, so each may write its own copy of common code (waiting for events, cancelling operations). The plan gate lets you choose a shared helper up front, and `--duplicates` checks for it afterwards.

## Known limitations

- The duplication check is an approximation of Sonar (token windows, string literals not normalized). It can miss near-copies and can differ from your server. Treat it as a hint, not a gate.
- The guard-test advice to workers does not always prevent an architecture-test failure at the final suite.
- Not yet exercised end to end: the cleanup after the PR, and the `--concurrency` and `--no-duplicates` flags.

## Development

```
src/ado_hierarchy_mcp/   cli.py, setup.py, config.py, client.py, server.py
skills/                  orchestrate_epic, duplicate-checks
scripts/                 pyinstaller_entry.py
packaging/homebrew/      formula template (no release yet)
.github/workflows/       release.yml
tests/
```

Run the tests with `.venv/bin/pip install -e ".[dev]" && .venv/bin/python -m pytest`.

**Releasing:** pushing a tag such as `v0.2.0` runs the release workflow. It runs the tests, builds a standalone macOS arm64 binary with PyInstaller, packages it with the `skills/` folder, and creates a GitHub release. The job summary prints the `url`, `sha256` and `version` for the Homebrew formula, which belongs in a separate tap repository. If this repository stays private, Homebrew needs an authenticated download for the release asset; this is not set up.

## Status

Beta. Try it first on a small epic with two or three independent PBIs and compare wall time and `/cost` with running them one by one.

## License

Not set. Add one before sharing outside your team.
