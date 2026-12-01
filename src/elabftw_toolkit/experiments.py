"""Service for creating, listing, and exporting Experiments (``elab.experiments``)."""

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

from . import _compat

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

from . import _http, common, metadata_utils, permissions, templates
from . import tags as tags_module
from .common import _has_meaningful_metadata

logger = logging.getLogger("elabftw_toolkit")

__all__ = [
    "experiments",
    "make_experiment_title",
]

# Internal functions

def _step_to_create_body(step: Any) -> dict[str, Any]:
    """Convert a template step object into a body for post_step.

    The attribute names of step objects and the contents of to_dict() may differ
    slightly between eLabFTW / elabapi-python versions, so candidate keys are checked in order.
    """
    if hasattr(step, "to_dict"):
        step_dict = step.to_dict()
    elif isinstance(step, dict):
        step_dict = step
    else:
        step_dict = vars(step)

    body_value = (
        step_dict.get("body")
        or step_dict.get("content")
        or step_dict.get("text")
        or ""
    )

    finished_value = (
        step_dict.get("finished")
        if step_dict.get("finished") is not None
        else step_dict.get("completed", 0)
    )

    create_body = {
        "body": body_value,
        "finished": int(bool(finished_value)),
    }

    # Pass ordering information when it is available.
    # If eLabFTW rejects unknown keys, post_step raises an error,
    # and the copy function below falls back.
    for key in ("ordering", "position", "rank"):
        if step_dict.get(key) is not None:
            create_body[key] = step_dict.get(key)
            break

    return create_body

def _copy_template_steps_to_experiment(
    *,
    api_client: elabapi_python.ApiClient,
    template_id: int,
    experiment_id: int,
    debug: bool = False,
) -> int:
    """Copy the Steps of an Experiment template to an Experiment.

    Notes
    -----
    The argument names and entity_type names of the generated client for the eLabFTW
    Steps API may differ between versions, so common entity_type candidates are tried in order.
    """
    steps_api = _compat.api_class("StepsApi")(api_client)

    template_entity_type_candidates = (
        "experiments_templates",
        "experiment_templates",
        "experiments_templates_steps",
    )

    last_error: Exception | None = None
    template_steps = None
    used_template_entity_type = None

    for template_entity_type in template_entity_type_candidates:
        try:
            template_steps = steps_api.read_steps(
                template_entity_type,
                int(template_id),
            )
            used_template_entity_type = template_entity_type
            break
        except Exception as exc:
            last_error = exc

    if template_steps is None:
        raise RuntimeError(
            "Could not read the template Steps. "
            "Check which template entity_type this eLabFTW / elabapi-python version supports."
        ) from last_error

    copied_count = 0

    for step in template_steps:
        create_body = _step_to_create_body(step)

        try:
            steps_api.post_step(
                "experiments",
                int(experiment_id),
                body=create_body,
            )
        except TypeError:
            # Fallback for generated clients that do not accept the body keyword
            steps_api.post_step(
                entity_type="experiments",
                id=int(experiment_id),
                body=create_body,
            )

        copied_count += 1

        if debug:
            print(f"Copied step: {create_body}")

    if debug:
        print(
            f"Copied {copied_count} step(s) from "
            f"{used_template_entity_type}/{template_id} "
            f"to experiments/{experiment_id}."
        )

    return copied_count

# Classes

