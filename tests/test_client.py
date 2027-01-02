"""Tests for the convenience features of client and entry.

They do not connect to eLabFTW; the API is replaced with mocks.

    pytest tests/test_client.py
"""
from __future__ import annotations

import ast
import json
import logging
import ssl
import sys
from pathlib import Path
from unittest import mock

import pytest
import requests

import elabftw_toolkit
from elabftw_toolkit import _http
from elabftw_toolkit.fields import (
    ExtraFields,
    extra_field_units,
    extra_fields,
    metadata_of,
)

client_module = sys.modules["elabftw_toolkit.client"]

KEY = "secret-key-value"


@pytest.fixture
def no_env(monkeypatch):
    for name in ("ELABFTW_HOST_URL", "ELABFTW_API_KEY", "ELABFTW_KEY_FILE", "ELABFTW_VERIFY_SSL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def make_client():
    return elabftw_toolkit.client("team", "https://eln.example.org/api/v2", api_key=KEY)


# -- Host URL and API key

@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("https://eln.example.org", "https://eln.example.org/api/v2"),
        ("https://eln.example.org/", "https://eln.example.org/api/v2"),
        ("https://eln.example.org/api/v2/", "https://eln.example.org/api/v2"),
        (" https://eln.example.org/elab/api/v2 ", "https://eln.example.org/elab/api/v2"),
    ],
)
def test_normalize_host_url(given, expected):
    assert client_module._normalize_host_url(given) == expected


def test_client_reads_host_and_key_from_env(no_env):
    no_env.setenv("ELABFTW_HOST_URL", "https://eln.example.org")
    no_env.setenv("ELABFTW_API_KEY", f" {KEY}\n")
    elab = elabftw_toolkit.client("team")
    assert elab.host_url == "https://eln.example.org/api/v2"
    assert elab.api_key == KEY


def test_client_reads_key_file_from_env(no_env, tmp_path):
    key_file = tmp_path / "key.txt"
    key_file.write_text(KEY + "\n", encoding="utf-8")
    no_env.setenv("ELABFTW_HOST_URL", "https://eln.example.org")
    no_env.setenv("ELABFTW_KEY_FILE", str(key_file))
    assert elabftw_toolkit.client("team").api_key == KEY


def test_key_file_argument_wins_over_env(no_env, tmp_path):
    key_file = tmp_path / "key.txt"
    key_file.write_text("from-file", encoding="utf-8")
    no_env.setenv("ELABFTW_API_KEY", "from-env")
    elab = elabftw_toolkit.client("team", "https://eln.example.org", key_file=key_file)
    assert elab.api_key == "from-file"


def test_missing_key_file_reports_path_only(no_env, tmp_path):
    with pytest.raises(FileNotFoundError, match=r"key\.txt"):
        elabftw_toolkit.client("team", "https://eln.example.org", key_file=tmp_path / "key.txt")


def test_missing_host_and_key_mention_env_names(no_env):
    with pytest.raises(ValueError, match="ELABFTW_HOST_URL"):
        elabftw_toolkit.client("team")
    with pytest.raises(ValueError, match="ELABFTW_API_KEY"):
        elabftw_toolkit.client("team", "https://eln.example.org")


# -- _http: GET is retried

def _response(status: int, data=None):
    response = mock.Mock()
    response.status_code = status
    response.json.return_value = data
    response.content = b"" if data is None else json.dumps(data).encode()
    response.text = ""
    return response


def test_get_retries_on_503_then_succeeds():
    responses = [_response(503), _response(200, {"ok": 1})]
    with mock.patch.object(_http.requests, "request", side_effect=responses) as req, \
            mock.patch.object(_http.time, "sleep") as sleep:
        assert _http.get("https://x/api/v2/items").status_code == 200
    assert req.call_count == 2
    sleep.assert_called_once()


def test_patch_is_not_retried():
    with mock.patch.object(_http.requests, "request", return_value=_response(503)) as req, \
            mock.patch.object(_http.time, "sleep"):
        assert _http.patch("https://x/api/v2/items/1").status_code == 503
    assert req.call_count == 1


