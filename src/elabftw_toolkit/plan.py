"""Plan writes, check them, then run them. Dry runs (dry_run=True) also return a Plan.

    plan = elab.plan()
    plan.update_fields(elab.items.entry(5), {"purity": "99.9%"})
    plan.add_tags(elab.items.entry(5), ["XAFS"])
    plan.create("items", title="ZnO pellet", category_title="XAFS標準試料・測定試料",
                fields={"master_sample": "858"})
    print(plan)                 # table of what changes and how (old value -> new value)
    plan.to_frame()             # DataFrame
    plan.check(schema)          # check against a schema (ValidationResult)
    plan.execute(backup_dir="backup", record=ChangeRecord(by="山田", reason="..."))

For a single operation, pass dry_run=True to it to get a Plan without running it:

    elab.items.entry(5).fields.update({"purity": "99.9%"}, dry_run=True)
    elab.items.entry(5).tags.add(["XAFS"], dry_run=True)
    elab.items.entry(5).links.add_item(858, dry_run=True)
    elab.items.entry(5).files.upload("a.png", dry_run=True)
    elab.items.entry(5).lock(dry_run=True)
    elab.items.init(title="...", category_id=3, dry_run=True)

Building a plan reads the entries to get the current values (nothing is written).
The ELN may change between building and running a plan (execute does not rebuild the plan).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .fields import metadata_of

__all__ = ["Change", "Operation", "Plan"]

logger = logging.getLogger("elabftw_toolkit")

NEW = "(new)"


def _short(v: Any, n: int = 200) -> str:
    if v is None:
        return "(none)"
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    s = s.replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


@dataclass
class Change:
    """One change (one row of the table)."""

    op: str                     # create / fields / patch / tags / link / upload / lock / unlock
    kind: str                   # items / experiments
    entity_id: int | None       # None when creating
    target: str = ""            # field name, attribute name, tag, link target or file name
    before: Any = None
    after: Any = None
    note: str = ""              # "unchanged", "already exists", etc.
    noop: bool = False          # running it changes nothing

    @property
    def entry(self) -> str:
        """Return the target entry as "items/5" (NEW for an entry not yet created)."""
        return f"{self.kind}/{self.entity_id if self.entity_id is not None else NEW}"

    def describe(self, n: int = 200) -> str:
        """Describe the change in one line (values shortened to n characters)."""
        label = {
            "create": "create", "fields": "field", "patch": "attribute", "tags": "add tag",
            "link": "add link", "upload": "upload", "lock": "lock", "unlock": "unlock",
        }.get(self.op, self.op)
        if self.op in ("tags", "link", "upload", "create"):
            return f"{label} {self.target}: {_short(self.after, n)}" if self.target else f"{label}: {_short(self.after, n)}"
        return f"{label} {self.target}: {_short(self.before, n)} → {_short(self.after, n)}".replace("  ", " ")

    def to_dict(self) -> dict[str, Any]:
        """Return as a dict (one row of the table)."""
        return {
            "entry": self.entry, "op": self.op, "target": self.target,
            "before": self.before, "after": self.after, "note": self.note, "noop": self.noop,
        }


@dataclass
class Operation:
    """One API call (groups one or more Changes)."""

    kind: str
    entity_id: int | None
    changes: list[Change]
    run: Callable[[], Any]
    category: str | None = None              # ELN category used for schema checks
    check_values: dict[str, Any] | None = None   # field values to check against the schema
    check_partial: bool = True
    current_values: dict[str, Any] | None = None  # current field values (for checking all fields)
    result: Any = None
    done: bool = False

    @property
    def noop(self) -> bool:
        """Whether running it changes nothing (every Change is a noop)."""
        return all(c.noop for c in self.changes)


class Plan:
    """A write plan. View it as a table, check it, back up, and run it."""

    def __init__(self, client) -> None:
        self._client = client
        self.operations: list[Operation] = []
        self.created_ids: list[int] = []
        self.issues = None          # result of the last check()
        self.backup_path: Path | None = None

    # -- View

    @property
    def changes(self) -> list[Change]:
        """List of all changes (table rows), in order."""
        return [c for op in self.operations for c in op.changes]

    def __len__(self) -> int:
        return len([c for c in self.changes if not c.noop])

    def __bool__(self) -> bool:
        return bool(self.operations)

    def __iter__(self):
        return iter(self.changes)

    def to_records(self, *, include_noop: bool = True) -> list[dict[str, Any]]:
        """Return the changes as a list of dicts. include_noop=False leaves out unchanged ones."""
        return [c.to_dict() for c in self.changes if include_noop or not c.noop]

    def to_dict(self) -> dict[str, Any]:
        """Return the changes and the IDs of created entries as a dict (for saving backups)."""
        return {"changes": self.to_records(), "created_ids": list(self.created_ids)}

    def to_frame(self, *, include_noop: bool = True):
        """Return the changes as a pandas DataFrame."""
        import pandas as pd

        cols = ["entry", "op", "target", "before", "after", "note", "noop"]
        return pd.DataFrame(self.to_records(include_noop=include_noop), columns=cols)

    def __str__(self) -> str:
        if not self.operations:
            return "(no changes)"
        lines = [f"Plan: {len(self)} change(s) ({len(self.changes) - len(self)} unchanged)"]
        for c in self.changes:
            mark = "  =" if c.noop else "  *"
            note = f"  [{c.note}]" if c.note else ""
            lines.append(f"{mark} {c.entry}  {c.describe(80)}{note}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return f"<Plan {len(self)} change(s), {len(self.operations)} operation(s)>"

    def _repr_html_(self) -> str:  # show as a table in Jupyter
        return self.to_frame()._repr_html_()

    # -- Building blocks

    def _entry(self, entry):
        if isinstance(entry, tuple):
            return self._client.entry(*entry)
        return entry

    def _add(self, op: Operation) -> Plan:
        self.operations.append(op)
        return self

    def extend(self, other: Plan) -> Plan:
        """Append the operations of another plan to this plan."""
        self.operations.extend(other.operations)
        return self

    # -- Operations

    def update_fields(
        self,
        entry,
        values: Mapping[str, Any],
        *,
        strict: bool = True,
        current: Mapping[str, Any] | None = None,
    ) -> Plan:
        """Write extra_fields values (one PATCH of metadata).

        If current is an entry (dict) read from the API, it is used for the old values (no re-read).
        """
        from .find import Ref, resolve_ref

        entry = self._entry(entry)
        if current is not None:
            md = metadata_of(dict(current))
            category = current.get("category_title")
        else:
            raw = entry.raw()
            md = metadata_of(raw)
            category = raw.get("category_title")
        defs = md.get("extra_fields") or {}
        values = dict(values)
        for k, v in list(values.items()):
            if isinstance(v, Ref):
                t = (defs.get(k) or {}).get("type") or v.kind or "items"
                values[k] = str(resolve_ref(self._client, v, t))
        if strict:
            missing = [k for k in values if k not in defs]
            if missing:
                raise ValueError(
                    f"{entry.kind}/{entry.id} has no such fields: {', '.join(missing)}"
                    " (with strict=False they are added as value-only fields)"
                )
        changes = []
        from .find import values_equal

        for k, v in values.items():
            before = (defs.get(k) or {}).get("value") if k in defs else None
            same = k in defs and values_equal(before, v) and not callable(v)
            changes.append(Change("fields", entry.kind, entry.id, k, before, v,
                                  note="unchanged" if same else ("add field" if k not in defs else ""),
                                  noop=same))
        to_write = {c.target: values[c.target] for c in changes if not c.noop}

        def run():
            if not to_write:
                return None
            update = {"extra_fields": {k: {"value": v} for k, v in to_write.items()}}
            return entry.metadata.update(update, overwrite=False, strict_extra_fields=strict)

        current_values = {k: (d or {}).get("value") for k, d in defs.items()}
        # check the new values inside the ELN definitions (type, unit) so mismatched definitions show up too
        check_values = {k: ({**(defs.get(k) or {}), "value": v} if k in defs else v) for k, v in values.items()}
        return self._add(Operation(entry.kind, entry.id, changes, run, category=category,
                                   check_values=check_values, current_values=current_values))

    def patch(self, entry, **attrs: Any) -> Plan:
        """Change entry attributes such as title, body and date (one PATCH)."""
        if not attrs:
            raise ValueError("Specify at least one attribute to update for patch.")
        entry = self._entry(entry)
        raw = entry.raw()
        changes = []
        for k, v in attrs.items():
            before = raw.get(k)
            if k == "metadata":
                before = metadata_of(raw)
            same = before == v or (k != "metadata" and str(before or "") == str(v or ""))
            changes.append(Change("patch", entry.kind, entry.id, k, before, v,
                                  note="unchanged" if same else "", noop=same))
        return self._add(Operation(entry.kind, entry.id, changes,
                                   lambda: entry.patch(**attrs), category=raw.get("category_title")))

    def add_tags(self, entry, tags: str | Iterable[str], **kwargs: Any) -> Plan:
        """Add tags."""
        entry = self._entry(entry)
        tag_list = [tags] if isinstance(tags, str) else list(tags)
        raw = entry.raw()
        have = [t for t in str(raw.get("tags") or "").split("|") if t]
        changes = [Change("tags", entry.kind, entry.id, t, have, t,
                          note="already exists" if t in have else "", noop=t in have) for t in tag_list]
        return self._add(Operation(entry.kind, entry.id, changes,
                                   lambda: entry.tags.add(tags, **kwargs), category=raw.get("category_title")))

    def add_link(self, entry, target_kind: str, target_id: int | str, **kwargs: Any) -> Plan:
        """Add a link to another entry (target_kind = items / experiments)."""
        from .common import _normalize_entity_type

        entry = self._entry(entry)
        target_kind = _normalize_entity_type(target_kind)
        raw = entry.raw()
        have = [int(x.get("entityid") or x.get("id") or 0) for x in raw.get(f"{target_kind}_links") or []]
        tid = int(target_id)
        same = tid in have
        change = Change("link", entry.kind, entry.id, f"{target_kind}/{tid}", have, tid,
                        note="already exists" if same else "", noop=same)
        if target_kind == "items":
            run = lambda: entry.links.add_item(tid, **kwargs)
        else:
            run = lambda: entry.links.add_experiment(tid, **kwargs)
        return self._add(Operation(entry.kind, entry.id, [change], run, category=raw.get("category_title")))

    def upload(self, entry, paths, **kwargs: Any) -> Plan:
        """Upload files (by default, files.upload replaces a file with the same name)."""
        entry = self._entry(entry)
        path_list = [paths] if isinstance(paths, (str, os.PathLike)) else list(paths)
        raw = entry.raw()
        uploads = {u.get("real_name"): u for u in raw.get("uploads") or []}
        changes = []
        for p in path_list:
            p = Path(p)
            if not p.is_file():
                raise FileNotFoundError(f"File to upload not found: {p}")
            data = p.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            old = uploads.get(p.name)
            before = None
            note = ""
            noop = False
            if old:
                before = {"id": old.get("id"), "filesize": old.get("filesize"), "hash": old.get("hash")}
                if old.get("hash") == sha and kwargs.get("skip_if_same", True):
                    note, noop = "same content already exists", True
                elif kwargs.get("overwrite", True):
                    note = "replace"
                else:
                    note = "add with the same name"
            changes.append(Change("upload", entry.kind, entry.id, p.name, before,
                                  {"path": str(p), "filesize": len(data), "sha256": sha}, note=note, noop=noop))
        return self._add(Operation(entry.kind, entry.id, changes,
                                   lambda: entry.files.upload(paths, **kwargs), category=raw.get("category_title")))

    def lock(self, entry, *, force: bool = True) -> Plan:
        """Add an operation that locks the entry ("unchanged" if already locked)."""
        return self._lock(entry, True, force)

    def unlock(self, entry, *, force: bool = True) -> Plan:
        """Add an operation that unlocks the entry ("unchanged" if not locked)."""
        return self._lock(entry, False, force)

    def _lock(self, entry, want: bool, force: bool) -> Plan:
        entry = self._entry(entry)
        raw = entry.raw()
        now = bool(int(raw.get("locked") or 0))
        change = Change("lock" if want else "unlock", entry.kind, entry.id, "locked", now, want,
                        note="unchanged" if now == want else "", noop=now == want)
        run = (lambda: entry.lock(force=force)) if want else (lambda: entry.unlock(force=force))
        return self._add(Operation(entry.kind, entry.id, [change], run, category=raw.get("category_title")))

    def create(
        self,
        kind: str,
        *,
        title: str,
        category_id: int | str | None = None,
        category_title: str | None = None,
        fields: Mapping[str, Any] | None = None,
        metadata_update: Mapping[str, Any] | None = None,
        **init_kwargs: Any,
    ) -> Plan:
        """Create an entry (namespace.init()). fields are merged in as extra_fields values.

        If category_title is given, category_id is looked up (read only). template_id, tags and
        other arguments are passed to init() as is.
        """
        from .common import _normalize_entity_type
        from .find import Ref, resolve_ref
        from .metadata_utils import deep_merge

        kind = _normalize_entity_type(kind)
        namespace = self._client.items if kind == "items" else self._client.experiments
        if category_id is None and category_title is not None:
            category_id = namespace.categories.id(category_title)
        fields = dict(fields or {})
        for k, v in list(fields.items()):
            if isinstance(v, Ref):
                fields[k] = str(resolve_ref(self._client, v, v.kind or "items"))
        md = dict(metadata_update or {})
        if fields:
            md = deep_merge(md, {"extra_fields": {k: {"value": v} for k, v in fields.items()}})
        args = {"title": title, **({"category_id": category_id} if category_id is not None else {}),
                **init_kwargs, **({"metadata_update": md} if md else {})}
        shown = {"title": title, "category_id": category_id, "category_title": category_title,
                 **({"fields": fields} if fields else {}),
                 **{k: v for k, v in init_kwargs.items() if k != "debug"}}
        change = Change("create", kind, None, title, None, shown)

        def run():
            new_id = namespace._get_service().init(**args)
            self.created_ids.append(int(new_id))
            return new_id

        return self._add(Operation(kind, None, [change], run, category=category_title,
                                   check_values=fields, check_partial=False))

    # -- Check

    def check(self, schema=None, *, resolve: Callable | None = None, full: bool = False):
        """Check against a schema and return a ValidationResult (also stored in plan.issues).

        Field writes (update_fields) check only the fields being written (with full=True, all
        fields as they will be after the write). Creates (create) check the given fields against
        all rules, including missing required fields. Entries whose category is not in the schema
        are skipped.
        """
        from .schema import ValidationResult

        schema = schema if schema is not None else getattr(self._client, "schema", None)
        if schema is None:
            raise ValueError("Pass a schema (or use elab.use_schema(schema))")
        out = ValidationResult()
        for op in self.operations:
            if op.check_values is None or not schema.has_category(op.category):
                continue
            values = op.check_values
            partial = op.check_partial
            if full and op.current_values is not None:
                values = {**op.current_values, **{k: (v.get("value") if isinstance(v, dict) else v)
                                                   for k, v in values.items()}}
                partial = False
            label = f"{op.kind}/{op.entity_id if op.entity_id is not None else NEW}"
            out.extend(schema.validate(values, op.category, resolve=resolve, partial=partial, entry=label))
        self.issues = out
        return out

    # -- Backup

    def backup(self, path: str | os.PathLike | None = None) -> dict[str, Any]:
        """Back up the current content (API JSON) of the entries the plan changes.

        If path is a directory (or a name without an extension), backup_<datetime>.json is created in it.
        Returns {"items/5": entry dict, ...}.
        """
        snap: dict[str, Any] = {}
        for op in self.operations:
            if op.entity_id is None:
                continue
            key = f"{op.kind}/{op.entity_id}"
            if key not in snap:
                snap[key] = self._client.entry(op.kind, op.entity_id).raw()
        if path is not None:
            p = Path(path)
            if p.suffix.lower() != ".json":
                p.mkdir(parents=True, exist_ok=True)
                p = p / f"backup_{dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json"
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
            body = {"saved_at": dt.datetime.now().isoformat(timespec="seconds"),
                    "host": getattr(self._client, "host_url", ""), "plan": self.to_records(), "entries": snap}
            p.write_text(json.dumps(body, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            self.backup_path = p
            logger.info("Saved backup: %s", p)
        return snap

    # -- Run

    def execute(
        self,
        *,
        backup_dir: str | os.PathLike | None = None,
        record: Any = None,
        schema: Any = None,
        skip_noop: bool = True,
    ) -> list[Any]:
        """Run the plan in order and return a list of the return values of each operation.

        schema    : if given (or with elab.use_schema(schema, on_write=True)), check() before
                    running and stop with SchemaError without writing anything if there are errors
                    (warnings pass). False skips the check.
        backup_dir: if given, back up the current content with backup(backup_dir) before running.
        record    : ChangeRecord (or dict / string). If given, add one change-record comment to
                    each changed entry (none by default).
        skip_noop : do not call operations that change nothing.
        If a step fails, the exception is raised there (earlier writes remain; restore them from the backup).
        """
        from .record import add_comment, as_record

        if schema is None and getattr(self._client, "validate_on_write", False):
            schema = getattr(self._client, "schema", None)
        if schema is False:  # already checked by the caller
            schema = None
        if schema is not None:
            result = self.check(schema)
            for w in result.warnings:
                logger.warning("%s", w)
            result.raise_for_errors()
        if backup_dir is not None:
            self.backup(backup_dir)
        rec = as_record(record)
        results: list[Any] = []
        written: dict[tuple[str, int], list[Change]] = {}
        for op in self.operations:
            if op.done:
                results.append(op.result)
                continue
            if skip_noop and op.noop:
                results.append(None)
                continue
            op.result = op.run()
            op.done = True
            results.append(op.result)
            eid = op.entity_id
            if eid is None and op.changes and op.changes[0].op == "create" and op.result is not None:
                eid = int(op.result)
                for c in op.changes:
                    c.entity_id = eid
            if eid is not None:
                written.setdefault((op.kind, int(eid)), []).extend(op.changes)
        if rec is not None:
            for (kind, eid), changes in written.items():
                add_comment(self._client.api_client, kind, eid, rec.format(changes))
        return results
