"""Tests for schema.py (schema validation).

They do not connect to eLabFTW.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from elabftw_toolkit.schema import (
    ERROR,
    WARNING,
    Schema,
    SchemaError,
    ValidationResult,
    severity_of,
)

# Same shape as BENTEN's eln_schema.json (contents are test data)
BENTEN_LIKE = {
    "source": "test.xlsx",
    "categories": {
        "原料": {
            "sheet": "原料", "category": "標準試料・原料", "kind": "items",
            "fields": {
                "name": {"name": "name", "required": "required", "type": "text", "unit": "", "enum": "",
                         "rules": "", "severity": "誤り"},
                "cas_number": {"name": "cas_number", "required": "optional", "type": "text", "enum": "",
                               "rules": "no_placeholder; cas", "severity": "誤り"},
                "weight": {"name": "weight", "required": "optional", "type": "number", "unit": "g",
                           "enum": "", "rules": "range:0-100", "severity": "誤り"},
                "storage": {"name": "storage", "required": "optional", "type": "text",
                            "enum": "冷蔵庫|薬品庫", "rules": "", "severity": "注意"},
                "qid": {"name": "qid", "required": "optional", "type": "text", "enum": "",
                        "rules": r"regex:^Q\d+$", "severity": "誤り"},
                "element": {"name": "element", "required": "required", "type": "link", "enum": "Element",
                            "rules": "", "severity": "誤り"},
                "supplier": {"name": "supplier", "required": "optional", "type": "text",
                             "enum": "vocab:suppliers", "rules": "", "severity": "注意"},
                "uri": {"name": "uri", "required": "optional", "type": "url", "enum": "",
                        "rules": "pair:qid", "severity": "注意"},
                "made_at": {"name": "made_at", "required": "automatic", "type": "date", "rules": "date"},
            },
        },
        "測定": {"sheet": "測定", "category": "標準試料・測定", "kind": "experiments",
                 "fields": {"edge": {"required": "required", "type": "text"}}},
    },
}

OK_VALUES = {"name": "Zinc oxide", "element": "12", "weight": "3.5", "storage": "冷蔵庫"}


def test_load_benten_form_and_field_specs():
    s = Schema.from_dict(BENTEN_LIKE)
    assert list(s.categories) == ["原料", "測定"]
    cat = s.category("標準試料・原料")  # can also be looked up by the ELN category name
    assert cat is s.category("原料") and cat.kind == "items"
    f = cat.fields
    assert f["name"].required and f["name"].severity == ERROR
    assert f["storage"].enum == ["冷蔵庫", "薬品庫"] and f["storage"].severity == WARNING
    assert f["element"].type == "items" and f["element"].target_category == "Element"
    assert f["supplier"].enum_ref == "vocab:suppliers" and not f["supplier"].enum
    assert f["made_at"].automatic and not f["made_at"].required
    assert f["cas_number"].rules == ["no_placeholder", "cas"]
    with pytest.raises(KeyError, match="Category not in the schema"):
        s.category("無い")
    with pytest.raises(ValueError, match="Specify a category"):
        s.category()


def test_validate_ok_and_unknown_rule_is_warning():
    s = Schema.from_dict(BENTEN_LIKE)
    r = s.validate({**OK_VALUES, "cas_number": "1314-13-2"}, "原料")
    assert r.ok
    assert [(i.field, i.severity) for i in r] == [("cas_number", WARNING)]   # cas is not registered
    assert "unregistered rule cas" in r[0].message


def test_required_type_enum_range_regex():
    s = Schema.from_dict(BENTEN_LIKE)
    r = s.validate({"element": "Zn", "weight": "200", "storage": "棚", "qid": "12", "name": " "}, "原料")
    got = {(i.field, i.kind, i.severity) for i in r}
    assert ("name", "必須", ERROR) in got
    assert ("element", "型", ERROR) in got          # a link must be a numeric ID
    assert ("weight", "range", ERROR) in got
    assert ("storage", "列挙", WARNING) in got      # enum issues use the field's severity
    assert ("qid", "regex", ERROR) in got
    assert ("uri", "pair", WARNING) in got          # qid is set but uri is missing (a rule that runs even on empty values)
    assert not r.ok and len(r.errors) == 4 and len(r.warnings) == 2
    r2 = s.validate({"weight": "abc"}, "原料")
    assert any(i.field == "weight" and i.kind == "型" for i in r2)


def test_placeholder_rule_and_other_rules_skip_placeholder():
    s = Schema.from_dict(BENTEN_LIKE)
    calls = []
    s.register_rule("cas", lambda v, arg, ctx: calls.append(v))
    r = s.validate({**OK_VALUES, "cas_number": "---"}, "原料")
    assert [i.kind for i in r] == ["no_placeholder"]
    assert calls == []  # placeholders for blank values are not passed to custom rules


def test_custom_rule_with_message_tuple_and_context():
    s = Schema.from_dict(BENTEN_LIKE)

    @s.rule("cas")
    def cas(value, arg, ctx):
        assert ctx.value_of("name") == "Zinc oxide"
        if not re.fullmatch(r"\d{2,7}-\d{2}-\d", value):
            return "CAS 番号の形でない"
        if value.endswith("-0"):
            return ("注意", "チェックディジットが怪しい")
        return None

    r = s.validate({**OK_VALUES, "cas_number": "abc"}, "原料")
    assert [(i.kind, i.severity, i.message) for i in r] == [("cas", ERROR, "CAS 番号の形でない")]
    r = s.validate({**OK_VALUES, "cas_number": "1314-13-0"}, "原料")
    assert [(i.severity, i.message) for i in r] == [(WARNING, "チェックディジットが怪しい")]


def test_enum_ref_resolver():
    s = Schema.from_dict(BENTEN_LIKE)
    s.register_enum("vocab:suppliers", lambda ref: {"Wako", "Aldrich"})
    assert s.validate({**OK_VALUES, "supplier": "Wako"}, "原料").ok
    r = s.validate({**OK_VALUES, "supplier": "誰か"}, "原料")
    assert [(i.field, i.severity) for i in r] == [("supplier", WARNING)]


def test_link_target_category_with_resolve():
    s = Schema.from_dict(BENTEN_LIKE)
    targets = {12: {"id": 12, "category_title": "Element"}, 13: {"id": 13, "category_title": "原料"}}
    assert s.validate(OK_VALUES, "原料", resolve=targets.get).ok           # resolve(id)
    r = s.validate({**OK_VALUES, "element": "13"}, "原料", resolve=lambda i, kind: targets.get(i))
    assert [i.kind for i in r] == ["リンク先"] and "Element" in r[0].message
    r = s.validate({**OK_VALUES, "element": "99"}, "原料", resolve=targets.get)
    assert "does not exist" in r[0].message


def test_definitions_mode_checks_eln_type_unit_and_extra_fields():
    s = Schema.from_dict(BENTEN_LIKE)
    defs = {
        "name": {"type": "text", "value": "Zinc oxide"},
        "element": {"type": "items", "value": "12"},
        "weight": {"type": "text", "value": "3", "unit": ""},   # ELN type differs
        "storage": {"type": "select", "value": "冷蔵庫"},         # differs from the type (text)
        "something": {"type": "text", "value": "x"},             # not in the schema
    }
    r = s.validate(defs, "原料")
    got = {(i.field, i.kind, i.severity) for i in r}
    assert ("weight", "定義", ERROR) in got
    assert ("storage", "定義", ERROR) in got
    assert ("something", "スキーマに無い項目", WARNING) in got
    assert ("cas_number", "定義", WARNING) in got   # not defined in the entry (optional field)
    defs["weight"] = {"type": "number", "value": "3", "unit": "kg"}
    assert ("weight", "定義", ERROR) in {(i.field, i.kind, i.severity) for i in s.validate(defs, "原料")}


def test_partial_only_checks_given_fields():
    s = Schema.from_dict(BENTEN_LIKE)
    assert s.validate({"weight": "5"}, "原料", partial=True).ok
    r = s.validate({"weight": "500"}, "原料", partial=True)
    assert [i.field for i in r] == ["weight"]


def test_simple_form_min_max_pattern_list_enum_and_types():
    s = Schema.from_dict({"fields": {
        "pct": {"type": "number", "min": 0, "max": 100, "required": True},
        "code": {"type": "text", "pattern": "^[A-Z]{3}$"},
        "modes": {"type": "select", "enum": ["a", "b"]},
        "when": {"type": "datetime-local"},
        "mail": {"type": "email"},
        "exp": {"type": "experiments"},
        "ok": {"type": "checkbox"},
    }})
    assert s.validate({"pct": 50, "code": "ABC", "modes": ["a", "b"], "when": "2026-01-02T03:04",
                       "mail": "a@b.jp", "exp": 3, "ok": "on"}).ok
    r = s.validate({"pct": -1, "code": "abc", "modes": ["a", "c"], "when": "2026-01-02",
                    "mail": "x", "exp": "E3", "ok": "yes"})
    assert {i.field for i in r.errors} == {"pct", "code", "modes", "when", "mail", "exp", "ok"}


def test_builtin_date_doi_rules():
    s = Schema.from_dict({"fields": {
        "d": {"type": "date", "rules": "date:2000-01-01~today"},
        "doi": {"type": "url", "rules": ["doi"]},
    }})
    assert s.validate({"d": "2020-02-29", "doi": "https://doi.org/10.1234/abc"}).ok
    r = s.validate({"d": "1999-12-31", "doi": "https://example.org/x"})
    assert {i.field for i in r} == {"d", "doi"}
    assert any(i.field == "d" for i in s.validate({"d": "2021-02-30"}))


def test_result_helpers_and_schema_error():
    s = Schema.from_dict(BENTEN_LIKE)
    r = s.validate({"element": "x"}, "原料", entry="items/5")
    assert isinstance(r, ValidationResult)
    df = r.to_frame()
    assert list(df.columns)[:3] == ["entry", "category", "field"] and (df["entry"] == "items/5").all()
    assert "[error] items/5 name" in str(r)
    with pytest.raises(SchemaError) as exc:
        r.raise_for_errors()
    assert exc.value.issues is r and "nothing was written" in str(exc.value)
    assert str(ValidationResult()) == "no problems"


def test_severity_of():
    assert severity_of("誤り") == ERROR and severity_of("注意") == WARNING and severity_of("") == ERROR
    with pytest.raises(ValueError):
        severity_of("たぶん")


def test_validate_entry_dict_uses_category_title():
    s = Schema.from_dict(BENTEN_LIKE)
    entry = {"id": 7, "category_title": "標準試料・測定",
             "metadata": json.dumps({"extra_fields": {"edge": {"type": "text", "value": ""}}})}
    r = s.validate_entry(entry, kind="experiments")
    assert [(i.entry, i.field, i.kind) for i in r] == [("experiments/7", "edge", "必須")]


def test_load_json_and_excel(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    p = tmp_path / "s.json"
    p.write_text(json.dumps(BENTEN_LIKE, ensure_ascii=False), encoding="utf-8")
    assert Schema.load(p).category("原料").fields["weight"].unit == "g"

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "category"
    ws.append(["シート", "ELN のカテゴリ", "種類"])
    ws.append(["原料", "標準試料・原料", "items"])
    ws2 = wb.create_sheet("原料")
    ws2.append(["項目名", "必須", "型", "単位", "列挙", "確かめ", "重さ", "メモ（決め方）"])
    ws2.append(["name", "required", "text", None, None, None, "誤り", "メモ"])
    ws2.append(["weight", "optional", "number", "g", None, "range:0-100", None, None])
    ws2.append(["element", "required", "link", None, "Element", None, None, None])
    x = tmp_path / "s.xlsx"
    wb.save(x)
    s = Schema.load(x)
    cat = s.category("標準試料・原料")
    assert set(cat.fields) == {"name", "weight", "element"}
    assert cat.fields["element"].target_category == "Element"
    r = s.validate({"name": "a", "element": "1", "weight": "101"}, "原料")
    assert [(i.field, i.kind) for i in r] == [("weight", "range")]

    # an Excel file with no category sheet (English column names) uses the first sheet as one category
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "sample"
    ws.append(["name", "required", "type", "enum"])
    ws.append(["form", "yes", "select", "powder|pellet"])
    x2 = tmp_path / "s2.xlsx"
    wb.save(x2)
    s2 = Schema.load(x2)
    assert s2.validate({"form": "powder"}).ok
    assert not s2.validate({"form": ""}).ok

def test_example_excel_schema():
    pytest.importorskip("openpyxl")
    path = Path(__file__).resolve().parents[1] / "examples" / "eln_schema_example.xlsx"
    s = Schema.load(path)
    assert set(s.categories) == {"試料", "測定"}
    assert s.category("計測").fields["sample"].target_category == "試料"
    assert s.validate({"sample_name": "ZnO", "purity": "99.9", "form": "粉末"}, "試料").ok
    r = s.validate({"sample_name": "ZnO", "purity": "120", "form": "粉末", "storage": "棚"}, "試料")
    assert [(i.field, i.severity) for i in r] == [("purity", "error"), ("storage", "warning")]


def test_example_xafs_excel_schema():
    pytest.importorskip("openpyxl")
    path = Path(__file__).resolve().parents[1] / "examples" / "eln_schema_xafs_example.xlsx"
    s = Schema.load(path)
    assert set(s.categories) == {"原料", "測定試料", "測定"}
    assert s.category("原料").kind == "items"
    assert s.category("測定").kind == "experiments"
    assert s.category("測定試料").fields["master_sample"].target_category == "試料・原料"
    assert s.validate({
        "name": "Zinc oxide", "name_ja": "酸化亜鉛",
        "chemical_formula": "ZnO", "element": "1", "supplier": "KOJUNDO",
    }, "原料").ok
    r = s.validate({"master_sample": "5", "target_absorption_edge": "10"}, "測定試料")
    assert r.ok
    r2 = s.validate({
        "measurement_method": "XAFS", "beamline": "1",
        "measurement_datetime": "2019-01-30 16:10:00", "sample": "5",
        "absorption_edge": "10", "detection_mode": "transmission",
        "monochromator_plane": "Si(111)", "dwell_time": "50",
        "measurement_filename": "Zn-K_ZnO.dat", "license": "CC BY 4.0",
    }, "測定")
    assert r2.ok
