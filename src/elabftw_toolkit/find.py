"""Find existing entries by a set of field values (duplicate checks), upsert, and resolve IDs for link fields.

    hits = elab.items.find_existing(
        category_title="XAFS標準試料・測定試料",
        fields={"master_sample": "858", "target_absorption_edge": "Zn K", "amount": 10},
        cache_dir="cache",
    )

    r = elab.items.upsert(
        title="ZnO pellet", category_title="XAFS標準試料・測定試料",
        fields={"master_sample": "858", "target_absorption_edge": "Zn K", "amount": 10, "note": "..."},
        match=["category", "master_sample", "target_absorption_edge", "amount"],
        on_exists="skip",            # "update" (default) / "skip" / "error"
        cache_dir="cache",
        dry_run=True,                # only plan what to do (r.plan)
    )
    r.action   # "create" / "update" / "skip"

    item_id = elab.items.resolve_id(title="Zinc oxide", category_title="XAFS標準試料・原料")
    # NotFoundError for 0 candidates, AmbiguousError for 2 or more (both are LinkResolutionError)

How values are compared: as strings with surrounding whitespace stripped; when both parse
as numbers, as numbers ("10" equals 10.0). Lists (multi-select) are compared as sets.
If a value is a function, entries for which it returns True match
(e.g. lambda v: v and v.startswith("Zn")).
"""
from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .fields import extra_fields

__all__ = [
    "LinkResolutionError",
    "NotFoundError",
    "AmbiguousError",
    "DuplicateError",
    "Ref",
    "UpsertResult",
    "values_equal",
    "match_entry",
    "find_existing",
    "resolve_id",
    "upsert",
]


class LinkResolutionError(LookupError):
    """No single ID could be resolved from a name or conditions. ``candidates`` holds the candidate entry dicts."""

    def __init__(self, message: str, candidates: list[dict] | None = None) -> None:
        super().__init__(message)
        self.candidates = candidates or []


class NotFoundError(LinkResolutionError):
    """No candidates were found."""


class AmbiguousError(LinkResolutionError):
    """Two or more candidates were found."""


class DuplicateError(LookupError):
    """upsert(on_exists="error") found a matching entry. ``existing`` holds the entry dicts."""

    def __init__(self, message: str, existing: list[dict]) -> None:
        super().__init__(message)
        self.existing = existing


@dataclass
class Ref:
    """Point to the entry for a link field by name (title) or conditions.

    With fields.update({"master_sample": Ref(title="Zinc oxide", category_title="XAFS標準試料・原料")}),
    the ID is looked up and filled in before writing (it stops unless exactly one candidate is found).
    If kind is omitted, it follows the field's type (items / experiments).
    """

    title: str | None = None
    category_title: str | None = None
    fields: dict[str, Any] | None = None
    kind: str | None = None
    id: int | None = None

    def describe(self) -> str:
        """Return the conditions as a string for error messages and the like."""
        parts = []
        if self.title is not None:
            parts.append(f"title={self.title!r}")
        if self.category_title is not None:
            parts.append(f"category={self.category_title!r}")
        if self.fields:
            parts.append(f"fields={self.fields!r}")
        return ", ".join(parts) or "(no conditions)"


# -----------------------------------------------------------------------------
# Comparing
# -----------------------------------------------------------------------------

def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def values_equal(a: Any, b: Any) -> bool:
    """Return True if two field values are equal (ignoring whitespace and number formatting)."""
    if callable(b):
        return bool(b(a))
    if isinstance(a, (list, tuple, set)) or isinstance(b, (list, tuple, set)):
        sa = {str(x).strip() for x in (a if isinstance(a, (list, tuple, set)) else [a]) if x is not None}
        sb = {str(x).strip() for x in (b if isinstance(b, (list, tuple, set)) else [b]) if x is not None}
        return sa == sb
    sa = "" if a is None else str(a).strip()
    sb = "" if b is None else str(b).strip()
    if sa == sb:
        return True
    na, nb = _num(sa), _num(sb)
    return na is not None and nb is not None and na == nb


