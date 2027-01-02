"""Look up and inspect Experiment and Resource item templates."""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from typing import Any

import elabapi_python
import pandas as pd
from elabapi_python.rest import ApiException

from . import _compat, _http

try:
    from IPython.display import HTML, display
except ImportError:  # Fall back to print when IPython is not available
    display = print

    def HTML(data):
        return data

from . import dataframe, metadata_utils

logger = logging.getLogger("elabftw_toolkit")


__all__ = [
    "experiment_templates",
    "item_templates",
]

# Internal functions

# --- experiment template functions

def _get_experiments_templates_list(api_client, debug=False):

    templatesApi = _compat.api_class("ExperimentsTemplatesApi")(api_client)
    
    # Get template IDs and titles
    templates_data = []
    errors = []

    try:
        templates_list = templatesApi.read_experiments_templates()
        
        for template in templates_list:
            try:
                templates_data.append({
                    'id': template.id,
                    'title': template.title
                })
            except AttributeError as e:
                errors.append(f"AttributeError for template ID {template.id}: {e}")
            except Exception as e:
                errors.append(f"An error occurred for template ID {template.id}: {e}")

    except ApiException as e:
        logger.debug(f"Exception when calling TemplatesApi->read_experiments_templates: {e}")
        if e.body:
            logger.debug(f"Error details: {e.body}")
        raise  # Re-raise: returning an empty list would look like "no templates found"

    # Convert to a DataFrame and display it
    templates_df = pd.DataFrame(templates_data)
    if "id" in templates_df.columns:
        templates_df["id"] = templates_df["id"].astype(int)

    if debug:
        display(templates_df)

    # Report any errors
    if errors:
        raise RuntimeError(
            "Errors occurred while reading experiment templates: " + "; ".join(errors)
        )

    return templates_df


def _get_experiments_template_id(api_client, template_name, debug=False):
    """Get the template_id from a template name."""

    templates_df = _get_experiments_templates_list(
        api_client,
        debug=debug,
    )

    template_id = dataframe.get_id_by_name(
        templates_df,
        template_name,
        label="template",
        debug=debug,
    )

    return int(template_id)


def _get_experiment_template(api_client, templates_df, template_id, debug=False):
    """Get the experiment template itself from its template_id."""
    
    if template_id is None:
        raise ValueError("template_id must be specified. None is not allowed.")

    if "id" not in templates_df.columns:
        raise ValueError(
            "templates_df must have an 'id' column. "
            f"Columns are: {templates_df.columns.tolist()}"
        )

    template_id = int(template_id)

    matched = templates_df[
        templates_df["id"].astype(int) == template_id
    ]

    if matched.empty:
        if debug:
            display(templates_df)
        raise ValueError(
            f"Template id {template_id} was not found in templates_df."
        )

    templatesApi = _compat.api_class("ExperimentsTemplatesApi")(api_client)

    try:
        template = templatesApi.get_experiment_template(template_id)

        if debug:
            template_title = (
                str(matched.iloc[0]["title"])
                if "title" in templates_df.columns
                else ""
            )

            template_dict = template.to_dict()
            body = template_dict.get("body", "") or ""
            metadata = template_dict.get("metadata")

            print(
                f'Template confirmed: "{template_title}" '
                f"-> template_id = {template_id}"
            )
            print(f"body length = {len(body)}")
            print(f"contains <table> = {'<table' in body.lower()}")
            print(f"metadata type = {type(metadata)}")

        return template

    except ApiException as e:
        logger.debug(
            "Exception when calling "
            f"ExperimentsTemplatesApi->get_experiment_template: {e}"
        )
        if e.body:
            logger.debug(f"Error details: {e.body}")
        raise


def _get_experiment_template_raw(
    template_id: int,
    api_client,
) -> dict[str, Any]:
    """Get an experiment template from the eLabFTW API over raw HTTP."""
    base_url = api_client.configuration.host.rstrip("/")
    api_key = api_client.configuration.api_key["api_key"]

    response = _http.get(
        f"{base_url}/experiments_templates/{template_id}",
        api_client=api_client,
        headers={
            "Authorization": api_key,
            "Accept": "application/json",
        },
    )
    response.raise_for_status()

    return response.json()



