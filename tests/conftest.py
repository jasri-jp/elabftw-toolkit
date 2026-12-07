"""A stand-in for the ELN (FakeELN) used by the offline tests.

It keeps entries as dicts and replaces the places where the toolkit calls the API (_http.api_get /
api_post, metadata reads and writes, and the tag, link, upload, lock, and create services).
It never connects to a real eLabFTW.
"""
from __future__ import annotations

import copy
import json
import os
import sys
from unittest import mock

import pytest

import elabftw_toolkit
from elabftw_toolkit import _http, metadata_utils

client_module = sys.modules["elabftw_toolkit.client"]


def make_entry(eid, title, category_title, fields=None, *, category=1, tags="", locked=0,
               items_links=None, uploads=None, types=None):
    """Build a dict that looks like an API v2 entry. fields is {field name: value}; types is {field name: type}."""
    types = types or {}
    extra = {k: {"type": types.get(k, "text"), "value": v} for k, v in (fields or {}).items()}
    return {
        "id": eid,
        "title": title,
        "category": category,
        "category_title": category_title,
        "modified_at": "t0",
        "tags": tags,
        "locked": locked,
        "items_links": [{"entityid": i} for i in (items_links or [])],
        "experiments_links": [],
        "uploads": uploads or [],
        "metadata": json.dumps({"extra_fields": extra}, ensure_ascii=False),
    }


class FakeELN:
    def __init__(self) -> None:
        self.entries: dict[tuple[str, int], dict] = {}
        self.comments: dict[tuple[str, int], list[dict]] = {}
        self.writes: list[tuple] = []     # log of writes, in order
        self.gets: list[str] = []

    def add(self, kind, entry):
        self.entries[(kind, entry["id"])] = entry
        return entry

    def values(self, kind, eid):
        md = json.loads(self.entries[(kind, eid)]["metadata"])
        return {k: v.get("value") for k, v in md["extra_fields"].items()}

    # -- _http

    def api_get(self, api_client, path, **params):
        self.gets.append(path)
        parts = path.strip("/").split("/")
        kind = parts[0]
        if len(parts) == 1:
            rows = sorted((e for (k, _), e in self.entries.items() if k == kind), key=lambda e: -e["id"])
            off = params.get("offset", 0)
            lim = params.get("limit", len(rows))
            return [{k: v for k, v in e.items() if k != "metadata"} for e in rows[off:off + lim]]
        eid = int(parts[1])
        if len(parts) == 3 and parts[2] == "comments":
            return list(self.comments.get((kind, eid), []))
        if (kind, eid) not in self.entries:
            raise LookupError(f"{kind}/{eid} がありません")
        return copy.deepcopy(self.entries[(kind, eid)])

    def api_patch(self, api_client, path, body):
        parts = path.strip("/").split("/")
        key = (parts[0], int(parts[1]))
        self.entries[key].update(body)
        self.writes.append(("patch", key, body))
        return copy.deepcopy(self.entries[key])

    def api_post(self, api_client, path, body):
        parts = path.strip("/").split("/")
        key = (parts[0], int(parts[1]))
        self.comments.setdefault(key, []).append(body)
        self.writes.append(("comment", key, body["comment"]))
        return {"location": f"/{path}/1"}

    # -- metadata

    def metadata_get(self, service):
        return json.loads(self.entries[(service.endpoint, service.entity_id)]["metadata"])

    def metadata_update(self, service, metadata_update, *, overwrite=False, strict_extra_fields=True):
        key = (service.endpoint, service.entity_id)
        md = json.loads(self.entries[key]["metadata"])
        for k, v in (metadata_update.get("extra_fields") or {}).items():
            if strict_extra_fields and k not in md["extra_fields"]:
                raise ValueError(f"no field {k}")
            md["extra_fields"].setdefault(k, {}).update(v)
        self.entries[key]["metadata"] = json.dumps(md, ensure_ascii=False)
        self.writes.append(("fields", key, metadata_update))
        return md