def match_entry(
    entry: Mapping[str, Any],
    *,
    title: Any = None,
    category_title: str | None = None,
    category_id: int | str | None = None,
    fields: Mapping[str, Any] | None = None,
) -> bool:
    """Return True if an entry (API dict) matches the conditions. Conditions set to None are ignored."""
    if title is not None and not values_equal(entry.get("title"), title):
        return False
    if category_title is not None and not values_equal(entry.get("category_title"), category_title):
        return False
    if category_id is not None and not values_equal(entry.get("category"), category_id):
        return False
    if fields:
        values = extra_fields(dict(entry))
        for k, want in fields.items():
            if k not in values and want is not None and not callable(want):
                return False
            if not values_equal(values.get(k), want):
                return False
    return True


# -----------------------------------------------------------------------------
# Finding
# -----------------------------------------------------------------------------

def find_existing(
    namespace,
    *,
    title: Any = None,
    category_title: str | None = None,
    category_id: int | str | None = None,
    fields: Mapping[str, Any] | None = None,
    cache_dir: str | os.PathLike | None = None,
    entries: Iterable[Mapping[str, Any]] | None = None,
) -> list[dict]:
    """Return matching entries (API dicts), newest first (descending id).

    If ``entries`` is given, search within it (the API is not called). Otherwise read with
    namespace.all(). When ``fields`` is given, metadata is needed, so all(full=True,
    cache_dir=cache_dir) is used (with cache_dir, only changed entries are re-read, which is faster).
    """
    if title is None and category_title is None and category_id is None and not fields:
        raise ValueError("find_existing needs at least one condition (title, category_title, category_id, or fields)")
    if entries is None:
        entries = namespace.all(full=bool(fields), cache_dir=cache_dir, category_title=category_title)
    hits = [
        dict(e) for e in entries
        if match_entry(e, title=title, category_title=category_title, category_id=category_id, fields=fields)
    ]
    hits.sort(key=lambda e: -int(e.get("id") or 0))
    return hits


def _describe_candidates(cands: list[dict], n: int = 5) -> str:
    s = ", ".join(f"#{c.get('id')} {c.get('title')!r} ({c.get('category_title')})" for c in cands[:n])
    return s + (" …" if len(cands) > n else "")


def resolve_id(
    namespace,
    *,
    title: Any = None,
    category_title: str | None = None,
    category_id: int | str | None = None,
    fields: Mapping[str, Any] | None = None,
    cache_dir: str | os.PathLike | None = None,
    entries: Iterable[Mapping[str, Any]] | None = None,
) -> int:
    """Return the ID of the single matching entry. Raise if there are none or more than one."""
    cands = find_existing(
        namespace, title=title, category_title=category_title, category_id=category_id,
        fields=fields, cache_dir=cache_dir, entries=entries,
    )
    cond = Ref(title=title, category_title=category_title, fields=dict(fields) if fields else None).describe()
    kind = getattr(namespace, "kind", "entry")
    if not cands:
        raise NotFoundError(f"{kind}: nothing matches the conditions ({cond})", [])
    if len(cands) > 1:
        raise AmbiguousError(
            f"{kind}: the conditions ({cond}) match {len(cands)} entries: {_describe_candidates(cands)}"
            " (add conditions to narrow it to one)",
            cands,
        )
    return int(cands[0]["id"])


def check_target(
    namespace,
    entity_id: int | str,
    *,
    category_title: str | None = None,
) -> dict:
    """Check that the entry exists and its category matches, and return it (dict). Raise otherwise."""
    kind = getattr(namespace, "kind", "entry")
    try:
        entry = namespace.entry(int(entity_id)).raw()
    except Exception as exc:
        raise NotFoundError(f"{kind}/{entity_id} could not be read ({exc})") from exc
    if category_title is not None and entry.get("category_title") != category_title:
        raise LinkResolutionError(
            f"{kind}/{entity_id} is in category '{entry.get('category_title')}' (expected '{category_title}')",
            [entry],
        )
    return entry


