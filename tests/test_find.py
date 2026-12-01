"""Tests for duplicate checks (find_existing), upsert, and link field helpers.

They do not connect to eLabFTW; they use FakeELN (conftest.py).
"""
from __future__ import annotations

import pytest
from conftest import make_entry

from elabftw_toolkit import (
    AmbiguousError,
    DuplicateError,
    LinkResolutionError,
    NotFoundError,
    Ref,
    Schema,
    SchemaError,
)
from elabftw_toolkit.find import match_entry, values_equal

PELLET = "測定試料"
RAW = "原料"


def _setup(fake):
    elab, eln = fake
    eln.add("items", make_entry(1, "Zinc oxide", RAW, {"formula": "ZnO"}, category=4))
    eln.add("items", make_entry(2, "Copper oxide", RAW, {"formula": "CuO"}, category=4))
    eln.add("items", make_entry(3, "Zinc oxide", "人・組織", {}, category=5))
    eln.add("items", make_entry(10, "ZnO pellet", PELLET,
                                {"master_sample": "1", "edge": "Zn K", "amount": "10", "note": "a"},
                                category=8, types={"master_sample": "items", "amount": "number"}))
    eln.add("items", make_entry(11, "ZnO pellet 2", PELLET,
                                {"master_sample": "1", "edge": "Zn K", "amount": "20", "note": ""},
                                category=8, types={"master_sample": "items", "amount": "number"}))
    eln.add("experiments", make_entry(20, "測定 1", "測定", {"sample": "", "exp": ""},
                                      types={"sample": "items", "exp": "experiments"}))
    return elab, eln


def test_values_equal_and_match_entry():
    assert values_equal("10", 10.0) and values_equal(" a ", "a") and not values_equal("1", "2")
    assert values_equal(["a", "b"], ["b", "a"]) and values_equal(None, "")
    assert values_equal("Zn K", lambda v: v.startswith("Zn"))
    e = make_entry(1, "t", "c", {"x": "1"}, category=4)
    assert match_entry(e, title="t", category_title="c", category_id=4, fields={"x": 1})
    assert not match_entry(e, fields={"y": "1"}) and match_entry(e, fields={"y": None})


def test_find_existing_uses_full_entries_and_cache(fake, tmp_path):
    elab, eln = _setup(fake)
    hits = elab.items.find_existing(category_title=PELLET, fields={"master_sample": 1, "edge": "Zn K", "amount": 10.0},
                                    cache_dir=tmp_path)
    assert [h["id"] for h in hits] == [10]
    assert (tmp_path / "eln_eln.example.org_items.json").exists()
    eln.gets.clear()
    hits = elab.items.find_existing(category_title=PELLET, fields={"master_sample": "1"}, cache_dir=tmp_path)
    assert [h["id"] for h in hits] == [11, 10]                     # newest first
    assert set(eln.gets) == {"/items"}                              # reads only the listing (full entries come from the cache)
    assert [h["id"] for h in elab.items.find_existing(title="Zinc oxide")] == [3, 1]
    with pytest.raises(ValueError, match="at least one condition"):
        elab.items.find_existing()
    # passing entries skips the API
    eln.gets.clear()
    got = elab.items.find_existing(title="x", entries=[{"id": 1, "title": "x"}])
    assert [g["id"] for g in got] == [1] and eln.gets == []


def test_resolve_id(fake):
    elab, _eln = _setup(fake)
    assert elab.items.resolve_id(title="Zinc oxide", category_title=RAW) == 1
    with pytest.raises(AmbiguousError) as exc:
        elab.items.resolve_id(title="Zinc oxide")
    assert {c["id"] for c in exc.value.candidates} == {1, 3} and "match 2 entries" in str(exc.value)
    with pytest.raises(NotFoundError):
        elab.items.resolve_id(title="Gold")
    assert issubclass(NotFoundError, LinkResolutionError) and issubclass(AmbiguousError, LinkResolutionError)


