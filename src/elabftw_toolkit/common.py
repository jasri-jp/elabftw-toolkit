"""Helpers shared by Experiments and Resource items (search by title, links between entries, setting link fields, etc.)."""

from __future__ import annotations

import re
from typing import Any

import elabapi_python
from elabapi_python.rest import ApiException

from . import _compat, links, metadata_utils

__all__ = [
    "print_api_exception",
    "sanitize_filename",
    "find_item_by_title",
    "find_experiment_by_title",
    "resolve_item_id_by_title",
    "resolve_experiment_id_by_title",
    "safe_link_item_to_experiment",
    "safe_link_experiment_to_item",
    "safe_link_experiment_to_experiment",
    "safe_link_item_to_item",
    "set_item_field_in_experiment_by_id",
    "set_item_field_in_experiment",
    "set_item_field_in_experiment_and_link",
    "set_linked_experiment_field_in_experiment_by_id",
    "set_linked_experiment_field_in_experiment",
    "set_linked_experiment_field_in_experiment_and_link",
    "set_linked_item_field_in_item_by_id",
    "set_linked_item_field_in_item",
    "set_linked_item_field_in_item_and_link",
    "set_experiment_field_in_item_by_id",
    "set_experiment_field_in_item",
    "set_experiment_field_in_item_and_link",
]

# Internal functions

_ENTITY_TYPE_ALIASES = {
    "experiment": "experiments",
    "experiments": "experiments",
    "item": "items",
    "items": "items",
}


def _normalize_entity_type(entity_type: str) -> str:
    """Normalize an entity_type (experiment(s) / item(s)) to the value used by the eLabFTW API."""
    normalized = str(entity_type).strip().lower()

    if normalized not in _ENTITY_TYPE_ALIASES:
        raise ValueError(
            "entity_type must be one of: experiment(s), item(s). "
            f"Got: {entity_type!r}"
        )

    return _ENTITY_TYPE_ALIASES[normalized]


def _patch_entity_body(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    body: str,
):
    """Update the body of an Experiment or Item and return the API response."""
    entity_type = _normalize_entity_type(entity_type)
    entity_id = int(entity_id)

    update_body = {
        "body": body,
    }

    if entity_type == "experiments":
        api = _compat.api_class("ExperimentsApi")(api_client)
        return api.patch_experiment(
            body=update_body,
            id=entity_id,
        )

    api = _compat.api_class("ItemsApi")(api_client)
    return api.patch_item(
        body=update_body,
        id=entity_id,
    )


def _to_dict(data: Any) -> dict[str, Any]:
    """Convert an API response or model object to a dict."""
    if data is None:
        return {}
    if isinstance(data, dict):
        return dict(data)
    if hasattr(data, "to_dict") and callable(data.to_dict):
        return data.to_dict()
    if hasattr(data, "__dict__"):
        return vars(data)
    return {"value": data}


def _has_meaningful_metadata(metadata_dict: dict[str, Any]) -> bool:
    """Return True if there is any metadata worth saving."""
    return any(
        value not in (None, {}, [], "")
        for value in metadata_dict.values()
    )


DEFAULT_PAGE_SIZE = 500


def _read_all_pages(
    read_fn,
    *,
    limit: int | None = None,
    offset: int = 0,
    page_size: int = DEFAULT_PAGE_SIZE,
    **kwargs,
) -> list:
    """Call read_experiments / read_items etc. repeatedly with limit / offset and return all results.

    The eLabFTW list API caps the number of rows per response by a server setting,
    so a single call may be truncated. This sorts by id (descending), reads page by
    page, and stops at an empty page (each id is counted once).

    Parameters
    ----------
    read_fn : callable
        SDK list method that accepts limit / offset / order / sort.
    limit : int or None, optional
        Maximum number of rows to return. None means all.
    offset : int, optional
        Number of rows to skip from the start.
    page_size : int, optional
        Number of rows to request per call.
    **kwargs
        Extra arguments passed through to read_fn (q, category, state, etc.).
    """
    if limit is not None and int(limit) <= 0:
        return []

    page_size = max(1, int(page_size))
    kwargs.setdefault("order", "id")
    kwargs.setdefault("sort", "desc")

    rows: list = []
    seen: set = set()
    current_offset = max(0, int(offset))

    while True:
        request_size = page_size
        if limit is not None:
            request_size = min(page_size, int(limit) - len(rows))

        page = read_fn(limit=request_size, offset=current_offset, **kwargs) or []
        if not page:
            break

        new_rows = 0
        for row in page:
            row_id = getattr(row, "id", None)
            if row_id is None and isinstance(row, dict):
                row_id = row.get("id")
            key = row_id if row_id is not None else id(row)
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
            new_rows += 1

        if new_rows == 0:
            # Avoid looping forever when the server ignores offset and keeps returning the same page
            break

        current_offset += len(page)

        if limit is not None and len(rows) >= int(limit):
            break

    if limit is not None:
        rows = rows[: int(limit)]

    return rows


