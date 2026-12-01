"""Thin read-only wrapper around the Azure DevOps work item tracking API."""

import os
from functools import lru_cache

from azure.devops.connection import Connection
from msrest.authentication import BasicAuthentication

from ado_hierarchy_mcp import config

HIERARCHY_FORWARD = "System.LinkTypes.Hierarchy-Forward"  # parent -> child
HIERARCHY_REVERSE = "System.LinkTypes.Hierarchy-Reverse"  # child -> parent

# Field names differ between process templates; override with env vars if needed.
ACCEPTANCE_FIELD = os.environ.get(
    "ADO_ACCEPTANCE_CRITERIA_FIELD", "Microsoft.VSTS.Common.AcceptanceCriteria"
)
EFFORT_FIELD = os.environ.get("ADO_EFFORT_FIELD", "Microsoft.VSTS.Scheduling.Effort")
TASK_TYPE = os.environ.get("ADO_TASK_TYPE", "Task")

SUMMARY_FIELDS = [
    "System.Title",
    "System.State",
    "System.WorkItemType",
    EFFORT_FIELD,
]

_BATCH_SIZE = 200  # Azure DevOps limit for a batch get


class ConfigError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _wit():
    """Create the API client lazily so the server can start (and list its tools)
    before credentials are configured."""
    org_url, pat = config.load()
    if not org_url or not pat:
        raise ConfigError(
            "No Azure DevOps credentials found. Run `ado-hierarchy-mcp setup`, or set "
            "ADO_ORG_URL (e.g. https://dev.azure.com/your-org) and ADO_PAT "
            "(a personal access token with Work Items: Read) in the server's environment."
        )
    connection = Connection(base_url=org_url.rstrip("/"), creds=BasicAuthentication("", pat))
    return connection.clients.get_work_item_tracking_client()


def id_from_url(url: str) -> int:
    """Work item relation URLs end with the numeric ID."""
    return int(url.rstrip("/").split("/")[-1])


def child_ids_from_relations(relations) -> list[int]:
    return [id_from_url(r.url) for r in (relations or []) if r.rel == HIERARCHY_FORWARD]


def parent_id_from_relations(relations) -> int | None:
    for r in relations or []:
        if r.rel == HIERARCHY_REVERSE:
            return id_from_url(r.url)
    return None


def link_entries(relations) -> list[dict]:
    """External links (design files, wiki pages, ...) and related items."""
    entries = []
    for r in relations or []:
        if r.rel == "Hyperlink":
            entries.append({"kind": "hyperlink", "url": r.url, "comment": (r.attributes or {}).get("comment")})
        elif r.rel == "System.LinkTypes.Related":
            entries.append({"kind": "related", "id": id_from_url(r.url)})
    return entries


def _summary(item) -> dict:
    f = item.fields
    return {
        "id": item.id,
        "type": f.get("System.WorkItemType"),
        "title": f.get("System.Title"),
        "state": f.get("System.State"),
        "effort": f.get(EFFORT_FIELD),
    }


def get_work_item(work_item_id: int) -> dict:
    item = _wit().get_work_item(work_item_id, expand="All")
    f = item.fields
    return {
        **_summary(item),
        "project": f.get("System.TeamProject"),
        "description": f.get("System.Description", ""),
        "acceptance_criteria": f.get(ACCEPTANCE_FIELD, ""),
        "tags": f.get("System.Tags", ""),
        "parent_id": parent_id_from_relations(item.relations),
        "child_ids": child_ids_from_relations(item.relations),
        "links": link_entries(item.relations),
    }


def _fetch_summaries(ids: list[int]) -> list[dict]:
    summaries = []
    for start in range(0, len(ids), _BATCH_SIZE):
        chunk = ids[start : start + _BATCH_SIZE]
        items = _wit().get_work_items(chunk, fields=SUMMARY_FIELDS, error_policy="omit")
        summaries.extend(_summary(i) for i in items if i is not None)
    return summaries


def _direct_child_ids(work_item_id: int) -> list[int]:
    item = _wit().get_work_item(work_item_id, expand="Relations")
    return child_ids_from_relations(item.relations)


def list_child_work_items(work_item_id: int, include_tasks: bool = False) -> list[dict]:
    ids = _direct_child_ids(work_item_id)
    if not ids:
        return []
    children = _fetch_summaries(ids)
    if include_tasks:
        return children
    return [c for c in children if c["type"] != TASK_TYPE]


def get_work_item_tree(work_item_id: int, max_depth: int = 3, include_tasks: bool = False) -> dict:
    """Return the item with its descendants nested under `children`."""
    root = _fetch_summaries([work_item_id])
    if not root:
        raise ValueError(f"Work item {work_item_id} not found")

    def build(node: dict, depth: int) -> dict:
        if depth >= max_depth:
            node["children"] = []
            return node
        kids = list_child_work_items(node["id"], include_tasks=include_tasks)
        node["children"] = [build(k, depth + 1) for k in kids]
        return node

    return build(root[0], 0)