@pytest.fixture
def fake():
    """Return (elab, fake), where elab is a client whose API calls go to FakeELN."""
    eln = FakeELN()
    elab = elabftw_toolkit.client("team", "https://eln.example.org/api/v2", api_key="k")
    elab._team_id = 1

    def tags_add(kind):
        def add(eid, tags, **kw):
            tags = [tags] if isinstance(tags, str) else list(tags)
            e = eln.entries[(kind, int(eid))]
            have = [t for t in e["tags"].split("|") if t]
            e["tags"] = "|".join(have + [t for t in tags if t not in have])
            eln.writes.append(("tags", (kind, int(eid)), tags))
        return add

    tags_service = mock.Mock()
    tags_service.add_to_item.side_effect = tags_add("items")
    tags_service.add_to_experiment.side_effect = tags_add("experiments")
    elab._tags_service = tags_service

    def links_service(entry):
        svc = mock.Mock()

        def add_item(tid, **kw):
            eln.entries[(entry.kind, entry.id)]["items_links"].append({"entityid": int(tid)})
            eln.writes.append(("link", (entry.kind, entry.id), ("items", int(tid))))

        svc.add_item.side_effect = add_item
        return svc

    def files_service(entry):
        svc = mock.Mock()

        def upload(paths, **kw):
            eln.writes.append(("upload", (entry.kind, entry.id), paths))
            e = eln.entries.get((entry.kind, entry.id))
            if e is not None:
                for p in [paths] if isinstance(paths, (str, os.PathLike)) else list(paths):
                    name = os.path.basename(p)
                    e.setdefault("uploads", []).append({"real_name": name, "long_name": f"ab/{name}.bin"})

        svc.upload.side_effect = upload
        return svc

    def lock_raw(want):
        def f(self, *, force=True):
            eln.entries[(self.kind, self.id)]["locked"] = int(want)
            eln.writes.append(("lock" if want else "unlock", (self.kind, self.id), None))
        return f

    def make_init(kind):
        def init(*, title, category_id=None, metadata_update=None, **kw):
            new_id = max([i for (k, i) in eln.entries] + [0]) + 1
            fields = {k: v.get("value") for k, v in ((metadata_update or {}).get("extra_fields") or {}).items()}
            eln.add(kind, make_entry(new_id, title, "新しいカテゴリ", fields, category=category_id or 0))
            eln.writes.append(("create", (kind, new_id), {"title": title, "category_id": category_id,
                                                          "metadata_update": metadata_update, **kw}))
            return new_id
        return init

    for ns in (elab.items, elab.experiments):
        ns._service = mock.Mock()
        ns._service.init.side_effect = make_init(ns.kind)
        ns._categories = mock.Mock()
        ns._categories.id.side_effect = lambda title, **kw: 3

    with mock.patch.object(_http, "api_get", side_effect=eln.api_get), \
            mock.patch.object(_http, "api_post", side_effect=eln.api_post),             mock.patch.object(_http, "api_patch", side_effect=eln.api_patch), \
            mock.patch.object(metadata_utils._BaseMetadata, "get", lambda self: eln.metadata_get(self)), \
            mock.patch.object(metadata_utils._BaseMetadata, "update",
                              lambda self, u, **kw: eln.metadata_update(self, u, **kw)), \
            mock.patch.object(client_module._ItemEntry, "_links_service", property(links_service)), \
            mock.patch.object(client_module._ExperimentEntry, "_links_service", property(links_service)), \
            mock.patch.object(client_module._ItemEntry, "_files_service", property(files_service)),             mock.patch.object(client_module._ExperimentEntry, "_files_service", property(files_service)), \
            mock.patch.object(client_module._ItemEntry, "_lock_raw", lock_raw(True)), \
            mock.patch.object(client_module._ItemEntry, "_unlock_raw", lock_raw(False)):
        yield elab, eln