_EXISTING_LINK_KEYWORDS = (
    "already",
    "duplicate",
    "exists",
    "unique",
)

# Messages such as "not exist" or "foreign key" mean a real failure, not an existing link
_NOT_EXISTING_LINK_KEYWORDS = (
    "not exist",
    "not found",
    "foreign key",
    "no such",
)


def _is_existing_link_error(exc: Exception) -> bool:
    """Return True if the error looks like it was caused by an existing link.

    Both the status and the message are checked to cope with differences between
    eLabFTW / elabapi_python versions.

    - 409 (Conflict) is treated as an existing link.
    - Otherwise (including 400), it is treated as an existing link only when the
      message or body contains a word meaning existing or duplicate
      (already / duplicate / exists / unique) and no word such as "not exist" or
      "foreign key". A 400 with an empty body is not treated as an existing link,
      so real failures are not hidden.
    - If links.py wrapped the ApiException in a RuntimeError, the status / body of
      the original exception (__cause__) are checked as well.
    """
    sources = [exc]
    cause = getattr(exc, "__cause__", None)
    if cause is not None:
        sources.append(cause)

    status = None
    texts = []
    for source in sources:
        if status is None:
            status = getattr(source, "status", None)
        texts.append(str(source))
        body = getattr(source, "body", None)
        if body:
            if isinstance(body, bytes):
                body = body.decode("utf-8", errors="replace")
            texts.append(str(body))

    if status == 409:
        return True

    text = " ".join(texts).lower()

    if any(keyword in text for keyword in _NOT_EXISTING_LINK_KEYWORDS):
        return False

    return any(keyword in text for keyword in _EXISTING_LINK_KEYWORDS)


# Public functions

# -- General helpers

def print_api_exception(e):
    """
    Print the contents of an ApiException in a readable form.
    """
    print("     status =", getattr(e, "status", None))
    print("     reason =", getattr(e, "reason", None))

    if getattr(e, "body", None):
        print("     body =", e.body)

    print()


def sanitize_filename(text: str) -> str:
    """
    Replace characters that are not allowed in file names with safe ones.

    Parameters
    ----------
    text : str
        Text to use in a file name.

    Returns
    -------
    str
        Text that is safe to use as a file name.
    """
    return re.sub(r'[\\/:*?"<>|]', "_", str(text)).strip()


# -- find functions

def find_item_by_title(
    title: str,
    api_client,
    *,
    category_id: int | None = None,
    category_title: str | None = None,
):
    """Search Resource / Database items by title and return the single exact match.

    If category_id or category_title is given, the search is limited to that category.
    """
    if category_id is not None and category_title is not None:
        raise ValueError("category_id and category_title cannot be specified together.")

    items_api = _compat.api_class("ItemsApi")(api_client)

    read_fn = getattr(items_api, "read_items", None) or items_api.get_items

    try:
        items = _read_all_pages(read_fn, q=title)
    except TypeError:
        items = []
    except ApiException as exc:
        # A title containing parentheses etc. is parsed as eLabFTW search syntax and returns 400
        if getattr(exc, "status", None) != 400:
            raise
        items = []

    # If q (full-text search) finds no exact match, check titles across all entries
    # (q may miss titles that contain symbols, for example).
    if not any(getattr(x, "title", None) == title for x in items):
        items = _read_all_pages(read_fn)

    if not items:
        raise ValueError(f"Resource / Database item not found: {title}")

    candidates = [
        item for item in items
        if getattr(item, "title", None) == title
    ]

    if category_id is not None:
        candidates = [
            item for item in candidates
            if int(getattr(item, "category", -1)) == int(category_id)
        ]

    if category_title is not None:
        candidates = [
            item for item in candidates
            if getattr(item, "category_title", None) == category_title
        ]

    if len(candidates) == 1:
        return candidates[0]

    if len(candidates) > 1:
        found = [
            {
                "id": getattr(item, "id", None),
                "title": getattr(item, "title", None),
                "category": getattr(item, "category", None),
                "category_title": getattr(item, "category_title", None),
            }
            for item in candidates
        ]
        raise ValueError(
            f"Multiple Resource / Database items match the conditions: "
            f"title={title!r}, category_id={category_id}, "
            f"category_title={category_title!r}, candidates={found}"
        )

    all_candidates = [
        {
            "id": getattr(item, "id", None),
            "title": getattr(item, "title", None),
            "category": getattr(item, "category", None),
            "category_title": getattr(item, "category_title", None),
        }
        for item in items[:20]
    ]

    raise ValueError(
        f"No Resource / Database item matches the conditions: "
        f"title={title!r}, category_id={category_id}, "
        f"category_title={category_title!r}\n"
        f"Candidates: {all_candidates}"
    )


