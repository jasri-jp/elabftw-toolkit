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


# ---------------------------------------------------------------- graph(): files spread over several folders
MEAS_UUID = "33333333-3333-5333-8333-333333333333"


@pytest.fixture
def spread(tmp_path):
    """The hub in one folder (a shared drive), the measurement in another (ELN downloads), a copy of the hub in a third."""
    hubs, eln, pub = tmp_path / "hubs", tmp_path / "eln", tmp_path / "public"
    for d in (hubs, eln, pub):
        d.mkdir()
    hub = hubs / "hub.maiml"
    hub.write_text(_doc(HUB_UUID, [("mat-raw", RAW_UUID, "Ag2O", {"ex:lot": "1"})]), encoding="utf-8")
    (pub / "hub-copy.maiml").write_bytes(hub.read_bytes())
    (eln / "meas.maiml").write_text(_doc(MEAS_UUID, [("mat-raw", RAW_UUID, "Ag2O", {"ex:lot": "1"})], _parent(hub)),
                                    encoding="utf-8")
    return hubs, eln, pub, hub


def test_check_across_places(spread):
    hubs, eln, pub, hub = spread
    assert [p["code"] for p in maiml.check([eln], schema=False)] == ["parent-missing"]   # the hub lives elsewhere
    assert maiml.check([eln], schema=False, context=[hubs]) == []


def test_graph_links_places_and_copies(spread):
    hubs, eln, pub, hub = spread
    g = maiml.graph([hubs, eln, pub])
    assert len(g["places"]) == 3
    docs = {d["uuid"]: d for d in g["documents"]}
    assert set(docs) == {HUB_UUID, MEAS_UUID}
    assert len(docs[HUB_UUID]["copies"]) == 1 and docs[HUB_UUID]["copies"][0]["same"]
    assert g["links"] == [{"child": MEAS_UUID, "parent": HUB_UUID, "key": "ex:raw", "status": "ok"}]
    assert g["materials"][0]["uuid"] == RAW_UUID and len(g["materials"][0]["documents"]) == 2

    text = maiml.to_mermaid(g, materials=True)
    assert text.startswith("flowchart LR") and text.count("subgraph") == 2   # the copy has no box of its own
    assert '-->|"ex:raw"|' in text and "ほかに 1 か所（同じ中身）" in text and "Ag2O" in text


def test_graph_missing_and_changed_parent(spread):
    hubs, eln, pub, hub = spread
    g = maiml.graph([eln])
    assert g["links"][0]["status"] == "missing"
    assert ":::missing" in maiml.to_mermaid(g)
    hub.write_text(hub.read_text(encoding="utf-8").replace("<value>1</value>", "<value>2</value>"), encoding="utf-8")
    g = maiml.graph([eln, hubs])
    assert g["links"][0]["status"] == "hash-differs" and "⚠ hash" in maiml.to_mermaid(g)


def test_graph_focus_and_cli(spread, tmp_path, capsys):
    hubs, eln, pub, hub = spread
    (hubs / "other.maiml").write_text(_doc("66666666-6666-5666-8666-666666666666", []), encoding="utf-8")
    g = maiml.graph([hubs, eln], focus=[str(eln / "meas.maiml")])
    assert {d["uuid"] for d in g["documents"]} == {HUB_UUID, MEAS_UUID}       # "other" is not linked
    out = tmp_path / "graph.md"
    assert maiml.main(["graph", str(hubs), str(eln), "-o", str(out), "--json", str(tmp_path / "g.json")]) == 0
    assert out.read_text(encoding="utf-8").startswith("```mermaid\nflowchart LR")
    assert "3 documents in 2 places" in capsys.readouterr().err
