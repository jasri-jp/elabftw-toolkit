"""Tests for elabftw_toolkit.maiml.

They do not connect to eLabFTW. Skipped if pymaiml is not installed.

    pytest tests/test_maiml.py
"""
from __future__ import annotations

import json

import pytest

pytest.importorskip("pymaiml")

from elabftw_toolkit import maiml

SITE = "https://eln.example.org"
ENTRY = {
    "id": 12,
    "title": "Ag2CO3 Ag K-edge",
    "metadata": json.dumps({"extra_fields": {
        "chemical_formula": {"value": "Ag2CO3"},
        "calculated_mass": {"value": "10.0", "unit": "mg"},
        "purity": {"value": ""},
        "measured": {"value": "2017-04-19T10:00:00"},
    }}),
    "uploads": [
        {"id": 5, "real_name": "Ag2CO3.dat", "hash": "a" * 64},
        {"id": 6, "real_name": "no_hash.txt", "hash": ""},
    ],
}
FMAP = [
    maiml.FieldMap("chemical_formula", "ex:chemical_formula", description="化学式"),
    maiml.FieldMap("calculated_mass", "ex:calculated_mass", "float", description="計算重量"),
    maiml.FieldMap("purity", "ex:purity"),
]


def test_extra_fields_and_units():
    f = maiml.extra_fields(ENTRY)
    assert f["chemical_formula"] == "Ag2CO3"
    assert maiml.extra_field_units(ENTRY) == {"calculated_mass": "mg"}


def test_stable_uuid_is_deterministic():
    a = maiml.stable_uuid(SITE, "items", 12)
    assert a == maiml.stable_uuid(SITE + "/", "items", "12")
    assert a != maiml.stable_uuid(SITE, "items", 13)


def test_qname():
    assert maiml.qname("ZnC2O4･2H2O (pellet)") == "ZnC2O4_2H2O__pellet"
    assert maiml.qname("2224") == "x_2224"
    assert maiml.qname("原料") == "原料"
    assert maiml.qname("CuCｌ_Q1851") == "CuCl_Q1851"          # NFKC turns full-width letters into ASCII


def test_props_skip_empty_and_use_eln_unit():
    props = maiml.props_from_fields(maiml.extra_fields(ENTRY), FMAP, maiml.extra_field_units(ENTRY))
    keys = [p.key for p in props]
    assert keys == ["ex:chemical_formula", "ex:calculated_mass"]          # purity is empty, so it is left out
    assert props[1].units == "mg" and props[1].value == 10.0


def test_uri_quote():
    assert maiml.uri_quote("ex:Ru/[Ru(NH3)5]Cl2/a b.dat") == "ex:Ru/%5BRu(NH3)5%5DCl2/a%20b.dat"
    assert maiml.uri_quote("ex:a%20b") == "ex:a%20b"


def test_insertions_only_with_sha256():
    ins = maiml.insertions_from_uploads(ENTRY, "ex:data/", base=SITE)
    assert [i.uri for i in ins] == ["ex:data/Ag2CO3.dat"]
    assert ins[0].uuid == maiml.stable_uuid(SITE, "uploads", 5)


def _build(tmp_path, parents=None):
    b = maiml.MaimlBuilder(namespaces={"ex": "https://example.org/ns#"})
    b.document("exp_12", "測定 12", uuid=maiml.stable_uuid(SITE, "experiments", 12, "maiml"),
               owner=("ORG", "Example Org"), vendor=("FAC", "Example Facility"),
               instrument=("BL1", "Beamline 1"), creator=("tool", "test"), parents=parents)
    b.flow("xas", places=[("raw", "原料"), ("pellet", "ペレット"), ("spec", "スペクトル")],
           transitions=[("prep", "作製"), ("meas", "測定")],
           arcs=[("place-raw", "tr-prep"), ("tr-prep", "place-pellet"), ("place-pellet", "tr-meas"), ("tr-meas", "place-spec")])
    b.method("XAS", "X 線吸収分光", properties=[b.uri("ex:technique", "http://purl.org/pan-science/PaNET/PaNET01196")],
             materials=[("raw", "原料"), ("pellet", "ペレット")], results=[("spec", "スペクトル")])
    f = maiml.extra_fields(ENTRY)
    b.material("mat-raw", "raw", "Ag2CO3", props=maiml.props_from_fields(f, FMAP), uuid=maiml.stable_uuid(SITE, "items", 1))
    b.material("mat-pellet", "pellet", "pellet 1", refs=["mat-raw"])
    b.result("res-spec", "spec", "spectrum", insertions=maiml.insertions_from_uploads(ENTRY, "ex:data/"))
    b.event("prep")
    b.event("meas", props=[maiml.prop("ex:measured", f["measured"], "datetime", description="測定日時")], with_results=True)
    return b, b.build()


def test_build_validates(tmp_path):
    b, root = _build(tmp_path)
    r = maiml.dump_and_validate(root, tmp_path / "a.maiml", namespaces=b.namespaces)
    assert r.ok, r


def test_parent_links_by_uuid_and_hash(tmp_path):
    b, root = _build(tmp_path)
    hub = tmp_path / "hub.maiml"
    maiml.dump_and_validate(root, hub, namespaces=b.namespaces)
    b2, root2 = _build(tmp_path, parents=[maiml.MaimlBuilder().parent("00000000-0000-5000-8000-000000000000", hub, "ex:hub")])
    r = maiml.dump_and_validate(root2, tmp_path / "b.maiml", namespaces=b2.namespaces)
    assert r.ok, r
    text = (tmp_path / "b.maiml").read_text(encoding="utf-8")
    assert '<parent key="ex:hub">' in text
    assert maiml.stable_uuid(SITE, "items", 1) in text      # the same raw-material uuid appears
