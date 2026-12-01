"""Tests for _compat.py, the layer that hides differences between elabapi_python versions.

They do not connect to eLabFTW.

They use dir() to check that the installed elabapi_python has every API class and method the toolkit uses.
If these fail after upgrading elabapi_python, add the new name to _compat.ALIASES (class names)
or to the candidates passed to _compat.call(...) at the call site (method names).
"""
from __future__ import annotations

import re
import types
from pathlib import Path

import pytest

import elabftw_toolkit
from elabftw_toolkit import _compat

SRC = Path(elabftw_toolkit.__file__).parent


def test_installed_sdk_has_everything_toolkit_uses():
    assert _compat.check_sdk() == [], f"elabapi_python {_compat.sdk_version()} に無いもの"


def test_every_api_class_named_in_source_is_resolvable():
    names = set()
    for f in SRC.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        names |= set(re.findall(r'_compat\.api_class\("(\w+)"\)', text))
        names |= set(re.findall(r'_api_class\(\s*"(\w+)"', text))
        if f.name != "_compat.py":
            assert not re.search(r"elabapi_python\.\w+Api\(", text), f"{f.name}: _compat.api_class を通してください"
    assert {"ItemsApi", "ExperimentStatusApi", "ResourceCategoriesApi"} <= names
    for n in names:
        assert _compat.api_class(n) is not None
        base = _compat._names(n)[0]
        assert base in _compat.REQUIRED or n in ("TeamgroupsApi",), f"{n} を REQUIRED に足してください"


def test_every_sdk_method_called_in_source_is_listed_in_required():
    required = {m for ms in _compat.REQUIRED.values() for m in ms if isinstance(m, str)}
    required |= {a for ms in _compat.REQUIRED.values() for m in ms if isinstance(m, tuple) for a in m}
    called = set()
    for f in SRC.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        called |= set(re.findall(r"\b(?:\w*_api|_api|api|templatesApi)\.([a-z_]+)\(", text))
    called -= {"configuration"}
    assert called <= required, f"REQUIRED に無い SDK のメソッド: {sorted(called - required)}"


def test_aliases_find_old_names():
    old = types.SimpleNamespace(
        ExperimentsCategoriesApi=type("ExperimentsCategoriesApi", (), {"read_team_experiments_categories": 1}),
        ResourcesStatusApi=type("ResourcesStatusApi", (), {"read_team_items_status": 1}),
    )
    assert _compat.api_class("ExperimentCategoriesApi", old).__name__ == "ExperimentsCategoriesApi"
    assert _compat.api_class("ResourceStatusApi", old).__name__ == "ResourcesStatusApi"
    with pytest.raises(AttributeError, match="ALIASES"):
        _compat.api_class("ItemsApi", old)


def test_check_sdk_reports_missing_classes_and_methods():
    fake = types.SimpleNamespace(
        ItemsApi=type("ItemsApi", (), {"read_items": 1}),
        LinksToItemsApi=type("LinksToItemsApi", (), {"delete_entitiy_items_link": 1}),  # the old spelling is accepted too
    )
    required = {"ItemsApi": ["read_items", "get_item"], "LinksToItemsApi": [("delete_entity_items_link",
                                                                              "delete_entitiy_items_link")],
                "TagsApi": ["post_tag"]}
    assert _compat.check_sdk(fake, required) == ["ItemsApi.get_item", "TagsApi"]


def test_method_and_call():
    obj = types.SimpleNamespace(new_name=lambda **kw: ("new", kw))
    assert _compat.call(obj, "old_name", "new_name", a=1) == ("new", {"a": 1})
    with pytest.raises(AttributeError, match="old_name"):
        _compat.method(obj, "old_name")


def test_status_and_category_clients_use_6x_names():
    elab = elabftw_toolkit.client("team", "https://eln.example.org/api/v2", api_key="k")
    elab._team_id = 1
    assert type(elab.items.statuses._api).__name__ in ("ResourceStatusApi", "ResourcesStatusApi")
    assert type(elab.experiments.statuses._api).__name__ in ("ExperimentStatusApi", "ExperimentsStatusApi")
    assert type(elab.items.categories._api).__name__ in ("ResourceCategoriesApi", "ResourcesCategoriesApi")
    assert elab.check_sdk() == []
