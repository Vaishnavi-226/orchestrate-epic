# ado-hierarchy-mcp

A small, **read-only** MCP server for Azure DevOps that reads work items and walks their parent/child hierarchy (Epic > Feature > PBI).

## Tools

| Tool | What it returns |
|---|---|
| `get_work_item(work_item_id)` | id, type, title, state, effort, description (HTML), acceptance criteria, tags, `parent_id`, `child_ids`, and `links` (hyperlinks such as design/Confluence URLs, plus related item IDs) |
| `list_child_work_items(work_item_id, include_tasks=false)` | Direct children: id, type, title, state, effort |
| `get_work_item_tree(work_item_id, max_depth=3, include_tasks=false)` | The item with all descendants nested under `children` |

It never writes to Azure DevOps.

## Setup

```sh
python3.12 -m venv .venv          # Python 3.10+ required
.venv/bin/pip install -e .
.venv/bin/python -m pytest        # optional
```

Create a personal access token in Azure DevOps with **Work Items: Read** scope only.

Register with Claude Code:

```sh
claude mcp add ado-hierarchy -s user \
  -e ADO_ORG_URL=https://dev.azure.com/<your-org> \
  -e ADO_PAT=<your-token> \
  -- /absolute/path/to/.venv/bin/ado-hierarchy-mcp
```

Note: `-e` values are stored in plain text in `~/.claude.json`. Use a read-only token and rotate it if the file is shared.

Optional environment variables for non-default process templates:
`ADO_EFFORT_FIELD`, `ADO_ACCEPTANCE_CRITERIA_FIELD`, `ADO_TASK_TYPE`.

## Verify the setup in Claude Code

1. Restart Claude Code so the new session picks up the registration.
2. Run `claude mcp list`. You should see a line like `ado-hierarchy: /…/.venv/bin/ado-hierarchy-mcp - ✔ Connected`. To undo, run `claude mcp remove ado-hierarchy`.
3. In Claude Code, ask: "List the child work items of work item <id>." You should get ids, types, titles and states.

If the server shows as failed, check that `ADO_ORG_URL` and `ADO_PAT` were passed with `-e` and that the token has the Work Items: Read scope.

## Test the server without Claude

```sh
npx @modelcontextprotocol/inspector /absolute/path/to/.venv/bin/ado-hierarchy-mcp
```

## How it works

`client.py` calls the Azure DevOps work item API. A work item's children are its `System.LinkTypes.Hierarchy-Forward` relations and its parent is the `Hierarchy-Reverse` one. `server.py` registers each function as an MCP tool with `@mcp.tool()`. The type hints become the argument schema, and the docstring becomes the description Claude reads.
