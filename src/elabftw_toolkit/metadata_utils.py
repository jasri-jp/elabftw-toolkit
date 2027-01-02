"""Read and write metadata (extra_fields and structured metadata) of Experiments and Resource items."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import elabapi_python

from . import _http

__all__ = [
    "experiment_metadata",
    "item_metadata",
    "normalize_metadata_for_elabftw",
    "deep_merge",
]


DEFAULT_STRUCTURED_METADATA_KEY = "structured_metadata"

_RESERVED_METADATA_KEYS = {
    "extra_fields",
    "elabftw",
    "extra_fields_groups",
    "extra_fields_groups_list",
    "groups",
}

_ALLOWED_ENDPOINTS = {
    "experiments",
    "items",
}


# =============================================================================
# Shared functions
# =============================================================================

def normalize_metadata_for_elabftw(metadata: dict[str, Any]) -> dict[str, Any]:
    """Prepare metadata in a form suitable for saving to eLabFTW.

    Parameters
    ----------
    metadata : dict[str, Any]
        Metadata to normalize.

    Returns
    -------
    dict[str, Any]
        Normalized metadata.
    """
    metadata = deepcopy(metadata)

    # Drop elabftw from what is saved when it is None
    if metadata.get("elabftw") is None:
        metadata.pop("elabftw", None)

    # Replace extra_fields with an empty dict when it is None
    if metadata.get("extra_fields") is None:
        metadata["extra_fields"] = {}

    return metadata


def deep_merge(
    base: dict[str, Any],
    update: dict[str, Any],
) -> dict[str, Any]:
    """Merge dicts recursively.

    When a key exists in both, the value from update wins.

    Parameters
    ----------
    base : dict[str, Any]
        Base dict.
    update : dict[str, Any]
        Dict whose values overwrite or are added to base.

    Returns
    -------
    dict[str, Any]
        Merged dict.
    """
    merged = deepcopy(base)

    for key, value in update.items():
        if (
            key in merged
            and isinstance(merged[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)

    return merged


# =============================================================================
# Internal helpers
# =============================================================================

def _validate_endpoint(endpoint: str) -> None:
    """Check the endpoint name for metadata operations."""
    if endpoint not in _ALLOWED_ENDPOINTS:
        raise ValueError(
            f"endpoint must be one of {_ALLOWED_ENDPOINTS}, but got {endpoint!r}"
        )


def _parse_metadata(metadata: Any) -> dict[str, Any]:
    """Convert eLabFTW metadata into a dict."""
    if metadata is None or metadata == "":
        return {}

    if isinstance(metadata, dict):
        return metadata

    if isinstance(metadata, str):
        try:
            parsed = json.loads(metadata)
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Existing metadata cannot be parsed as JSON."
            ) from exc

        if parsed is None:
            return {}

        if not isinstance(parsed, dict):
            raise ValueError(
                "The top level of the existing metadata is not a dict/object."
            )

        return parsed

    # Handle elabapi_python Metadata objects
    if hasattr(metadata, "to_dict"):
        parsed = metadata.to_dict()

        if parsed is None:
            return {}

        if not isinstance(parsed, dict):
            raise ValueError(
                f"metadata.to_dict() did not return a dict: {type(parsed)}"
            )

        return parsed

    # Just in case: an object with an extra_fields attribute
    if hasattr(metadata, "extra_fields"):
        extra_fields = metadata.extra_fields

        if extra_fields is None:
            return {}

        return {"extra_fields": extra_fields}

    raise TypeError(f"Unexpected metadata type: {type(metadata)}")


def _validate_extra_fields_exist(
    current_metadata: dict[str, Any],
    metadata_update: dict[str, Any],
) -> None:
    """Check that the extra_fields in metadata_update exist in the existing metadata.

    Raises ValueError if any field does not exist.
    """
    update_extra_fields = metadata_update.get("extra_fields", {})

    if not update_extra_fields:
        return

    current_extra_fields = current_metadata.get("extra_fields", {})

    if current_extra_fields is None:
        current_extra_fields = {}

    if not isinstance(current_extra_fields, dict):
        raise TypeError(
            "current_metadata['extra_fields'] must be dict, "
            f"but got {type(current_extra_fields)}"
        )

    missing_fields = [
        field_name
        for field_name in update_extra_fields.keys()
        if field_name not in current_extra_fields
    ]

    if missing_fields:
        existing_fields = sorted(current_extra_fields.keys())

        raise ValueError(
            "metadata_update contains fields that do not exist in the existing metadata.extra_fields.\n"
            f"missing fields: {missing_fields}\n"
            f"existing fields: {existing_fields}"
        )


def _metadata_update_has_group_name(metadata_update: dict[str, Any]) -> bool:
    """Check whether metadata_update specifies any group_name."""
    extra_fields = metadata_update.get("extra_fields", {})

    if not isinstance(extra_fields, dict):
        return False

    return any(
        isinstance(field, dict) and "group_name" in field
        for field in extra_fields.values()
    )


def _validate_structured_metadata_key(metadata_key: str) -> None:
    """Check that the name can be used as a structured metadata key."""
    if not isinstance(metadata_key, str):
        raise TypeError(
            f"metadata_key must be str, but got {type(metadata_key)}"
        )

    if metadata_key.strip() == "":
        raise ValueError("metadata_key must not be empty.")

    if metadata_key in _RESERVED_METADATA_KEYS:
        raise ValueError(
            f"{metadata_key!r} is a key reserved by eLabFTW, "
            "so it cannot be used as a structured metadata key."
        )


def _get_extra_field_groups(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    """Get the extra field group definitions from metadata.

    The location of the group definitions may differ by eLabFTW version and how the data was fetched,
    so several candidates are checked.
    """
    candidates = []

    elabftw_info = metadata.get("elabftw")

    if isinstance(elabftw_info, dict):
        candidates.extend(
            [
                elabftw_info.get("extra_fields_groups"),
                elabftw_info.get("extra_fields_groups_list"),
                elabftw_info.get("groups"),
            ]
        )

    candidates.extend(
        [
            metadata.get("extra_fields_groups"),
            metadata.get("extra_fields_groups_list"),
            metadata.get("groups"),
        ]
    )

    for candidate in candidates:
        if isinstance(candidate, list):
            return candidate

    return []


def _resolve_group_id_by_name(
    metadata: dict[str, Any],
    group_name: str,
) -> int:
    """Get the group_id for a group_name."""
    groups = _get_extra_field_groups(metadata)

    matches = [
        group for group in groups
        if isinstance(group, dict) and group.get("name") == group_name
    ]

    if len(matches) == 1:
        group_id = matches[0].get("id")

        if group_id is None:
            raise ValueError(
                f"group_name={group_name!r} was found but has no id: "
                f"{matches[0]}"
            )

        return int(group_id)

    if len(matches) > 1:
        raise ValueError(
            f"More than one group matches group_name={group_name!r}: {matches}"
        )

    available_groups = [
        {
            "id": group.get("id"),
            "name": group.get("name"),
        }
        for group in groups
        if isinstance(group, dict)
    ]

    raise ValueError(
        f"No group matches group_name={group_name!r}.\n"
        f"available groups: {available_groups}"
    )


def _replace_group_name_with_group_id(
    metadata_update: dict[str, Any],
    current_metadata: dict[str, Any],
) -> dict[str, Any]:
    """Replace group_name with group_id in metadata_update.

    group_name is not kept in the metadata that is saved.
    """
    update = deepcopy(metadata_update)

    extra_fields = update.get("extra_fields", {})

    if not isinstance(extra_fields, dict):
        return update

    for _field_name, field in extra_fields.items():
        if not isinstance(field, dict):
            continue

        group_name = field.pop("group_name", None)

        if group_name is not None:
            field["group_id"] = _resolve_group_id_by_name(
                current_metadata,
                group_name,
            )

    return update


# =============================================================================
# Metadata operations shared by Experiments and Items
# =============================================================================

def _get_metadata(
    endpoint: str,
    entity_id: int | str,
    api_client,
) -> dict[str, Any]:
    """Get Experiment / Item metadata from the eLabFTW API over raw HTTP.

    Parameters
    ----------
    endpoint : {"experiments", "items"}
        Endpoint to read from.
    entity_id : int or str
        Experiment ID or Item ID.
    api_client
        eLabFTW API client。

    Returns
    -------
    dict[str, Any]
        The metadata.
    """
    _validate_endpoint(endpoint)

    entity_id = int(entity_id)

    base_url = api_client.configuration.host.rstrip("/")
    api_key = api_client.configuration.api_key["api_key"]

    response = _http.get(
        f"{base_url}/{endpoint}/{entity_id}",
        api_client=api_client,
        headers={
            "Authorization": api_key,
            "Accept": "application/json",
        },
    )
    response.raise_for_status()

    data = response.json()

    if isinstance(data.get("metadata_decoded"), dict):
        return data["metadata_decoded"]

    metadata = data.get("metadata")

    return _parse_metadata(metadata)


def _update_metadata(
    endpoint: str,
    entity_id: int | str,
    metadata_update: dict[str, Any],
    api_client,
    *,
    overwrite: bool = False,
    strict_extra_fields: bool = True,
) -> dict[str, Any]:
    """Safely update Experiment / Item metadata.

    Parameters
    ----------
    endpoint : {"experiments", "items"}
        Endpoint to update.
    entity_id : int or str
        Experiment ID or Item ID.
    metadata_update : dict[str, Any]
        Metadata to write.
    api_client
        eLabFTW API client。
    overwrite : bool, optional
        If True, replace the whole existing metadata with metadata_update.
        If False, deep-merge it into the existing metadata.
    strict_extra_fields : bool, optional
        If True, check that the extra_fields in metadata_update
        exist in the existing metadata.

    Returns
    -------
    dict[str, Any]
        The updated metadata.
    """
    _validate_endpoint(endpoint)

    entity_id = int(entity_id)

    base_url = api_client.configuration.host.rstrip("/")
    api_key = api_client.configuration.api_key["api_key"]

    if overwrite:
        # overwrite=True does not read the existing metadata, so group_name cannot be resolved.
        # Use overwrite=False to use group_name.
        new_metadata = deepcopy(metadata_update)

        if _metadata_update_has_group_name(new_metadata):
            raise ValueError(
                "group_name cannot be resolved to group_id with overwrite=True. "
                "Use overwrite=False to use group_name."
            )

    else:
        current_metadata = _get_metadata(
            endpoint=endpoint,
            entity_id=entity_id,
            api_client=api_client,
        )
        current_metadata = normalize_metadata_for_elabftw(current_metadata)

        metadata_update = _replace_group_name_with_group_id(
            metadata_update=metadata_update,
            current_metadata=current_metadata,
        )

        if strict_extra_fields:
            _validate_extra_fields_exist(
                current_metadata=current_metadata,
                metadata_update=metadata_update,
            )

        new_metadata = deep_merge(current_metadata, metadata_update)

    new_metadata = normalize_metadata_for_elabftw(new_metadata)

    payload = {
        "metadata": json.dumps(new_metadata, ensure_ascii=False),
    }

    response = _http.patch(
        f"{base_url}/{endpoint}/{entity_id}",
        api_client=api_client,
        headers={
            "Authorization": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        json=payload,
    )
    response.raise_for_status()

    return _get_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        api_client=api_client,
    )


# =============================================================================
# Structured metadata operations shared by Experiments and Items
# =============================================================================

def _get_structured_metadata(
    endpoint: str,
    entity_id: int | str,
    api_client,
    *,
    metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
    default: Any | None = None,
) -> Any:
    """Get structured metadata from Experiment / Item metadata."""
    _validate_structured_metadata_key(metadata_key)

    metadata = _get_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        api_client=api_client,
    )

    return metadata.get(metadata_key, default)


def _update_structured_metadata(
    endpoint: str,
    entity_id: int | str,
    structured_metadata: dict[str, Any],
    api_client,
    *,
    metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Update structured metadata in Experiment / Item metadata.

    `extra_fields` is kept.
    """
    _validate_structured_metadata_key(metadata_key)

    if not isinstance(structured_metadata, dict):
        raise TypeError(
            f"structured_metadata must be dict, but got {type(structured_metadata)}"
        )

    current_metadata = _get_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        api_client=api_client,
    )
    current_metadata = normalize_metadata_for_elabftw(current_metadata)

    current_structured_metadata = current_metadata.get(metadata_key, {})

    if current_structured_metadata is None:
        current_structured_metadata = {}

    if overwrite:
        new_structured_metadata = deepcopy(structured_metadata)

    else:
        if not isinstance(current_structured_metadata, dict):
            raise TypeError(
                f"Existing metadata[{metadata_key!r}] is not a dict: "
                f"{type(current_structured_metadata)}"
            )

        new_structured_metadata = deep_merge(
            current_structured_metadata,
            structured_metadata,
        )

    # Replace only metadata_key in the fetched metadata, then write the whole thing.
    # (A deep merge would keep existing structured metadata keys even with overwrite=True.)
    current_metadata[metadata_key] = new_structured_metadata

    return _update_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        metadata_update=current_metadata,
        api_client=api_client,
        overwrite=True,
        strict_extra_fields=False,
    )


