"""Search Experiments and Resource items by conditions and return a DataFrame (``elab.experiments.query`` and similar)."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any, Literal

import elabapi_python
import pandas as pd
from elabapi_python.rest import ApiException

from . import _compat
from .common import _read_all_pages, _to_dict
from .tags import _normalize_tags

logger = logging.getLogger("elabftw_toolkit")

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print


__all__ = [
    "experiment_search",
    "item_search",
]

TagMatchMode = Literal["all", "any"]


# Internal functions

def _normalize_text(value: str | None) -> str | None:
    """Normalize a string for searching."""
    if value is None:
        return None

    value = str(value).strip()

    if not value:
        return None

    return value


# Classes

class _BaseSearch:
    """Base class with the DataFrame handling shared by Experiment and Item searches."""

    entity_label = "record"

    def _objects_to_dataframe(self, objects) -> pd.DataFrame:
        """Convert objects returned by the API into a DataFrame."""
        rows = [_to_dict(obj) for obj in objects]
        df = pd.DataFrame(rows)

        if df.empty:
            return df

        return self._normalize_dataframe(df)

    def _normalize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize the column types of a search result DataFrame."""
        df = df.copy()

        for col in ["id", "category", "status"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

        for col in ["_date", "date", "created_at", "modified_at"]:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")

        return df

    def _sort_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Sort in descending order by date or ID."""
        for col in ["_date", "date", "created_at", "modified_at", "id"]:
            if col in df.columns:
                # On equal dates, put the larger id first
                sort_by = [col] if col == "id" or "id" not in df.columns else [col, "id"]
                return df.sort_values(by=sort_by, ascending=False, kind="mergesort")

        return df

    def _filter_dataframe(
        self,
        df: pd.DataFrame,
        *,
        title_contains: str | None,
        category_id: int | str | None,
        category_title: str | None,
        status_id: int | str | None,
        status_title: str | None,
        owner: str | None,
        tags: list[str] | None,
        tag_match: TagMatchMode,
        case_sensitive: bool,
    ) -> pd.DataFrame:
        """Filter the DataFrame by the common conditions."""

        df = self._filter_by_id(
            df,
            column="category",
            value=category_id,
        )

        df = self._filter_by_text_exact(
            df,
            column="category_title",
            value=category_title,
            case_sensitive=case_sensitive,
        )

        df = self._filter_by_id(
            df,
            column="status",
            value=status_id,
        )

        df = self._filter_by_text_exact(
            df,
            column="status_title",
            value=status_title,
            case_sensitive=case_sensitive,
        )

        df = self._filter_by_text_contains(
            df,
            column="title",
            value=title_contains,
            case_sensitive=case_sensitive,
        )

        df = self._filter_by_text_contains(
            df,
            column="fullname",
            value=owner,
            case_sensitive=case_sensitive,
        )

        df = self._filter_by_tags(
            df,
            tags=tags,
            tag_match=tag_match,
            case_sensitive=case_sensitive,
        )

        return self._sort_dataframe(df)

    def _filter_by_id(
        self,
        df: pd.DataFrame,
        *,
        column: str,
        value: int | str | None,
    ) -> pd.DataFrame:
        """Filter by an ID column."""
        if value is None or column not in df.columns:
            return df

        return df[df[column].astype("Int64") == int(value)]

    def _filter_by_text_exact(
        self,
        df: pd.DataFrame,
        *,
        column: str,
        value: str | None,
        case_sensitive: bool,
    ) -> pd.DataFrame:
        """Filter a text column by exact match."""
        if value is None or column not in df.columns:
            return df

        series = df[column].fillna("").astype(str)

        if case_sensitive:
            return df[series == value]

        return df[series.str.lower() == value.lower()]

    def _filter_by_text_contains(
        self,
        df: pd.DataFrame,
        *,
        column: str,
        value: str | None,
        case_sensitive: bool,
    ) -> pd.DataFrame:
        """Filter a text column by substring match."""
        if value is None or column not in df.columns:
            return df

        return df[
            df[column]
            .fillna("")
            .astype(str)
            .str.contains(value, case=case_sensitive, regex=False)
        ]

    def _filter_by_tags(
        self,
        df: pd.DataFrame,
        *,
        tags: list[str] | None,
        tag_match: TagMatchMode,
        case_sensitive: bool,
    ) -> pd.DataFrame:
        """Filter by tags."""
        if tags is None or "tags" not in df.columns:
            return df

        if not case_sensitive:
            target_tags = {tag.lower() for tag in tags}
        else:
            target_tags = set(tags)

        def has_tags(value) -> bool:
            if value is None:
                record_tags = []

            elif isinstance(value, list):
                record_tags = [str(tag).strip() for tag in value]

            else:
                text = str(value)
                for sep in ["|", ",", ";"]:
                    text = text.replace(sep, "\n")
                record_tags = [
                    tag.strip()
                    for tag in text.splitlines()
                    if tag.strip()
                ]

            if not case_sensitive:
                record_tag_set = {tag.lower() for tag in record_tags}
            else:
                record_tag_set = set(record_tags)

            if tag_match == "all":
                return target_tags.issubset(record_tag_set)

            return bool(target_tags & record_tag_set)

        return df[df["tags"].apply(has_tags)]

    def _first_from_dataframe(self, df: pd.DataFrame) -> pd.Series:
        """Return the first search result."""
        if df.empty:
            raise ValueError(
                f"No {self.entity_label} matches the given conditions."
            )

        return df.iloc[0]

    def _ids_from_dataframe(self, df: pd.DataFrame) -> list[int]:
        """Return the IDs of the search results."""
        if df.empty or "id" not in df.columns:
            return []

        return [int(value) for value in df["id"].dropna().tolist()]
    

class _ExperimentSearch(_BaseSearch):
    """Search service for Experiments."""

    entity_label = "Experiment"

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        *,
        team_id: int | None = None,
    ) -> None:
        self.api_client = api_client
        self.team_id = team_id
        self.experiments_api = _compat.api_class("ExperimentsApi")(api_client)

    def _read_experiments(
        self,
        *,
        api_q: str | None,
        category_id: int | str | None,
        status_id: int | str | None,
        tags: list[str] | None,
        tag_match: TagMatchMode,
        limit: int | None,
    ):
        """Fetch Experiments, passing as many conditions to the API as it supports."""
        kwargs: dict[str, Any] = {}

        if api_q is not None:
            kwargs["q"] = api_q

        if category_id is not None:
            kwargs["category"] = int(category_id)

        if status_id is not None:
            kwargs["status"] = int(status_id)

        if tags is not None and tag_match == "all":
            kwargs["tags"] = tags

        # The list API may truncate a single response, so fetch all entries (or up to limit) page by page
        read_fn = self.experiments_api.read_experiments

        try:
            return _read_all_pages(read_fn, limit=limit, **kwargs)

        except TypeError:
            fallback_kwargs: dict[str, Any] = {}

            if api_q is not None:
                fallback_kwargs["q"] = api_q

            return _read_all_pages(read_fn, limit=limit, **fallback_kwargs)

    def search(
        self,
        *,
        title_contains: str | None = None,
        q: str | None = None,
        category_id: int | str | None = None,
        category_title: str | None = None,
        status_id: int | str | None = None,
        status_title: str | None = None,
        owner: str | None = None,
        tags: str | Iterable[str] | None = None,
        tag_match: TagMatchMode = "all",
        case_sensitive: bool = False,
        limit: int | None = None,
        debug: bool = False,
    ) -> pd.DataFrame:
        """Search Experiments by multiple conditions."""
        if tag_match not in {"all", "any"}:
            raise ValueError("tag_match must be 'all' or 'any'.")

        title_contains = _normalize_text(title_contains)
        q = _normalize_text(q)
        category_title = _normalize_text(category_title)
        status_title = _normalize_text(status_title)
        owner = _normalize_text(owner)
        normalized_tags = _normalize_tags(tags)

        api_q = q or title_contains

        try:
            experiments = self._read_experiments(
                api_q=api_q,
                category_id=category_id,
                status_id=status_id,
                tags=normalized_tags,
                tag_match=tag_match,
                limit=limit,
            )

        except ApiException as exc:
            logger.debug("Exception when calling ExperimentsApi.read_experiments")
            logger.debug("status = %s", getattr(exc, "status", None))
            logger.debug("reason = %s", getattr(exc, "reason", None))
            if getattr(exc, "body", None):
                logger.debug("body = %s", exc.body)
            raise

        df = self._objects_to_dataframe(experiments)

        if df.empty:
            return df

        df = self._filter_dataframe(
            df,
            title_contains=title_contains,
            category_id=category_id,
            category_title=category_title,
            status_id=status_id,
            status_title=status_title,
            owner=owner,
            tags=normalized_tags,
            tag_match=tag_match,
            case_sensitive=case_sensitive,
        )

        if debug:
            print(f"Number of matched experiments: {len(df)}")
            display(df)

        return df.reset_index(drop=True)

    def first(self, **kwargs) -> pd.Series:
        """Return the first search result."""
        return self._first_from_dataframe(self.search(**kwargs))

    def ids(self, **kwargs) -> list[int]:
        """Return the Experiment IDs of the search results."""
        return self._ids_from_dataframe(self.search(**kwargs))
    

class _ItemSearch(_BaseSearch):
    """Search service for Resource / Database items."""

    entity_label = "Resource / Database item"

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        *,
        team_id: int | None = None,
    ) -> None:
        self.api_client = api_client
        self.team_id = team_id
        self.items_api = _compat.api_class("ItemsApi")(api_client)

    def _read_items(
        self,
        *,
        api_q: str | None,
        category_id: int | str | None,
        status_id: int | str | None,
        tags: list[str] | None,
        tag_match: TagMatchMode,
        limit: int | None,
    ):
        """Fetch Resource / Database items, passing as many conditions to the API as it supports."""
        kwargs: dict[str, Any] = {}

        if api_q is not None:
            kwargs["q"] = api_q

        if category_id is not None:
            kwargs["category"] = int(category_id)

        if status_id is not None:
            kwargs["status"] = int(status_id)

        if tags is not None and tag_match == "all":
            kwargs["tags"] = tags

        # The list API may truncate a single response, so fetch all entries (or up to limit) page by page
        read_fn = self.items_api.read_items

        try:
            return _read_all_pages(read_fn, limit=limit, **kwargs)

        except TypeError:
            fallback_kwargs: dict[str, Any] = {}

            if api_q is not None:
                fallback_kwargs["q"] = api_q

            return _read_all_pages(read_fn, limit=limit, **fallback_kwargs)

    def search(
        self,
        *,
        title_contains: str | None = None,
        q: str | None = None,
        category_id: int | str | None = None,
        category_title: str | None = None,
        status_id: int | str | None = None,
        status_title: str | None = None,
        owner: str | None = None,
        tags: str | Iterable[str] | None = None,
        tag_match: TagMatchMode = "all",
        case_sensitive: bool = False,
        limit: int | None = None,
        debug: bool = False,
    ) -> pd.DataFrame:
        """Search Resource / Database items by multiple conditions."""
        if tag_match not in {"all", "any"}:
            raise ValueError("tag_match must be 'all' or 'any'.")

        title_contains = _normalize_text(title_contains)
        q = _normalize_text(q)
        category_title = _normalize_text(category_title)
        status_title = _normalize_text(status_title)
        owner = _normalize_text(owner)
        normalized_tags = _normalize_tags(tags)

        api_q = q or title_contains

        try:
            items = self._read_items(
                api_q=api_q,
                category_id=category_id,
                status_id=status_id,
                tags=normalized_tags,
                tag_match=tag_match,
                limit=limit,
            )

        except ApiException as exc:
            logger.debug("Exception when calling ItemsApi.read_items")
            logger.debug("status = %s", getattr(exc, "status", None))
            logger.debug("reason = %s", getattr(exc, "reason", None))
            if getattr(exc, "body", None):
                logger.debug("body = %s", exc.body)
            raise

        df = self._objects_to_dataframe(items)

        if df.empty:
            return df

        df = self._filter_dataframe(
            df,
            title_contains=title_contains,
            category_id=category_id,
            category_title=category_title,
            status_id=status_id,
            status_title=status_title,
            owner=owner,
            tags=normalized_tags,
            tag_match=tag_match,
            case_sensitive=case_sensitive,
        )

        if debug:
            print(f"Number of matched items: {len(df)}")
            display(df)

        return df.reset_index(drop=True)

    def first(self, **kwargs) -> pd.Series:
        """Return the first search result."""
        return self._first_from_dataframe(self.search(**kwargs))

    def ids(self, **kwargs) -> list[int]:
        """Return the Resource / Database item IDs of the search results."""
        return self._ids_from_dataframe(self.search(**kwargs))
    
# Factory functions

def experiment_search(
    api_client: elabapi_python.ApiClient,
    *,
    team_id: int | None = None,
) -> _ExperimentSearch:
    """Create an Experiment search service."""
    return _ExperimentSearch(
        api_client=api_client,
        team_id=team_id,
    )


def item_search(
    api_client: elabapi_python.ApiClient,
    *,
    team_id: int | None = None,
) -> _ItemSearch:
    """Create a Resource / Database item search service."""
    return _ItemSearch(
        api_client=api_client,
        team_id=team_id,
    )

