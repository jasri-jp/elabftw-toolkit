"""Read and write HTML tables in the body of an Experiment or Resource item."""

from __future__ import annotations

import logging
from typing import Any, Literal

import elabapi_python
from bs4 import BeautifulSoup
from elabapi_python.rest import ApiException

from . import _compat
from .common import _normalize_entity_type, _patch_entity_body

logger = logging.getLogger("elabftw_toolkit")


EntityType = Literal["experiments", "items"]


__all__ = [
    "entity_tables",
    "experiment_tables",
    "item_tables",
]


# Internal functions

def _get_entity_label(
    *,
    entity_type: EntityType,
    entity_id: int | str,
) -> str:
    """Build an entity label for debug and error output."""
    return f"{entity_type}/{int(entity_id)}"


def _get_entity(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
):
    """Get an Experiment or Item."""
    entity_id = int(entity_id)

    if entity_type == "experiments":
        api = _compat.api_class("ExperimentsApi")(api_client)
        return api.get_experiment(id=entity_id)

    if entity_type == "items":
        api = _compat.api_class("ItemsApi")(api_client)
        return api.get_item(id=entity_id)

    raise ValueError(f"Unsupported entity_type: {entity_type!r}")


def _get_entity_dict(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
) -> dict:
    """Get an Experiment or Item as a dict."""
    entity = _get_entity(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    return entity.to_dict()


def _get_entity_body_from_dict(
    entity_dict: dict,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    allow_empty: bool = False,
) -> str:
    """Get the body HTML from an entity dict."""
    body = entity_dict.get("body", "") or ""

    if not body and not allow_empty:
        raise ValueError(
            f"{_get_entity_label(entity_type=entity_type, entity_id=entity_id)} "
            "has no body."
        )

    return body


def _get_soup_from_entity(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
) -> BeautifulSoup:
    """Get the body of an Experiment or Item as BeautifulSoup."""
    entity_dict = _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    body = _get_entity_body_from_dict(
        entity_dict,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    return BeautifulSoup(body, "html.parser")


def _get_updated_entity_dict(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
) -> dict:
    """Get the updated Experiment or Item as a dict."""
    return _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


def _get_tables(
    soup: BeautifulSoup,
) -> list:
    """Get all tables from BeautifulSoup."""
    return soup.find_all("table")


def _normalize_update_contents(
    update_contents: dict[str, Any] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize table update contents to list[dict]."""
    if isinstance(update_contents, dict):
        update_contents = [update_contents]

    if not isinstance(update_contents, list):
        raise TypeError(
            "update_contents must be a dictionary or a list of dictionaries."
        )

    for index, contents in enumerate(update_contents):
        if not isinstance(contents, dict):
            raise TypeError(
                f"update_contents[{index}] must be a dictionary."
            )

    return update_contents


def _validate_vertical_indices(
    *,
    key_col_index: int,
    value_col_index: int,
) -> None:
    """Validate the column indices for a vertical table."""
    if key_col_index < 0:
        raise ValueError("key_col_index must be greater than or equal to 0.")

    if value_col_index < 0:
        raise ValueError("value_col_index must be greater than or equal to 0.")

    if key_col_index == value_col_index:
        raise ValueError(
            "key_col_index and value_col_index must be different. "
            f"Both are {key_col_index}."
        )


def _validate_horizontal_indices(
    *,
    header_row_index: int,
    target_row_index: int,
) -> None:
    """Validate the row indices for updating a horizontal table."""
    if header_row_index < 0:
        raise ValueError("header_row_index must be greater than or equal to 0.")

    if target_row_index < 0:
        raise ValueError("target_row_index must be greater than or equal to 0.")

    if header_row_index == target_row_index:
        raise ValueError(
            "header_row_index and target_row_index must be different. "
            f"Both are {header_row_index}."
        )


def _validate_horizontal_get_indices(
    *,
    header_row_index: int,
    data_start_row_index: int,
) -> None:
    """Validate the row indices for reading a horizontal table."""
    if header_row_index < 0:
        raise ValueError("header_row_index must be greater than or equal to 0.")

    if data_start_row_index < 0:
        raise ValueError("data_start_row_index must be greater than or equal to 0.")

    if header_row_index == data_start_row_index:
        raise ValueError(
            "header_row_index and data_start_row_index must be different. "
            f"Both are {header_row_index}."
        )


def _get_headers(
    rows: list,
    *,
    table_index: int,
    header_row_index: int,
    debug: bool = False,
) -> list[str]:
    """Get the header names from the given header row."""
    header_cells = rows[header_row_index].find_all(["th", "td"])

    headers = [
        cell.get_text(strip=True)
        for cell in header_cells
    ]

    if debug:
        print(f"Table {table_index}: headers = {headers}")

    return headers


def _get_horizontal_headers(
    rows: list,
    *,
    table_index: int,
    header_row_index: int,
    debug: bool = False,
) -> list[str]:
    """Get the header names from the header row of a horizontal table."""
    return _get_headers(
        rows,
        table_index=table_index,
        header_row_index=header_row_index,
        debug=debug,
    )


def _ensure_horizontal_target_row(
    soup: BeautifulSoup,
    table,
    *,
    table_index: int,
    header_row_index: int,
    target_row_index: int,
    debug: bool = False,
):
    """Add empty rows to a horizontal table as needed so that row target_row_index exists."""
    rows = table.find_all("tr")

    if len(rows) <= header_row_index:
        raise ValueError(
            f"Table {table_index} has no header row at index {header_row_index}."
        )

    header_cells = rows[header_row_index].find_all(["th", "td"])
    column_count = len(header_cells)

    if column_count == 0:
        raise ValueError(
            f"Table {table_index} has no header cells at row {header_row_index}."
        )

    while len(rows) <= target_row_index:
        new_row = soup.new_tag("tr")

        for _ in range(column_count):
            new_cell = soup.new_tag("td")
            new_row.append(new_cell)

        table.append(new_row)
        rows.append(new_row)

        if debug:
            print(
                f"Table {table_index}: added empty row "
                f"at row index {len(rows) - 1}."
            )

    return rows


def _get_table_summaries(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    header_row_index: int = 0,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """List the tables in an Experiment or Item body with their headers."""
    soup = _get_soup_from_entity(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    tables = _get_tables(soup)

    summaries = []

    for table_index, table in enumerate(tables):
        rows = table.find_all("tr")

        if len(rows) <= header_row_index:
            headers = []
        else:
            headers = _get_headers(
                rows,
                table_index=table_index,
                header_row_index=header_row_index,
                debug=debug,
            )

        summaries.append(
            {
                "table_index": table_index,
                "row_count": len(rows),
                "headers": headers,
            }
        )

    return summaries


# Internal functions for vertical tables

def _update_vertical_table(
    soup: BeautifulSoup,
    table,
    *,
    table_index: int,
    contents: dict,
    key_col_index: int = 0,
    value_col_index: int = 1,
    allow_new_keys: bool = False,
    debug: bool = False,
) -> None:
    """Update a vertical table with keys in the first column and values in the second.

    If allow_new_keys=True, keys that are not found are added as new rows.
    """
    rows = table.find_all("tr")

    if not rows:
        raise ValueError(f"Table {table_index} has no rows.")

    required_col_index = max(key_col_index, value_col_index)

    for key, value in contents.items():
        matched = False

        for row_index, row in enumerate(rows):
            cells = row.find_all(["th", "td"])

            if len(cells) <= required_col_index:
                continue

            row_key = cells[key_col_index].get_text(strip=True)

            if row_key != key:
                continue

            cells[value_col_index].clear()
            cells[value_col_index].append(str(value))
            matched = True

            if debug:
                print(
                    f'Table {table_index}, row {row_index}: '
                    f'"{key}" -> value column {value_col_index} = {value}'
                )

            break

        if matched:
            continue

        if allow_new_keys:
            new_row = soup.new_tag("tr")

            for cell_index in range(required_col_index + 1):
                if cell_index == key_col_index:
                    new_cell = soup.new_tag("th")
                    new_cell.append(str(key))
                else:
                    new_cell = soup.new_tag("td")

                    if cell_index == value_col_index:
                        new_cell.append(str(value))

                new_row.append(new_cell)

            table.append(new_row)
            rows.append(new_row)

            if debug:
                print(
                    f'Table {table_index}: added new key "{key}" '
                    f'with value "{value}".'
                )

            continue

        available_keys = []

        for row in rows:
            cells = row.find_all(["th", "td"])
            if len(cells) > key_col_index:
                available_keys.append(cells[key_col_index].get_text(strip=True))

        raise ValueError(
            f'Key "{key}" was not found in vertical table {table_index}. '
            f"Available keys: {available_keys}"
        )


def _update_entity_vertical_tables(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    update_contents: dict[str, Any] | list[dict[str, Any]],
    table_index: int | None = None,
    key_col_index: int = 0,
    value_col_index: int = 1,
    allow_new_keys: bool = False,
    debug: bool = False,
) -> dict:
    """Update vertical HTML tables in an Experiment or Item body."""
    _validate_vertical_indices(
        key_col_index=key_col_index,
        value_col_index=value_col_index,
    )

    entity_id = int(entity_id)
    update_contents = _normalize_update_contents(update_contents)

    entity_dict = _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    current_body = _get_entity_body_from_dict(
        entity_dict,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    current_title = entity_dict.get("title", "")

    soup = BeautifulSoup(current_body, "html.parser")
    tables = _get_tables(soup)

    if table_index is not None:
        if table_index < 0 or table_index >= len(tables):
            raise ValueError(
                f"table_index={table_index} is out of range. "
                f"Number of tables: {len(tables)}."
            )

        if len(update_contents) != 1:
            raise ValueError(
                "When table_index is specified, "
                "update_contents must contain exactly one dictionary."
            )

        _update_vertical_table(
            soup,
            tables[table_index],
            table_index=table_index,
            contents=update_contents[0],
            key_col_index=key_col_index,
            value_col_index=value_col_index,
            allow_new_keys=allow_new_keys,
            debug=debug,
        )

    else:
        if len(tables) < len(update_contents):
            raise ValueError(
                f"Number of tables ({len(tables)}) is fewer than "
                f"update_contents ({len(update_contents)})."
            )

        for current_table_index, contents in enumerate(update_contents):
            _update_vertical_table(
                soup,
                tables[current_table_index],
                table_index=current_table_index,
                contents=contents,
                key_col_index=key_col_index,
                value_col_index=value_col_index,
                allow_new_keys=allow_new_keys,
                debug=debug,
            )

    _patch_entity_body(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        body=str(soup),
    )

    if debug:
        print(
            f"Entity updated: "
            f"{_get_entity_label(entity_type=entity_type, entity_id=entity_id)} "
            f'"{current_title}"'
        )

    return _get_updated_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


# Internal functions for horizontal tables

def _update_horizontal_table(
    soup: BeautifulSoup,
    table,
    *,
    table_index: int,
    contents: dict,
    header_row_index: int = 0,
    target_row_index: int = 1,
    debug: bool = False,
) -> None:
    """Update a horizontal table that has a header row and value rows."""
    rows = _ensure_horizontal_target_row(
        soup,
        table,
        table_index=table_index,
        header_row_index=header_row_index,
        target_row_index=target_row_index,
        debug=debug,
    )

    headers = _get_horizontal_headers(
        rows,
        table_index=table_index,
        header_row_index=header_row_index,
        debug=debug,
    )

    target_cells = rows[target_row_index].find_all(["th", "td"])

    if len(target_cells) < len(headers):
        for _ in range(len(headers) - len(target_cells)):
            new_cell = soup.new_tag("td")
            rows[target_row_index].append(new_cell)

        target_cells = rows[target_row_index].find_all(["th", "td"])

        if debug:
            print(
                f"Table {table_index}: added cells to row {target_row_index}. "
                f"cell count = {len(target_cells)}"
            )

    for key, value in contents.items():
        if key not in headers:
            raise ValueError(
                f'Key "{key}" was not found in horizontal table {table_index}. '
                f"Available headers: {headers}"
            )

        cell_index = headers.index(key)

        target_cells[cell_index].clear()
        target_cells[cell_index].append(str(value))

        if debug:
            print(
                f'Table {table_index}, row {target_row_index}: '
                f'"{key}" -> cell {cell_index} = {value}'
            )


def _update_entity_horizontal_tables(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    update_contents: dict[str, Any] | list[dict[str, Any]],
    table_index: int | None = None,
    header_row_index: int = 0,
    target_row_index: int = 1,
    debug: bool = False,
) -> dict:
    """Update horizontal HTML tables in an Experiment or Item body."""
    _validate_horizontal_indices(
        header_row_index=header_row_index,
        target_row_index=target_row_index,
    )

    entity_id = int(entity_id)
    update_contents = _normalize_update_contents(update_contents)

    entity_dict = _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    current_body = _get_entity_body_from_dict(
        entity_dict,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    current_title = entity_dict.get("title", "")

    soup = BeautifulSoup(current_body, "html.parser")
    tables = _get_tables(soup)

    if table_index is not None:
        if table_index < 0 or table_index >= len(tables):
            raise ValueError(
                f"table_index={table_index} is out of range. "
                f"Number of tables: {len(tables)}."
            )

        for offset, contents in enumerate(update_contents):
            _update_horizontal_table(
                soup,
                tables[table_index],
                table_index=table_index,
                contents=contents,
                header_row_index=header_row_index,
                target_row_index=target_row_index + offset,
                debug=debug,
            )

    else:
        if len(tables) < len(update_contents):
            raise ValueError(
                f"Number of tables ({len(tables)}) is fewer than "
                f"update_contents ({len(update_contents)})."
            )

        for current_table_index, contents in enumerate(update_contents):
            _update_horizontal_table(
                soup,
                tables[current_table_index],
                table_index=current_table_index,
                contents=contents,
                header_row_index=header_row_index,
                target_row_index=target_row_index,
                debug=debug,
            )

    _patch_entity_body(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        body=str(soup),
    )

    if debug:
        print(
            f"Entity updated: "
            f"{_get_entity_label(entity_type=entity_type, entity_id=entity_id)} "
            f'"{current_title}"'
        )

    return _get_updated_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


def _clear_horizontal_table(
    soup: BeautifulSoup,
    table,
    *,
    table_index: int,
    header_row_index: int = 0,
    debug: bool = False,
) -> None:
    """Reset a horizontal table to its header row and one empty value row."""
    rows = table.find_all("tr")

    if len(rows) <= header_row_index:
        raise ValueError(
            f"Table {table_index} has no header row at index {header_row_index}."
        )

    header_cells = rows[header_row_index].find_all(["th", "td"])
    column_count = len(header_cells)

    if column_count == 0:
        raise ValueError(
            f"Table {table_index} has no header cells at row {header_row_index}."
        )

    header_row = rows[header_row_index]

    for row in rows:
        if row is not header_row:
            row.decompose()

    new_row = soup.new_tag("tr")
    for _ in range(column_count):
        new_row.append(soup.new_tag("td"))
    table.append(new_row)

    if debug:
        print(
            f"Table {table_index}: cleared to header row + 1 empty row "
            f"({column_count} columns)."
        )


def _clear_entity_horizontal_table(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    table_index: int,
    header_row_index: int = 0,
    debug: bool = False,
) -> dict:
    """Reset a horizontal HTML table in an Experiment or Item body to its header row and one empty value row."""
    entity_id = int(entity_id)

    entity_dict = _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    current_body = _get_entity_body_from_dict(
        entity_dict,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    soup = BeautifulSoup(current_body, "html.parser")
    tables = _get_tables(soup)

    if table_index < 0 or table_index >= len(tables):
        raise ValueError(
            f"table_index={table_index} is out of range. "
            f"Number of tables: {len(tables)}."
        )

    _clear_horizontal_table(
        soup,
        tables[table_index],
        table_index=table_index,
        header_row_index=header_row_index,
        debug=debug,
    )

    _patch_entity_body(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        body=str(soup),
    )

    if debug:
        print(
            f"Entity has been updated successfully. "
            f"entity = {_get_entity_label(entity_type=entity_type, entity_id=entity_id)}"
        )

    return _get_updated_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


# Internal functions for reading tables

def _table_to_horizontal_records(
    table,
    *,
    table_index: int,
    header_row_index: int = 0,
    data_start_row_index: int = 1,
    debug: bool = False,
) -> list[dict[str, str]]:
    """Convert a horizontal table to list[dict]."""
    rows = table.find_all("tr")

    if len(rows) <= header_row_index:
        raise ValueError(
            f"Table {table_index} has no header row at index {header_row_index}."
        )

    headers = _get_horizontal_headers(
        rows,
        table_index=table_index,
        header_row_index=header_row_index,
        debug=debug,
    )

    records = []

    for row_index, row in enumerate(rows[data_start_row_index:], start=data_start_row_index):
        cells = row.find_all(["th", "td"])

        if not cells:
            continue

        record = {}

        for cell_index, header in enumerate(headers):
            if cell_index >= len(cells):
                record[header] = ""
            else:
                record[header] = cells[cell_index].get_text(strip=True)

        records.append(record)

        if debug:
            print(f"Table {table_index}, row {row_index}: {record}")

    return records


def _table_to_vertical_dict(
    table,
    *,
    table_index: int,
    key_col_index: int = 0,
    value_col_index: int = 1,
    data_start_row_index: int = 1,
    debug: bool = False,
) -> dict[str, str]:
    """Convert a vertical table to a dict."""
    rows = table.find_all("tr")
    required_col_index = max(key_col_index, value_col_index)

    result = {}

    for row_index, row in enumerate(rows[data_start_row_index:], start=data_start_row_index):
        cells = row.find_all(["th", "td"])

        if len(cells) <= required_col_index:
            continue

        key = cells[key_col_index].get_text(strip=True)
        value = cells[value_col_index].get_text(strip=True)

        if not key:
            continue

        if key in result:
            raise ValueError(
                f'Duplicate key "{key}" was found in vertical table {table_index}.'
            )

        result[key] = value

        if debug:
            print(f'Table {table_index}, row {row_index}: "{key}" = "{value}"')

    return result


def _get_entity_table_data(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    table_index: int,
    layout: str = "horizontal",
    header_row_index: int = 0,
    data_start_row_index: int = 1,
    key_col_index: int = 0,
    value_col_index: int = 1,
    debug: bool = False,
):
    """Get the given table in an Experiment or Item body as structured data."""
    soup = _get_soup_from_entity(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    tables = _get_tables(soup)

    if table_index < 0 or table_index >= len(tables):
        raise ValueError(
            f"table_index={table_index} is out of range. "
            f"Number of tables: {len(tables)}."
        )

    table = tables[table_index]

    if layout == "horizontal":
        _validate_horizontal_get_indices(
            header_row_index=header_row_index,
            data_start_row_index=data_start_row_index,
        )

        return _table_to_horizontal_records(
            table,
            table_index=table_index,
            header_row_index=header_row_index,
            data_start_row_index=data_start_row_index,
            debug=debug,
        )

    if layout == "vertical":
        _validate_vertical_indices(
            key_col_index=key_col_index,
            value_col_index=value_col_index,
        )

        if data_start_row_index < 0:
            raise ValueError("data_start_row_index must be greater than or equal to 0.")

        return _table_to_vertical_dict(
            table,
            table_index=table_index,
            key_col_index=key_col_index,
            value_col_index=value_col_index,
            data_start_row_index=data_start_row_index,
            debug=debug,
        )

    raise ValueError(
        f'Unsupported layout: "{layout}". '
        'Use "horizontal" or "vertical".'
    )


def _set_table_collapsible(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    table_index: int,
    summary_text: str | None = None,
    open: bool = False,
    debug: bool = False,
) -> dict:
    """Wrap the given table in <details> to make it collapsible."""
    entity_id = int(entity_id)

    entity_dict = _get_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    current_body = _get_entity_body_from_dict(
        entity_dict,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    soup = BeautifulSoup(current_body, "html.parser")
    tables = _get_tables(soup)

    if table_index < 0 or table_index >= len(tables):
        raise ValueError(
            f"table_index={table_index} is out of range. "
            f"Number of tables: {len(tables)}."
        )

    table = tables[table_index]

    # If the table is already wrapped in details, reuse that details element.
    parent_details = table.find_parent("details")

    if parent_details is not None:
        details_tag = parent_details
        summary_tag = details_tag.find("summary", recursive=False)

        if summary_tag is None:
            summary_tag = soup.new_tag("summary")
            details_tag.insert(0, summary_tag)

    else:
        details_tag = soup.new_tag("details")
        summary_tag = soup.new_tag("summary")

        table.replace_with(details_tag)
        details_tag.append(summary_tag)
        details_tag.append(table)

    if summary_text is None:
        summary_text = f"Table {table_index}"

    summary_tag.clear()
    summary_tag.append(str(summary_text))

    if open:
        details_tag["open"] = ""
    else:
        details_tag.attrs.pop("open", None)

    _patch_entity_body(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        body=str(soup),
    )

    if debug:
        state = "open" if open else "closed"
        print(
            f"Table {table_index} was wrapped with <details>; "
            f"initial state = {state}."
        )

    return _get_updated_entity_dict(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


# Classes

class _EntityTables:
    """Service for working with HTML tables in an Experiment or Item body."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_type: str,
        entity_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.entity_type = _normalize_entity_type(entity_type)
        self.entity_id = int(entity_id)

    def list(
        self,
        *,
        header_row_index: int = 0,
        debug: bool = False,
    ) -> list[dict[str, Any]]:
        """List the tables in the body with their headers."""
        return _get_table_summaries(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            header_row_index=header_row_index,
            debug=debug,
        )

    def update(
        self,
        update_contents: dict[str, Any] | list[dict[str, Any]],
        *,
        layout: str = "horizontal",
        debug: bool = False,
        **kwargs,
    ) -> dict:
        """Update HTML tables in the body.

        Parameters
        ----------
        update_contents : dict[str, Any] | list[dict[str, Any]]
            Update contents for each table.
        layout : str, optional
            "horizontal" or "vertical".
        debug : bool, optional
            If True, print diagnostic output.
        **kwargs
            Extra arguments for each layout.
            horizontal: table_index, header_row_index, target_row_index
            vertical: table_index, key_col_index, value_col_index, allow_new_keys
        """
        if layout == "horizontal":
            return self.update_horizontal(
                update_contents,
                debug=debug,
                **kwargs,
            )

        if layout == "vertical":
            return self.update_vertical(
                update_contents,
                debug=debug,
                **kwargs,
            )

        raise ValueError(
            f'Unsupported layout: "{layout}". '
            'Use "horizontal" or "vertical".'
        )

    def update_vertical(
        self,
        update_contents: dict[str, Any] | list[dict[str, Any]],
        *,
        table_index: int | None = None,
        key_col_index: int = 0,
        value_col_index: int = 1,
        allow_new_keys: bool = False,
        debug: bool = False,
    ) -> dict:
        """Update vertical HTML tables in the body.

        A vertical table is expected to have a key column and a value column.

        If allow_new_keys=True, keys that are not found are added as new rows.
        """
        try:
            return _update_entity_vertical_tables(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                update_contents=update_contents,
                table_index=table_index,
                key_col_index=key_col_index,
                value_col_index=value_col_index,
                allow_new_keys=allow_new_keys,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise

    def update_horizontal(
        self,
        update_contents: dict[str, Any] | list[dict[str, Any]],
        *,
        table_index: int | None = None,
        header_row_index: int = 0,
        target_row_index: int = 1,
        debug: bool = False,
    ) -> dict:
        """Update horizontal HTML tables in the body.

        A horizontal table is expected to have keys in the header row and values in the target row.
        """
        try:
            return _update_entity_horizontal_tables(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                update_contents=update_contents,
                table_index=table_index,
                header_row_index=header_row_index,
                target_row_index=target_row_index,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise

    def clear_horizontal(
        self,
        *,
        table_index: int,
        header_row_index: int = 0,
        debug: bool = False,
    ) -> dict:
        """Reset a horizontal table to its header row and one empty value row.

        Intended to be called before update_horizontal to reinitialize the table,
        for example when the number of columns in update_contents changes.
        """
        try:
            return _clear_entity_horizontal_table(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                table_index=table_index,
                header_row_index=header_row_index,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise

    def get(
        self,
        *,
        table_index: int,
        layout: str = "horizontal",
        debug: bool = False,
        **kwargs,
    ):
        """Get the given table in the body as structured data.

        Parameters
        ----------
        table_index : int
            Index of the table to read.
        layout : str, optional
            "horizontal" or "vertical".
        debug : bool, optional
            If True, print diagnostic output.
        **kwargs
            Extra arguments for each layout.
            horizontal: header_row_index, data_start_row_index
            vertical: key_col_index, value_col_index, data_start_row_index

        Returns
        -------
        list[dict[str, str]] | dict[str, str]
            list[dict] for horizontal,
            dict for vertical.
        """
        if layout == "horizontal":
            return self.get_horizontal(
                table_index=table_index,
                debug=debug,
                **kwargs,
            )

        if layout == "vertical":
            return self.get_vertical(
                table_index=table_index,
                debug=debug,
                **kwargs,
            )

        raise ValueError(
            f'Unsupported layout: "{layout}". '
            'Use "horizontal" or "vertical".'
        )

    def get_horizontal(
        self,
        *,
        table_index: int,
        header_row_index: int = 0,
        data_start_row_index: int = 1,
        debug: bool = False,
    ) -> list[dict[str, str]]:
        """Get a horizontal HTML table in the body.

        A horizontal table is expected to have keys in the header row and values in the rows below.
        """
        try:
            return _get_entity_table_data(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                table_index=table_index,
                layout="horizontal",
                header_row_index=header_row_index,
                data_start_row_index=data_start_row_index,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise

    def get_vertical(
        self,
        *,
        table_index: int,
        key_col_index: int = 0,
        value_col_index: int = 1,
        data_start_row_index: int = 1,
        debug: bool = False,
    ) -> dict[str, str]:
        """Get a vertical HTML table in the body.

        A vertical table is expected to have a key column and a value column.
        """
        try:
            return _get_entity_table_data(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                table_index=table_index,
                layout="vertical",
                key_col_index=key_col_index,
                value_col_index=value_col_index,
                data_start_row_index=data_start_row_index,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise

    def set_collapsible(
        self,
        *,
        table_index: int,
        summary_text: str | None = None,
        open: bool = False,
        debug: bool = False,
    ) -> dict:
        """Make the given table collapsible.

        Parameters
        ----------
        table_index : int
            Index of the table to make collapsible.
        summary_text : str | None, optional
            Text shown as the collapsible heading.
        open : bool, optional
            If True, the table starts expanded.
            If False, the table starts collapsed.
        debug : bool, optional
            If True, print diagnostic output.
        """
        try:
            return _set_table_collapsible(
                api_client=self.api_client,
                entity_type=self.entity_type,
                entity_id=self.entity_id,
                table_index=table_index,
                summary_text=summary_text,
                open=open,
                debug=debug,
            )

        except ApiException as exc:
            logger.debug(f"Exception when calling eLabFTW API: {exc}")
            if getattr(exc, "body", None):
                logger.debug(f"Error details: {exc.body}")
            raise

        except Exception as exc:
            logger.debug(f"An error occurred: {exc}")
            raise


# Factory functions

def entity_tables(
    api_client: elabapi_python.ApiClient,
    entity_type: str,
    entity_id: int | str,
) -> _EntityTables:
    """Create a service for working with HTML tables in an Experiment or Item body."""
    return _EntityTables(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


def experiment_tables(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
) -> _EntityTables:
    """Create a service for working with HTML tables in an Experiment body."""
    return entity_tables(
        api_client=api_client,
        entity_type="experiments",
        entity_id=experiment_id,
    )


def item_tables(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
) -> _EntityTables:
    """Create a service for working with HTML tables in an Item body.

    The eLabFTW API treats a Resource as an Item,
    so use this function for Resource tables too.
    """
    return entity_tables(
        api_client=api_client,
        entity_type="items",
        entity_id=item_id,
    )