def test_api_patch_dumps_metadata_dict_and_raises_with_message():
    elab = make_client()
    with mock.patch.object(_http, "patch", return_value=_response(200, {"id": 1})) as patch:
        elab.items.entry(1).patch(metadata={"a": "日本"}, title="t")
    sent = patch.call_args.kwargs["json"]
    assert sent == {"metadata": json.dumps({"a": "日本"}, ensure_ascii=False), "title": "t"}
    assert patch.call_args.args[0] == "https://eln.example.org/api/v2/items/1"

    bad = _response(400, {"message": "Invalid update target."})
    bad.request.method = "PATCH"
    bad.url = "https://eln.example.org/api/v2/items/1"
    with mock.patch.object(_http, "patch", return_value=bad):
        with pytest.raises(requests.HTTPError, match="Invalid update target"):
            elab.items.entry(1).patch(title="t")


def test_entry_raw_reads_json_and_has_id():
    elab = make_client()
    entry = elab.experiments.entry("7")
    assert entry.id == entry.experiment_id == 7
    assert repr(entry) == "<experiments #7>"
    with mock.patch.object(_http, "get", return_value=_response(200, {"id": 7, "uploads": []})) as get:
        assert entry.raw() == {"id": 7, "uploads": []}
    assert get.call_args.args[0] == "https://eln.example.org/api/v2/experiments/7"
    assert get.call_args.kwargs["headers"]["Authorization"] == KEY


# -- unlocked()

def _entry_with_lock_state(locked: bool):
    entry = make_client().items.entry(5)
    calls = []
    entry.is_locked = lambda: locked
    entry.lock = lambda: calls.append("lock")
    entry.unlock = lambda: calls.append("unlock")
    return entry, calls


def test_unlocked_restores_lock():
    entry, calls = _entry_with_lock_state(True)
    with entry.unlocked() as e:
        assert e is entry
        calls.append("edit")
    assert calls == ["unlock", "edit", "lock"]


def test_unlocked_restores_lock_on_exception():
    entry, calls = _entry_with_lock_state(True)
    with pytest.raises(RuntimeError):
        with entry.unlocked():
            raise RuntimeError("boom")
    assert calls == ["unlock", "lock"]


def test_unlocked_does_nothing_when_not_locked():
    entry, calls = _entry_with_lock_state(False)
    with entry.unlocked():
        calls.append("edit")
    assert calls == ["edit"]


def test_unlocked_relock_true_always_locks():
    entry, calls = _entry_with_lock_state(False)
    with entry.unlocked(relock=True):
        pass
    assert calls == ["lock"]
    entry, calls = _entry_with_lock_state(True)
    with entry.unlocked(relock=False):
        pass
    assert calls == ["unlock"]


# -- fields

METADATA = {
    "extra_fields": {
        "purity": {"type": "text", "value": "99%", "group_id": 1},
        "mass": {"type": "number", "value": "3.2", "unit": "mg"},
        "empty": {"type": "text"},
    },
    "elabftw": {"extra_fields_groups": [{"id": 1, "name": "試料"}]},
    "structured_metadata": {"a": 1},
}


def test_extra_fields_reads_values_and_units():
    service = mock.Mock()
    service.get.return_value = METADATA
    f = ExtraFields(service)
    assert f["purity"] == "99%"
    assert f.get("empty") is None
    assert f.get("nothing", "x") == "x"
    assert "mass" in f and len(f) == 3
    assert f.units == {"mass": "mg"}
    assert dict(f) == {"purity": "99%", "mass": "3.2", "empty": None}
    with pytest.raises(KeyError, match="nothing"):
        f["nothing"]
    service.get.assert_called_once()  # read only once


def test_extra_fields_update_goes_through_metadata_update():
    service = mock.Mock()
    service.update.return_value = {"extra_fields": {"purity": {"value": "99.9%"}}}
    f = ExtraFields(service)
    f.update({"purity": "99.9%"}, mass="4")
    service.update.assert_called_once_with(
        {"extra_fields": {"purity": {"value": "99.9%"}, "mass": {"value": "4"}}},
        overwrite=False,
        strict_extra_fields=True,
    )
    assert f["purity"] == "99.9%"  # uses the metadata returned by the write

    f["purity"] = "1"
    assert service.update.call_args.args[0] == {"extra_fields": {"purity": {"value": "1"}}}


