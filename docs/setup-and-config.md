# Setup and configuration

## What `setup` does

`orchestrate-epic setup` runs four steps in order:

1. **Preflight.** Checks for the `claude`, `git`, `gh` and `xcodegen` CLIs, whether the Azure DevOps server is already registered and connected, whether a config file exists, and whether the two skills are installed. `claude` is the only mandatory one.
2. **Credentials.** Asks for your Azure DevOps org URL and token (input hidden) and writes them to `~/.config/orchestrate-epic/config.json` with owner-only permissions. The token is not put on a command line and does not end up in `~/.claude.json`.
3. **Skills.** Installs the two skills for Claude Code by copying them from this repo's `skills/` folder into `~/.claude/skills`, the folder Claude Code reads your skills from. An identical copy is left alone. A different copy is replaced only if you say yes, and the old one is kept as `<name>.bak-<timestamp>`.
4. **Registration.** Registers the server with Claude Code as `ado-hierarchy`, using the full path of the command you ran. It is skipped if the server is already registered.

## Verify

1. Restart Claude Code.
2. Run `claude mcp list`. `ado-hierarchy` should show `✔ Connected`.
3. In Claude Code, ask: "List the child work items of work item `<id>`." You should get ids, types, titles and states.
4. Try `/orchestrate_epic <epic id>` on a small epic.

## Commands

| Command | What it does |
|---|---|
| `orchestrate-epic setup` | Preflight, credentials, skills, registration |
| `orchestrate-epic doctor` | Preflight only, to diagnose a broken setup without changing anything |
| `orchestrate-epic` or `orchestrate-epic serve` | Runs the Azure DevOps server (the default, so existing registrations keep working) |

The old command name `ado-hierarchy-mcp` still works as an alias.

## Configuration

The config file is JSON (see `config.example.json`):

| Key | Required | Description |
|---|---|---|
| `org_url` | yes | for example `https://dev.azure.com/your-org` |
| `pat` | yes | Personal access token with the Work Items: Read scope |

It is read from `~/.config/orchestrate-epic/config.json`, or from the path in `ORCHESTRATE_EPIC_CONFIG`. If both `ADO_ORG_URL` and `ADO_PAT` are set in the environment, they take precedence. The file holds the token in plain text: keep it out of version control and rotate the token if it is shared.

For non-default process templates, set `ADO_EFFORT_FIELD`, `ADO_ACCEPTANCE_CRITERIA_FIELD` or `ADO_TASK_TYPE`.

## Registering by hand

Only needed if you do not want to use `setup`:

```sh
claude mcp add ado-hierarchy -s user \
  -e ADO_ORG_URL=https://dev.azure.com/<your-org> \
  -e ADO_PAT=<your-token> \
  -- /absolute/path/to/.venv/bin/orchestrate-epic serve
```

The `-e` values are stored in plain text in `~/.claude.json`. Undo with `claude mcp remove ado-hierarchy`.

## Adapting the skill to your team

The skill text, `skills/orchestrate_epic/SKILL.md`, has conventions built in that another team may want to edit: commit and PR titles of the form `AB#<id> - <title>`, and Azure Boards links.

## Troubleshooting

- **`Refusing to load formula … from untrusted tap`.** Homebrew trusts third-party taps only after you say so, once per machine: `brew trust Vaishnavi-226/orchestrate-epic`, then run `brew install orchestrate-epic` again.
- **`Your Command Line Tools are too outdated`.** Homebrew checks the Xcode Command Line Tools before any install, even for a prebuilt binary like this one. Update them in System Settings, then Software Update (or `sudo softwareupdate -i "<the Command Line Tools label shown by softwareupdate --list>"`), and install again. If you cannot, use the source install.
- **Updating the Homebrew install.** `brew upgrade orchestrate-epic`, then `orchestrate-epic setup` to refresh the skills. A skill that differs is replaced only if you agree, and the old copy is kept as a backup.
- **"No matching distribution found for mcp" during install.** Your default `python3` is older than 3.10. Create the environment with a newer one, for example `python3.12 -m venv .venv`.
- **The server shows as failed in `claude mcp list`.** Run `orchestrate-epic doctor`, and check that the config file exists and the token has the Work Items: Read scope.
