import sys

USAGE = "usage: orchestrate-epic [serve | setup | doctor]\n  serve   run the Azure DevOps hierarchy MCP server (the default, so existing registrations keep working)\n  setup   check prerequisites, store credentials, install the skills and register the server\n  doctor  check prerequisites only"


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"

    if command == "serve":
        from ado_hierarchy_mcp.server import main as serve

        serve()
        return

    if command == "setup":
        from ado_hierarchy_mcp.setup import run_setup

        sys.exit(run_setup())

    if command == "doctor":
        from ado_hierarchy_mcp.setup import run_preflight

        run_preflight()
        return

    print(USAGE, file=sys.stderr)
    sys.exit(2)