def test_entry_fields_uses_entry_metadata_service():
    entry = make_client().items.entry(5)
    assert isinstance(entry.fields, ExtraFields)
    assert entry.fields._metadata is entry.metadata


def test_fields_helpers_on_entry_dict():
    entry = {"metadata": json.dumps(METADATA)}
    assert metadata_of(entry)["structured_metadata"] == {"a": 1}
    assert metadata_of({"metadata": None}) == {}
    assert extra_fields(entry)["mass"] == "3.2"
    assert extra_field_units(entry) == {"mass": "mg"}
    assert elabftw_toolkit.extra_fields is extra_fields


# -- all()

def _fake_get(listing, full_entries, calls):
    def get(path, **params):
        calls.append(path)
        if path == "/items":
            offset = params.get("offset", 0)
            return listing[offset:offset + params["limit"]]
        return full_entries[int(path.rsplit("/", 1)[1])]
    return get


def test_all_full_uses_cache_and_rereads_only_changed(tmp_path):
    elab = make_client()
    listing = [
        {"id": 2, "modified_at": "t2", "category_title": "A"},
        {"id": 1, "modified_at": "t1", "category_title": "B"},
    ]
    full_entries = {1: {"id": 1, "v": "one"}, 2: {"id": 2, "v": "two"}}
    calls = []
    with mock.patch.object(elab, "get", side_effect=_fake_get(listing, full_entries, calls)):
        out = elab.items.all(full=True, cache_dir=tmp_path)
    assert [e["v"] for e in out] == ["two", "one"]
    assert "/items/1" in calls and "/items/2" in calls
    cache_file = tmp_path / "eln_eln.example.org_items.json"
    assert json.loads(cache_file.read_text(encoding="utf-8"))["1"]["modified_at"] == "t1"

    listing[0] = {"id": 2, "modified_at": "t2b", "category_title": "A"}
    full_entries[2] = {"id": 2, "v": "two-b"}
    calls.clear()
    with mock.patch.object(elab, "get", side_effect=_fake_get(listing, full_entries, calls)):
        out = elab.items.all(full=True, cache_dir=tmp_path)
    assert [e["v"] for e in out] == ["two-b", "one"]
    assert "/items/1" not in calls and "/items/2" in calls

    calls.clear()
    with mock.patch.object(elab, "get", side_effect=_fake_get(listing, full_entries, calls)):
        out = elab.items.all(full=True, cache_dir=tmp_path, category_title="B")
    assert [e["v"] for e in out] == ["one"]
    assert [c for c in calls if c != "/items"] == []
    # cached copies of entries excluded by the filter are kept too
    assert set(json.loads(cache_file.read_text(encoding="utf-8"))) == {"1", "2"}


def test_all_without_full_returns_listing():
    elab = make_client()
    listing = [{"id": 2, "category_title": "A"}, {"id": 1, "category_title": "B"}]
    calls = []
    with mock.patch.object(elab, "get", side_effect=_fake_get(listing, {}, calls)):
        assert elab.items.all(category_title="A") == [listing[0]]
    assert set(calls) == {"/items"}


# -- elab.entry(kind, id)

def test_client_entry_by_kind():
    elab = make_client()
    assert repr(elab.entry("items", 3)) == "<items #3>"
    assert repr(elab.entry("experiment", "4")) == "<experiments #4>"
    with pytest.raises(ValueError):
        elab.entry("templates", 1)


# -- metadata.update_structured(overwrite=True) replaces

