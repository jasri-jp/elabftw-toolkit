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


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for v in ("ELABFTW_ALLOW_WRITE", "ELABFTW_READ_ONLY", "ELABFTW_UPLOAD_DIR", "ELABFTW_SCHEMA_DIR",
              "ELABFTW_SCHEMA", "ELABFTW_SM_SCHEMA"):
        monkeypatch.delenv(v, raising=False)


@pytest.fixture
def server(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}, tags="BENTEN公開|Zn", items_links=[7]))
    return build_server(client=lambda: elab, read_only=False), eln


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
    srv = build_server(client=lambda: elab, read_only=False, on_write=lambda k, i: seen.append((k, i)))
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, dry_run=True)
    assert seen == []
    call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"})
    assert seen == [("items", 5)]


def test_protected_tags_are_refused_even_in_dry_run(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab, read_only=False, protected_tags=["公開"])
    for args in ({"dry_run": True}, {}):
        with pytest.raises(Exception):  # noqa: B017
            call(srv, "add_tags", kind="items", entry_id=5, tags=["Zn", "公開"], **args)
        with pytest.raises(Exception):  # noqa: B017
            call(srv, "create_entry", kind="items", category_title="原料", title="x", tags=["公開"], **args)
    assert call(srv, "add_tags", kind="items", entry_id=5, tags=["Zn"])["added"] == ["Zn"]
    assert [w[0] for w in eln.writes] == ["tags"]


@pytest.mark.parametrize("tag", [
    "X公開 ", "\u3000X公開", "\nX公開", "X\\公開", "|X公開", "X|公開", "x公開", "Ｘ公開", "X\u200b公開", "X\u00ad公開",
    "X\u0301公開", "Ẋ公開", "X 公開", "\U0001d54f公開", "X公開\ufe00",
])
def test_protected_tags_are_refused_however_they_are_written(fake, tag):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab, read_only=False, protected_tags=["X公開"])
    for args in ({"dry_run": True}, {}):
        with pytest.raises(Exception, match="only be set by a person"):
            call(srv, "add_tags", kind="items", entry_id=5, tags=["Zn", tag], **args)
        with pytest.raises(Exception, match="only be set by a person"):
            call(srv, "create_entry", kind="items", category_title="原料", title="x", tags=[tag], **args)
    assert eln.writes == []


def test_tags_that_only_resemble_a_protected_tag_are_allowed(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", tags="X公開"))      # 人が付けたもの
    srv = build_server(client=lambda: elab, read_only=False, protected_tags="X公開")
    tags = ["X非公開", "公開", "XY公開", "X公開済"]
    assert call(srv, "add_tags", kind="items", entry_id=5, tags=tags)["added"] == tags


def test_a_protected_tag_that_appears_after_writing_is_reported(fake):
    """A way of writing the tag that the check does not know, but the server takes for the protected tag."""
    elab, eln = fake
    entry = eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab, read_only=False, protected_tags=["X公開"])
    elab.tags.add_to_item.side_effect = lambda *a, **k: entry.update(tags="X公開")
    with pytest.raises(Exception, match="only a person may set: X公開"):
        call(srv, "add_tags", kind="items", entry_id=5, tags=["unknown spelling"])


def test_tag_key_treats_kana_and_accents_like_the_database():
    from elabftw_toolkit.tags import _tag_key

    for a, b in (("カッコ", "かつこ"), ("ｶﾞｽ", "かす"), ("Café", "CAFE"), ("Øre", "ore"), ("①", "1")):
        assert _tag_key(a) == _tag_key(b)
    assert _tag_key("Fe") != _tag_key("Fe2O3")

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


# ── 安全側の既定: 書き込みは ELABFTW_ALLOW_WRITE=1 のときだけ、ローカルのファイルは決めたフォルダの中だけ ──

def _blocked(srv, eln):
    with pytest.raises(Exception):  # noqa: B017
        call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"})
    assert eln.writes == []


def test_write_is_off_by_default(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}))
    srv = build_server(client=lambda: elab)
    assert call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, dry_run=True)["dry_run"]
    _blocked(srv, eln)


def test_allow_write_env_enables_and_read_only_wins(fake, monkeypatch):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%"}))
    monkeypatch.setenv("ELABFTW_ALLOW_WRITE", "1")
    monkeypatch.setenv("ELABFTW_READ_ONLY", "1")
    _blocked(build_server(client=lambda: elab), eln)
    monkeypatch.delenv("ELABFTW_READ_ONLY")
    assert call(build_server(client=lambda: elab), "update_fields", kind="items", entry_id=5,
                fields={"purity": "1"})["updated"]