class _Experiments:
    """Internal service class for eLabFTW Experiment operations."""
    def __init__(self, api_client):
        self.api_client = api_client
        self.experiments_api = _compat.api_class("ExperimentsApi")(api_client)

    def list(
        self,
        debug: bool = False,
        *,
        category_id: int | str | None = None,
        category_title: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> pd.DataFrame:
        """Fetch the list of Experiments as a DataFrame.

        Fetches all entries by default (calling the API page by page with limit / offset).
        category_id is also filtered on the server (limit counts entries after filtering).
        category_title is filtered after fetching, so limit counts entries before that filter.

        Parameters
        ----------
        debug : bool, optional
            If True, display the fetched results.
        category_id : int or str or None, optional
            Experiment category ID to filter by.
        category_title : str or None, optional
            Experiment category name to filter by.
        limit : int or None, optional
            Maximum number of entries to fetch. None fetches all.
        offset : int, optional
            Number of entries to skip from the start, in descending id order.

        Returns
        -------
        pandas.DataFrame
            List of Experiments.
        """

        try:
            server_filters: dict[str, Any] = {}
            if category_id is not None:
                server_filters["category"] = int(category_id)

            experiments_list = common._read_all_pages(
                self.experiments_api.read_experiments,
                limit=limit,
                offset=offset,
                **server_filters,
            )

            exp_data = []

            for experiment in experiments_list:
                exp_dict = experiment.to_dict()

                exp_data.append(
                    {
                        "id": exp_dict.get("id"),
                        "title": exp_dict.get("title"),
                        "_date": exp_dict.get("_date"),
                        "created_at": exp_dict.get("created_at"),
                        "modified_at": exp_dict.get("modified_at"),
                        "category": exp_dict.get("category"),
                        "category_title": exp_dict.get("category_title"),
                        "status": exp_dict.get("status"),
                        "status_title": exp_dict.get("status_title"),
                        "fullname": exp_dict.get("fullname"),
                        "tags": exp_dict.get("tags"),
                        "tags_id": exp_dict.get("tags_id"),
                        "up_item_id": exp_dict.get("up_item_id"),
                    }
                )

            experiments_df = pd.DataFrame(exp_data)

            if experiments_df.empty:
                if debug:
                    print("No experiments found.")
                return experiments_df

            if category_id is not None and "category" in experiments_df.columns:
                experiments_df = experiments_df[
                    experiments_df["category"].astype(str) == str(category_id)
                ]

            if category_title is not None and "category_title" in experiments_df.columns:
                experiments_df = experiments_df[
                    experiments_df["category_title"].astype(str) == str(category_title)
                ]

            for col in ["_date", "created_at", "modified_at"]:
                if col in experiments_df.columns:
                    experiments_df[col] = pd.to_datetime(
                        experiments_df[col],
                        errors="coerce",
                    )

            sort_col = None
            for candidate in ["_date", "created_at", "modified_at", "id"]:
                if candidate in experiments_df.columns:
                    sort_col = candidate
                    break

            if sort_col is not None:
                # On equal dates, put the larger id first (so latest_id is stable)
                sort_by = [sort_col] if sort_col == "id" else [sort_col, "id"]
                experiments_df = experiments_df.sort_values(
                    by=sort_by,
                    ascending=False,
                    kind="mergesort",
                ).reset_index(drop=True)

            if debug:
                print(f"Number of experiments: {len(experiments_df)}")
                display(experiments_df)

            return experiments_df

        except ApiException as e:
            logger.debug(f"Exception when calling experiments_api->read_experiments: {e}")
            if e.body:
                logger.debug(f"Error details: {e.body}")
            raise

    def latest_id(
        self,
        debug: bool = False,
        *,
        category_id: int | str | None = None,
        category_title: str | None = None,
    ) -> int:
        """Return the latest Experiment ID (optionally filtered by category)."""

        experiments_df = self.list(
            debug=debug,
            category_id=category_id,
            category_title=category_title,
        )

        if experiments_df.empty:
            raise ValueError("No experiments found.")

        latest_row = experiments_df.iloc[0]
        experiment_id = int(latest_row["id"])

        if debug:
            print(f"Selected latest experiment ID: {experiment_id}")
            display(latest_row.to_frame().T)

        return experiment_id


    def init(
        self,
        *,
        title: str,
        template_id: int | str | None = None,
        template_name: str | None = None,
        category_id: int | str | None = None,
        status_id: int | str | None = None,
        tags: str | Iterable[str] | None = None,
        allowed_tags: Iterable[str] | None = None,
        require_existing_tags: bool = True,
        metadata_update: dict[str, Any] | None = None,
        copy_template_metadata: bool = True,
        clear_template_values: bool = False,
        copy_template_steps: bool = True,
        copy_template_permissions: bool = True,
        fail_if_title_exists_in_category: bool = False,
        debug: bool = False
        ) -> int: 
        """Create an Experiment.

        If template_id or template_name is given, the Experiment is created
        from that template's body and metadata.
        Otherwise, the Experiment is created with an empty body.

        Parameters
        ----------
        title : str
            Title of the Experiment to create.
        template_id : int or str or None, optional
            Experiment template ID to use.
            Cannot be combined with template_name.
        template_name : str or None, optional
            Experiment template name to use.
            Cannot be combined with template_id.
        category_id : int or str or None, optional
            Experiment category ID。
        status_id : int or str or None, optional
            Experiment status ID。
        tags : str or Iterable[str] or None, optional
            Tags to add after creation.
        allowed_tags : Iterable[str] or None, optional
            Allowed tags used to validate tags.
        require_existing_tags : bool, optional
            If True, require every tag in tags to be in allowed_tags.
        metadata_update : dict or None, optional
            Metadata to add to or override the template metadata.
        copy_template_metadata : bool, optional
            If True, copy the template metadata to the new Experiment.
        clear_template_values : bool, optional
            If True, clear only the values in the template metadata.
            Field definitions such as required are kept.
        copy_template_steps : bool, optional
            If True, copy the template's Steps to the new Experiment.
            Defaults to True.
        copy_template_permissions : bool, optional
            If True, copy the template's read/write permissions for derived entries
            to the new Experiment. Does not fall back to the template's own permissions.
        fail_if_title_exists_in_category : bool, optional
            If True and category_id is given, raise an error instead of creating the Experiment
            when the category already has an Experiment with the same title (as in items.init). Defaults to False.
        debug : bool, optional
            If True, print diagnostic information.

        Returns
        -------
        int
            ID of the created Experiment.
        """

        if not title:
            raise ValueError("title must be specified.")

        if fail_if_title_exists_in_category and category_id is not None:
            existing_df = self.list(category_id=int(category_id))
            if not existing_df.empty and "title" in existing_df.columns:
                matched_df = existing_df[existing_df["title"].astype(str) == str(title)]
                if not matched_df.empty:
                    raise ValueError(
                        f'Experiment title "{title}" already exists in category_id={int(category_id)}. '
                        f"Existing experiment IDs: {matched_df['id'].tolist()}"
                    )

        try:

            # 1. Create the Experiment template service
            template_service = templates.experiment_templates(self.api_client)

            # 2. Resolve template_id / template_name
            if template_id is not None and template_name is not None:
                raise ValueError(
                    "template_id and template_name cannot be specified together."
                )
            
            use_template = template_id is not None or template_name is not None

            if template_name is not None:
                template_id = template_service.id(template_name)

            # 3. Initial values for the template body and metadata
            template_body = ""
            template_metadata: dict[str, Any] = {}

            # 4. Fetch the template only when one is specified 
            if use_template:
                template_id = int(template_id)

                template_raw = template_service.raw(template_id)

                template_body = template_raw.get("body", "") or ""

                if copy_template_metadata:
                    template_metadata = template_service.metadata_from_raw(template_raw)
                    template_metadata = template_service.prepare_metadata(
                        template_metadata,
                        clear_values=clear_template_values,
                    )
                    
            # 5. Create the Experiment
            #    When a template is specified, pass it at creation time,
            #    because creating an empty Experiment returns 400 when the team
            #    settings forbid creating experiments without a template.
            if use_template:
                _, status_code, headers = (
                    self.experiments_api.post_experiment_with_http_info(
                        body={"template": int(template_id)}
                    )
                )
            else:
                _, status_code, headers = (
                    self.experiments_api.post_experiment_with_http_info()
                )

            if status_code != 201:
                raise RuntimeError(f"Experiment creation failed: status={status_code}")

            location = headers.get("Location")
            if not location:
                raise RuntimeError("Location header was not found in the response.")

            new_experiment_id = int(location.rstrip("/").split("/")[-1])

            # 6. Update the title, body, category, and status
            update_body = {
                "title": title,
                "body": template_body,
            }

            if category_id is not None:
                update_body["category"] = int(category_id)

            if status_id is not None:
                update_body["status"] = int(status_id)

            # In this environment the argument order is patch_experiment(body, id)
            update_response = self.experiments_api.patch_experiment(
                update_body,
                new_experiment_id,
            )

            # 7. Build the metadata
            final_metadata: dict[str, Any] = {}

            if copy_template_metadata:
                # Copy the full field definitions, including required
                final_metadata = metadata_utils.deep_merge(
                    final_metadata,
                    template_metadata,
                )

            if metadata_update is not None:
                # The same field/key in metadata_update overrides the template value
                final_metadata = metadata_utils.deep_merge(
                    final_metadata,
                    metadata_update,
                )

            final_metadata = metadata_utils.normalize_metadata_for_elabftw(final_metadata)

            # 8. Create the metadata service
            metadata_service = metadata_utils.experiment_metadata(
                api_client=self.api_client,
                experiment_id=new_experiment_id,
            )

            # 9. Save the metadata only if there is any
            if _has_meaningful_metadata(final_metadata):
                metadata_service.update(
                    final_metadata,
                    overwrite=True,
                    strict_extra_fields=False,
                )



            # 9.4. Add tags
            added_tags_response = None

            if tags is not None:
                added_tags_response = tags_module.tags(
                    self.api_client
                ).add_to_experiment(
                    experiment_id=new_experiment_id,
                    tags=tags,
                    allowed_tags=allowed_tags,
                    require_existing=require_existing_tags,
                    debug=debug,
                )

            # 9.5. Copy the template steps
            copied_steps_count = 0

            if copy_template_steps and use_template:
                if not use_template:
                    raise ValueError(
                        "copy_template_steps=True can be used only when template_id or template_name is specified."
                    )

                copied_steps_count = _copy_template_steps_to_experiment(
                    api_client=self.api_client,
                    template_id=int(template_id),
                    experiment_id=new_experiment_id,
                    debug=debug,
                )


            # 9.6. Copy the template's permissions for derived entries
            copied_template_permissions = False

            if copy_template_permissions:
                if not use_template:
                    raise ValueError(
                        "copy_template_permissions=True can be used only when template_id or template_name is specified."
                    )

                permissions.experiment_permissions(self.api_client).copy_template_target_permissions(
                    template_id=int(template_id),
                    entity_id=new_experiment_id,
                    template_entity_type="experiments_templates",
                    debug=debug,
                )
                copied_template_permissions = True

            # 10. Check what was saved
            saved_metadata = metadata_service.get()

            if debug:
                print(f"Experiment created successfully: ID={new_experiment_id}")
                print(f"title = {title}")
                print(f"template_id = {template_id if use_template else None}")
                print(f"category_id = {category_id}")
                print(f"status_id = {status_id}")
                print(f"tags = {tags}")
                print(f"added tags response = {added_tags_response}")
                print(f"body length = {len(template_body)}")
                print(f"contains <table> = {'<table' in template_body.lower()}")

                print("template metadata:")
                print(json.dumps(template_metadata, ensure_ascii=False, indent=2))

                print("final metadata to save:")
                print(json.dumps(final_metadata, ensure_ascii=False, indent=2))

                print("saved metadata:")
                print(json.dumps(saved_metadata, ensure_ascii=False, indent=2))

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
                print(f"copied steps count = {copied_steps_count}")
                print(f"copied template permissions = {copied_template_permissions}")

            return new_experiment_id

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
        """Find an Experiment by title and return the single exact match."""
        return common.find_experiment_by_title(
        title=title,
        api_client=self.api_client,
        category_id=category_id,
        category_title=category_title,
    )

    def download(
        self,
        experiment_id: int | str,
        experiment_title: str,
        file_path: str | Path,
        formats: tuple[str, ...] = ("pdf", "eln", "json"),
    ) -> dict[str, Path]:
        """
        Download an eLabFTW Experiment in the given formats.

        Files are saved as
        "(Experiment ID)_(Experiment title)_(current time)_export".

        Parameters
        ----------
        experiment_id : int or str
            ID of the Experiment to download.
        experiment_title : str
            Title of the Experiment.
        file_path : str or pathlib.Path
            Destination folder.
        formats : tuple of str, optional
            Formats to download.
            Defaults to ("pdf", "eln", "json").
            In PDF exports, Japanese (CJK) text may be garbled depending on the setup.
            To avoid this, enable the CJK fonts option for PDF generation in the eLabFTW general settings (PDF section).

        Returns
        -------
        dict[str, Path]
            Mapping from each format to the saved file path.

        Examples
        --------
        >>> saved_files = elab.experiments.download(
        ...     experiment_id=123,
        ...     experiment_title="test experiment",
        ...     file_path="./downloads/"
        ... )
        """
        
        file_path = Path(file_path)
        file_path.mkdir(parents=True, exist_ok=True)

        cur_time = datetime.datetime.today()

        safe_title = common.sanitize_filename(experiment_title)

        output_base = (
            file_path
            / f'{experiment_id}_{safe_title}_{cur_time.strftime("%Y-%m-%d_%H-%M-%S")}_export'
        )

        saved_files: dict[str, Path] = {}

        for fmt in formats:
            fmt = fmt.lower()

            output_file = output_base.parent / f"{output_base.name}.{fmt}"  # Do not treat a "." in the title as the extension

            response = self.experiments_api.get_experiment(
                experiment_id,
                format=fmt,
                _preload_content=False,
            )

            with open(output_file, "wb") as f:
                f.write(response.data)

            logger.info(f"A {fmt.upper()} file has been extracted: {output_file}")

            saved_files[fmt] = output_file

        return saved_files


    def set_item_field(
        self,
        experiment_id: int,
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
        """Set a Resource / Database item ID in an items-type field of the Experiment metadata."""
        return common.set_item_field_in_experiment(
            experiment_id=experiment_id,
            field_name=field_name,
            item_title=item_title,
            api_client=self.api_client,
            item_category_id=item_category_id,
            item_category_title=item_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            debug=debug,
        )


    def set_item_field_and_link(
        self,
        experiment_id: int,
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
        """Update an items-type field of the Experiment metadata and also create an Experiment -> item link."""
        return common.set_item_field_in_experiment_and_link(
            experiment_id=experiment_id,
            field_name=field_name,
            item_title=item_title,
            api_client=self.api_client,
            item_category_id=item_category_id,
            item_category_title=item_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            link_back_to_experiment=link_back,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )


    def set_experiment_field(
        self,
        experiment_id: int,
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
        """Set an Experiment ID in a linked experiment field of the Experiment metadata."""
        return common.set_linked_experiment_field_in_experiment(
            experiment_id=experiment_id,
            field_name=field_name,
            linked_experiment_title=experiment_title,
            api_client=self.api_client,
            linked_experiment_category_id=experiment_category_id,
            linked_experiment_category_title=experiment_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            allowed_field_types=allowed_field_types,
        )


    def set_experiment_field_and_link(
        self,
        experiment_id: int,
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
        """Update an Experiment-link-type field of the Experiment metadata and also create an Experiment link."""
        return common.set_linked_experiment_field_in_experiment_and_link(
            experiment_id=experiment_id,
            field_name=field_name,
            linked_experiment_title=experiment_title,
            api_client=self.api_client,
            linked_experiment_category_id=experiment_category_id,
            linked_experiment_category_title=experiment_category_title,
            expected_group_id=expected_group_id,
            expected_group_name=expected_group_name,
            strict_extra_fields=strict_extra_fields,
            allowed_field_types=allowed_field_types,
            link_back_to_source_experiment=link_back,
            ignore_existing_link_error=ignore_existing_link_error,
            debug=debug,
        )
    


    def raw(self, experiment_id: int | str) -> dict[str, Any]:
        """Fetch an Experiment as the raw API v2 JSON (dict).

        Bypasses the SDK models, so the result is the server response as is, including uploads, items_links, and so on.
        """
        return _http.api_get(self.api_client, f"/experiments/{int(experiment_id)}")

    def category(self, experiment_id: int | str) -> dict[str, Any]:
        """Return the category ID and title of an Experiment."""
        raw = self.raw(experiment_id)
        return {
            "id": raw.get("category"),
            "title": raw.get("category_title"),
        }

    def category_id(self, experiment_id: int | str) -> int | None:
        """Return the category ID of an Experiment."""
        value = self.category(experiment_id).get("id")
        return None if value is None else int(value)

    def category_title(self, experiment_id: int | str) -> str | None:
        """Return the category title of an Experiment."""
        value = self.category(experiment_id).get("title")
        return None if value is None else str(value)

    def set_category(
        self,
        experiment_id: int | str,
        category_id: int | str,
    ) -> Any:
        """Update the category ID of an Experiment."""
        return self.experiments_api.patch_experiment(
            {"category": int(category_id)},
            int(experiment_id),
        )

    def status(self, experiment_id: int | str) -> dict[str, Any]:
        """Return the status ID and title of an Experiment."""
        raw = self.raw(experiment_id)
        return {
            "id": raw.get("status"),
            "title": raw.get("status_title"),
        }

    def status_id(self, experiment_id: int | str) -> int | None:
        """Return the status ID of an Experiment."""
        value = self.status(experiment_id).get("id")
        return None if value is None else int(value)

    def status_title(self, experiment_id: int | str) -> str | None:
        """Return the status title of an Experiment."""
        value = self.status(experiment_id).get("title")
        return None if value is None else str(value)

    def set_status(
        self,
        experiment_id: int | str,
        status_id: int | str,
    ) -> Any:
        """Update the status ID of an Experiment."""
        return self.experiments_api.patch_experiment(
            {"status": int(status_id)},
            int(experiment_id),
        )

    def timestamp(self, experiment_id: int | str) -> Any:
        """Run the eLabFTW timestamp action on an Experiment.

        Note
        ----
        A timestamp is treated as finalizing the Experiment's content, so run it
        after the body, metadata, attachments, links, and so on are updated, not right after creation.
        """
        return self.experiments_api.patch_experiment(
            {"action": "timestamp"},
            int(experiment_id),
        )


    def lock(self, experiment_id: int | str, *, force: bool = True) -> Any:
        """Lock an Experiment.

        Parameters
        ----------
        experiment_id : int or str
            ID of the Experiment to lock.
        force : bool, optional
            If True, use forcelock, which does not toggle the state if the Experiment is already locked.
            If False, check the current state and send the lock action only when it is unlocked
            (in eLabFTW 6.x the lock action toggles the state).
        """
        if force:
            return self.experiments_api.patch_experiment(
                {"action": "forcelock"},
                int(experiment_id),
            )
        if self.is_locked(experiment_id):
            return None
        return self.experiments_api.patch_experiment(
            {"action": "lock"},
            int(experiment_id),
        )


    def is_locked(self, experiment_id: int | str) -> bool:
        """Return whether an Experiment is locked."""
        return bool(self.experiments_api.get_experiment(int(experiment_id)).locked)


    def unlock(self, experiment_id: int | str, *, force: bool = True) -> Any:
        """Unlock an Experiment.
        
         Note
        ----
        Unlock with care, following your lab's rules and permission settings.
        The behavior for timestamped Experiments may depend on the eLabFTW version and settings.

        force=True uses forceunlock (no change if already unlocked).
        force=False checks the current state and unlocks with the lock action (toggle) only when locked.
        eLabFTW 6.0.6 has no unlock action (it fails with "Invalid update target.").
        """
        if force:
            return self.experiments_api.patch_experiment(
                {"action": "forceunlock"},
                int(experiment_id),
            )
        if not self.is_locked(experiment_id):
            return None
        return self.experiments_api.patch_experiment(
            {"action": "lock"},
            int(experiment_id),
        )


# Factory functions

def make_experiment_title(proposal_id: str, sample_context: str) -> str:
    """Build an Experiment title by joining two strings with "-".

    A small helper that just returns "<proposal_id>-<sample_context>".
    Pass the identifier that starts the title (such as a proposal or project number) as proposal_id,
    and the rest of the title (such as the sample name or measurement conditions) as sample_context.
    It does not depend on any facility-specific format.

    Examples
    --------
    >>> make_experiment_title("2026T0001", "XAFS-test_sample-300K")
    '2026T0001-XAFS-test_sample-300K'
    """
    return f"{proposal_id}-{sample_context}"

def experiments(
    api_client: elabapi_python.ApiClient,
) -> _Experiments:
    """Create the Experiment service."""
    return _Experiments(api_client=api_client)
