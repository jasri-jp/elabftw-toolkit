"""maiml.check(): links between MaiML files (parent uuid / hash, the same material in parent and child)."""
import base64
import hashlib

import pytest

from elabftw_toolkit import maiml

pytest.importorskip("lxml")

HUB_UUID = "11111111-1111-5111-8111-111111111111"
RAW_UUID = "22222222-2222-5222-8222-222222222222"


def _doc(uuid, materials, parent=""):
    mats = "".join(
        f'<material id="{mid}" ref="tpl"><uuid>{u}</uuid><name>{name}</name><description>d</description>'
        + "".join(f'<property key="{k}" xsi:type="stringType"><value>{v}</value></property>' for k, v in props.items())
        + "</material>"
        for mid, u, name, props in materials)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<maiml xmlns="http://www.maiml.org/schemas" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
            f'<document id="document-1"><uuid>{uuid}</uuid><name>n</name>{parent}</document>\n'
            f'<data id="data-1"><results id="results-1">{mats}</results></data></maiml>\n')


def _parent(path, uuid=HUB_UUID):
    h = base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode()
    return (f'<parent key="ex:raw">\n<uuid>{uuid}</uuid><hash method="SHA-256">{h}</hash></parent>')


@pytest.fixture
def folder(tmp_path):
    hub = tmp_path / "hub.maiml"
    hub.write_text(_doc(HUB_UUID, [("mat-raw", RAW_UUID, "Ag2O", {"ex:supplier": "A", "ex:lot": "1"})]), encoding="utf-8")
    return tmp_path, hub


def _codes(probs):
    return sorted((p["code"], p["level"]) for p in probs)


def test_linked_files_are_fine(folder):
    d, hub = folder
    (d / "meas.maiml").write_text(
        _doc("33333333-3333-5333-8333-333333333333",
             [("mat-raw", RAW_UUID, "Ag2O", {"ex:supplier": "A", "ex:lot": "1"})], _parent(hub)), encoding="utf-8")
    assert maiml.check([d], schema=False) == []


def test_broken_links(folder):
    d, hub = folder
    meas = d / "meas.maiml"
    meas.write_text(
        _doc("33333333-3333-5333-8333-333333333333",
             [("mat-raw", RAW_UUID, "Ag2O", {"ex:supplier": "B", "ex:lot": "1"})], _parent(hub)), encoding="utf-8")
    (d / "lost.maiml").write_text(
        _doc("44444444-4444-5444-8444-444444444444", [], _parent(hub, uuid="55555555-5555-5555-8555-555555555555")),
        encoding="utf-8")
    probs = maiml.check([d], schema=False)
    assert _codes(probs) == [("material-differs", "warning"), ("parent-missing", "warning")]
    differs = next(p for p in probs if p["code"] == "material-differs")
    assert "ex:supplier" in differs["message"] and differs["line"] > 1

    hub.write_text(hub.read_text(encoding="utf-8").replace("<value>1</value>", "<value>2</value>"), encoding="utf-8")
    probs = maiml.check([meas], schema=False)          # a single file: parents are looked up in its folder
    assert ("parent-hash", "error") in _codes(probs)


def test_unreadable_xml(tmp_path):
    (tmp_path / "bad.maiml").write_text("<maiml><document>", encoding="utf-8")
    probs = maiml.check([tmp_path], schema=False)
    assert _codes(probs) == [("xml", "error")]


def test_cli_prints_problem_matcher_lines(folder, capsys):
    d, hub = folder
    (d / "lost.maiml").write_text(
        _doc("44444444-4444-5444-8444-444444444444", [], _parent(hub, uuid="55555555-5555-5555-8555-555555555555")),
        encoding="utf-8")
    assert maiml.main(["check", str(d), "--no-schema"]) == 0          # warnings only: exit 0
    line = capsys.readouterr().out.strip().splitlines()[0]
    assert line.endswith("[parent-missing]") and "lost.maiml:3:1: warning: " in line   # the <parent> line


def test_entity_uuids_are_stable():
    pytest.importorskip("pymaiml")
    docs = []
    for _ in range(2):
        b = maiml.MaimlBuilder()
        docs.append(b.document("d", "d", owner=("ORG", "Org"), vendor=("FAC", "Facility"),
                               instrument=("BL1", "Beamline 1"), creator=("tool", "Tool")))
    uu = [[d.owners[0].content.uuid, d.vendors[0].content.uuid, d.instruments[0].content.uuid,
           d.creators[0].content.uuid] for d in docs]
    assert uu[0] == uu[1]
    assert uu[0][0] == maiml.stable_uuid(maiml.ENTITY_UUID_BASE, "owner", "ORG")
