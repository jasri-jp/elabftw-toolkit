"""Tests for dry runs (dry_run), plans (Plan), and change records (record).

They do not connect to eLabFTW; they use FakeELN (conftest.py).
"""
from __future__ import annotations

import json

import pytest
from conftest import make_entry

from elabftw_toolkit import ChangeRecord, Plan, Schema, SchemaError
from elabftw_toolkit.record import as_record

SCHEMA = Schema.from_dict({"categories": {"原料": {
    "category": "原料", "kind": "items",
    "fields": {
        "purity": {"type": "text", "rules": "no_placeholder", "severity": "注意"},
        "mass": {"type": "number", "rules": "range:0-100"},
        "lot": {"type": "text", "required": "required"},
    },
}}})


def _item(fake, **kw):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料", {"purity": "99%", "mass": "3", "lot": "L1"},
                                types={"mass": "number"}, tags="XAFS", items_links=[7], **kw))
    return elab.items.entry(5)


# -- dry_run

def test_fields_update_dry_run_returns_plan_and_writes_nothing(fake):
    _elab, eln = fake
    entry = _item(fake)
    plan = entry.fields.update({"purity": "99.9%", "mass": 3.0}, dry_run=True)
    assert isinstance(plan, Plan) and eln.writes == []
    rows = plan.to_records()
    assert rows[0] == {"entry": "items/5", "op": "fields", "target": "purity", "before": "99%",
                       "after": "99.9%", "note": "", "noop": False}
    assert rows[1]["noop"] and rows[1]["note"] == "unchanged"   # "3" and 3.0 are equal
    assert len(plan) == 1
    assert "items/5" in str(plan) and "99% → 99.9%" in str(plan)
    df = plan.to_frame(include_noop=False)
    assert list(df["target"]) == ["purity"]
    with pytest.raises(ValueError, match="has no such fields"):
        entry.fields.update({"nothing": 1}, dry_run=True)


def test_fields_update_default_path_is_unchanged(fake):
    _elab, eln = fake
    entry = _item(fake)
    entry.fields.update({"purity": "99.9%"})
    assert eln.gets == []  # does not read the previous values (same as before)
    assert eln.writes == [("fields", ("items", 5), {"extra_fields": {"purity": {"value": "99.9%"}}})]


def test_patch_tags_link_lock_dry_run(fake):
    _elab, eln = fake
    entry = _item(fake)
    p = entry.patch(title="ZnO 2", dry_run=True)
    assert [(c.target, c.before, c.after) for c in p] == [("title", "ZnO", "ZnO 2")]
    p = entry.tags.add(["XAFS", "new"], dry_run=True)
    assert [(c.target, c.noop) for c in p] == [("XAFS", True), ("new", False)]
    p = entry.links.add_item(7, dry_run=True)
    assert p.changes[0].noop and p.changes[0].note == "already exists"
    p = entry.links.add_item(8, dry_run=True)
    assert not p.changes[0].noop and p.changes[0].target == "items/8"
    p = entry.lock(dry_run=True)
    assert (p.changes[0].before, p.changes[0].after) == (False, True)
    assert eln.writes == []


def test_upload_dry_run_detects_same_content(fake, tmp_path):
    import hashlib

    _elab, eln = fake
    f = tmp_path / "a.txt"
    f.write_bytes(b"hello")
    sha = hashlib.sha256(b"hello").hexdigest()
    entry = _item(fake, uploads=[{"id": 1, "real_name": "a.txt", "filesize": 5, "hash": sha}])
    p = entry.files.upload(f, dry_run=True)
    assert p.changes[0].noop and p.changes[0].note == "same content already exists"
    f.write_bytes(b"hello2")
    p = entry.files.upload([f], dry_run=True)
    assert p.changes[0].note == "replace" and p.changes[0].before["id"] == 1
    p.execute()
    assert eln.writes[-1][0] == "upload"
    with pytest.raises(FileNotFoundError):
        entry.files.upload(tmp_path / "none.txt", dry_run=True)


def test_init_dry_run_and_create(fake):
    elab, eln = fake
    p = elab.items.init(title="新しい", category_id=3, metadata_update={"extra_fields": {"lot": {"value": "L9"}}},
                        dry_run=True)
    c = p.changes[0]
    assert c.op == "create" and c.entry == "items/(new)" and c.after["fields"] == {"lot": "L9"}
    assert eln.writes == []
    new_id = p.execute()[0]
    assert p.created_ids == [new_id] and eln.values("items", new_id) == {"lot": "L9"}
    # the default init goes straight to the base service
    elab.items.init(title="x", category_id=3)
    assert elab.items._service.init.call_args.kwargs == {"title": "x", "category_id": 3}


# -- Plan -> check -> execute

