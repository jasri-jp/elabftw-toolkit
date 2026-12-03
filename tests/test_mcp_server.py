import asyncio
import json

import pytest

pytest.importorskip("mcp")

from conftest import make_entry  # noqa: E402

from elabftw_toolkit.mcp_server import build_server  # noqa: E402


def call(server, name, **args):
    out = asyncio.run(server.call_tool(name, args))
    if isinstance(out, tuple):  # mcp 1.x: (content, structured)
        out = out[0]
    if hasattr(out, "content"):  # mcp 2.x: CallToolResult
        out = out.content
    return json.loads(out[0].text)


@pytest.fixture(autouse=True)
def _audit_to_tmp(tmp_path, monkeypatch):  # 試験の呼び出しを本物の監査ログに書かない
    monkeypatch.setenv("ELABFTW_MCP_AUDIT_DIR", str(tmp_path))


@pytest.fixture
def server(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}, tags="BENTEN公開|Zn", items_links=[7]))
    return build_server(client=lambda: elab), eln


def test_get_entry_reads_tags_and_links(server):
    srv, _ = server
    e = call(srv, "get_entry", kind="items", entry_id=5)
    assert e["tags"] == ["BENTEN公開", "Zn"]
    assert e["items_links"][0]["id"] == 7
    assert e["extra_fields"] == {"purity": "99%"}


def test_update_fields_dry_run_writes_nothing(server):
    srv, eln = server
    r = call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "99.9%"}, dry_run=True)
    assert r["dry_run"] and r["changes"][0]["before"] == "99%" and r["changes"][0]["after"] == "99.9%"
    assert eln.writes == []


def test_update_fields_with_reason_records_comment(server):
    srv, eln = server
    r = call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "99.9%"}, reason="typo")
    assert r["updated"] and r["recorded"]
    assert eln.values("items", 5)["purity"] == "99.9%"
    assert [w[0] for w in eln.writes] == ["fields", "comment"]
    assert "理由: typo" in eln.writes[1][2]


def test_on_write_is_called_after_writes_only(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}))
    seen = []
    srv = build_server(client=lambda: elab, on_write=lambda k, i: seen.append((k, i)))
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, dry_run=True)
    assert seen == []
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"})
    assert seen == [("items", 5)]


def test_protected_tags_are_refused_even_in_dry_run(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab, protected_tags=["公開"])
    for args in ({"dry_run": True}, {}):
        with pytest.raises(Exception):  # noqa: B017
            call(srv, "add_tags", kind="items", entry_id=5, tags=["Zn", "公開"], **args)
        with pytest.raises(Exception):  # noqa: B017
            call(srv, "create_entry", kind="items", category_title="原料", title="x", tags=["公開"], **args)
    assert call(srv, "add_tags", kind="items", entry_id=5, tags=["Zn"])["added"] == ["Zn"]
    assert [w[0] for w in eln.writes] == ["tags"]


def test_unlock_restores_lock(server):
    srv, eln = server
    eln.entries[("items", 5)]["locked"] = 1
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, unlock=True)
    assert [w[0] for w in eln.writes] == ["unlock", "fields", "lock"]


def test_read_only_blocks_writes_but_not_dry_run(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}))
    srv = build_server(client=lambda: elab, read_only=True)
    assert call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, dry_run=True)["dry_run"]
    with pytest.raises(Exception, match="Read-only mode"):  # 文面が AI まで届くこと（ToolError）
        call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"})
    assert eln.writes == []


def test_client_output_does_not_reach_stdout(fake, capsys):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))

    def noisy():
        print("=== eLabFTW API connection check ===")
        return elab

    call(build_server(client=noisy), "get_entry", kind="items", entry_id=5)
    out = capsys.readouterr()
    assert "connection check" not in out.out and "connection check" in out.err


def test_validate_structured_metadata_dict(server):
    srv, _ = server
    md = {"data_info": {"identifier": {"pid": "x"}, "access_rights": "public"}, "local": {"a": 1}}
    r = call(srv, "validate_structured_metadata", structured_metadata=md)
    assert not r["ok"]
    assert r["counts"]["enum"] == 1 and r["counts"]["local"] == 1


