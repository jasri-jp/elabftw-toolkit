from elabftw_toolkit import benten_schema as bs

SCHEMA = {
    "items": {
        "data_info.identifier.pid": {"key": "@data_info@identifier@pid", "option": "required", "type": "keyword", "enum": []},
        "data_info.access_rights": {"key": "@data_info@access_rights", "option": "required", "type": "keyword",
                                    "enum": ["open", "close"]},
        "data_info.date.create_time": {"key": "@data_info@date@create_time", "option": "optional", "type": "date", "enum": []},
        "facility.ring.energy": {"key": "@facility@ring@energy", "option": "optional", "type": "double", "enum": []},
        "sample": {"key": "@sample", "option": "optional", "type": "array", "enum": []},
        "sample[].chemical_formula": {"key": "@sample.chemical_formula", "option": "optional", "type": "keyword", "enum": []},
        "instrument.slit": {"key": "@instrument@slit", "option": "optional", "type": "array", "enum": []},
        "instrument.slit[].name": {"key": "@instrument@slit.name", "option": "required", "type": "keyword", "enum": []},
        "dataset.file_caption_list": {"key": "@dataset@file_caption_list", "option": "optional", "type": "array", "enum": []},
    }
}

GOOD = {
    "data_info": {"identifier": {"pid": "spring8.x"}, "access_rights": "open",
                  "date": {"create_time": "2020-01-15 18:51:18"}},
    "facility": {"ring": {"energy": 8.0}},
    "sample": [{"chemical_formula": "Ag2O"}],
    "dataset": {"file_caption_list": [{"anything": 1}]},
    "local": {"measurement_time": 267.0},
}


def kinds(md):
    return sorted((p["kind"], p["path"]) for p in bs.validate(md, SCHEMA))


def test_key_to_path():
    assert bs.key_to_path("@sample.element.name") == "sample[].element[].name"
    assert bs.key_to_path("@data_info@date@create_time") == "data_info.date.create_time"


def test_good_metadata_only_reports_local():
    assert kinds(GOOD) == [("local", "local.measurement_time")]


def test_type_enum_required_unknown():
    md = {"data_info": {"access_rights": "public", "date": {"create_time": "yesterday"}, "foo": 1},
          "facility": {"ring": {"energy": "8 GeV"}}}
    assert kinds(md) == [
        ("enum", "data_info.access_rights"),
        ("required", "data_info.identifier.pid"),
        ("type", "data_info.date.create_time"),
        ("type", "facility.ring.energy"),
        ("unknown", "data_info.foo"),
    ]


def test_array_shape():
    md = {**GOOD, "sample": {"chemical_formula": "Ag2O"}}
    assert ("array", "sample") in kinds(md)


def test_required_inside_absent_array_is_not_reported():
    assert not any(k == "required" for k, _ in kinds(GOOD))
    md = {**GOOD, "instrument": {"slit": [{"vertical_size": 1.0}]}}
    assert ("required", "instrument.slit[].name") in kinds(md)


def test_dict_where_leaf_expected_is_a_type_problem():
    md = {**GOOD, "facility": {"ring": {"energy": {"value": 8.0, "unit": "GeV"}}}}
    assert kinds(md) == [("local", "local.measurement_time"), ("type", "facility.ring.energy")]


def test_flatten_at():
    assert bs.flatten_at({"a": {"b": [{"c": 1}, {"c": None}]}}) == [("@a@b.0@c", 1), ("@a@b.1@c", "")]


def test_unflatten_at_is_the_inverse_of_flatten_at():
    md = {"data_info": {"identifier": {"pid": "x"}, "access_rights": "open"},
          "sample": [{"chemical_formula": "Ag2O", "element": [{"name": "Ag"}, {"name": "O"}]}],
          "local": {"xafs_filename_list": ["a.dat", "b.dat"], "n": 3.5}}
    rows = bs.flatten_at(md)
    assert ("@sample.0@element.1@name", "O") in rows
    assert bs.unflatten_at(rows) == md
    assert bs.unflatten_at(dict(rows)) == md
    assert bs.unflatten_at([("@m.0.1", 2)]) == {"m": [[None, 2]]}


def test_unflatten_at_rejects_other_keys():
    import pytest

    with pytest.raises(ValueError):
        bs.unflatten_at([("data_info.pid", 1)])


def test_path_of():
    assert bs.path_of("@sample.0@element.1@name") == "sample[].element[].name"
    assert bs.path_of("@data_info@identifier@pid") == "data_info.identifier.pid"
    assert bs.path_of("@local@xafs_filename_list.0") == "local.xafs_filename_list[]"


