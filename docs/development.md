# Development

## Repository layout

```
src/ado_hierarchy_mcp/   cli.py, setup.py, config.py, client.py, server.py
skills/                  orchestrate_epic, duplicate-checks
scripts/                 pyinstaller_entry.py
packaging/homebrew/      formula template (no release yet)
.github/workflows/       release.yml
tests/
docs/
```

## The Azure DevOps server

The server is read-only. It exposes three tools:

| Tool | What it returns |
|---|---|
| `get_work_item(work_item_id)` | id, type, title, state, effort, description (HTML), acceptance criteria, tags, `parent_id`, `child_ids`, and `links` (hyperlinks such as design or Confluence URLs, plus related item IDs) |
| `list_child_work_items(work_item_id, include_tasks=false)` | Direct children: id, type, title, state, effort |
| `get_work_item_tree(work_item_id, max_depth=3, include_tasks=false)` | The item with all descendants nested under `children` |

`client.py` calls the Azure DevOps work item API. A work item's children are its `System.LinkTypes.Hierarchy-Forward` relations and its parent is the `Hierarchy-Reverse` one. `server.py` registers each function as an MCP tool.

To try the server without Claude: `npx @modelcontextprotocol/inspector /absolute/path/to/.venv/bin/orchestrate-epic`.

## Tests

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

## Releasing and publishing to Homebrew

Status: the release workflow and the formula template exist, but **no release or tap has been published yet**. Until the steps below are done and tested on a clean machine, the install in the README (clone, venv, `setup`) is the supported route.

**What the workflow does.** Pushing a tag such as `v0.2.0` runs `.github/workflows/release.yml` on a macOS arm64 runner. It runs the tests, builds a standalone binary with PyInstaller, packs it with the `skills/` folder into `orchestrate-epic-macos-arm64.tar.gz`, and creates a GitHub release. The job summary prints the `url`, `sha256` and `version` for the formula.

**Before the first release**
- Merge everything to `main` and check the tests pass.
- The repository must be **public**, or Homebrew cannot download the release file without a token. Making a repository public exposes its whole history: check the history for secrets and internal names first.
- The binary is macOS arm64 only. Other platforms install from source.

**Steps**
1. Tag and push: `git tag v0.2.0 && git push origin v0.2.0`.
2. Watch the Actions run. If it fails, fix the cause, delete the tag (`git tag -d v0.2.0 && git push origin :refs/tags/v0.2.0`) and tag again.
3. Create the tap repository, named `homebrew-orchestrate-epic` (the `homebrew-` prefix is required). Copy `packaging/homebrew/orchestrate-epic.rb` to `Formula/orchestrate-epic.rb` in it, and fill in the `url`, `sha256` and `version` from the job summary.
4. On a clean machine, test:
   ```sh
   brew tap Vaishnavi-226/orchestrate-epic
   brew install orchestrate-epic
   orchestrate-epic setup
   ```
5. Only then add the Homebrew install to the README.

**Tested locally.** The binary builds with the workflow's flags once `typer` is installed in the build environment (the workflow does this). Run in a Homebrew-like layout (`bin/` and `share/orchestrate-epic/skills`), the binary finds the skills, installs them, registers itself with its full path, and `serve` exits cleanly. This was done with a stand-in `claude` command, not through Homebrew itself.

**Each later release.** Tag again, then update the `url`, `sha256` and `version` in the tap's formula.
