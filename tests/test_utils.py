"""Tests for pure functions and for code paths with the API mocked.

They do not connect to eLabFTW.

    pytest tests/test_utils.py
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from unittest import mock

import pytest

from elabftw_toolkit import common, metadata_utils, permissions, search, tags
from elabftw_toolkit.experiments import _Experiments
from elabftw_toolkit.items import _Items

# -- sanitize_filename / export file names

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("plain", "plain"),
        ('a\\b/c:d*e?f"g<h>i|j', "a_b_c_d_e_f_g_h_i_j"),
        ("  spaced  ", "spaced"),
        ("1.5mm", "1.5mm"),
        (123, "123"),
    ],
)
def test_sanitize_filename(text, expected):
    assert common.sanitize_filename(text) == expected


def _fake_response(data: bytes = b"x"):
    response = mock.Mock()
    response.data = data
    return response


def test_experiment_download_keeps_dot_in_title(tmp_path):
    service = _Experiments(api_client=None)
    service.experiments_api = mock.Mock()
    service.experiments_api.get_experiment.return_value = _fake_response(b"data")

    saved = service.download(12, "Ag 1.5mm / 300K", tmp_path, formats=("json", "PDF"))

    assert set(saved) == {"json", "pdf"}
    for fmt, path in saved.items():
        assert path.parent == tmp_path
        assert path.name.startswith("12_Ag 1.5mm _ 300K_")
        assert path.name.endswith(f"_export.{fmt}")
        assert path.read_bytes() == b"data"


def test_item_download_keeps_dot_in_title(tmp_path):
    service = _Items(api_client=None, team_id=1)
    with mock.patch(
        "elabftw_toolkit.items._download_item_export", return_value=b"data"
    ):
        saved = service.download(5, "v1.2", tmp_path, formats=("json",))

    path = saved["json"]
    assert path.name.startswith("5_v1.2_")
    assert path.name.endswith("_export.json")


# -- metadata

def test_normalize_metadata_for_elabftw():
    src = {"elabftw": None, "extra_fields": None, "other": 1}
    out = metadata_utils.normalize_metadata_for_elabftw(src)
    assert out == {"extra_fields": {}, "other": 1}
    # the original dict is not modified
    assert src == {"elabftw": None, "extra_fields": None, "other": 1}


def test_normalize_metadata_keeps_values():
    src = {"elabftw": {"display_main_text": False}, "extra_fields": {"a": {"value": "1"}}}
    assert metadata_utils.normalize_metadata_for_elabftw(src) == src


def test_deep_merge():
    base = {"a": 1, "nested": {"x": 1, "y": {"k": "old"}}, "list": [1, 2]}
    update = {"b": 2, "nested": {"y": {"k": "new"}, "z": 3}, "list": [3]}
    merged = metadata_utils.deep_merge(base, update)
    assert merged == {
        "a": 1,
        "b": 2,
        "nested": {"x": 1, "y": {"k": "new"}, "z": 3},
        "list": [3],
    }
    # the input is not modified (deepcopy)
    assert base["nested"]["y"]["k"] == "old"
    merged["list"].append(4)
    assert update["list"] == [3]


# -- tags

@pytest.mark.parametrize("normalize", [tags._normalize_tags, search._normalize_tags])
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("XAFS", ["XAFS"]),
        ("  ", None),
        ([" a ", "b", "a", "", "b "], ["a", "b"]),
        ([], None),
        (("x", 1), ["x", "1"]),
    ],
)
def test_normalize_tags(normalize, value, expected):
    assert normalize(value) == expected


# -- permissions

@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (permissions.BasePermission.TEAM, 30),
        (20, 20),
        (10, 10),
        ("owner_admin", 20),
        ("Owner-Admin", 20),
        ("team", 30),
    ],
)
def test_normalize_base_permission(value, expected, monkeypatch):
    monkeypatch.delenv(permissions.ALLOW_BROAD_PERMISSIONS_ENV, raising=False)
    assert permissions._normalize_base_permission(value) == expected


@pytest.mark.parametrize("value", [99, "nobody"])
def test_normalize_base_permission_unknown(value):
    with pytest.raises(ValueError):
        permissions._normalize_base_permission(value)


@pytest.mark.parametrize("value", [40, 50, permissions.BasePermission.PUBLIC])
def test_broad_permission_needs_env(value, monkeypatch):
    monkeypatch.delenv(permissions.ALLOW_BROAD_PERMISSIONS_ENV, raising=False)
    with pytest.raises(ValueError):
        permissions._normalize_base_permission(value)

    monkeypatch.setenv(permissions.ALLOW_BROAD_PERMISSIONS_ENV, "1")
    assert permissions._normalize_base_permission(value) == int(value)


# -- Internal functions in common

@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("experiment", "experiments"),
        (" Experiments ", "experiments"),
        ("item", "items"),
        ("ITEMS", "items"),
    ],
)
def test_normalize_entity_type(value, expected):
    assert common._normalize_entity_type(value) == expected


def test_normalize_entity_type_rejects_unknown():
    with pytest.raises(ValueError):
        common._normalize_entity_type("resources")


def test_to_dict():
    class Model:
        def to_dict(self):
            return {"id": 1}

    class Plain:
        def __init__(self):
            self.a = 1

    src = {"k": "v"}
    assert common._to_dict(None) == {}
    assert common._to_dict(src) == src and common._to_dict(src) is not src
    assert common._to_dict(Model()) == {"id": 1}
    assert common._to_dict(Plain()) == {"a": 1}
    assert common._to_dict(5) == {"value": 5}


def test_has_meaningful_metadata():
    assert not common._has_meaningful_metadata({})
    assert not common._has_meaningful_metadata({"a": None, "b": {}, "c": [], "d": ""})
    assert common._has_meaningful_metadata({"a": 0})
    assert common._has_meaningful_metadata({"a": {"x": 1}})


# -- lock / unlock (in eLabFTW 6.x the lock action toggles)

def _experiments_with_state(locked: bool) -> _Experiments:
    service = _Experiments(api_client=None)
    service.experiments_api = mock.Mock()
    service.experiments_api.get_experiment.return_value = mock.Mock(locked=locked)
    return service


def _items_with_state(locked: bool) -> _Items:
    service = _Items(api_client=None, team_id=1)
    service.items_api = mock.Mock()
    service.items_api.get_item.return_value = mock.Mock(locked=locked)
    return service


def _sent_actions(api_mock, method: str) -> list[str]:
    return [c.args[0]["action"] for c in getattr(api_mock, method).call_args_list]


@pytest.mark.parametrize(
    ("op", "force", "locked", "expected"),
    [
        ("lock", True, False, ["forcelock"]),
        ("lock", True, True, ["forcelock"]),
        ("lock", False, False, ["lock"]),
        ("lock", False, True, []),
        ("unlock", True, True, ["forceunlock"]),
        ("unlock", True, False, ["forceunlock"]),
        ("unlock", False, True, ["lock"]),
        ("unlock", False, False, []),
    ],
)
def test_lock_action_selection(op, force, locked, expected):
    exp = _experiments_with_state(locked)
    getattr(exp, op)(7, force=force)
    assert _sent_actions(exp.experiments_api, "patch_experiment") == expected

    item = _items_with_state(locked)
    getattr(item, op)(7, force=force)
    assert _sent_actions(item.items_api, "patch_item") == expected


def test_is_locked():
    assert _experiments_with_state(True).is_locked(1) is True
    assert _items_with_state(False).is_locked(1) is False


# -- Importable without IPython / Pillow

def test_import_without_ipython_and_pillow(monkeypatch):
    class _Block:
        def find_spec(self, name, path=None, target=None):
            if name.split(".")[0] in ("IPython", "PIL"):
                raise ImportError(f"blocked: {name}")
            return

    for name in list(sys.modules):
        if name.split(".")[0] in ("elabftw_toolkit", "IPython", "PIL"):
            monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "meta_path", [_Block(), *sys.meta_path])

    pkg = importlib.import_module("elabftw_toolkit")
    for path in Path(pkg.__file__).parent.glob("*.py"):
        importlib.import_module(f"elabftw_toolkit.{path.stem}")

    images = sys.modules["elabftw_toolkit.images"]
    assert images.Image is None
    with pytest.raises(ImportError):
        images._calculate_display_size("dummy.png")


# -- Paging through listings

class _Row:
    def __init__(self, row_id):
        self.id = row_id


def _fake_reader(total: int, *, cap: int | None = None, ignore_offset: bool = False):
    """Stand-in for a listing API with total entries in descending id order. cap is the per-response limit."""
    rows = [_Row(i) for i in range(total, 0, -1)]
    calls = []

    def read(limit=None, offset=0, **kwargs):
        calls.append({"limit": limit, "offset": offset, **kwargs})
        size = limit if cap is None else min(limit, cap)
        start = 0 if ignore_offset else offset
        return rows[start:start + size]

    read.calls = calls
    return read


def test_read_all_pages_returns_everything():
    read = _fake_reader(1234)
    rows = common._read_all_pages(read, page_size=500)
    assert [r.id for r in rows] == list(range(1234, 0, -1))
    assert read.calls[0]["order"] == "id" and read.calls[0]["sort"] == "desc"
    assert [c["offset"] for c in read.calls] == [0, 500, 1000, 1234]


def test_read_all_pages_with_server_cap():
    # fetches everything even if the server returns at most 100 per response
    read = _fake_reader(250, cap=100)
    assert len(common._read_all_pages(read, page_size=500)) == 250


def test_read_all_pages_limit_offset_and_kwargs():
    read = _fake_reader(50)
    rows = common._read_all_pages(read, limit=7, offset=10, page_size=5, q="x")
    assert [r.id for r in rows] == list(range(40, 33, -1))
    assert all(c["q"] == "x" for c in read.calls)
    assert common._read_all_pages(read, limit=0) == []


def test_read_all_pages_stops_when_offset_ignored():
    read = _fake_reader(30, ignore_offset=True)
    rows = common._read_all_pages(read, page_size=10)
    assert len(rows) == 10
    assert len(read.calls) == 2


def test_experiments_list_uses_paging_and_latest_id():
    service = _Experiments(api_client=None)
    service.experiments_api = mock.Mock()

    def fake_model(i, date):
        m = mock.Mock()
        m.to_dict.return_value = {"id": i, "title": f"t{i}", "_date": date}
        m.id = i
        return m

    models = [fake_model(i, "2026-01-02" if i in (3, 9) else "2026-01-01") for i in range(12, 0, -1)]

    def read(limit=None, offset=0, **kwargs):
        return models[offset:offset + limit]

    service.experiments_api.read_experiments.side_effect = read
    df = service.list()
    assert len(df) == 12
    # on equal dates, the larger id wins
    assert service.latest_id() == 9
    assert len(service.list(limit=5)) == 5


def test_find_item_by_title_falls_back_when_q_fails():
    from elabapi_python.rest import ApiException

    title = "ZrO2(YSZ)_1"
    rows = [mock.Mock(id=i, title=f"t{i}", category=1, category_title="c") for i in range(5, 0, -1)]
    rows.insert(2, mock.Mock(id=9, title=title, category=1, category_title="c"))

    def read_items(limit=None, offset=0, q=None, **kwargs):
        if q is not None:
            raise ApiException(status=400, reason="extended search syntax error")
        return rows[offset:offset + limit]

    api = mock.Mock()
    api.read_items.side_effect = read_items
    with mock.patch("elabftw_toolkit.common.elabapi_python.ItemsApi", return_value=api):
        assert common.find_item_by_title(title, api_client=None).id == 9
        with pytest.raises(ValueError):
            common.find_item_by_title("nothing", api_client=None)


# -- Detecting "link already exists" errors

def _api_exc(status, body=None, reason="Bad Request"):
    from elabapi_python.rest import ApiException

    exc = ApiException(status=status, reason=reason)
    exc.body = body
    return exc


def _wrapped(exc):
    # links.py wraps ApiException in RuntimeError
    try:
        raise RuntimeError(
            f"Failed to add item link: items/1 -> items/2. status={exc.status}, "
            f"reason={exc.reason}, body={exc.body}"
        ) from exc
    except RuntimeError as wrapped:
        return wrapped


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (_api_exc(409, None, "Conflict"), True),
        (_api_exc(400, b'{"message":"This link already exists"}'), True),
        (_api_exc(400, "SQLSTATE[23000]: 1062 Duplicate entry '1-2' for key 'unique_link'"), True),
        (_api_exc(500, "Integrity constraint violation: 1062 Duplicate entry"), True),
        # a 400 alone does not count as an existing link
        (_api_exc(400, None), False),
        (_api_exc(400, '{"message":"Invalid update target."}'), False),
        # a missing target or a foreign key violation is a real failure
        (_api_exc(400, "Integrity constraint violation: a foreign key constraint fails"), False),
        (_api_exc(404, '{"message":"Nothing to show with this id"}', "Not Found"), False),
        (_api_exc(403, '{"message":"Permission denied"}', "Forbidden"), False),
        (ValueError("something else"), False),
        (RuntimeError("link already exists"), True),
    ],
)
def test_is_existing_link_error(exc, expected):
    assert common._is_existing_link_error(exc) is expected
    if hasattr(exc, "status"):
        assert common._is_existing_link_error(_wrapped(exc)) is expected


def test_experiments_list_category_filter_and_duplicate_title():
    service = _Experiments(api_client=None)
    service.experiments_api = mock.Mock()

    def model(i, cat):
        m = mock.Mock()
        m.id = i
        m.to_dict.return_value = {
            "id": i, "title": f"t{i}", "_date": "2026-01-01",
            "category": cat, "category_title": f"c{cat}",
        }
        return m

    models = [model(i, 1 if i % 2 else 2) for i in range(6, 0, -1)]

    def read(limit=None, offset=0, category=None, **kwargs):
        rows = [m for m in models if category is None or m.to_dict()["category"] == category]
        return rows[offset:offset + limit]

    service.experiments_api.read_experiments.side_effect = read
    assert service.list(category_id=1).id.tolist() == [5, 3, 1]
    assert service.list(category_title="c2").id.tolist() == [6, 4, 2]
    assert service.latest_id(category_id=1) == 5

    with pytest.raises(ValueError, match="already exists"):
        service.init(title="t3", category_id=1, fail_if_title_exists_in_category=True)
    service.experiments_api.post_experiment_with_http_info.assert_not_called()