def find_experiment_by_title(
    title: str,
    api_client,
    *,
    category_id: int | None = None,
    category_title: str | None = None,
):
    """Search Experiments by title and return the single exact match.

    If category_id or category_title is given, the search is limited to that category.
    """
    if category_id is not None and category_title is not None:
        raise ValueError("category_id and category_title cannot be specified together.")

    experiments_api = _compat.api_class("ExperimentsApi")(api_client)

    read_fn = getattr(experiments_api, "read_experiments", None) or experiments_api.get_experiments

    try:
        experiments = _read_all_pages(read_fn, q=title)
    except TypeError:
        experiments = []
    except ApiException as exc:
        # A title containing parentheses etc. is parsed as eLabFTW search syntax and returns 400
        if getattr(exc, "status", None) != 400:
            raise
        experiments = []

    # If q (full-text search) finds no exact match, check titles across all entries
    # (q may miss titles that contain symbols, for example).
    if not any(getattr(x, "title", None) == title for x in experiments):
        experiments = _read_all_pages(read_fn)

    if not experiments:
        raise ValueError(f"Experiment not found: {title}")

    candidates = [
        experiment for experiment in experiments
        if getattr(experiment, "title", None) == title
    ]

    if category_id is not None:
        candidates = [
            experiment for experiment in candidates
            if int(getattr(experiment, "category", -1)) == int(category_id)
        ]

    if category_title is not None:
        candidates = [
            experiment for experiment in candidates
            if getattr(experiment, "category_title", None) == category_title
        ]

    if len(candidates) == 1:
        return candidates[0]

    if len(candidates) > 1:
        found = [
            {
                "id": getattr(experiment, "id", None),
                "title": getattr(experiment, "title", None),
                "category": getattr(experiment, "category", None),
                "category_title": getattr(experiment, "category_title", None),
                "date": getattr(experiment, "date", None),
                "fullname": getattr(experiment, "fullname", None),
            }
            for experiment in candidates
        ]
        raise ValueError(
            f"Multiple Experiments match the conditions: "
            f"title={title!r}, category_id={category_id}, "
            f"category_title={category_title!r}, candidates={found}"
        )

    all_candidates = [
        {
            "id": getattr(experiment, "id", None),
            "title": getattr(experiment, "title", None),
            "category": getattr(experiment, "category", None),
            "category_title": getattr(experiment, "category_title", None),
            "date": getattr(experiment, "date", None),
            "fullname": getattr(experiment, "fullname", None),
        }
        for experiment in experiments[:20]
    ]

    raise ValueError(
        f"No Experiment matches the conditions: "
        f"title={title!r}, category_id={category_id}, "
        f"category_title={category_title!r}\n"
        f"Candidates: {all_candidates}"
    )


# -- resolve functions

def resolve_item_id_by_title(
    item_title: str,
    api_client,
    *,
    category_id: int | None = None,
    category_title: str | None = None,
) -> int:
    """Resolve an item title to a single Resource / Database item ID."""
    linked_item = find_item_by_title(
        title=item_title,
        api_client=api_client,
        category_id=category_id,
        category_title=category_title,
    )

    linked_item_id = getattr(linked_item, "id", None)

    if linked_item_id is None:
        raise ValueError(
            "Could not get the ID of the linked Item: "
            f"item_title={item_title!r}"
        )

    return int(linked_item_id)


def resolve_experiment_id_by_title(
    linked_experiment_title: str,
    api_client,
    *,
    category_id: int | None = None,
    category_title: str | None = None,
) -> int:
    """Resolve an Experiment title to a single Experiment ID."""
    linked_experiment = find_experiment_by_title(
        title=linked_experiment_title,
        api_client=api_client,
        category_id=category_id,
        category_title=category_title,
    )

    linked_experiment_id = getattr(linked_experiment, "id", None)

    if linked_experiment_id is None:
        raise ValueError(
            "Could not get the ID of the linked Experiment: "
            f"linked_experiment_title={linked_experiment_title!r}"
        )
    return int(linked_experiment_id)


# -- safe_link functions

def safe_link_item_to_experiment(
    api_client,
    *,
    item_id: int,
    experiment_id: int,
    ignore_existing_link_error: bool,
    debug: bool,
) -> None:
    """Create a Resource / Database item -> Experiment link, tolerating an existing link."""
    try:
        links.item_links(
            api_client,
            item_id,
        ).add_experiment(
            experiment_id,
            debug=debug,
        )
    except Exception as exc:
        if ignore_existing_link_error and _is_existing_link_error(exc):
            if debug:
                print(
                    "Resource / Database item -> Experiment link already exists or was skipped: "
                    f"items/{item_id} -> experiments/{experiment_id}"
                )
            return

        raise


def safe_link_experiment_to_item(
    api_client,
    *,
    experiment_id: int,
    item_id: int,
    ignore_existing_link_error: bool,
    debug: bool,
) -> None:
    """Create an Experiment -> Resource / Database item link, tolerating an existing link."""
    try:
        links.experiment_links(
            api_client, 
            experiment_id
        ).add_item(
            item_id, 
            debug=debug
        )
    except Exception as exc:
        if ignore_existing_link_error and _is_existing_link_error(exc):
            if debug:
                print(
                    "Experiment -> Resource / Database Item link already exists or was skipped: "
                    f"experiments/{experiment_id} -> items/{item_id}"
                )
            return

        raise


