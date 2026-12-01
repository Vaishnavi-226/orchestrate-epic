from types import SimpleNamespace

from ado_hierarchy_mcp import client


def rel(kind, work_item_id=None, url=None, attributes=None):
    return SimpleNamespace(
        rel=kind,
        url=url or f"https://dev.azure.com/org/_apis/wit/workItems/{work_item_id}",
        attributes=attributes,
    )


def test_children_and_parent_are_separated():
    relations = [
        rel(client.HIERARCHY_REVERSE, 1),
        rel(client.HIERARCHY_FORWARD, 11),
        rel(client.HIERARCHY_FORWARD, 12),
        rel("System.LinkTypes.Related", 99),
    ]
    assert client.child_ids_from_relations(relations) == [11, 12]
    assert client.parent_id_from_relations(relations) == 1


def test_no_relations():
    assert client.child_ids_from_relations(None) == []
    assert client.parent_id_from_relations(None) is None
    assert client.link_entries(None) == []


def test_links_include_hyperlinks_and_related():
    relations = [
        rel("Hyperlink", url="https://figma.com/file/abc", attributes={"comment": "design"}),
        rel("System.LinkTypes.Related", 99),
        rel(client.HIERARCHY_FORWARD, 11),
    ]
    assert client.link_entries(relations) == [
        {"kind": "hyperlink", "url": "https://figma.com/file/abc", "comment": "design"},
        {"kind": "related", "id": 99},
    ]


def test_tree_nests_children_and_respects_depth(monkeypatch):
    kids = {1: [2, 3], 2: [4], 3: [], 4: []}
    types = {1: "Feature", 2: "Product Backlog Item", 3: "Product Backlog Item", 4: "Task"}

    def fake_summaries(ids):
        return [{"id": i, "type": types[i], "title": f"t{i}", "state": "New", "effort": None} for i in ids]

    monkeypatch.setattr(client, "_fetch_summaries", fake_summaries)
    monkeypatch.setattr(client, "_direct_child_ids", lambda i: kids[i])

    tree = client.get_work_item_tree(1, max_depth=3)
    assert [c["id"] for c in tree["children"]] == [2, 3]
    assert tree["children"][0]["children"] == []  # task 4 excluded

    with_tasks = client.get_work_item_tree(1, include_tasks=True)
    assert [c["id"] for c in with_tasks["children"][0]["children"]] == [4]

    shallow = client.get_work_item_tree(1, max_depth=1)
    assert shallow["children"][0]["children"] == []