def resolve_ref(client, ref: Ref, kind: str, *, cache_dir=None) -> int:
    """Resolve a Ref to an ID (if it has an id, only the category is checked)."""
    kind = ref.kind or kind
    if kind not in ("items", "experiments"):
        raise ValueError(f"Ref can only be used for link fields (items / experiments) (got {kind})")
    namespace = client.items if kind == "items" else client.experiments
    if ref.id is not None:
        check_target(namespace, ref.id, category_title=ref.category_title)
        return int(ref.id)
    return resolve_id(
        namespace, title=ref.title, category_title=ref.category_title, fields=ref.fields, cache_dir=cache_dir,
    )


# -----------------------------------------------------------------------------
# upsert
# -----------------------------------------------------------------------------

@dataclass
class UpsertResult:
    """Result of upsert."""

    action: str                      # "create" / "update" / "skip"
    id: int | None                   # ID of the created, updated, or found entry (None for create with dry_run)
    plan: Any = None                 # plan.Plan (not executed if dry_run=True)
    existing: list[dict] = field(default_factory=list)
    executed: bool = False
    result: Any = None               # Result of plan.execute()

    def __repr__(self) -> str:
        state = "executed" if self.executed else "not executed"
        return f"UpsertResult(action={self.action!r}, id={self.id}, {state}, {len(self.plan or [])} changes)"


def upsert(
    namespace,
    *,
    title: str,
    fields: Mapping[str, Any] | None = None,
    category_id: int | str | None = None,
    category_title: str | None = None,
    match: Iterable[str] = ("title", "category"),
    on_exists: str = "update",
    on_many: str = "error",
    cache_dir: str | os.PathLike | None = None,
    entries: Iterable[Mapping[str, Any]] | None = None,
    dry_run: bool = False,
    record: Any = None,
    validate: Any = None,
    **create_kwargs: Any,
) -> UpsertResult:
    """Search by the ``match`` conditions; create if none, follow ``on_exists`` if one is found.

    match     : "title", "category", and field names. Example: ["category", "master_sample", "amount"]
    on_exists : "update" (write fields; fields with the same value are skipped) / "skip" (do nothing) /
                "error" (raise DuplicateError)
    on_many   : what to do with 2 or more matches. "error" (raise AmbiguousError) / "first" (the newest)
    create_kwargs : passed to namespace.init() when creating (template_id, tags, etc.)
    validate  : a Schema. Checked before writing; raises SchemaError on errors
    """
    from .plan import Plan

    if on_exists not in ("update", "skip", "error"):
        raise ValueError("on_exists must be 'update', 'skip', or 'error'")
    if on_many not in ("error", "first"):
        raise ValueError("on_many must be 'error' or 'first'")
    fields = dict(fields or {})
    match = list(match)
    cond: dict[str, Any] = {}
    for m in match:
        if m == "title":
            cond["title"] = title
        elif m == "category":
            if category_title is None and category_id is None:
                raise ValueError("When match includes 'category', specify category_title or category_id")
            cond["category_title"] = category_title
            cond["category_id"] = category_id if category_title is None else None
        else:
            if m not in fields:
                raise ValueError(f"match field {m!r} is not in fields")
            cond.setdefault("fields", {})[m] = fields[m]
    existing = find_existing(namespace, cache_dir=cache_dir, entries=entries, **cond)
    client = namespace._client
    plan = Plan(client)
    if len(existing) > 1 and on_many == "error":
        raise AmbiguousError(
            f"Found {len(existing)} matching entries: {_describe_candidates(existing)}", existing,
        )
    if not existing:
        plan.create(namespace.kind, title=title, category_id=category_id, category_title=category_title,
                    fields=fields, **create_kwargs)
        res = UpsertResult("create", None, plan, [])
    else:
        target = existing[0]
        if on_exists == "error":
            raise DuplicateError(f"Already exists: {_describe_candidates(existing)}", existing)
        if on_exists == "skip":
            return UpsertResult("skip", int(target["id"]), plan, existing, executed=not dry_run)
        entry = namespace.entry(int(target["id"]))
        plan.update_fields(entry, fields, current=target if "metadata" in target else None)
        res = UpsertResult("update", int(target["id"]), plan, existing)
    if dry_run:
        if validate is not None:
            plan.check(validate)
        return res
    results = plan.execute(record=record, schema=validate)
    res.executed = True
    res.result = results
    if res.action == "create":
        res.id = plan.created_ids[0] if plan.created_ids else None
    return res