def safe_link_experiment_to_experiment(
    api_client,
    *,
    source_experiment_id: int,
    target_experiment_id: int,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> None:
    """Create an Experiment -> Experiment link, tolerating an existing link."""
    try:
        links.experiment_links(
            api_client,
            source_experiment_id,
        ).add_experiment(
            target_experiment_id,
            debug=debug,
        )
    except Exception as exc:
        if ignore_existing_link_error and _is_existing_link_error(exc):
            if debug:
                print(
                    "Experiment -> Experiment link already exists or was skipped: "
                    f"experiments/{source_experiment_id} -> "
                    f"experiments/{target_experiment_id}"
                )
            return

        raise


def safe_link_item_to_item(
    api_client,
    *,
    source_item_id: int,
    target_item_id: int,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> None:
    """Create a Resource / Database item -> Resource / Database item link, tolerating an existing link."""
    try:
        links.item_links(
            api_client,
            source_item_id,
        ).add_item(
            target_item_id,
            debug=debug,
        )
    except Exception as exc:
        if ignore_existing_link_error and _is_existing_link_error(exc):
            if debug:
                print(
                    "Resource / Database item -> Resource / Database item link "
                    "already exists or was skipped: "
                    f"items/{source_item_id} -> items/{target_item_id}"
                )
            return

        raise

# set item field

def set_item_field_in_experiment_by_id(
    experiment_id: int,
    field_name: str,
    item_id: int | str,
    api_client,
    *,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Set an item ID in an existing items-type field of an Experiment's metadata."""
    if expected_group_id is not None and expected_group_name is not None:
        raise ValueError(
            "expected_group_id and expected_group_name cannot be specified together."
        )

    experiment_id = int(experiment_id)

    metadata_service = metadata_utils.experiment_metadata(
        api_client=api_client,
        experiment_id=experiment_id,
    )

    current_metadata = metadata_service.get()
    current_metadata = metadata_utils.normalize_metadata_for_elabftw(
        current_metadata
    )

    extra_fields = current_metadata.get("extra_fields", {}) or {}

    if field_name not in extra_fields:
        existing_fields = sorted(extra_fields.keys())
        raise ValueError(
            f"field_name={field_name!r} does not exist in metadata.extra_fields. "
            "Only fields defined in the template can be updated.\n"
            f"existing fields: {existing_fields}"
        )

    field = extra_fields[field_name]

    if not isinstance(field, dict):
        raise TypeError(
            f"metadata.extra_fields[{field_name!r}] is not a dict: "
            f"{type(field)}"
        )

    if field.get("type") != "items":
        raise ValueError(
            f"metadata.extra_fields[{field_name!r}] is not of type items."
            f" current type={field.get('type')!r}"
        )

    resolved_expected_group_id = None

    if expected_group_id is not None:
        resolved_expected_group_id = int(expected_group_id)
    elif expected_group_name is not None:
        resolved_expected_group_id = metadata_utils._resolve_group_id_by_name(
            current_metadata,
            expected_group_name,
        )

    if resolved_expected_group_id is not None:
        current_group_id = field.get("group_id")

        if current_group_id is None:
            raise ValueError(
                f"field_name={field_name!r} does not belong to a group."
                f" expected group_id={resolved_expected_group_id}"
            )

        if int(current_group_id) != int(resolved_expected_group_id):
            raise ValueError(
                f"field_name={field_name!r} has an unexpected group_id."
                f" current group_id={current_group_id}, "
                f"expected group_id={resolved_expected_group_id}"
            )

    if item_id is None:
        raise ValueError(
            f"Could not get the Resource / Database item ID: item_id={item_id!r}"
        )

    item_id = int(item_id)

    metadata_update = {
        "extra_fields": {
            field_name: {
                "value": str(item_id),
            }
        }
    }

    updated_metadata = metadata_service.update(
        metadata_update,
        overwrite=False,
        strict_extra_fields=strict_extra_fields,
    )

    if debug:
        print(
            "Resource / Database item field was updated: "
            f"experiment_id={experiment_id}, "
            f"field_name={field_name!r}, "
            f"item_id={item_id}"
        )

    return updated_metadata


def set_item_field_in_experiment(
    experiment_id: int,
    field_name: str,
    item_title: str,
    api_client,
    *,
    item_category_id: int | None = None,
    item_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Find a Resource / Database item by name and set its ID in an existing items-type metadata field."""

    item_id = resolve_item_id_by_title(
        item_title=item_title,
        api_client=api_client,
        category_id=item_category_id,
        category_title=item_category_title,
    )

    return set_item_field_in_experiment_by_id(
        experiment_id=experiment_id,
        field_name=field_name,
        item_id=item_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        debug=debug,
    )


def set_item_field_in_experiment_and_link(
    experiment_id: int,
    field_name: str,
    item_title: str,
    api_client,
    *,
    item_category_id: int | None = None,
    item_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    link_back_to_experiment: bool = False,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Update an items field in the metadata and also create an Experiment -> Resource / Database Item link."""

    item_id = resolve_item_id_by_title(
        item_title=item_title,
        api_client=api_client,
        category_id=item_category_id,
        category_title=item_category_title,
    )

    updated_metadata = set_item_field_in_experiment_by_id(
        experiment_id=experiment_id,
        field_name=field_name,
        item_id=item_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        debug=debug,
    )

    safe_link_experiment_to_item(
        api_client=api_client,
        experiment_id=int(experiment_id),
        item_id=item_id,
        ignore_existing_link_error=ignore_existing_link_error,
        debug=debug,
    )

    if link_back_to_experiment:
        safe_link_item_to_experiment(
            api_client=api_client,
            item_id=item_id,
            experiment_id=int(experiment_id),
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )

    return updated_metadata


# -- set linked experiment field

def set_linked_experiment_field_in_experiment_by_id(
    experiment_id: int,
    field_name: str,
    linked_experiment_id: int,
    api_client,
    *,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
) -> dict[str, Any]:
    """ Set a linked Experiment ID in an existing experiment-link field of an Experiment's metadata."""
    if expected_group_id is not None and expected_group_name is not None:
        raise ValueError(
            "expected_group_id and expected_group_name cannot be specified together."
        )

    experiment_id = int(experiment_id)

    metadata_service = metadata_utils.experiment_metadata(
        api_client=api_client,
        experiment_id=experiment_id,
    )

    current_metadata = metadata_service.get()
    current_metadata = metadata_utils.normalize_metadata_for_elabftw(
        current_metadata
    )

    extra_fields = current_metadata.get("extra_fields", {}) or {}

    if field_name not in extra_fields:
        existing_fields = sorted(extra_fields.keys())
        raise ValueError(
            f"field_name={field_name!r} does not exist in metadata.extra_fields. "
            "Only fields defined in the template can be updated.\n"
            f"existing fields: {existing_fields}"
        )

    field = extra_fields[field_name]

    if not isinstance(field, dict):
        raise TypeError(
            f"metadata.extra_fields[{field_name!r}] is not a dict: "
            f"{type(field)}"
        )

    field_type = field.get("type")

    if field_type not in allowed_field_types:
        raise ValueError(
            f"metadata.extra_fields[{field_name!r}] is not an Experiment link type."
            f" current type={field_type!r}, "
            f"allowed types={allowed_field_types!r}"
        )

    resolved_expected_group_id = None

    if expected_group_id is not None:
        resolved_expected_group_id = int(expected_group_id)
    elif expected_group_name is not None:
        resolved_expected_group_id = metadata_utils._resolve_group_id_by_name(
            current_metadata,
            expected_group_name,
        )

    if resolved_expected_group_id is not None:
        current_group_id = field.get("group_id")

        if current_group_id is None:
            raise ValueError(
                f"field_name={field_name!r} does not belong to a group."
                f" expected group_id={resolved_expected_group_id}"
            )

        if int(current_group_id) != int(resolved_expected_group_id):
            raise ValueError(
                f"field_name={field_name!r} has an unexpected group_id."
                f" current group_id={current_group_id}, "
                f"expected group_id={resolved_expected_group_id}"
            )

    if linked_experiment_id is None:
        raise ValueError(
            "Could not get the ID of the linked Experiment: "
            f"linked_experiment_id={linked_experiment_id!r}"
        )

    linked_experiment_id = int(linked_experiment_id)

    metadata_update = {
        "extra_fields": {
            field_name: {
                "value": str(linked_experiment_id),
            }
        }
    }

    return metadata_service.update(
        metadata_update,
        overwrite=False,
        strict_extra_fields=strict_extra_fields,
    )


def set_linked_experiment_field_in_experiment(
    experiment_id: int,
    field_name: str,
    linked_experiment_title: str,
    api_client,
    *,
    linked_experiment_category_id: int | None = None,
    linked_experiment_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
) -> dict[str, Any]:
    """Find an Experiment by title and set its ID in a metadata field."""

    linked_experiment_id = resolve_experiment_id_by_title(
        linked_experiment_title=linked_experiment_title,
        api_client=api_client,
        category_id=linked_experiment_category_id,
        category_title=linked_experiment_category_title,
    )

    return set_linked_experiment_field_in_experiment_by_id(
        experiment_id=experiment_id,
        field_name=field_name,
        linked_experiment_id=linked_experiment_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        allowed_field_types=allowed_field_types,
    )


def set_linked_experiment_field_in_experiment_and_link(
    experiment_id: int,
    field_name: str,
    linked_experiment_title: str,
    api_client,
    *,
    linked_experiment_category_id: int | None = None,
    linked_experiment_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
    link_back_to_source_experiment: bool = False,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Set an Experiment ID in an Experiment-link field of an Experiment's metadata and create the link.

    This function does the following:

    1. Find the linked Experiment by linked_experiment_title.
    2. Set the linked Experiment ID in the given field of the source Experiment's metadata.
    3. Create the source Experiment -> linked Experiment link.
    4. If link_back_to_source_experiment=True, also create the reverse link.
    """
    experiment_id = int(experiment_id)

    linked_experiment_id = resolve_experiment_id_by_title(
        linked_experiment_title=linked_experiment_title,
        api_client=api_client,
        category_id=linked_experiment_category_id,
        category_title=linked_experiment_category_title,
    )

    updated_metadata = set_linked_experiment_field_in_experiment_by_id(
        experiment_id=experiment_id,
        field_name=field_name,
        linked_experiment_id=linked_experiment_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        allowed_field_types=allowed_field_types,
    )

    safe_link_experiment_to_experiment(
        api_client=api_client,
        source_experiment_id=experiment_id,
        target_experiment_id=linked_experiment_id,
        ignore_existing_link_error=ignore_existing_link_error,
        debug=debug,
    )

    if link_back_to_source_experiment:
        safe_link_experiment_to_experiment(
            api_client=api_client,
            source_experiment_id=linked_experiment_id,
            target_experiment_id=experiment_id,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )

    if debug:
        print(
            "Linked experiment field was updated and experiment link was created: "
            f"experiment_id={experiment_id}, "
            f"field_name={field_name!r}, "
            f"linked_experiment_title={linked_experiment_title!r}, "
            f"linked_experiment_id={linked_experiment_id}, "
            f"linked_experiment_category_id={linked_experiment_category_id}, "
            f"linked_experiment_category_title={linked_experiment_category_title!r}, "
            f"link_back_to_source_experiment={link_back_to_source_experiment}"
        )

    return updated_metadata


# set linked item field in item

def set_linked_item_field_in_item_by_id(
    item_id: int,
    field_name: str,
    linked_item_id: int | str,
    api_client,
    *,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Set a linked item ID in an existing items-type field of an Item's metadata."""
    if expected_group_id is not None and expected_group_name is not None:
        raise ValueError(
            "expected_group_id and expected_group_name cannot be specified together."
        )

    item_id = int(item_id)

    metadata_service = metadata_utils.item_metadata(
        api_client=api_client,
        item_id=item_id,
    )

    current_metadata = metadata_service.get()
    current_metadata = metadata_utils.normalize_metadata_for_elabftw(
        current_metadata
    )

    extra_fields = current_metadata.get("extra_fields", {}) or {}

    if field_name not in extra_fields:
        existing_fields = sorted(extra_fields.keys())
        raise ValueError(
            f"field_name={field_name!r} does not exist in metadata.extra_fields. "
            "Only fields defined in the template can be updated.\n"
            f"existing fields: {existing_fields}"
        )

    field = extra_fields[field_name]

    if not isinstance(field, dict):
        raise TypeError(
            f"metadata.extra_fields[{field_name!r}] is not a dict: "
            f"{type(field)}"
        )

    if field.get("type") != "items":
        raise ValueError(
            f"metadata.extra_fields[{field_name!r}] is not of type items."
            f" current type={field.get('type')!r}"
        )

    resolved_expected_group_id = None

    if expected_group_id is not None:
        resolved_expected_group_id = int(expected_group_id)
    elif expected_group_name is not None:
        resolved_expected_group_id = metadata_utils._resolve_group_id_by_name(
            current_metadata,
            expected_group_name,
        )

    if resolved_expected_group_id is not None:
        current_group_id = field.get("group_id")

        if current_group_id is None:
            raise ValueError(
                f"field_name={field_name!r} does not belong to a group."
                f" expected group_id={resolved_expected_group_id}"
            )

        if int(current_group_id) != int(resolved_expected_group_id):
            raise ValueError(
                f"field_name={field_name!r} has an unexpected group_id."
                f" current group_id={current_group_id}, "
                f"expected group_id={resolved_expected_group_id}"
            )

    if linked_item_id is None:
        raise ValueError(
            f"Could not get the ID of the linked item: linked_item_id={linked_item_id!r}"
        )

    linked_item_id = int(linked_item_id)

    metadata_update = {
        "extra_fields": {
            field_name: {
                "value": str(linked_item_id),
            }
        }
    }

    updated_metadata = metadata_service.update(
        metadata_update,
        overwrite=False,
        strict_extra_fields=strict_extra_fields,
    )

    if debug:
        print(
            "Linked item field was updated: "
            f"item_id={item_id}, "
            f"field_name={field_name!r}, "
            f"linked_item_id={linked_item_id}"
        )

    return updated_metadata


def set_linked_item_field_in_item(
    item_id: int,
    field_name: str,
    linked_item_title: str,
    api_client,
    *,
    linked_item_category_id: int | None = None,
    linked_item_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Find the linked item by title and set its ID in an items-type field of an Item's metadata."""
    linked_item_id = resolve_item_id_by_title(
        item_title=linked_item_title,
        api_client=api_client,
        category_id=linked_item_category_id,
        category_title=linked_item_category_title,
    )

    return set_linked_item_field_in_item_by_id(
        item_id=item_id,
        field_name=field_name,
        linked_item_id=linked_item_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        debug=debug,
    )


def set_linked_item_field_in_item_and_link(
    item_id: int,
    field_name: str,
    linked_item_title: str,
    api_client,
    *,
    linked_item_category_id: int | None = None,
    linked_item_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    link_back_to_source_item: bool = False,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Update an items-type field of an Item's metadata and also create an Item -> Item link."""
    item_id = int(item_id)

    linked_item_id = resolve_item_id_by_title(
        item_title=linked_item_title,
        api_client=api_client,
        category_id=linked_item_category_id,
        category_title=linked_item_category_title,
    )

    updated_metadata = set_linked_item_field_in_item_by_id(
        item_id=item_id,
        field_name=field_name,
        linked_item_id=linked_item_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        debug=debug,
    )

    safe_link_item_to_item(
        api_client=api_client,
        source_item_id=item_id,
        target_item_id=linked_item_id,
        ignore_existing_link_error=ignore_existing_link_error,
        debug=debug,
    )

    if link_back_to_source_item:
        safe_link_item_to_item(
            api_client=api_client,
            source_item_id=linked_item_id,
            target_item_id=item_id,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )

    return updated_metadata


def set_experiment_field_in_item_by_id(
    item_id: int,
    field_name: str,
    experiment_id: int | str,
    api_client,
    *,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
    debug: bool = False,
) -> dict[str, Any]:
    """Set an Experiment ID in an existing Experiment-link field of an Item's metadata.

    Parameters
    ----------
    item_id : int
        ID of the Resource / Database item to update.
    field_name : str
        Name of the metadata.extra_fields field to update.
    experiment_id : int or str
        Experiment ID to set.
    api_client
        eLabFTW API client.
    expected_group_id : int or None, optional
        Group ID the field is expected to belong to.
    expected_group_name : str or None, optional
        Group name the field is expected to belong to.
    strict_extra_fields : bool, optional
        If True, updating extra_fields that do not exist is not allowed.
    allowed_field_types : tuple of str, optional
        Field types allowed as an Experiment link field.
    debug : bool, optional
        If True, print diagnostic output.

    Returns
    -------
    dict[str, Any]
        The updated metadata.
    """
    if expected_group_id is not None and expected_group_name is not None:
        raise ValueError(
            "expected_group_id and expected_group_name cannot be specified together."
        )

    item_id = int(item_id)

    metadata_service = metadata_utils.item_metadata(
        api_client=api_client,
        item_id=item_id,
    )

    current_metadata = metadata_service.get()
    current_metadata = metadata_utils.normalize_metadata_for_elabftw(
        current_metadata
    )

    extra_fields = current_metadata.get("extra_fields", {}) or {}

    if field_name not in extra_fields:
        existing_fields = sorted(extra_fields.keys())
        raise ValueError(
            f"field_name={field_name!r} does not exist in metadata.extra_fields. "
            "Only fields defined in the template can be updated.\n"
            f"existing fields: {existing_fields}"
        )

    field = extra_fields[field_name]

    if not isinstance(field, dict):
        raise TypeError(
            f"metadata.extra_fields[{field_name!r}] is not a dict: "
            f"{type(field)}"
        )

    field_type = field.get("type")

    if field_type not in allowed_field_types:
        raise ValueError(
            f"metadata.extra_fields[{field_name!r}] is not an Experiment link type."
            f" current type={field_type!r}, "
            f"allowed types={allowed_field_types!r}"
        )

    resolved_expected_group_id = None

    if expected_group_id is not None:
        resolved_expected_group_id = int(expected_group_id)
    elif expected_group_name is not None:
        resolved_expected_group_id = metadata_utils._resolve_group_id_by_name(
            current_metadata,
            expected_group_name,
        )

    if resolved_expected_group_id is not None:
        current_group_id = field.get("group_id")

        if current_group_id is None:
            raise ValueError(
                f"field_name={field_name!r} does not belong to a group."
                f" expected group_id={resolved_expected_group_id}"
            )

        if int(current_group_id) != int(resolved_expected_group_id):
            raise ValueError(
                f"field_name={field_name!r} has an unexpected group_id."
                f" current group_id={current_group_id}, "
                f"expected group_id={resolved_expected_group_id}"
            )

    if experiment_id is None:
        raise ValueError(
            f"Could not get the Experiment ID: experiment_id={experiment_id!r}"
        )

    experiment_id = int(experiment_id)

    metadata_update = {
        "extra_fields": {
            field_name: {
                "value": str(experiment_id),
            }
        }
    }

    updated_metadata = metadata_service.update(
        metadata_update,
        overwrite=False,
        strict_extra_fields=strict_extra_fields,
    )

    if debug:
        print(
            "Experiment field in item metadata was updated: "
            f"item_id={item_id}, "
            f"field_name={field_name!r}, "
            f"experiment_id={experiment_id}"
        )

    return updated_metadata


def set_experiment_field_in_item(
    item_id: int,
    field_name: str,
    experiment_title: str,
    api_client,
    *,
    experiment_category_id: int | None = None,
    experiment_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
    debug: bool = False,
) -> dict[str, Any]:
    """Find an Experiment by title and set its ID in an Experiment-link field of an Item's metadata.

    Parameters
    ----------
    item_id : int
        ID of the Resource / Database item to update.
    field_name : str
        Name of the metadata.extra_fields field to update.
    experiment_title : str
        Title of the Experiment to set.
    api_client
        eLabFTW API client.
    experiment_category_id : int or None, optional
        Filter the search results by Experiment category ID.
    experiment_category_title : str or None, optional
        Filter the search results by Experiment category title.
    expected_group_id : int or None, optional
        Group ID the field is expected to belong to.
    expected_group_name : str or None, optional
        Group name the field is expected to belong to.
    strict_extra_fields : bool, optional
        If True, updating extra_fields that do not exist is not allowed.
    allowed_field_types : tuple of str, optional
        Field types allowed as an Experiment link field.
    debug : bool, optional
        If True, print diagnostic output.

    Returns
    -------
    dict[str, Any]
        The updated metadata.
    """
    experiment_id = resolve_experiment_id_by_title(
        linked_experiment_title=experiment_title,
        api_client=api_client,
        category_id=experiment_category_id,
        category_title=experiment_category_title,
    )

    return set_experiment_field_in_item_by_id(
        item_id=item_id,
        field_name=field_name,
        experiment_id=experiment_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        allowed_field_types=allowed_field_types,
        debug=debug,
    )


def set_experiment_field_in_item_and_link(
    item_id: int,
    field_name: str,
    experiment_title: str,
    api_client,
    *,
    experiment_category_id: int | None = None,
    experiment_category_title: str | None = None,
    expected_group_id: int | None = None,
    expected_group_name: str | None = None,
    strict_extra_fields: bool = True,
    allowed_field_types: tuple[str, ...] = ("experiments",),
    link_back_to_item: bool = False,
    ignore_existing_link_error: bool = True,
    debug: bool = False,
) -> dict[str, Any]:
    """Update an Experiment-link field of an Item's metadata and also create an Item -> Experiment link.

    This function does the following:

    1. Find the linked Experiment by experiment_title.
    2. Set the Experiment ID in the given field of the source Item's metadata.
    3. Create the source Item -> Experiment link.
    4. If link_back_to_item=True, also create the reverse Experiment -> Item link.

    Parameters
    ----------
    item_id : int
        ID of the Resource / Database item to update.
    field_name : str
        Name of the metadata.extra_fields field to update.
    experiment_title : str
        Title of the Experiment to set and link.
    api_client
        eLabFTW API client.
    experiment_category_id : int or None, optional
        Filter the search results by Experiment category ID.
    experiment_category_title : str or None, optional
        Filter the search results by Experiment category title.
    expected_group_id : int or None, optional
        Group ID the field is expected to belong to.
    expected_group_name : str or None, optional
        Group name the field is expected to belong to.
    strict_extra_fields : bool, optional
        If True, updating extra_fields that do not exist is not allowed.
    allowed_field_types : tuple of str, optional
        Field types allowed as an Experiment link field.
    link_back_to_item : bool, optional
        If True, also create the reverse Experiment -> Item link.
    ignore_existing_link_error : bool, optional
        If True, ignore errors caused by an existing link.
    debug : bool, optional
        If True, print diagnostic output.

    Returns
    -------
    dict[str, Any]
        The updated metadata.
    """
    item_id = int(item_id)

    experiment_id = resolve_experiment_id_by_title(
        linked_experiment_title=experiment_title,
        api_client=api_client,
        category_id=experiment_category_id,
        category_title=experiment_category_title,
    )

    updated_metadata = set_experiment_field_in_item_by_id(
        item_id=item_id,
        field_name=field_name,
        experiment_id=experiment_id,
        api_client=api_client,
        expected_group_id=expected_group_id,
        expected_group_name=expected_group_name,
        strict_extra_fields=strict_extra_fields,
        allowed_field_types=allowed_field_types,
        debug=debug,
    )

    safe_link_item_to_experiment(
        api_client=api_client,
        item_id=item_id,
        experiment_id=experiment_id,
        ignore_existing_link_error=ignore_existing_link_error,
        debug=debug,
    )

    if link_back_to_item:
        safe_link_experiment_to_item(
            api_client=api_client,
            experiment_id=experiment_id,
            item_id=item_id,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )

    if debug:
        print(
            "Experiment field in item metadata was updated and item -> experiment "
            "link was created: "
            f"item_id={item_id}, "
            f"field_name={field_name!r}, "
            f"experiment_title={experiment_title!r}, "
            f"experiment_id={experiment_id}, "
            f"experiment_category_id={experiment_category_id}, "
            f"experiment_category_title={experiment_category_title!r}, "
            f"link_back_to_item={link_back_to_item}"
        )

    return updated_metadata