def test_upsert_create_update_skip_error(fake):
    elab, eln = _setup(fake)
    match = ["category", "master_sample", "edge", "amount"]
    base = {"category_title": PELLET, "match": match}

    r = elab.items.upsert(title="新しい", fields={"master_sample": "1", "edge": "Zn K", "amount": "30"},
                          dry_run=True, **base)
    assert r.action == "create" and r.id is None and not r.executed and eln.writes == []
    r = elab.items.upsert(title="新しい", fields={"master_sample": "1", "edge": "Zn K", "amount": "30"}, **base)
    assert r.action == "create" and r.executed and r.id == eln.writes[-1][1][1]
    assert eln.writes[-1][2]["category_id"] == 3                  # categories.id(PELLET)

    eln.writes.clear()
    r = elab.items.upsert(title="ZnO pellet", fields={"master_sample": "1", "edge": "Zn K", "amount": 10, "note": "b"},
                          **base)
    assert (r.action, r.id) == ("update", 10)
    assert eln.writes == [("fields", ("items", 10), {"extra_fields": {"note": {"value": "b"}}})]  # only the fields that change

    eln.writes.clear()
    r = elab.items.upsert(title="x", fields={"master_sample": "1", "edge": "Zn K", "amount": "10"},
                          on_exists="skip", **base)
    assert (r.action, r.id) == ("skip", 10) and eln.writes == []
    with pytest.raises(DuplicateError) as exc:
        elab.items.upsert(title="x", fields={"master_sample": "1", "edge": "Zn K", "amount": "10"},
                          on_exists="error", **base)
    assert exc.value.existing[0]["id"] == 10

    with pytest.raises(AmbiguousError):
        elab.items.upsert(title="x", fields={"master_sample": "1"}, category_title=PELLET,
                          match=["category", "master_sample"])
    r = elab.items.upsert(title="x", fields={"master_sample": "1"}, category_title=PELLET,
                          match=["category", "master_sample"], on_many="first", on_exists="skip")
    assert r.id == 11
    with pytest.raises(ValueError, match="is not in fields"):
        elab.items.upsert(title="x", fields={}, category_title=PELLET, match=["amount"])


def test_upsert_validate_and_record(fake):
    elab, eln = _setup(fake)
    schema = Schema.from_dict({"categories": {PELLET: {"fields": {
        "amount": {"type": "number", "rules": "range:0-5"}, "master_sample": {"type": "items"}}}}})
    with pytest.raises(SchemaError, match="outside the range"):
        elab.items.upsert(title="ZnO pellet", fields={"master_sample": "1", "edge": "Zn K", "amount": "10", "note": "c"},
                          category_title=PELLET, match=["title", "category"], validate=schema)
    assert eln.writes == []
    r = elab.items.upsert(title="ZnO pellet", fields={"note": "c"}, category_title=PELLET,
                          match=["title", "category"], validate=schema, record={"by": "山田", "reason": "メモ"})
    assert r.action == "update" and [w[0] for w in eln.writes] == ["fields", "comment"]


def test_set_link_by_title_and_id(fake):
    elab, eln = _setup(fake)
    entry = elab.items.entry(10)
    p = entry.fields.set_link("master_sample", title="Copper oxide", category_title=RAW, dry_run=True)
    assert [(c.target, c.before, c.after) for c in p] == [("master_sample", "1", "2")] and eln.writes == []
    assert entry.fields.set_link("master_sample", title="Copper oxide", category_title=RAW) == 2
    assert eln.values("items", 10)["master_sample"] == "2"
    with pytest.raises(AmbiguousError):
        entry.fields.set_link("master_sample", title="Zinc oxide")
    with pytest.raises(NotFoundError):
        entry.fields.set_link("master_sample", title="Gold")
    with pytest.raises(LinkResolutionError, match="is in category"):
        entry.fields.set_link("master_sample", 3, category_title=RAW)     # the ID exists but the category differs
    with pytest.raises(ValueError, match="is not a link type"):
        entry.fields.set_link("edge", 1)
    with pytest.raises(KeyError):
        entry.fields.set_link("nothing", 1)
    assert entry.fields.set_link("master_sample", 1, category_title=RAW, also_link=True) == 1
    assert eln.writes[-1] == ("link", ("items", 10), ("items", 1))


def test_set_link_uses_schema_target_category_and_experiments(fake):
    elab, _eln = _setup(fake)
    elab.use_schema(Schema.from_dict({"categories": {"測定": {"fields": {
        "sample": {"type": "link", "enum": RAW}, "exp": {"type": "experiments"}}}}}), on_write=False)
    entry = elab.experiments.entry(20)
    assert entry.fields.set_link("sample", title="Zinc oxide") == 1    # the target category comes from the schema
    assert entry.fields.set_link("exp", title="測定 1") == 20


def test_ref_in_update_resolves_id(fake):
    elab, eln = _setup(fake)
    entry = elab.items.entry(11)
    p = entry.fields.update({"master_sample": Ref(title="Copper oxide", category_title=RAW)}, dry_run=True)
    assert p.changes[0].after == "2"
    entry.fields.update({"master_sample": Ref(title="Copper oxide", category_title=RAW)})
    assert eln.values("items", 11)["master_sample"] == "2"
    with pytest.raises(NotFoundError):
        entry.fields.update({"master_sample": Ref(title="Gold")})
    plan = elab.plan().create("items", title="n", category_id=8,
                              fields={"master_sample": Ref(id=1, category_title=RAW)})
    assert plan.changes[0].after["fields"] == {"master_sample": "1"}