def test_plan_multiple_operations_backup_and_execute(fake, tmp_path):
    elab, eln = fake
    entry = _item(fake)
    plan = elab.plan()
    plan.update_fields(entry, {"purity": "99.99%"})
    plan.add_tags(("items", 5), "checked")
    plan.add_link(entry, "items", 9)
    plan.create("items", title="pellet", category_title="原料", fields={"lot": "P1"})
    plan.lock(entry)
    assert len(plan) == 5 and [c.op for c in plan] == ["fields", "tags", "link", "create", "lock"]
    assert plan.check(SCHEMA).ok

    results = plan.execute(backup_dir=tmp_path / "bk")
    saved = json.loads(plan.backup_path.read_text(encoding="utf-8"))
    assert set(saved["entries"]) == {"items/5"}
    assert json.loads(saved["entries"]["items/5"]["metadata"])["extra_fields"]["purity"]["value"] == "99%"
    assert [w[0] for w in eln.writes] == ["fields", "tags", "link", "create", "lock"]
    assert eln.values("items", 5)["purity"] == "99.99%"
    assert plan.created_ids == [results[3]]
    assert eln.writes[3][2]["category_id"] == 3          # ID looked up from category_title
    # executing again does not repeat completed operations
    plan.execute()
    assert len(eln.writes) == 5


def test_execute_with_schema_errors_writes_nothing(fake):
    elab, eln = fake
    entry = _item(fake)
    plan = elab.plan().update_fields(entry, {"mass": "500"})
    plan.add_tags(entry, "x")
    with pytest.raises(SchemaError, match="mass"):
        plan.execute(schema=SCHEMA)
    assert eln.writes == []
    assert [i.field for i in plan.issues] == ["mass"]
    # with full=True, check all fields as they will be after the write
    plan2 = elab.plan().update_fields(entry, {"lot": ""})
    assert not plan2.check(SCHEMA).ok
    plan3 = elab.plan().create("items", title="t", category_title="原料", fields={"mass": 1})
    assert [i.field for i in plan3.check(SCHEMA)] == ["lot"]   # on create, missing required fields are checked too


def test_use_schema_validates_on_write(fake, caplog):
    elab, eln = fake
    entry = _item(fake)
    elab.use_schema(SCHEMA)
    with pytest.raises(SchemaError):
        entry.fields.update({"mass": "abc"})
    assert eln.writes == []
    entry.fields.update({"purity": "---"})          # warnings pass (they go to logging)
    assert eln.values("items", 5)["purity"] == "---"
    assert "placeholder for an empty value" in caplog.text
    entry.fields.update({"mass": "abc"}, validate=False)  # no validation
    assert eln.values("items", 5)["mass"] == "abc"
    p = entry.fields.update({"mass": "200"}, dry_run=True)  # a dry run collects issues instead of stopping
    assert [i.field for i in p.issues] == ["mass"]
    elab.use_schema(None)
    entry.fields.update({"mass": "300"})
    assert eln.values("items", 5)["mass"] == "300"


def test_init_validates_with_use_schema(fake):
    elab, eln = fake
    elab.use_schema(SCHEMA)
    with pytest.raises(SchemaError):
        elab.items.init(title="t", category_title="原料",
                        metadata_update={"extra_fields": {"mass": {"value": "999"}}})
    assert eln.writes == []
    new_id = elab.items.init(title="t", category_title="原料",
                             metadata_update={"extra_fields": {"mass": {"value": "9"}}})
    assert eln.values("items", new_id) == {"mass": "9"}


# -- Change records

def test_record_posts_comment_after_write(fake):
    _elab, eln = fake
    entry = _item(fake)
    entry.fields.update({"purity": "99.9%", "mass": "3"}, record=ChangeRecord(by="山田", reason="誤記", extra={"依頼": "#12"}))
    assert [w[0] for w in eln.writes] == ["fields", "comment"]
    text = eln.writes[1][2]
    assert text.splitlines()[0] == "[変更の記録] 担当者: 山田"
    assert "理由: 誤記" in text and "依頼: #12" in text
    assert "- field purity: 99% → 99.9%" in text and "mass" not in text   # unchanged fields are not written
    assert entry.comments.list()[0]["comment"] == text


def test_record_on_tags_lock_and_plan(fake):
    elab, eln = fake
    entry = _item(fake)
    entry.tags.add("new", record="タグの付け忘れ")
    assert eln.writes[-1][0] == "comment" and "理由: タグの付け忘れ" in eln.writes[-1][2]
    entry.lock(record={"by": "松本", "reason": "確定"})
    assert "担当者: 松本" in eln.writes[-1][2]
    eln.writes.clear()
    plan = elab.plan().update_fields(entry, {"purity": "1"}).add_tags(entry, "z")
    plan.create("items", title="新", category_id=3)
    plan.execute(record=ChangeRecord(by="A"))
    comments = [w for w in eln.writes if w[0] == "comment"]
    assert len(comments) == 2                         # one per entry (items/5 and the new entry)
    assert "field purity" in comments[0][2] and "add tag z" in comments[0][2]


def test_no_record_by_default(fake):
    _elab, eln = fake
    entry = _item(fake)
    entry.tags.add("new")
    entry.lock()
    assert [w[0] for w in eln.writes] == ["tags", "lock"]


def test_as_record():
    assert as_record(None) is None
    assert as_record("理由").reason == "理由"
    r = as_record({"by": "a", "reason": "b", "ticket": 3})
    assert (r.by, r.reason, r.extra) == ("a", "b", {"ticket": 3})
    with pytest.raises(TypeError):
        as_record(3)