def test_xlsx_round_trip(tmp_path):
    import pytest

    pytest.importorskip("openpyxl")
    schema = bs.load_schema(raw=True)
    path = bs.write_xlsx_schema(schema, tmp_path / "s.xlsx")
    back = bs.load_xlsx(path)
    assert back["items"] == schema["items"]


def test_xlsx_with_an_added_section_and_string_type(tmp_path):
    import pytest

    openpyxl = pytest.importorskip("openpyxl")
    path = bs.write_xlsx_schema(bs.load_schema(raw=True), tmp_path / "s.xlsx")
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames[0] == "README"
    ws = wb.create_sheet("analysis")
    ws.append(bs.XLSX_COLUMNS)
    ws.append(["@analysis@software", "required", "string", "", "", "", "", "", ""])
    ws.append(["@analysis@e0", "optional", "double", "", "", "", "", "", ""])
    wb.save(path)
    schema = bs.load_schema(path)
    assert schema["items"]["analysis.software"]["category"] == "analysis"
    probs = bs.validate({"analysis": {"software": 3, "e0": "x"}}, schema)
    got = {(p["kind"], p["path"]) for p in probs}
    assert ("type", "analysis.software") in got and ("type", "analysis.e0") in got


def test_check_command_writes_json_and_xlsx(tmp_path):
    import json

    import pytest

    pytest.importorskip("openpyxl")
    pytest.importorskip("yaml")
    import openpyxl

    d = tmp_path / "ds"
    d.mkdir()
    (d / "metadata.all.yml").write_text("data_info:\n  access_rights: public\nlocal:\n  t: 1\n", encoding="utf-8")
    code = bs.main(["check", str(tmp_path), "--json", str(tmp_path / "r.json"), "--xlsx", str(tmp_path / "r.xlsx")])
    assert code == 1
    kinds = {r["kind"] for r in json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["summary"]}
    assert {"enum", "required", "local"} <= kinds
    assert openpyxl.load_workbook(tmp_path / "r.xlsx").sheetnames == ["まとめ", "問題の一覧", "詳細", "スキーマ"]


def test_json_schema_agrees_with_validate():
    import copy

    import pytest

    jsonschema = pytest.importorskip("jsonschema")
    strict = jsonschema.Draft7Validator(bs.to_json_schema(SCHEMA, strict=True))
    loose = jsonschema.Draft7Validator(bs.to_json_schema(SCHEMA, strict=False))
    md = {**GOOD, "instrument": {"slit": [{"name": "4Dslit"}]}}
    assert not list(strict.iter_errors(md)) and not list(loose.iter_errors(md))
    broken = {
        "enum": lambda m: m["data_info"].__setitem__("access_rights", "public"),
        "type": lambda m: m["facility"]["ring"].__setitem__("energy", "8 GeV"),
        "date": lambda m: m["data_info"]["date"].__setitem__("create_time", "2016-06-24 05:4:00"),
        "unknown": lambda m: m["data_info"].__setitem__("facilty", 1),
        "required": lambda m: m["data_info"]["identifier"].pop("pid"),
        "required in array": lambda m: m["instrument"]["slit"][0].pop("name"),
        "array": lambda m: m.__setitem__("sample", {"chemical_formula": "Ag2O"}),
    }
    for name, change in broken.items():
        m = copy.deepcopy(md)
        change(m)
        assert list(strict.iter_errors(m)), name
        assert [p for p in bs.validate(m, SCHEMA) if p["kind"] != "local"], name
    m = copy.deepcopy(md)
    m["local"]["free"] = {"x": [1]}
    assert not list(strict.iter_errors(m))


def test_export_jsonschema_command(tmp_path):
    import json

    assert bs.main(["export-jsonschema", "-o", str(tmp_path / "s.json")]) == 0
    js = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert js["$schema"].startswith("http://json-schema.org/draft-07")
    assert js["properties"]["data_info"]["required"]
    assert "local" in js["properties"]
    assert js["title"].startswith("Metadata schema (")
    rights = js["properties"]["data_info"]["properties"]["access_rights"]
    assert rights["title"] == "アクセス権限"                  # the hover heading in editors
    assert rights["description"] == "access rights (required · keyword)"


def test_bundled_schema_loads():
    schema = bs.load_schema()
    assert "data_info.identifier.pid" in schema["items"]
    assert schema["items"]["instrument.xafs.I2.element[].amp_gain"]["type"] == "double"