def _delete_structured_metadata(
    endpoint: str,
    entity_id: int | str,
    api_client,
    *,
    metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
) -> dict[str, Any]:
    """Delete structured metadata from Experiment / Item metadata."""
    _validate_structured_metadata_key(metadata_key)

    metadata = _get_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        api_client=api_client,
    )
    metadata = normalize_metadata_for_elabftw(metadata)

    if metadata_key not in metadata:
        return metadata

    metadata.pop(metadata_key)

    return _update_metadata(
        endpoint=endpoint,
        entity_id=entity_id,
        metadata_update=metadata,
        api_client=api_client,
        overwrite=True,
        strict_extra_fields=False,
    )


# =============================================================================
# obsolete functions
# =============================================================================

def _normalize_metadata(metadata):
    """Normalize metadata into a form that can be used as a dict.

    Notes
    -----
    Old helper kept for compatibility.
    New code should use _parse_metadata().
    """
    if metadata is None:
        return None

    if isinstance(metadata, str):
        if metadata.strip() == "":
            return None
        return json.loads(metadata)

    if isinstance(metadata, dict):
        return metadata

    raise TypeError(f"Unsupported metadata type: {type(metadata)}")


# =============================================================================
# Classes
# =============================================================================

class _BaseMetadata:
    """Shared service for Experiment / Item metadata operations."""

    endpoint: str
    entity_label: str

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.entity_id = int(entity_id)

    def get(self) -> dict[str, Any]:
        """Get the metadata."""
        return _get_metadata(
            endpoint=self.endpoint,
            entity_id=self.entity_id,
            api_client=self.api_client,
        )

    def update(
        self,
        metadata_update: dict[str, Any],
        *,
        overwrite: bool = False,
        strict_extra_fields: bool = True,
    ) -> dict[str, Any]:
        """Update the metadata."""
        return _update_metadata(
            endpoint=self.endpoint,
            entity_id=self.entity_id,
            metadata_update=metadata_update,
            api_client=self.api_client,
            overwrite=overwrite,
            strict_extra_fields=strict_extra_fields,
        )

    def structured(
        self,
        *,
        metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
        default: Any | None = None,
    ) -> Any:
        """Get structured metadata from the metadata."""
        return _get_structured_metadata(
            endpoint=self.endpoint,
            entity_id=self.entity_id,
            api_client=self.api_client,
            metadata_key=metadata_key,
            default=default,
        )

    def update_structured(
        self,
        structured_metadata: dict[str, Any],
        *,
        metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Update the structured metadata in the metadata."""
        return _update_structured_metadata(
            endpoint=self.endpoint,
            entity_id=self.entity_id,
            structured_metadata=structured_metadata,
            api_client=self.api_client,
            metadata_key=metadata_key,
            overwrite=overwrite,
        )

    def delete_structured(
        self,
        *,
        metadata_key: str = DEFAULT_STRUCTURED_METADATA_KEY,
    ) -> dict[str, Any]:
        """Delete structured metadata from the metadata."""
        return _delete_structured_metadata(
            endpoint=self.endpoint,
            entity_id=self.entity_id,
            api_client=self.api_client,
            metadata_key=metadata_key,
        )


class _ExperimentMetadata(_BaseMetadata):
    """Service for Experiment metadata operations."""

    endpoint = "experiments"
    entity_label = "Experiment"

    @property
    def experiment_id(self) -> int:
        """Return the Experiment ID."""
        return self.entity_id


class _ItemMetadata(_BaseMetadata):
    """Service for Resource / Database item metadata operations."""

    endpoint = "items"
    entity_label = "Resource / Database item"

    @property
    def item_id(self) -> int:
        """Return the Resource / Database item ID."""
        return self.entity_id


# =============================================================================
# Factory functions
# =============================================================================

def experiment_metadata(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
) -> _ExperimentMetadata:
    """Create a service for Experiment metadata operations."""
    return _ExperimentMetadata(
        api_client=api_client,
        entity_id=experiment_id,
    )


def item_metadata(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
) -> _ItemMetadata:
    """Create a service for Resource / Database item metadata operations."""
    return _ItemMetadata(
        api_client=api_client,
        entity_id=item_id,
    )

