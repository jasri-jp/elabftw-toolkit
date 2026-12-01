"""Read and write an entry's metadata.extra_fields (eLabFTW "extra fields") like a dict.

    f = elab.items.entry(5).fields
    f["purity"]                 # value
    f.get("lot_number", "")     # default if absent
    f.units                     # {field name: unit}
    f.update({"purity": "99.9%", "form": "粉末"})   # write several at once (one API call)
    f["purity"] = "99.99%"      # write a single field

    f.validate(schema)                                   # check against a schema (schema.py)
    f.update({...}, dry_run=True)                        # return a plan (plan.Plan) without writing
    f.update({...}, record=ChangeRecord(by="山田", reason="..."))   # leave a change record as a comment
    f.set_link("master_sample", title="Zinc oxide", category_title="XAFS標準試料・原料")

For an entry (dict) already fetched from the API, read with extra_fields() / extra_field_units() / metadata_of().
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from typing import Any

__all__ = [
    "ExtraFields",
    "entry_resolver",
    "metadata_of",
    "extra_fields",
    "extra_field_units",
]

logger = logging.getLogger("elabftw_toolkit")


def metadata_of(entry: dict | None) -> dict[str, Any]:
    """Return the metadata of an entry (API v2 JSON) as a dict (parsed if it is a string; {} if absent)."""
    md = (entry or {}).get("metadata") or {}
    md = json.loads(md) if isinstance(md, str) else md
    return md or {}


def extra_fields(entry: dict | None) -> dict[str, Any]:
    """Return an entry's metadata.extra_fields as {field name: value} (None for fields without a value)."""
    return {k: (v or {}).get("value") for k, v in (metadata_of(entry).get("extra_fields") or {}).items()}


def extra_field_units(entry: dict | None) -> dict[str, str]:
    """Units written in an entry's extra_fields, as {field name: unit}."""
    return {
        k: v.get("unit")
        for k, v in (metadata_of(entry).get("extra_fields") or {}).items()
        if (v or {}).get("unit")
    }


def entry_resolver(client):
    """Return a function that reads (id, kind) -> entry (API dict). Each entry is read once; None if it cannot be read.

    Use it to check the category of linked entries, as in Schema.validate(..., resolve=entry_resolver(elab)).
    """
    cache: dict = {}

    def resolve(entity_id, kind):
        key = (kind, int(entity_id))
        if key not in cache:
            try:
                cache[key] = client.entry(kind, int(entity_id)).raw()
            except Exception:
                cache[key] = None
        return cache[key]

    return resolve