# --- item template / resource category functions

def _get_item_templates_list(api_client, team_id, debug=False):
    """Get the list of Resource item templates / categories as a DataFrame."""
    from .categories import _api_class
    api = _api_class("ResourceCategoriesApi", "ResourcesCategoriesApi")(api_client)
    templates_list = api.read_team_resources_categories(int(team_id))
    templates_df = dataframe.objects_to_dataframe(templates_list)

    if "id" in templates_df.columns:
        templates_df["id"] = templates_df["id"].astype(int)

    if debug:
        display(templates_df)

    return templates_df


def _get_item_template_id(api_client, team_id, template_name, debug=False):
    """Get the ID from a Resource item template / category name."""
    templates_df = _get_item_templates_list(
        api_client=api_client,
        team_id=team_id,
        debug=debug,
    )

    return dataframe.get_id_by_name(
        templates_df,
        template_name,
        label="item template",
        debug=debug,
    )


def _get_item_template_raw(
    template_id: int,
    api_client,
    team_id: int | str,
    *,
    debug: bool = False,
) -> dict[str, Any]:
    """Get information about a Resource item template / category.

    In eLabFTW, a Resource item template is an item category / item type,
    not a template entity with a body like an Experiment template, so this
    finds the matching row in the category / item type list and returns it as a dict.
    """
    template_id = int(template_id)

    templates_df = _get_item_templates_list(
        api_client=api_client,
        team_id=team_id,
        debug=False,
    )

    if "id" not in templates_df.columns:
        raise ValueError(
            "item templates DataFrame must have an 'id' column. "
            f"Columns are: {templates_df.columns.tolist()}"
        )

    matched = templates_df[templates_df["id"].astype(int) == template_id]

    if matched.empty:
        if debug:
            display(templates_df)
        raise ValueError(
            f"Resource item template / category id {template_id} was not found."
        )

    row = matched.iloc[0].to_dict()

    # pandas / numpy scalar values are converted to plain Python values where possible.
    result = {
        key: value.item() if hasattr(value, "item") else value
        for key, value in row.items()
    }

    if debug:
        title = result.get("title", "")
        print(
            f'Resource item template / category confirmed: "{title}" '
            f"-> id = {template_id}"
        )

    return result


# --- common functions

def _assign_template(
    templates_df,
    template_id=None,
    template_title=None,
    debug=False,
):
    """Return the template_id and title from a template ID or template name."""

    if template_id is None and (
        template_title is None or str(template_title).strip() == ""
    ):
        return None, None

    if template_id is None:
        template_id = dataframe.get_id_by_name(
            templates_df,
            template_title,
            label="template",
            debug=debug,
        )

    template_id = int(template_id)

    matched = templates_df[templates_df["id"].astype(int) == template_id]

    if matched.empty:
        display(templates_df)
        raise ValueError(f"Template id {template_id} was not found.")

    detected_title = str(matched.iloc[0]["title"])

    if debug:
        print(f'Template confirmed: "{detected_title}" -> template_id = {template_id}')

    return template_id, detected_title


def _extract_metadata_from_raw_entity(
    data: dict[str, Any],
) -> dict[str, Any]:
    """Extract metadata as a dict from a raw API response.

    In an eLabFTW raw response, metadata_decoded is used if present.
    Otherwise the metadata JSON string is parsed with json.loads().
    """
    if isinstance(data.get("metadata_decoded"), dict):
        return data["metadata_decoded"]

    metadata = data.get("metadata")

    if metadata is None or metadata == "":
        return {}

    if isinstance(metadata, dict):
        return metadata

    if isinstance(metadata, str):
        parsed = json.loads(metadata)
        if parsed is None:
            return {}
        if not isinstance(parsed, dict):
            raise ValueError(
                f"The top level of metadata is not a dict: {type(parsed)}"
            )
        return parsed

    raise TypeError(f"Unsupported metadata type: {type(metadata)}")


