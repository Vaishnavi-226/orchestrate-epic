from mcp.server import MCPServer

from ado_hierarchy_mcp import client

mcp = MCPServer("ado-hierarchy-mcp")


@mcp.tool()
def get_work_item(work_item_id: int) -> dict:
    """Read one work item: id, type, title, state, effort, description (HTML),
    acceptance criteria, tags, parent_id, child_ids, and `links` (hyperlinks such as
    design/Confluence URLs, plus related work item IDs). Read-only."""
    return client.get_work_item(work_item_id)


@mcp.tool()
def list_child_work_items(work_item_id: int, include_tasks: bool = False) -> list[dict]:
    """List the DIRECT children of a work item (e.g. the PBIs/Bugs under a Feature, or
    the Features under an Epic): id, type, title, state, effort. Child Tasks are
    excluded unless include_tasks is true."""
    return client.list_child_work_items(work_item_id, include_tasks)


@mcp.tool()
def get_work_item_tree(work_item_id: int, max_depth: int = 3, include_tasks: bool = False) -> dict:
    """Return a work item with all its descendants nested under `children`, down to
    `max_depth` levels (default 3). Use this to go from an Epic through its Features
    to the PBIs in one call. Tasks are excluded unless include_tasks is true."""
    return client.get_work_item_tree(work_item_id, max_depth, include_tasks)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
