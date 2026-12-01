"""Helpers that turn API responses into pandas DataFrames and look up IDs by name."""

from __future__ import annotations

from difflib import get_close_matches
from typing import Any

import pandas as pd

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print


__all__ = [
    "objects_to_dataframe",
    "get_id_by_name",
]


def objects_to_dataframe(objects: list[Any]) -> pd.DataFrame:
    """Convert a list of API response objects to a DataFrame."""
    rows = []

    for obj in objects:
        if hasattr(obj, "to_dict"):
            rows.append(obj.to_dict())
        else:
            rows.append(
                {
                    key: getattr(obj, key)
                    for key in dir(obj)
                    if not key.startswith("_")
                    and not callable(getattr(obj, key))
                }
            )

    return pd.DataFrame(rows)


def get_id_by_name(
    df: pd.DataFrame,
    target_name: str,
    *,
    label: str = "entry",
    cutoff: float = 0.7,
    debug: bool = False,
) -> int:
    """Get the id from a DataFrame by name/title."""
    name_col = None

    for candidate in ["title", "name"]:
        if candidate in df.columns:
            name_col = candidate
            break

    if name_col is None:
        raise ValueError(
            f"{label} name column was not found. "
            f"Columns are: {df.columns.tolist()}"
        )

    if "id" not in df.columns:
        raise ValueError(
            f"{label} id column 'id' was not found. "
            f"Columns are: {df.columns.tolist()}"
        )

    target_name = str(target_name).strip()
    names = df[name_col].astype(str).tolist()

    if target_name in names:
        matched_name = target_name
    else:
        stripped_map = {
            name.strip(): name
            for name in names
        }

        if target_name in stripped_map:
            matched_name = stripped_map[target_name]
        else:
            matches = get_close_matches(
                target_name,
                names,
                n=3,
                cutoff=cutoff,
            )

            if not matches:
                raise ValueError(
                    f'{label} "{target_name}" was not found. '
                    f"Available {label}s: {names}"
                )

            matched_name = matches[0]

            if debug:
                print(
                    f'{label} "{target_name}" was not found exactly. '
                    f'Using closest match: "{matched_name}"'
                )

    matched_rows = df[df[name_col].astype(str) == matched_name]

    if len(matched_rows) > 1:
        display(matched_rows)
        raise ValueError(
            f'Multiple {label}s matched "{matched_name}". '
            "Please specify more strictly."
        )

    matched_id = int(matched_rows.iloc[0]["id"])

    if debug:
        print(f'{label} confirmed: "{matched_name}" -> id = {matched_id}')

    return matched_id