def _check_template(
    template,
    show_body: bool = True,
    show_metadata: bool = True,
) -> dict[str, Any]:
    """Show the contents of a template object."""

    if template is None:
        raise ValueError("template must not be None.")

    if not hasattr(template, "to_dict"):
        raise TypeError("template must have a to_dict() method.")

    try:
        template_dict = template.to_dict()

        body = template_dict.get("body", "") or ""
        metadata_raw = template_dict.get("metadata")
        normalized_metadata = metadata_utils._normalize_metadata(metadata_raw)

        extra_fields = None
        if isinstance(normalized_metadata, dict):
            extra_fields = normalized_metadata.get("extra_fields")

        has_body_table = "<table" in body.lower()
        has_extra_fields = bool(extra_fields)

        summary_rows = {
            "id": template_dict.get("id"),
            "title": template_dict.get("title"),
            "body_length": len(body),
            "body_contains_table": has_body_table,
            "metadata_type": type(metadata_raw).__name__,
            "extra_fields_type": type(extra_fields).__name__,
            "extra_fields_exists": has_extra_fields,
        }

        summary_html = "<h2>Template Summary</h2>"
        summary_html += "<table border='1' style='border-collapse: collapse;'>"
        summary_html += "<tr><th>Key</th><th>Value</th></tr>"

        for key, value in summary_rows.items():
            summary_html += (
                "<tr>"
                f"<td><strong>{key}</strong></td>"
                f"<td>{value}</td>"
                "</tr>"
            )

        summary_html += "</table>"
        display(HTML(summary_html))

        if show_metadata:
            display(HTML("<h2>Template Metadata</h2>"))

            if normalized_metadata is None:
                display(HTML("<p><em>metadata is None.</em></p>"))
            else:
                display(normalized_metadata)

            display(HTML("<h3>extra_fields</h3>"))

            if extra_fields:
                display(extra_fields)
            else:
                display(
                    HTML(
                        "<p><em>No extra_fields were found "
                        "in this template metadata.</em></p>"
                    )
                )

        if show_body:
            display(HTML("<h2>Template Body Preview</h2>"))

            if body:
                display(HTML(body))
            else:
                display(HTML("<p><em>No body was found in this template.</em></p>"))

        return template_dict

    except Exception as exc:
        print(f"An error occurred while checking template: {exc}")
        raise


def _prepare_template_metadata_for_new_experiment(
    template_metadata: dict[str, Any],
    *,
    clear_values: bool = False,
) -> dict[str, Any]:
    """Prepare template metadata for a new Experiment.

    Definition attributes such as required, description, options, and units are kept.
    Values are reset only when clear_values=True.
    """
    metadata = deepcopy(template_metadata)

    if metadata.get("elabftw") is None:
        metadata.pop("elabftw", None)

    if metadata.get("extra_fields") is None:
        metadata["extra_fields"] = {}

    if not isinstance(metadata["extra_fields"], dict):
        raise TypeError(
            f"metadata['extra_fields'] must be dict, "
            f"but got {type(metadata['extra_fields'])}"
        )

    if clear_values:
        for _field_name, field in metadata["extra_fields"].items():
            if not isinstance(field, dict):
                continue

            field_type = field.get("type")

            # Change only value; keep required, description, options, etc.
            if field_type == "checkbox":
                field["value"] = False
            elif field_type == "select" and field.get("allow_multi_values"):
                field["value"] = []
            else:
                field["value"] = ""

    return metadata


