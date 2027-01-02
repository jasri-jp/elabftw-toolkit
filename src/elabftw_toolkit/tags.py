"""Add and remove tags on Experiments and Resource items."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Literal

import elabapi_python
import pandas as pd

from . import _compat

__all__ = [
    "tags",
]


EntityType = Literal["experiments", "items"]


# =============================================================================
# Internal functions
# =============================================================================

def _normalize_tags(
    tags: str | Iterable[str] | None,
) -> list[str] | None:
    """Normalize the tags argument to list[str].

    Parameters
    ----------
    tags : str or Iterable[str] or None
        Tags as a single string, an iterable of strings, or None.

    Returns
    -------
    list[str] or None
        Normalized tags.
        None if there are no valid tags.

    Notes
    -----
    - Leading and trailing whitespace is removed.
    - Empty strings are dropped.
    - Duplicates are removed, keeping the original order.
    """
    if tags is None:
        return None

    if isinstance(tags, str):
        tags = [tags]

    normalized_tags = [
        str(tag).strip()
        for tag in tags
        if str(tag).strip()
    ]

    if not normalized_tags:
        return None

    return list(dict.fromkeys(normalized_tags))


_LATIN_VARIANT = re.compile(r"LATIN (?:SMALL|CAPITAL) LETTER ([A-Z]) WITH ")
_KANA = {c: c - 0x60 for c in range(0x30A1, 0x30F7)}                       # カタカナ → ひらがな
_SMALL_KANA = str.maketrans("ぁぃぅぇぉっゃゅょゎゕゖ", "あいうえおつやゆよわかけ")


def _tag_key(tag: str) -> str:
    """A form of the tag for asking "would eLabFTW take these for the same tag?".

    eLabFTW drops "\\", turns "|" into a space and trims, and its database compares tags without regard to
    case, width, accents, kana type and invisible characters, so a tag written differently can end up as an
    existing one. Spaces are ignored too. This errs on the side of calling two tags the same.
    """
    text = str(tag).replace("\\", "").replace("|", " ")
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", text).casefold())
    out = []
    for ch in text:
        category = unicodedata.category(ch)
        if category in ("Mn", "Me") or category[0] in "CZ" or ch.isspace():
            continue
        variant = _LATIN_VARIANT.match(unicodedata.name(ch, ""))
        out.append(variant[1].lower() if variant else ch)
    return "".join(out).translate(_KANA).translate(_SMALL_KANA)


def _validate_allowed_tags(
    tags: list[str],
    allowed_tags: Iterable[str] | None,
    *,
    require_existing: bool,
) -> None:
    """Check that the tags are in the allowed tags.

    Parameters
    ----------
    tags : list[str]
        Tags to check.
    allowed_tags : Iterable[str] or None
        Allowed tags.
    require_existing : bool
        If True, every tag must be in allowed_tags.

    Raises
    ------
    ValueError
        If require_existing=True but allowed_tags is not given.
    ValueError
        If allowed_tags is empty.
    ValueError
        If tags contains a tag that is not in allowed_tags.
    """
    if not require_existing:
        return

    if allowed_tags is None:
        raise ValueError(
            "allowed_tags must be provided when require_existing=True."
        )

    normalized_allowed_tags = _normalize_tags(allowed_tags)

    if normalized_allowed_tags is None:
        raise ValueError("allowed_tags is empty.")

    allowed_tag_set = set(normalized_allowed_tags)

    missing_tags = [
        tag for tag in tags
        if tag not in allowed_tag_set
    ]

    if missing_tags:
        raise ValueError(
            "The following tags do not exist in allowed_tags: "
            f"{missing_tags}. No tags were added."
        )


def _load_allowed_tags_from_csv(
    csv_path: str,
    *,
    tag_column: str = "tag",
) -> list[str]:
    """Load the allowed tags from a CSV file.

    Parameters
    ----------
    csv_path : str
        Path of the CSV file with the allowed tags.
    tag_column : str, default "tag"
        Name of the column that holds the tag names.

    Returns
    -------
    list[str]
        Allowed tags read from the CSV file.

    Raises
    ------
    ValueError
        If the given column is not in the CSV file.
    """
    df = pd.read_csv(csv_path)

    if tag_column not in df.columns:
        raise ValueError(
            f"Column {tag_column!r} was not found in {csv_path!r}. "
            f"Available columns: {list(df.columns)}"
        )

    allowed_tags = _normalize_tags(df[tag_column].dropna().astype(str))

    if allowed_tags is None:
        return []

    return allowed_tags


def _add_tags_to_entity(
    api_client: elabapi_python.ApiClient,
    entity_type: EntityType,
    entity_id: int | str,
    tags: str | Iterable[str],
    *,
    allowed_tags: Iterable[str] | None = None,
    require_existing: bool = True,
    debug: bool = False,
):
    """Add tags to an entity.

    Parameters
    ----------
    api_client : elabapi_python.ApiClient
        eLabFTW API client.
    entity_type : {"experiments", "items"}
        Type of the entity to tag.
    entity_id : int or str
        ID of the target entity.
    tags : str or Iterable[str]
        Tags to add.
    allowed_tags : Iterable[str] or None, optional
        Allowed tags.
    require_existing : bool, default True
        If True, tags that are not in allowed_tags are not added.
    debug : bool, default False
        If True, print debug information.

    Returns
    -------
    object
        API response from elabapi_python.
    """
    entity_id = int(entity_id)

    normalized_tags = _normalize_tags(tags)

    if normalized_tags is None:
        raise ValueError("No valid tags were provided.")

    _validate_allowed_tags(
        normalized_tags,
        allowed_tags,
        require_existing=require_existing,
    )

    tags_api = _compat.api_class("TagsApi")(api_client)

    body = {
        "tags": normalized_tags,
    }

    response = tags_api.post_tag(
        body=body,
        entity_type=entity_type,
        id=entity_id,
    )

    if debug:
        print(f"Tags added to {entity_type} id = {entity_id}")
        print(f"tags = {normalized_tags}")

    return response


def _clear_tags_from_entity(
    api_client: elabapi_python.ApiClient,
    entity_type: EntityType,
    entity_id: int | str,
    *,
    confirm: bool = False,
    debug: bool = False,
):
    """Remove all tags from an entity.

    Parameters
    ----------
    api_client : elabapi_python.ApiClient
        eLabFTW API client.
    entity_type : {"experiments", "items"}
        Type of the entity to clear.
    entity_id : int or str
        ID of the target entity.
    confirm : bool, default False
        Remove all tags only if True.
    debug : bool, default False
        If True, print debug information.

    Returns
    -------
    object
        API response from elabapi_python.

    Raises
    ------
    ValueError
        If confirm=True is not given.

    Notes
    -----
    The eLabFTW API delete_tag removes all tags from the entity.
    It cannot remove a single tag.
    """
    if not confirm:
        raise ValueError(
            "clear operation requires confirm=True to avoid accidental deletion."
        )

    entity_id = int(entity_id)

    tags_api = _compat.api_class("TagsApi")(api_client)

    response = tags_api.delete_tag(
        entity_type=entity_type,
        id=entity_id,
    )

    if debug:
        print(f"All tags cleared from {entity_type} id = {entity_id}")

    return response

# =============================================================================
# Experiment wrappers
# =============================================================================

def _add_tags_to_experiment(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
    tags: str | Iterable[str],
    *,
    allowed_tags: Iterable[str] | None = None,
    require_existing: bool = True,
    debug: bool = False,
):
    """Add tags to an Experiment."""
    return _add_tags_to_entity(
        api_client=api_client,
        entity_type="experiments",
        entity_id=experiment_id,
        tags=tags,
        allowed_tags=allowed_tags,
        require_existing=require_existing,
        debug=debug,
    )


def _clear_tags_from_experiment(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
    *,
    confirm: bool = False,
    debug: bool = False,
):
    """Remove all tags from an Experiment."""
    return _clear_tags_from_entity(
        api_client=api_client,
        entity_type="experiments",
        entity_id=experiment_id,
        confirm=confirm,
        debug=debug,
    )


# =============================================================================
# Item wrappers
# =============================================================================

def _add_tags_to_item(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
    tags: str | Iterable[str],
    *,
    allowed_tags: Iterable[str] | None = None,
    require_existing: bool = True,
    debug: bool = False,
):
    """Add tags to an Item."""
    return _add_tags_to_entity(
        api_client=api_client,
        entity_type="items",
        entity_id=item_id,
        tags=tags,
        allowed_tags=allowed_tags,
        require_existing=require_existing,
        debug=debug,
    )


def _clear_tags_from_item(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
    *,
    confirm: bool = False,
    debug: bool = False,
):
    """Remove all tags from an Item."""
    return _clear_tags_from_entity(
        api_client=api_client,
        entity_type="items",
        entity_id=item_id,
        confirm=confirm,
        debug=debug,
    )


# =============================================================================
# Classes
# =============================================================================

class _Tags:
    """Internal service for tag operations."""

    def __init__(self, api_client: elabapi_python.ApiClient) -> None:
        """Initialize _Tags.

        Parameters
        ----------
        api_client : elabapi_python.ApiClient
            eLabFTW API client.
        """
        self.api_client = api_client

    def load_allowed(
        self,
        csv_path: str,
        *,
        tag_column: str = "tag",
    ) -> list[str]:
        """Load the allowed tags from a CSV file.

        Parameters
        ----------
        csv_path : str
            Path of the CSV file with the allowed tags.
        tag_column : str, default "tag"
            Name of the column that holds the tag names.

        Returns
        -------
        list[str]
            Allowed tags.
        """
        return _load_allowed_tags_from_csv(
            csv_path,
            tag_column=tag_column,
        )

    # -------------------------------------------------------------------------
    # Experiment
    # -------------------------------------------------------------------------

    def add_to_experiment(
        self,
        experiment_id: int | str,
        tags: str | Iterable[str],
        *,
        allowed_tags: Iterable[str] | None = None,
        require_existing: bool = True,
        debug: bool = False,
    ):
        """Add tags to an Experiment.

        Parameters
        ----------
        experiment_id : int or str
            Experiment ID.
        tags : str or Iterable[str]
            Tags to add.
        allowed_tags : Iterable[str] or None, optional
            Allowed tags.
        require_existing : bool, default True
            If True, tags that are not in allowed_tags are not added.
        debug : bool, default False
            If True, print debug information.

        Returns
        -------
        object
            API response from elabapi_python.
        """
        return _add_tags_to_experiment(
            api_client=self.api_client,
            experiment_id=experiment_id,
            tags=tags,
            allowed_tags=allowed_tags,
            require_existing=require_existing,
            debug=debug,
        )

    def clear_experiment(
        self,
        experiment_id: int | str,
        *,
        confirm: bool = False,
        debug: bool = False,
    ):
        """Remove all tags from an Experiment.

        Parameters
        ----------
        experiment_id : int or str
            Experiment ID.
        confirm : bool, default False
            Remove all tags only if True.
        debug : bool, default False
            If True, print debug information.

        Returns
        -------
        object
            API response from elabapi_python.
        """
        return _clear_tags_from_experiment(
            api_client=self.api_client,
            experiment_id=experiment_id,
            confirm=confirm,
            debug=debug,
        )

    # -------------------------------------------------------------------------
    # Item
    # -------------------------------------------------------------------------

    def add_to_item(
        self,
        item_id: int | str,
        tags: str | Iterable[str],
        *,
        allowed_tags: Iterable[str] | None = None,
        require_existing: bool = True,
        debug: bool = False,
    ):
        """Add tags to an Item.

        Parameters
        ----------
        item_id : int or str
            Item ID.
        tags : str or Iterable[str]
            Tags to add.
        allowed_tags : Iterable[str] or None, optional
            Allowed tags.
        require_existing : bool, default True
            If True, tags that are not in allowed_tags are not added.
        debug : bool, default False
            If True, print debug information.

        Returns
        -------
        object
            API response from elabapi_python.
        """
        return _add_tags_to_item(
            api_client=self.api_client,
            item_id=item_id,
            tags=tags,
            allowed_tags=allowed_tags,
            require_existing=require_existing,
            debug=debug,
        )

    def clear_item(
        self,
        item_id: int | str,
        *,
        confirm: bool = False,
        debug: bool = False,
    ):
        """Remove all tags from an Item.

        Parameters
        ----------
        item_id : int or str
            Item ID.
        confirm : bool, default False
            Remove all tags only if True.
        debug : bool, default False
            If True, print debug information.

        Returns
        -------
        object
            API response from elabapi_python.
        """
        return _clear_tags_from_item(
            api_client=self.api_client,
            item_id=item_id,
            confirm=confirm,
            debug=debug,
        )


# =============================================================================
# Factory functions
# =============================================================================

def tags(api_client: elabapi_python.ApiClient) -> _Tags:
    """Create a service for tag operations.

    Parameters
    ----------
    api_client : elabapi_python.ApiClient
        eLabFTW API client.

    Returns
    -------
    _Tags
        Service for tag operations.
    """
    return _Tags(api_client=api_client)