class ExtraFields(Mapping):
    """Treat the extra_fields of one entry as {field name: value}.

    The metadata is fetched on first read and that copy is used (to read new values, get
    entry.fields again or call refresh()). Writes go through entry.metadata.update(), so other
    metadata (structured_metadata, groups, field types and options, etc.) is kept as is.
    """

    def __init__(self, metadata_service, entry=None) -> None:
        self._metadata = metadata_service
        self._entry = entry  # used for dry runs, records, schemas and links (reading and writing work without it)
        self._data: dict[str, Any] | None = None

    # -- Read

    @property
    def definitions(self) -> dict[str, dict[str, Any]]:
        """The raw extra_fields {field name: {"type", "value", "unit", "group_id", ...}}."""
        if self._data is None:
            self.refresh()
        return self._data.get("extra_fields") or {}

    def refresh(self) -> ExtraFields:
        """Re-read the metadata from the API."""
        self._data = self._metadata.get() or {}
        return self

    def __getitem__(self, name: str) -> Any:
        definitions = self.definitions
        if name not in definitions:
            raise KeyError(f"{name!r} is not in extra_fields. Available fields: {', '.join(definitions)}")
        return (definitions[name] or {}).get("value")

    def __iter__(self) -> Iterator[str]:
        return iter(self.definitions)

    def __len__(self) -> int:
        return len(self.definitions)

    def __repr__(self) -> str:
        return f"ExtraFields({dict(self)!r})"

    @property
    def units(self) -> dict[str, str]:
        """{field name: unit} (only fields with a unit)."""
        return {k: v.get("unit") for k, v in self.definitions.items() if (v or {}).get("unit")}

    # -- Write

    def update(
        self,
        values: Mapping[str, Any] | None = None,
        /,
        *,
        strict: bool = True,
        dry_run: bool = False,
        record: Any = None,
        validate: Any = None,
        **kwargs: Any,
    ) -> Any:
        """Write several field values at once (one metadata GET and one PATCH).

        With strict=True (default), a field that is not in the entry raises ValueError.
        With strict=False, it is added as a value-only field (use metadata.update() when a type or
        other definition is needed).

        If a value is find.Ref(title=..., category_title=...), the ID to put in the link field is
        looked up (stops unless there is exactly one candidate).

        dry_run=True : do not write; return a plan.Plan showing what would change and how.
        record       : ChangeRecord (or dict / string). After writing, leave a change record as a comment.
        validate     : a schema (Schema). Check the fields being written and stop with SchemaError on
                       errors (warnings are logged and the write goes ahead). True uses the schema from
                       elab.use_schema(); False skips the check. None (default) follows
                       elab.use_schema(..., on_write=True).
        Returns None (plan.Plan with dry_run=True).
        """
        from .find import Ref

        values = {**(values or {}), **kwargs}
        if not values:
            return None
        schema = self._write_schema(validate)
        needs_plan = (
            dry_run or record is not None or schema is not None
            or any(isinstance(v, Ref) for v in values.values())
        )
        if not needs_plan:  # same as before (old values are not read)
            update = {"extra_fields": {k: {"value": v} for k, v in values.items()}}
            self._data = self._metadata.update(update, overwrite=False, strict_extra_fields=strict) or None
            return None
        plan = self._plan().update_fields(self._require_entry(), values, strict=strict)
        return self._finish(plan, schema, dry_run, record)

    def __setitem__(self, name: str, value: Any) -> None:
        self.update({name: value})

    def _finish(self, plan, schema, dry_run: bool, record: Any) -> Any:
        """Check (stop on errors), then return the plan for dry_run or run it otherwise."""
        if schema is not None:
            result = plan.check(schema)
            if dry_run:
                return plan
            for w in result.warnings:
                logger.warning("%s", w)
            result.raise_for_errors()
        if dry_run:
            return plan
        results = plan.execute(record=record, schema=False)
        first = results[0] if results else None
        self._data = first if isinstance(first, dict) and first else None
        return None

    # -- Schema and links

    def _require_entry(self):
        if self._entry is None:
            raise ValueError("This operation needs an entry (get it like elab.items.entry(5).fields)")
        return self._entry

    def _plan(self):
        from .plan import Plan

        return Plan(self._require_entry()._client)

    def _write_schema(self, validate: Any):
        """The schema to use before writing (None if none)."""
        if validate is False:
            return None
        if validate is not None and validate is not True:
            return validate
        client = getattr(self._entry, "_client", None)
        if validate is True or getattr(client, "validate_on_write", False) is True:
            schema = getattr(client, "schema", None)
            if schema is None and validate is True:
                raise ValueError("validate=True, but no schema has been set with elab.use_schema(schema)")
            return schema
        return None

    def validate(
        self,
        schema: Any = None,
        category: str | None = None,
        *,
        resolve: Any = True,
        context: dict | None = None,
    ):
        """Check the current fields against a schema and return a schema.ValidationResult.

        schema   : Schema (if omitted, the schema from elab.use_schema())
        category : if omitted, the entry's category (category_title)
        resolve  : if True (default), read the targets of link fields from the API and check their
                   category. A function is used to read them if given. None / False does not read them.
        """
        client = getattr(self._entry, "_client", None)
        schema = schema if schema is not None else getattr(client, "schema", None)
        if schema is None:
            raise ValueError("Pass a schema (or use elab.use_schema(schema))")
        label = None
        if self._entry is not None:
            label = f"{self._entry.kind}/{self._entry.id}"
            if category is None:
                raw = self._entry.raw()
                category = raw.get("category_title")
                self._data = metadata_of(raw)
        if resolve is True:
            resolve = entry_resolver(client) if client is not None else None
        elif resolve is False:
            resolve = None
        return schema.validate(self.definitions, category, resolve=resolve, context=context, entry=label)

    def set_link(
        self,
        name: str,
        target: int | str | None = None,
        *,
        title: Any = None,
        category_title: str | None = None,
        fields: Mapping[str, Any] | None = None,
        cache_dir: Any = None,
        also_link: bool = False,
        dry_run: bool = False,
        record: Any = None,
        validate: Any = None,
    ) -> Any:
        """Put the ID of an entry, found by name or conditions, in a link field (items / experiments type).

        target   : the ID, if known (only checks that it exists and its category matches)
        title / category_title / fields : search conditions (same as find_existing). Stops with
                   NotFoundError if there are no candidates, or AmbiguousError if there are two or
                   more (both are LinkResolutionError).
        If category_title is omitted and the schema from elab.use_schema() has a target category
        (target_category) for the field, that is used.
        also_link : if True, also add a link between the entries (links).
        Returns the ID that was set (plan.Plan with dry_run=True).
        """
        from .find import check_target, resolve_id

        entry = self._require_entry()
        client = entry._client
        definition = self.definitions.get(name)
        if definition is None:
            raise KeyError(f"{name!r} is not in extra_fields. Available fields: {', '.join(self.definitions)}")
        kind = (definition or {}).get("type") or "text"
        if kind not in ("items", "experiments"):
            raise ValueError(f"{name!r} is not a link type (items / experiments) ({kind})")
        if category_title is None:
            category_title = _target_category_from_schema(client, entry, name)
        namespace = client.items if kind == "items" else client.experiments
        if target is not None:
            check_target(namespace, target, category_title=category_title)
            target_id = int(target)
        else:
            target_id = resolve_id(namespace, title=title, category_title=category_title,
                                   fields=fields, cache_dir=cache_dir)
        plan = self._plan().update_fields(entry, {name: str(target_id)})
        if also_link:
            plan.add_link(entry, kind, target_id)
        out = self._finish(plan, self._write_schema(validate), dry_run, record)
        return plan if dry_run else (target_id if out is None else out)


def _target_category_from_schema(client, entry, name: str) -> str | None:
    """Read a field's target category from the schema set with elab.use_schema() (None if absent)."""
    schema = getattr(client, "schema", None)
    if schema is None:
        return None
    try:
        spec = schema.category(entry.raw().get("category_title")).fields.get(name)
    except (KeyError, ValueError):
        return None
    return (spec.target_category or None) if spec else None
