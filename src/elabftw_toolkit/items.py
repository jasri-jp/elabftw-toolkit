"""Service for creating, listing, and exporting Resource / Database items (``elab.items``)."""

from __future__ import annotations

import datetime
import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import elabapi_python
import pandas as pd
from elabapi_python.rest import ApiException

from . import _compat, _http

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

from . import common, metadata_utils
from . import tags as tags_module
from .common import _has_meaningful_metadata, _to_dict

logger = logging.getLogger("elabftw_toolkit")

__all__ = [
    "items",
]

# Internal functions

def _download_item_export(
    items_api: elabapi_python.ItemsApi,
    item_id: int | str,
    fmt: str,
) -> bytes:
    """Fetch an item export as bytes.

    The export method name may differ between elabapi_python versions,
    so several candidates are tried in order.
    """
    method_names = (
        "get_item",
        "read_item",
    )

    last_error: Exception | None = None

    for method_name in method_names:
        method = getattr(items_api, method_name, None)
        if not callable(method):
            continue

        call_patterns = (
            lambda: method(
                item_id,
                format=fmt,
                _preload_content=False,
            ),
            lambda: method(
                item_id,
                _format=fmt,
                _preload_content=False,
            ),
            lambda: method(
                item_id,
                export_format=fmt,
                _preload_content=False,
            ),
        )

        for call in call_patterns:
            try:
                response = call()
            except TypeError as e:
                last_error = e
                continue
            except ApiException as e:
                last_error = e
                continue

            # urllib3.HTTPResponse and similar
            if hasattr(response, "data"):
                data = response.data
                if isinstance(data, bytes):
                    return data
                if isinstance(data, str):
                    return data.encode("utf-8")

            # bytes returned directly
            if isinstance(response, bytes):
                return response

            # str returned directly
            if isinstance(response, str):
                return response.encode("utf-8")

            # An Entity means a normal read, not an export, so reject it
            if hasattr(response, "to_dict"):
                last_error = TypeError(
                    f"{method_name} returned Entity-like object, not export bytes."
                )
                continue

    raise RuntimeError(
        f"Item export failed for item_id={item_id}, format={fmt}. "
        f"Last error: {last_error}"
    )



# --> add (2026/06/24)

def _get_api_base_url(api_client: elabapi_python.ApiClient) -> str:
    """Get the API base URL from api_client."""

    configuration = getattr(api_client, "configuration", None)
    host = getattr(configuration, "host", None)

    if not host:
        raise RuntimeError("api_client.configuration.host was not found.")

    return str(host).rstrip("/")

def _get_api_key(api_client: elabapi_python.ApiClient) -> str:
    """Get the API key from api_client."""

    configuration = getattr(api_client, "configuration", None)
    api_key = getattr(configuration, "api_key", None)

    if isinstance(api_key, dict):
        # In elabapi_python this is usually {'api_key': '...'}.
        for key in ("api_key", "Authorization"):
            if api_key.get(key):
                return str(api_key[key])

    if isinstance(api_key, str) and api_key:
        return api_key

    # Also check default_headers, just in case.
    default_headers = getattr(api_client, "default_headers", None)
    if isinstance(default_headers, dict):
        auth = default_headers.get("Authorization")
        if auth:
            return str(auth)

    raise RuntimeError("Could not get the API key from api_client.")