@pytest.fixture
def files(tmp_path):
    up = tmp_path / "uploads"
    up.mkdir()
    (up / "result.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("key", encoding="utf-8")
    return up, secret


def test_upload_needs_upload_dir(server, files):
    srv, eln = server
    up, _ = files
    r = call(srv, "upload_file", kind="items", entry_id=5, file_path=str(up / "result.csv"))
    assert "ELABFTW_UPLOAD_DIR" in r["error"] and eln.writes == []


def test_upload_only_inside_upload_dir(fake, files, monkeypatch):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    up, secret = files
    monkeypatch.setenv("ELABFTW_UPLOAD_DIR", str(up))
    srv = build_server(client=lambda: elab, read_only=False)
    for bad in (str(secret), str(up / ".." / "secret.txt")):
        for dry in (True, False):
            r = call(srv, "upload_file", kind="items", entry_id=5, file_path=bad, dry_run=dry)
            assert "outside" in r["error"], bad
    assert eln.writes == []
    assert "not found" in call(srv, "upload_file", kind="items", entry_id=5, file_path=str(up / "none.csv"))["error"]
    r = call(srv, "upload_file", kind="items", entry_id=5, file_path=str(up / "result.csv"))
    assert r["uploaded"] == "result.csv"


def test_schema_paths_only_inside_schema_dir(server, files, tmp_path, monkeypatch):
    srv, eln = server
    _, secret = files
    for tool, args in (("load_schema", {"path": str(secret)}),
                       ("validate_entry", {"kind": "items", "entry_id": 5, "schema_path": str(secret)}),
                       ("validate_structured_metadata", {"structured_metadata": {}, "schema_path": str(secret)})):
        assert "ELABFTW_SCHEMA_DIR" in call(srv, tool, **args)["error"], tool
    sdir = tmp_path / "schemas"
    sdir.mkdir()
    (sdir / "notes.txt").write_text("x", encoding="utf-8")
    srv2 = build_server(client=lambda: None, schema_dirs=[sdir])
    assert "outside" in call(srv2, "load_schema", path=str(secret))["error"]
    assert ".xlsx" in call(srv2, "load_schema", path=str(sdir / "notes.txt"))["error"]


def test_schema_env_folders_are_allowed(fake, tmp_path, monkeypatch):
    from elabftw_toolkit import mcp_server as ms

    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "x.json").write_text("{}", encoding="utf-8")
    (b / "y.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("ELABFTW_SCHEMA", str(a / "eln_schema.json"))
    monkeypatch.setenv("ELABFTW_SM_SCHEMA", str(b / "sm.json"))
    dirs = ms._dirs_from_env("ELABFTW_SCHEMA_DIR") + ms._parent_of_env("ELABFTW_SCHEMA") + ms._parent_of_env("ELABFTW_SM_SCHEMA")
    for p in (a / "x.json", b / "y.json"):
        assert ms._checked_file(str(p), dirs, "ELABFTW_SCHEMA_DIR", (".json",)) == p.resolve()


def test_append_log_tool_appends_and_hides_the_log_in_the_audit_log(fake, tmp_path):
    elab, eln = fake
    e = make_entry(42, "測定", "XAFS")
    e["body"] = "<p>本文</p>"
    eln.add("experiments", e)
    (tmp_path / "fig.png").write_bytes(b"png")
    srv = build_server(client=lambda: elab, read_only=False, upload_dirs=[tmp_path])
    md = "結果\n\n![図](fig.png)"
    plan = call(srv, "append_log", kind="experiments", entry_id=42, markdown=md, dry_run=True)
    assert plan["dry_run"] and eln.writes == []   # base_dir の既定は upload フォルダ
    r = call(srv, "append_log", kind="experiments", entry_id=42, markdown=md, title="確認", reason="測定中のメモ")
    assert r["appended"] and r["recorded"] and r["entry_id"] == 42
    assert [w[0] for w in eln.writes] == ["upload", "patch", "comment"]
    log = [json.loads(x) for x in next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert "結果" not in json.dumps(log, ensure_ascii=False)


def test_append_log_files_only_inside_upload_dir(fake, files):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    up, secret = files
    srv = build_server(client=lambda: elab, read_only=False, upload_dirs=[up])
    for args in ({"markdown": f"[key]({secret.as_posix()})"}, {"markdown": "[key](../secret.txt)"},
                 {"markdown": "x", "attachments": [str(secret)]}):
        for dry in (True, False):
            r = call(srv, "append_log", kind="items", entry_id=5, dry_run=dry, **args)
            assert "outside" in r["error"], args
    assert eln.writes == []
    nodir = build_server(client=lambda: elab, read_only=False)
    assert "ELABFTW_UPLOAD_DIR" in call(nodir, "append_log", kind="items", entry_id=5,
                                        markdown=f"![図]({(up / 'result.csv').as_posix()})")["error"]
    assert call(nodir, "append_log", kind="items", entry_id=5, markdown="文字だけなら書ける")["appended"]


def test_append_log_is_refused_in_read_only_mode(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab)   # 既定は読むだけ
    with pytest.raises(Exception):  # noqa: B017
        call(srv, "append_log", kind="items", entry_id=5, markdown="x")
    assert eln.writes == []


def test_list_logs_and_corrections_through_mcp(fake):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    srv = build_server(client=lambda: elab, read_only=False)
    first = call(srv, "append_log", kind="items", entry_id=5, markdown="E0 は " + "7118.4 eV。" * 400, title="E0")
    logs = call(srv, "list_logs", kind="items", entry_id=5)
    assert [lg["at"] for lg in logs] == [first["at"]] and logs[0]["text"].endswith("full_text=true for all)")
    assert len(call(srv, "list_logs", kind="items", entry_id=5, full_text=True)[0]["text"]) > 2100
    assert "No AI log" in call(srv, "append_log", kind="items", entry_id=5, markdown="x",
                               corrects="1999-01-01 00:00")["error"]
    r = call(srv, "append_log", kind="items", entry_id=5, markdown="E0 は 7118.6 eV", corrects=first["at"])
    assert r["corrects"] == first["at"]
    logs = call(srv, "list_logs", kind="items", entry_id=5)
    assert logs[0]["corrected_by"] == [logs[1]["at"]] and logs[1]["label"] == "訂正"
    tools = {t.name: t for t in asyncio.run(srv.list_tools())}
    assert tools["list_logs"].annotations.read_only_hint is True


# ── 引数の確かめ: 間違った引数は黙って捨てず・型を変えず、呼ぶ前に断る ──────────────

def test_unknown_argument_is_refused_with_a_suggestion(server):
    srv, _ = server
    with pytest.raises(Exception, match=r"no argument 'entryid' \(did you mean 'entry_id'\?\)"):
        call(srv, "get_entry", kind="items", entryid=5)
    with pytest.raises(Exception, match="no argument 'foo'"):  # 前は黙って捨てていた
        call(srv, "get_entry", kind="items", entry_id=5, foo=1)


def test_types_are_not_coerced(server):
    srv, eln = server
    with pytest.raises(Exception, match=r"'entry_id' must be an integer .*e\.g\. 5"):  # 前は "5" → 5
        call(srv, "get_entry", kind="items", entry_id="5")
    with pytest.raises(Exception, match="'dry_run' must be true or false"):  # 前は "yes" → True
        call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": "1"}, dry_run="yes")
    with pytest.raises(Exception, match=r"'tags' must be a list .*\[\"x\"\]"):
        call(srv, "add_tags", kind="items", entry_id=5, tags="x", dry_run=True)
    with pytest.raises(Exception, match=r"'fields\.purity' must be a string"):
        call(srv, "update_fields", kind="items", entry_id=5, fields={"purity": 99.9}, dry_run=True)
    assert eln.writes == []


def test_required_and_null(server):
    srv, _ = server
    with pytest.raises(Exception, match="'entry_id' is required"):
        call(srv, "get_entry", kind="items")
    assert call(srv, "list_entries", kind="items", q=None)  # null は渡していないのと同じ


def test_refusal_says_nothing_was_done_and_lists_all_problems(server):
    srv, _ = server
    with pytest.raises(Exception) as ei:
        call(srv, "get_entry", kind="items", entry_id="x", foo=1)
    msg = str(ei.value)
    assert "nothing was done" in msg and "'foo'" in msg and "'entry_id'" in msg


def test_limit_out_of_range_is_refused_not_clamped(server):
    srv, _ = server
    with pytest.raises(Exception, match="limit must be 1-200"):
        call(srv, "list_entries", kind="items", limit=1000)


def test_refusals_are_audited(fake, tmp_path, monkeypatch):
    elab, _ = fake
    monkeypatch.setenv("ELABFTW_MCP_AUDIT", "meta")
    srv = build_server(client=lambda: elab)
    with pytest.raises(Exception):  # noqa: B017
        call(srv, "get_entry", kind="items", entryid=5)
    rec = json.loads(next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
    assert rec["tool"] == "get_entry" and rec["error"] == "declined" and "entryid" in rec["message"]


def test_check_arguments_on_a_schema():
    from elabftw_toolkit.mcp_server import check_arguments

    schema = {"properties": {"n": {"type": "integer"}, "m": {"enum": ["a", "b"], "type": "string"},
                             "xs": {"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}]}},
              "required": ["n"]}
    assert check_arguments("t", schema, {"n": 1, "m": "a", "xs": ["p"]}) == []
    assert check_arguments("t", schema, {"n": 1, "xs": None}) == []
    assert any("Choose one of" in x for x in check_arguments("t", schema, {"n": 1, "m": "z"}))
    assert any("xs[1]" in x for x in check_arguments("t", schema, {"n": 1, "xs": ["p", 2]}))
    assert any("must be an integer" in x for x in check_arguments("t", schema, {"n": True}))  # bool は整数ではない
    assert check_arguments("t", schema, ["n"])[0].startswith("Arguments must be an object")