# Classes
class _ExperimentTemplates:
    """Service for working with Experiment templates."""

    def __init__(self, api_client: elabapi_python.ApiClient) -> None:
        self.api_client = api_client

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Experiment templates as a DataFrame."""
        return _get_experiments_templates_list(
            api_client=self.api_client,
            debug=debug,
        )

    def id(
        self,
        template_name: str,
        *,
        debug: bool = False,
    ) -> int:
        """Get the template ID from a template name."""
        return _get_experiments_template_id(
            api_client=self.api_client,
            template_name=template_name,
            debug=debug,
        )

    def assign(
        self,
        templates_df: pd.DataFrame,
        *,
        template_id: int | None = None,
        template_title: str | None = None,
        debug: bool = False,
    ) -> tuple[int | None, str | None]:
        """Resolve the template_id and title from template_id or template_title."""
        return _assign_template(
            templates_df=templates_df,
            template_id=template_id,
            template_title=template_title,
            debug=debug,
        )

    def entry(
        self,
        template_id: int,
        *,
        templates_df: pd.DataFrame | None = None,
        debug: bool = False,
    ):
        """Get the Experiment template itself from its template_id."""
        if templates_df is None:
            templates_df = self.list(debug=False)

        return _get_experiment_template(
            api_client=self.api_client,
            templates_df=templates_df,
            template_id=template_id,
            debug=debug,
        )

    def raw(
        self,
        template_id: int,
    ) -> dict[str, Any]:
        """Get the raw API response for a template_id."""
        return _get_experiment_template_raw(
            template_id=template_id,
            api_client=self.api_client,
        )

    def check(
        self,
        template,
        *,
        show_body: bool = True,
        show_metadata: bool = True,
    ) -> dict[str, Any]:
        """Show the contents of a template object."""
        return _check_template(
            template,
            show_body=show_body,
            show_metadata=show_metadata,
        )

    def metadata_from_raw(
        self,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract metadata as a dict from a raw API response."""
        return _extract_metadata_from_raw_entity(data)


    def prepare_metadata(
        self,
        template_metadata: dict[str, Any],
        *,
        clear_values: bool = False,
    ) -> dict[str, Any]:
        """Prepare template metadata for a new Experiment."""
        return _prepare_template_metadata_for_new_experiment(
            template_metadata,
            clear_values=clear_values,
        )


class _ItemTemplates:
    """Service for working with Resource item templates / categories."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Resource item templates / categories as a DataFrame."""
        return _get_item_templates_list(
            api_client=self.api_client,
            team_id=self.team_id,
            debug=debug,
        )

    def id(
        self,
        template_name: str,
        *,
        debug: bool = False,
    ) -> int:
        """Get the ID from a template / category name."""
        return _get_item_template_id(
            api_client=self.api_client,
            team_id=self.team_id,
            template_name=template_name,
            debug=debug,
        )

    def assign(
        self,
        templates_df: pd.DataFrame,
        *,
        template_id: int | None = None,
        template_title: str | None = None,
        debug: bool = False,
    ) -> tuple[int | None, str | None]:
        """Resolve the template_id and title from template_id or template_title."""
        return _assign_template(
            templates_df=templates_df,
            template_id=template_id,
            template_title=template_title,
            debug=debug,
        )

    def entry(
        self,
        template_id: int,
        *,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Get Resource item template / category information from its template_id."""
        return self.raw(template_id, debug=debug)

    def raw(
        self,
        template_id: int,
        *,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Get Resource item template / category information from its template_id."""
        return _get_item_template_raw(
            template_id=template_id,
            api_client=self.api_client,
            team_id=self.team_id,
            debug=debug,
        )

    def metadata_from_raw(
        self,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract metadata as a dict from a raw API response."""
        return _extract_metadata_from_raw_entity(data)

    def prepare_metadata(
        self,
        template_metadata: dict[str, Any],
        *,
        clear_values: bool = False,
    ) -> dict[str, Any]:
        """Prepare template metadata for a new Resource item."""
        return metadata_utils.normalize_metadata_for_elabftw(
            _prepare_template_metadata_for_new_experiment(
                template_metadata,
                clear_values=clear_values,
            )
        )


# Factory functions
def experiment_templates(api_client: elabapi_python.ApiClient) -> _ExperimentTemplates:
    """Create a service for working with Experiment templates."""
    return _ExperimentTemplates(api_client=api_client)


def item_templates(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
) -> _ItemTemplates:
    """Create a service for working with Resource item templates / categories."""
    return _ItemTemplates(
        api_client=api_client,
        team_id=team_id,
    )