def _get_resource_templates_raw(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
    *,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Fetch the list of Resource templates directly from /items_types."""

    base_url = _get_api_base_url(api_client)
    api_key = _get_api_key(api_client)

    url = f"{base_url}/items_types"

    headers = {
        "Authorization": api_key,
        "Accept": "application/json",
    }

    response = _http.get(
        url,
        api_client=api_client,
        headers=headers,
        timeout=30,
    )

    if debug:
        print("DEBUG GET", url)
        print("DEBUG status_code =", response.status_code)
        print("DEBUG response text preview:")
        print(response.text[:2000])

    response.raise_for_status()

    raw = response.json()

    if isinstance(raw, dict):
        for key in ("data", "items", "items_types", "templates"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break

    if not isinstance(raw, list):
        raise RuntimeError(
            "The Resource template list response is not a list."
            f" type={type(raw)}, value={raw}"
        )

    rows = [_to_dict(row) for row in raw]

    rows = [
        row
        for row in rows
        if row.get("team") is None or int(row.get("team")) == int(team_id)
    ]

    if debug:
        print(f"DEBUG resource templates count: {len(rows)}")
        for row in rows:
            print(
                "  id =",
                row.get("id"),
                "title =",
                row.get("title"),
                "category =",
                row.get("category"),
                "category_title =",
                row.get("category_title"),
            )

    return rows

def _get_resource_template_id_by_name(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
    template_name: str,
    *,
    category_id: int | None = None,
    debug: bool = False,
) -> int:
    """Resolve a Resource template name to its template ID (as used in resources-templates.php)."""

    template_name_normalized = template_name.strip()

    templates_list = _get_resource_templates_raw(
        api_client=api_client,
        team_id=team_id,
        debug=debug,
    )

    matched: list[dict[str, Any]] = []

    for row in templates_list:
        title = row.get("title") or row.get("name")
        title_normalized = str(title).strip() if title is not None else ""

        if title_normalized != template_name_normalized:
            continue

        if category_id is not None:
            row_category = (
                row.get("category")
                or row.get("category_id")
                or row.get("items_category")
                or row.get("items_category_id")
            )

            if row_category is not None and int(row_category) != int(category_id):
                continue

        matched.append(row)

    if not matched:
        available = [
            {
                "id": row.get("id"),
                "title": row.get("title") or row.get("name"),
                "category": (
                    row.get("category")
                    or row.get("category_id")
                    or row.get("items_category")
                    or row.get("items_category_id")
                ),
                "category_title": row.get("category_title") or row.get("category_name"),
            }
            for row in templates_list
        ]

        raise ValueError(
            f'Resource template "{template_name}" was not found. '
            f"Available resource templates: {available}"
        )

    if len(matched) >= 2:
        details = [
            {
                "id": row.get("id"),
                "title": row.get("title") or row.get("name"),
                "category": (
                    row.get("category")
                    or row.get("category_id")
                    or row.get("items_category")
                    or row.get("items_category_id")
                ),
                "category_title": row.get("category_title") or row.get("category_name"),
            }
            for row in matched
        ]

        raise ValueError(
            f'Resource template "{template_name}" is ambiguous. '
            f"Matched templates: {details}. "
            "Specify template_id directly or narrow down with category_id."
        )

    template_id = matched[0].get("id")

    if template_id is None:
        raise ValueError(
            f'Resource template "{template_name}" was found, but it has no id.'
        )

    if debug:
        print(
            f'Resource template resolved: "{template_name_normalized}" '
            f"-> id = {template_id}"
        )

    return int(template_id)

# <-- add (2026/06/24)

# Classes

class _Items:
    """Internal service class for eLabFTW Resource / Database item operations."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)
        self.items_api = _compat.api_class("ItemsApi")(api_client)

    def list(
        self,
        *,
        category_id: int | str | None = None,
        category_title: str | None = None,
        limit: int | None = None,
        offset: int = 0,
        debug: bool = False,
    ) -> pd.DataFrame:
        """Fetch the list of Resource / Database items as a DataFrame.

        Fetches all entries by default (calling the API page by page with limit / offset).
        category_id is also filtered on the server (limit counts entries after filtering).
        category_title is filtered after fetching, so limit counts entries before that filter.

        Parameters
        ----------
        category_id : int or str or None, optional
            Item category / item type ID to filter by.
        category_title : str or None, optional
            Item category / item type name to filter by.
        limit : int or None, optional
            Maximum number of entries to fetch. None fetches all.
        offset : int, optional
            Number of entries to skip from the start, in descending id order.
        debug : bool, optional
            If True, display the fetched results.

        Returns
        -------
        pandas.DataFrame
            List of Resource / Database items.
        """
        try:
            server_filters: dict[str, Any] = {}
            if category_id is not None:
                server_filters["category"] = int(category_id)

            items_list = common._read_all_pages(
                self.items_api.read_items,
                limit=limit,
                offset=offset,
                **server_filters,
            )

            item_data: list[dict[str, Any]] = []

            for item in items_list:
                item_dict = item.to_dict()

                item_data.append(
                    {
                        "id": item_dict.get("id"),
                        "title": item_dict.get("title"),
                        "_date": item_dict.get("_date"),
                        "created_at": item_dict.get("created_at"),
                        "modified_at": item_dict.get("modified_at"),
                        "category": item_dict.get("category"),
                        "category_title": item_dict.get("category_title"),
                        "status": item_dict.get("status"),
                        "status_title": item_dict.get("status_title"),
                        "fullname": item_dict.get("fullname"),
                        "tags": item_dict.get("tags"),
                        "tags_id": item_dict.get("tags_id"),
                        "rating": item_dict.get("rating"),
                        "state": item_dict.get("state"),
                    }
                )

            items_df = pd.DataFrame(item_data)

            if items_df.empty:
                if debug:
                    print("No items found.")
                return items_df

            if category_id is not None and "category" in items_df.columns:
                items_df = items_df[
                    items_df["category"].astype(str) == str(category_id)
                ]

            if category_title is not None and "category_title" in items_df.columns:
                items_df = items_df[
                    items_df["category_title"].astype(str) == str(category_title)
                ]

            for col in ["_date", "created_at", "modified_at"]:
                if col in items_df.columns:
                    items_df[col] = pd.to_datetime(
                        items_df[col],
                        errors="coerce",
                    )

            sort_col = None
            for candidate in ["_date", "created_at", "modified_at", "id"]:
                if candidate in items_df.columns:
                    sort_col = candidate
                    break

            if sort_col is not None:
                # On equal dates, put the larger id first (so latest_id is stable)
                sort_by = [sort_col] if sort_col == "id" else [sort_col, "id"]
                items_df = items_df.sort_values(
                    by=sort_by,
                    ascending=False,
                    kind="mergesort",
                ).reset_index(drop=True)

            if debug:
                print(f"Number of items: {len(items_df)}")
                display(items_df)

            return items_df

        except ApiException as e:
            logger.debug(f"Exception when calling items_api->read_items: {e}")
            if e.body:
                logger.debug(f"Error details: {e.body}")
            raise

    def latest_id(
        self,
        *,
        category_id: int | str | None = None,
        category_title: str | None = None,
        debug: bool = False,
    ) -> int:
        """Return the latest Resource / Database item ID."""
        items_df = self.list(
            category_id=category_id,
            category_title=category_title,
            debug=debug,
        )

        if items_df.empty:
            raise ValueError("No items found.")

        latest_row = items_df.iloc[0]
        item_id = int(latest_row["id"])

        if debug:
            print(f"Selected latest item ID: {item_id}")
            display(latest_row.to_frame().T)

        return item_id

    def init(
        self,
        *,
        title: str,
        category_id: int | str | None = None,
        template_id: int | str | None = None,
        template_name: str | None = None,
        status_id: int | str | None = None,
        tags: str | Iterable[str] | None = None,
        allowed_tags: Iterable[str] | None = None,
        require_existing_tags: bool = True,
        metadata_update: dict[str, Any] | None = None,
        clear_template_values: bool = False,
        fail_if_title_exists_in_category: bool = True,
        debug: bool = False,
    ) -> int:
        """Create a Resource / Database item.

        category_id is used as the Resource category / Database item type of the new item.

        template_id, if given, is treated as an eLabFTW Resource template ID.
        This is the ID in resources-templates.php?mode=view&id=...,
        not a regular item ID from database.php?mode=view&id=....

        template_id / template_name is passed as the "template" parameter of the eLabFTW
        item creation API. eLabFTW itself fills in the template's body and metadata.

        If template_name is given, template_id is resolved from the Resource template name.
        template_id and template_name cannot be combined.

        After creation, title / status / tags are set.
        If metadata_update is given, it is merged on top of the metadata that eLabFTW
        filled in from the template, and the result is saved.

        Parameters
        ----------
        title : str
            Title of the Resource / Database item to create.
        category_id : int or str or None, optional
            Item category / item type ID of the new item.
            Example: the category id for people and organizations.
        template_id : int or str or None, optional
            Resource template ID.
            Use the ID from resources-templates.php?mode=view&id=...,
            not a regular item ID from database.php?mode=view&id=....
        template_name : str or None, optional
            Resource template name.
            If given, the Resource template ID is looked up in /items_types.
            Cannot be combined with template_id.
        status_id : int or str or None, optional
            Item status ID to set after creation.
        tags : str or Iterable[str] or None, optional
            Tags to add after creation.
        allowed_tags : Iterable[str] or None, optional
            Allowed tags used to validate tags.
        require_existing_tags : bool, optional
            If True, require every tag in tags to be in allowed_tags.
        metadata_update : dict or None, optional
            Metadata to add to or override the metadata filled in from the template.
        clear_template_values : bool, optional
            If True, clear only the values in the metadata filled in from the template.
            Field definitions such as required are kept.
        fail_if_title_exists_in_category : bool, optional
            If True and category_id is given, raise an error when the category already has an item with the same title.
            If False, create the item even if the title already exists.
        debug : bool, optional
            If True, print diagnostic information.

        Returns
        -------
        int
            ID of the created Resource / Database item.
        """
        if not title:
            raise ValueError("title must be specified.")

        if template_id is not None and template_name is not None:
            raise ValueError("template_id and template_name cannot be specified together.")

        try:
            # ------------------------------------------------------------
            # Resolve category_id.
            # category_id is the category of the new item.
            # ------------------------------------------------------------
            resolved_category_id: int | None = None
            if category_id is not None:
                resolved_category_id = int(category_id)

            # ------------------------------------------------------------
            # Check for a duplicate title in the same category.
            # ------------------------------------------------------------
            if fail_if_title_exists_in_category and resolved_category_id is not None:
                existing_items_df = self.list(
                    category_id=resolved_category_id,
                    debug=False,
                )

                if not existing_items_df.empty and "title" in existing_items_df.columns:
                    matched_items_df = existing_items_df[
                        existing_items_df["title"].astype(str) == str(title)
                    ]

                    if not matched_items_df.empty:
                        existing_ids = matched_items_df["id"].tolist()

                        if resolved_category_id is None:
                            raise ValueError(
                                f'Item title "{title}" already exists. '
                                f"Existing item IDs: {existing_ids}"
                            )

                        raise ValueError(
                            f'Item title "{title}" already exists in category_id={resolved_category_id}. '
                            f"Existing item IDs: {existing_ids}"
                        )

            # ------------------------------------------------------------
            # Resolve template_id / template_name.
            # template_id is treated as the ID in resources-templates.php.
            # Do not read it with self.raw(template_id).
            # ------------------------------------------------------------
            resolved_template_id: int | None = None

            if template_id is not None:
                resolved_template_id = int(template_id)

            elif template_name is not None:
                resolved_template_id = _get_resource_template_id_by_name(
                    api_client=self.api_client,
                    team_id =self.team_id,
                    template_name=template_name,
                    category_id=resolved_category_id,
                    debug=debug,
                )

            # ------------------------------------------------------------
            # Build the item creation body.
            # category is the category of the new item.
            # template is the Resource template ID.
            # ------------------------------------------------------------
            create_body: dict[str, Any] = {}

            if resolved_category_id is not None:
                create_body["category"] = resolved_category_id

            if resolved_template_id is not None:
                create_body["template"] = resolved_template_id

            if debug:
                print("create_body =", create_body)
                print("resolved_category_id =", resolved_category_id)
                print("resolved_template_id =", resolved_template_id)

            _, status_code, headers = self.items_api.post_item_with_http_info(
                body=create_body,
            )

            if status_code != 201:
                raise RuntimeError(f"Item creation failed: status={status_code}")

            location = headers.get("Location")
            if not location:
                raise RuntimeError("Location header was not found in the response.")

            new_item_id = int(location.rstrip("/").split("/")[-1])

            # ------------------------------------------------------------
            # Update title / status after creation.
            # Leave body alone to keep what was filled in from the template.
            # ------------------------------------------------------------
            update_body: dict[str, Any] = {
                "title": title,
            }

            if status_id is not None:
                update_body["status"] = int(status_id)

            update_response = self.items_api.patch_item(
                update_body,
                new_item_id,
            )

            # ------------------------------------------------------------
            # Read the metadata after creation.
            # eLabFTW itself fills in the metadata from the Resource template.
            # ------------------------------------------------------------
            metadata_service = metadata_utils.item_metadata(
                api_client=self.api_client,
                item_id=new_item_id,
            )

            final_metadata = metadata_service.get()
            final_metadata = metadata_utils.normalize_metadata_for_elabftw(
                final_metadata,
            )

            if debug:
                print("metadata after item creation:")
                print(
                    json.dumps(
                        final_metadata,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                )

            # ------------------------------------------------------------
            # Clear values if requested.
            # Keep the field definitions, required, type, options, and so on.
            # ------------------------------------------------------------
            should_update_metadata = False

            if clear_template_values and _has_meaningful_metadata(final_metadata):
                for field in final_metadata.get("extra_fields", {}).values():
                    if isinstance(field, dict) and "value" in field:
                        field["value"] = ""

                should_update_metadata = True

            # ------------------------------------------------------------
            # Merge metadata_update on top.
            # ------------------------------------------------------------
            if metadata_update is not None:
                final_metadata = metadata_utils.deep_merge(
                    final_metadata,
                    metadata_update,
                )
                final_metadata = metadata_utils.normalize_metadata_for_elabftw(
                    final_metadata,
                )
                should_update_metadata = True

            if should_update_metadata and _has_meaningful_metadata(final_metadata):
                metadata_service.update(
                    final_metadata,
                    overwrite=True,
                    strict_extra_fields=False,
                )

            saved_metadata = metadata_service.get()

            # ------------------------------------------------------------
            # Add tags.
            # ------------------------------------------------------------
            added_tags_response = None

            if tags is not None and len(tags) > 0:
                added_tags_response = tags_module.tags(
                    self.api_client,
                ).add_to_item(
                    item_id=new_item_id,
                    tags=tags,
                    allowed_tags=allowed_tags,
                    require_existing=require_existing_tags,
                    debug=debug,
                )

            if debug:
                created_item_raw = self.raw(new_item_id)
                created_item_raw = _to_dict(created_item_raw)

                print(f"Item created successfully: ID={new_item_id}")
                print(f"title = {title}")
                print(f"category_id = {resolved_category_id}")
                print(f"template_id = {resolved_template_id}")
                print(f"status_id = {status_id}")
                print(f"tags = {tags}")
                print(f"added tags response = {added_tags_response}")

                print("created item:")
                print("  id =", new_item_id)
                print("  title =", created_item_raw.get("title"))
                print("  category =", created_item_raw.get("category"))
                print("  category_title =", created_item_raw.get("category_title"))
                print("  template =", created_item_raw.get("template"))

                print("final metadata to save:")
                print(
                    json.dumps(
                        final_metadata,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                )

                print("saved metadata:")
                print(
                    json.dumps(
                        saved_metadata,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                )

                print("required fields in saved metadata:")
                for field_name, field in saved_metadata.get("extra_fields", {}).items():
                    if isinstance(field, dict):
                        print(
                            f"  {field_name}: "
                            f"required={field.get('required')}, "
                            f"type={field.get('type')}, "
                            f"value={field.get('value')}"
                        )

                print("patch response:")
                print(update_response)

            return new_item_id

        except ApiException as e:
            logger.debug(f"ApiException: {e}")
            if e.body:
                logger.debug(f"Error details: {e.body}")
            raise

        except Exception as e:
            logger.debug(f"An error occurred: {e}")
            raise

    def find(
        self,
        title: str,
        *,
        category_id: int | None = None,
        category_title: str | None = None,
    ):
        """Find a Resource / Database item by title and return the single exact match."""
        return common.find_item_by_title(
            title=title,
            api_client=self.api_client,
            category_id=category_id,
            category_title=category_title,
        )

    def download(
        self,
        item_id: int | str,
        item_title: str,
        file_path: str | Path,
        formats: tuple[str, ...] = ("pdf", "eln", "json"),
    ) -> dict[str, Path]:
        """Download an eLabFTW Resource / Database item in the given formats.

        Files are saved as
        "(Item ID)_(Item title)_(current time)_export".
        """
        file_path = Path(file_path)
        file_path.mkdir(parents=True, exist_ok=True)

        cur_time = datetime.datetime.today()
        safe_title = common.sanitize_filename(item_title)

        output_base = (
            file_path
            / f'{item_id}_{safe_title}_{cur_time.strftime("%Y-%m-%d_%H-%M-%S")}_export'
        )

        saved_files: dict[str, Path] = {}

        for fmt in formats:
            fmt = fmt.lower()
            output_file = output_base.parent / f"{output_base.name}.{fmt}"  # Do not treat a "." in the title as the extension

            data = _download_item_export(
                self.items_api,
                item_id=item_id,
                fmt=fmt,
            )

            with open(output_file, "wb") as f:
                f.write(data)

            logger.info(f"A {fmt.upper()} file has been extracted: {output_file}")
            saved_files[fmt] = output_file

        return saved_files

    def set_item_field(
        self,
        item_id: int,
        field_name: str,
        item_title: str,
        *,
        item_category_id: int | None = None,
        item_category_title: str | None = None,
        expected_group_id: int | None = None,
        expected_group_name: str | None = None,
        strict_extra_fields: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Set a Resource / Database item ID in an items-type field of the item metadata."""
        return common.set_linked_item_field_in_item(
            item_id=item_id,
            field_name=field_name,
            linked_item_title=item_title,
            api_client=self.api_client,
            linked_item_category_id=item_category_id,
            linked_item_category_title=item_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            debug=debug,
        )

    def set_item_field_and_link(
        self,
        item_id: int,
        field_name: str,
        item_title: str,
        *,
        item_category_id: int | None = None,
        item_category_title: str | None = None,
        expected_group_id: int | None = None,
        expected_group_name: str | None = None,
        strict_extra_fields: bool = True,
        link_back: bool = False,
        ignore_existing_link_error: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Update an items-type field of the item metadata and also create an Item -> item link."""
        return common.set_linked_item_field_in_item_and_link(
            item_id=item_id,
            field_name=field_name,
            linked_item_title=item_title,
            api_client=self.api_client,
            linked_item_category_id=item_category_id,
            linked_item_category_title=item_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            link_back_to_source_item=link_back,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )

    def set_experiment_field(
        self,
        item_id: int,
        field_name: str,
        experiment_title: str,
        *,
        experiment_category_id: int | None = None,
        experiment_category_title: str | None = None,
        expected_group_id: int | None = None,
        expected_group_name: str | None = None,
        strict_extra_fields: bool = True,
        allowed_field_types: tuple[str, ...] = ("experiments",),
    ) -> dict[str, Any]:
        """Set an Experiment ID in an experiment field of the item metadata."""
        return common.set_experiment_field_in_item(
            item_id=item_id,
            field_name=field_name,
            experiment_title=experiment_title,
            api_client=self.api_client,
            experiment_category_id=experiment_category_id,
            experiment_category_title=experiment_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            allowed_field_types=allowed_field_types,
        )

    def set_experiment_field_and_link(
        self,
        item_id: int,
        field_name: str,
        experiment_title: str,
        *,
        experiment_category_id: int | None = None,
        experiment_category_title: str | None = None,
        expected_group_id: int | None = None,
        expected_group_name: str | None = None,
        strict_extra_fields: bool = True,
        allowed_field_types: tuple[str, ...] = ("experiments",),
        link_back: bool = False,
        ignore_existing_link_error: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Update an Experiment-type field of the item metadata and also create an Item -> Experiment link."""
        return common.set_experiment_field_in_item_and_link(
            item_id=item_id,
            field_name=field_name,
            experiment_title=experiment_title,
            api_client=self.api_client,
            experiment_category_id=experiment_category_id,
            experiment_category_title=experiment_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            allowed_field_types=allowed_field_types,
            link_back_to_item=link_back,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )


    def raw(self, item_id: int | str) -> dict[str, Any]:
        """Fetch a Resource / Database item as the raw API v2 JSON (dict).

        Bypasses the SDK models, so the result is the server response as is, including uploads, items_links, and so on.
        """
        return _http.api_get(self.api_client, f"/items/{int(item_id)}")

    def category(self, item_id: int | str) -> dict[str, Any]:
        """Return the category ID and title of an item."""
        raw = self.raw(item_id)
        return {
            "id": raw.get("category"),
            "title": raw.get("category_title"),
        }

    def category_id(self, item_id: int | str) -> int | None:
        """Return the category ID of an item."""
        value = self.category(item_id).get("id")
        return None if value is None else int(value)

    def category_title(self, item_id: int | str) -> str | None:
        """Return the category title of an item."""
        value = self.category(item_id).get("title")
        return None if value is None else str(value)

    def set_category(
        self,
        item_id: int | str,
        category_id: int | str,
    ) -> Any:
        """Update the category ID of an item."""
        return self.items_api.patch_item(
            {"category": int(category_id)},
            int(item_id),
        )

    def status(self, item_id: int | str) -> dict[str, Any]:
        """Return the status ID and title of an item."""
        raw = self.raw(item_id)
        return {
            "id": raw.get("status"),
            "title": raw.get("status_title"),
        }

    def status_id(self, item_id: int | str) -> int | None:
        """Return the status ID of an item."""
        value = self.status(item_id).get("id")
        return None if value is None else int(value)

    def status_title(self, item_id: int | str) -> str | None:
        """Return the status title of an item."""
        value = self.status(item_id).get("title")
        return None if value is None else str(value)

    def set_status(
        self,
        item_id: int | str,
        status_id: int | str,
    ) -> Any:
        """Update the status ID of an item."""
        return self.items_api.patch_item(
            {"status": int(status_id)},
            int(item_id),
        )

    def timestamp(self, item_id: int | str) -> Any:
        """Run the eLabFTW timestamp action on an item."""
        return self.items_api.patch_item(
            {"action": "timestamp"},
            int(item_id),
        )

    def is_locked(self, item_id: int | str) -> bool:
        """Return whether an item is locked."""
        return bool(self.items_api.get_item(int(item_id)).locked)

    def lock(self, item_id: int | str, *, force: bool = True) -> Any:
        """Lock an item.

        force=True: use the forcelock action (no change if already locked).
        force=False: check the current state and send the lock action only when unlocked.
        In eLabFTW 6.x the lock action toggles the state,
        so sending it without checking would unlock an already locked entry.
        """
        if force:
            return self.items_api.patch_item({"action": "forcelock"}, int(item_id))
        if self.is_locked(item_id):
            return None
        return self.items_api.patch_item({"action": "lock"}, int(item_id))

    def unlock(self, item_id: int | str, *, force: bool = True) -> Any:
        """Unlock an item.

        force=True: use the forceunlock action (no change if already unlocked).
        force=False: check the current state and unlock with the lock action (toggle) only when locked.
        eLabFTW 6.0.6 has no unlock action (it fails with "Invalid update target.").
        """
        if force:
            return self.items_api.patch_item({"action": "forceunlock"}, int(item_id))
        if not self.is_locked(item_id):
            return None
        return self.items_api.patch_item({"action": "lock"}, int(item_id))


# Factory functions

def items(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
) -> _Items:
    """Create the Resource / Database item service."""
    return _Items(
        api_client=api_client,
        team_id=team_id,
    )