def _audit(tmp_path):
    return [json.loads(x) for f in sorted(tmp_path.glob("*.jsonl")) for x in f.read_text(encoding="utf-8").splitlines()]


def test_audit_log_keeps_calls_but_not_body(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("ELABFTW_MCP_AUDIT_DIR", str(tmp_path))
    monkeypatch.delenv("ELABFTW_MCP_AUDIT", raising=False)
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}))
    srv = build_server(client=lambda: elab)
    call(srv, "get_entry", kind="items", entry_id=5)
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "secret-value"}, dry_run=True)
    call(srv, "set_body", kind="items", entry_id=5, body_html="<p>未公開の結果</p>", dry_run=True)
    log = _audit(tmp_path)
    assert [r["tool"] for r in log] == ["get_entry", "update_fields", "set_body"]
    assert log[0]["ok"] and log[0]["ids"] == [5] and log[0]["ms"] >= 0
    assert log[1]["args"]["fields"] == ["purity"] and log[1]["dry_run"]
    text = json.dumps(log, ensure_ascii=False)
    assert "secret-value" not in text and "未公開の結果" not in text
    assert set(log[2]["args"]["body_html"]) == {"len", "sha256"}


def test_audit_off_and_failure_is_an_error_not_empty(fake, tmp_path, monkeypatch):
    import requests

    monkeypatch.setenv("ELABFTW_MCP_AUDIT_DIR", str(tmp_path))
    elab, _ = fake

    def down(*a, **k):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(elab, "get", down)
    srv = build_server(client=lambda: elab)
    with pytest.raises(Exception, match="could not be reached"):
        call(srv, "list_entries", kind="items")
    assert _audit(tmp_path)[-1]["error"] == "unreachable"
    monkeypatch.setenv("ELABFTW_MCP_AUDIT", "off")
    n = len(_audit(tmp_path))
    with pytest.raises(Exception):  # noqa: B017
        call(srv, "list_entries", kind="items")
    assert len(_audit(tmp_path)) == n


def test_write_tools_are_marked(server):
    srv, _ = server
    tools = {t.name: t for t in asyncio.run(srv.list_tools())}
    assert tools["get_entry"].annotations.read_only_hint is True
    assert tools["set_body"].annotations.read_only_hint is False and tools["set_body"].annotations.destructive_hint
    assert tools["add_tags"].annotations.destructive_hint is False


def test_maiml_tools_across_folders(server, tmp_path):
    pytest.importorskip("lxml")
    from test_maiml_check import HUB_UUID, RAW_UUID, _doc, _parent

    srv, _ = server
    hubs, eln = tmp_path / "hubs", tmp_path / "eln"
    hubs.mkdir()
    eln.mkdir()
    hub = hubs / "hub.maiml"
    hub.write_text(_doc(HUB_UUID, [("mat-raw", RAW_UUID, "Ag2O", {})]), encoding="utf-8")
    meas_uuid = "33333333-3333-5333-8333-333333333333"
    (eln / "meas.maiml").write_text(_doc(meas_uuid, [("mat-raw", RAW_UUID, "Ag2O", {})], _parent(hub)), encoding="utf-8")

    r = call(srv, "check_maiml", paths=[str(eln)], schema=False)
    assert r["counts"]["warning"] == 1 and r["problems"][0]["code"] == "parent-missing"
    r = call(srv, "check_maiml", paths=[str(eln)], context=[str(hubs)], schema=False)
    assert r["problems"] == []

    g = call(srv, "maiml_graph", paths=[str(hubs), str(eln)], materials=True)
    assert g["links"] == [{"child": meas_uuid, "parent": HUB_UUID, "key": "ex:raw", "status": "ok"}]
    assert g["mermaid"].startswith("flowchart LR") and len(g["places"]) == 2 and g["materials"]
    g = call(srv, "maiml_graph", paths=[str(hubs), str(eln)], max_documents=1)
    assert g["mermaid"] == "" and "focus" in g["note"] and "materials" not in g