def test_update_structured_overwrite_replaces_old_keys():
    from elabftw_toolkit import metadata_utils

    current = {"extra_fields": {"a": {"value": 1}}, "structured_metadata": {"old": 1, "keep": {"x": 1}}}
    with mock.patch.object(metadata_utils, "_get_metadata", return_value=json.loads(json.dumps(current))), \
            mock.patch.object(metadata_utils._http, "patch", return_value=_response(200, {})) as patch:
        make_client().items.entry(1).metadata.update_structured({"keep": {"y": 2}}, overwrite=True)
    sent = json.loads(patch.call_args.kwargs["json"]["metadata"])
    assert sent["structured_metadata"] == {"keep": {"y": 2}}
    assert sent["extra_fields"] == {"a": {"value": 1}}

    with mock.patch.object(metadata_utils, "_get_metadata", return_value=json.loads(json.dumps(current))), \
            mock.patch.object(metadata_utils._http, "patch", return_value=_response(200, {})) as patch:
        make_client().items.entry(1).metadata.update_structured({"keep": {"y": 2}})
    sent = json.loads(patch.call_args.kwargs["json"]["metadata"])
    assert sent["structured_metadata"] == {"old": 1, "keep": {"x": 1, "y": 2}}


# -- Server certificate (verify_ssl)

def _sent_verify(elab):
    """The verify value a direct call uses, and the setting of the SDK's connection pool."""
    with mock.patch.object(_http.requests, "request", return_value=_response(200, {})) as req:
        elab.get("/items/1")
    return req.call_args.kwargs["verify"], elab.api_client.rest_client.pool_manager.connection_pool_kw["cert_reqs"]


def _client(**kw):
    return elabftw_toolkit.client("team", "https://eln.example.org", api_key=KEY, **kw)


def test_certificate_is_checked_by_default(no_env):
    assert _sent_verify(_client()) == (True, ssl.CERT_REQUIRED)


@pytest.mark.parametrize("value", ["0", "false", "No", " off "])
def test_certificate_check_can_be_turned_off_from_env(no_env, value):
    no_env.setenv("ELABFTW_VERIFY_SSL", value)
    assert _sent_verify(_client()) == (False, ssl.CERT_NONE)
    assert _sent_verify(_client(verify_ssl=True)) == (True, ssl.CERT_REQUIRED)   # 引数が優先


def test_certificate_check_with_a_ca_file(no_env):
    import certifi

    no_env.setenv("ELABFTW_VERIFY_SSL", certifi.where())
    elab = _client()
    assert _sent_verify(elab) == (certifi.where(), ssl.CERT_REQUIRED)
    assert elab.api_client.rest_client.pool_manager.connection_pool_kw["ca_certs"] == certifi.where()


def test_verify_ssl_typo_is_an_error_not_unchecked(no_env):
    no_env.setenv("ELABFTW_VERIFY_SSL", "flase")
    with pytest.raises(FileNotFoundError, match="ELABFTW_VERIFY_SSL"):
        _client()


def test_each_client_keeps_its_own_certificate_setting(no_env):
    checked, unchecked = _client(), _client(verify_ssl=False)
    assert _sent_verify(unchecked)[0] is False
    assert _sent_verify(checked) == (True, ssl.CERT_REQUIRED)


def test_unchecked_certificate_warns_once_per_server(no_env, caplog):
    client_module._warned_hosts.clear()
    with caplog.at_level(logging.WARNING, logger="elabftw_toolkit"):
        for _ in range(3):
            _ = _client(verify_ssl=False).api_client
    assert len(caplog.records) == 1
    assert KEY not in caplog.text


def test_certificate_error_says_what_to_do_and_is_not_retried(no_env):
    error = requests.exceptions.SSLError("[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate")
    with mock.patch.object(_http.requests, "request", side_effect=error) as req, \
            pytest.raises(requests.exceptions.SSLError, match="ELABFTW_VERIFY_SSL=0"):
        _client().get("/items/1")
    assert req.call_count == 1


def test_every_direct_call_passes_its_api_client():
    """Without api_client, a call would ignore the client's verify_ssl."""
    missing = []
    for path in Path(elabftw_toolkit.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "_http"
                    and node.func.attr in ("request", "get", "post", "patch", "delete")
                    and "api_client" not in [k.arg for k in node.keywords]):
                missing.append(f"{path.name}:{node.lineno}")
    assert missing == []
