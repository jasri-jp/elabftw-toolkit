"""Manage Steps (checklists) on Experiments and Resource items."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import elabapi_python
import pandas as pd
import requests
from elabapi_python.rest import ApiException

from . import _compat, _http
from .common import _to_dict

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

__all__ = [
    "steps",
    "experiment_steps",
    "item_steps",
]


def _step_id(step: dict[str, Any]) -> int | None:
    """Get the step ID from a step dict."""
    for key in ("id", "step_id", "subid"):
        value = step.get(key)
        if value is not None:
            return int(value)
    return None


def _step_body(step: dict[str, Any]) -> str:
    """Get the display text from a step dict."""
    for key in ("body", "content", "text"):
        value = step.get(key)
        if value is not None:
            return str(value)
    return ""


def _as_bool(value: Any) -> bool:
    """Convert 0/1, true/false, or bool values from the eLabFTW API to bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("1", "true", "yes", "on"):
            return True
        if normalized in ("0", "false", "no", "off", ""):
            return False
    return bool(value)


def _step_finished(step: dict[str, Any]) -> bool:
    """Get the finished state from a step dict as a bool."""
    for key in ("finished", "completed", "done", "checked"):
        if key in step and step.get(key) is not None:
            return _as_bool(step.get(key))
    return False


def _step_ordering(step: dict[str, Any]) -> Any:
    """Get the ordering from a step dict."""
    for key in ("ordering", "position", "rank"):
        if step.get(key) is not None:
            return step.get(key)
    return None


def _normalize_create_body(
    body: str | dict[str, Any],
    *,
    finished: bool | int = False,
    ordering: int | None = None,
) -> dict[str, Any]:
    """Normalize a step body for creating or updating it through the eLabFTW API."""
    if isinstance(body, dict):
        source = body
        result = {
            "body": _step_body(source),
            "finished": int(_step_finished(source)),
        }
        if _step_ordering(source) is not None:
            result["ordering"] = _step_ordering(source)
        return result

    result = {
        "body": str(body),
        "finished": int(_as_bool(finished)),
    }
    if ordering is not None:
        result["ordering"] = int(ordering)
    return result


def _normalize_update_payloads(
    *,
    body: str | None = None,
    finished: bool | int | None = None,
) -> list[dict[str, Any]]:
    """Build the list of candidate PATCH payloads for updating a step.

    Depending on the eLabFTW version, a body update accepts ``{"body": ...}``
    or requires ``{"action": "update", "body": ...}``, so body updates
    get several candidates.

    Updating the finished state requires ``action="finish"``.
    """
    if body is None and finished is None:
        raise ValueError("Specify at least one of body or finished.")

    if body is not None and finished is not None:
        raise ValueError(
            "body and finished cannot be specified together. "
            "Update the body and the finished state in separate calls."
        )

    if body is not None:
        text = str(body)
        return [
            {"body": text},
            {"action": "update", "body": text},
        ]

    return [
        {"action": "finish", "finished": int(_as_bool(finished))},
    ]


class _Steps:
    """Service for eLabFTW Steps (checklists)."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_type: str = "experiments",
    ) -> None:
        self.api_client = api_client
        self.entity_type = entity_type
        self.steps_api = _compat.api_class("StepsApi")(api_client)

    @property
    def _base_url(self) -> str:
        return self.api_client.configuration.host.rstrip("/")

    @property
    def _headers(self) -> dict[str, str]:
        api_key = self.api_client.configuration.api_key["api_key"]
        return {
            "Authorization": api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _url(self, entity_id: int | str, step_id: int | str | None = None) -> str:
        url = f"{self._base_url}/{self.entity_type}/{int(entity_id)}/steps"
        if step_id is not None:
            url = f"{url}/{int(step_id)}"
        return url

    def raw(self, entity_id: int | str) -> list[dict[str, Any]]:
        """Get the Steps as a list of raw dicts."""
        try:
            response = self.steps_api.read_steps(
                self.entity_type,
                int(entity_id),
            )
            return [_to_dict(step) for step in response]
        except (ApiException, TypeError, AttributeError):
            # Raw HTTP fallback for differences between generated elabapi-python versions.
            response = _http.get(
                self._url(entity_id),
                api_client=self.api_client,
                headers=self._headers,
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, list):
                return [_to_dict(step) for step in data]
            return [_to_dict(step) for step in data.get("steps", [])]

    def list(self, entity_id: int | str, *, debug: bool = False) -> pd.DataFrame:
        """Get the Steps as a DataFrame."""
        rows = []
        for step in self.raw(entity_id):
            rows.append(
                {
                    "id": _step_id(step),
                    "body": _step_body(step),
                    "finished": _step_finished(step),
                    "ordering": _step_ordering(step),
                }
            )

        steps_df = pd.DataFrame(rows)
        if not steps_df.empty:
            sort_columns = [
                col for col in ("ordering", "id") if col in steps_df.columns
            ]
            if sort_columns:
                steps_df = steps_df.sort_values(sort_columns).reset_index(drop=True)

        if debug:
            display(steps_df)

        return steps_df

    def add(
        self,
        entity_id: int | str,
        body: str,
        *,
        finished: bool | int = False,
        ordering: int | None = None,
    ) -> dict[str, Any]:
        """Add one step."""
        create_body = _normalize_create_body(
            body,
            finished=finished,
            ordering=ordering,
        )

        try:
            response = self.steps_api.post_step(
                self.entity_type,
                int(entity_id),
                body=create_body,
            )
            return _to_dict(response)
        except TypeError:
            response = self.steps_api.post_step(
                entity_type=self.entity_type,
                id=int(entity_id),
                body=create_body,
            )
            return _to_dict(response)
        except (ApiException, AttributeError):
            response = _http.post(
                self._url(entity_id),
                api_client=self.api_client,
                headers=self._headers,
                json=create_body,
            )
            response.raise_for_status()
            if response.text.strip():
                return _to_dict(response.json())
            return {}

    def _patch_step_once(
        self,
        entity_id: int | str,
        step_id: int | str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Send a step PATCH with a single payload."""
        try:
            response = self.steps_api.patch_step(
                self.entity_type,
                int(entity_id),
                int(step_id),
                body=payload,
            )
            return _to_dict(response)
        except TypeError:
            response = self.steps_api.patch_step(
                entity_type=self.entity_type,
                id=int(entity_id),
                subid=int(step_id),
                body=payload,
            )
            return _to_dict(response)
        except (ApiException, AttributeError):
            response = _http.patch(
                self._url(entity_id, step_id),
                api_client=self.api_client,
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            if response.text.strip():
                return _to_dict(response.json())
            return {}

    def update(
        self,
        entity_id: int | str,
        step_id: int | str,
        *,
        body: str | None = None,
        finished: bool | int | None = None,
    ) -> dict[str, Any]:
        """Update the body or finished state of a step."""
        payloads = _normalize_update_payloads(body=body, finished=finished)
        errors: list[str] = []

        for payload in payloads:
            try:
                return self._patch_step_once(entity_id, step_id, payload)
            except (ApiException, requests.HTTPError) as exc:
                errors.append(f"payload={payload!r}: {exc}")
                continue

        raise RuntimeError(
            "Failed to update the step. Payloads tried: "
            + " | ".join(errors)
        )

    def set_finished(
        self,
        entity_id: int | str,
        step_id: int | str,
        finished: bool | int = True,
    ) -> dict[str, Any]:
        """Update only the finished state of a step."""
        return self.update(entity_id, step_id, finished=finished)

    def toggle(self, entity_id: int | str, step_id: int | str) -> dict[str, Any]:
        """Toggle the finished state of a step."""
        steps_df = self.list(entity_id)
        matched = steps_df[steps_df["id"].astype(int) == int(step_id)]
        if matched.empty:
            raise ValueError(f"Step id {step_id} was not found.")
        current = bool(matched.iloc[0]["finished"])
        return self.set_finished(entity_id, step_id, not current)

    def delete(self, entity_id: int | str, step_id: int | str) -> None:
        """Delete one step."""
        try:
            self.steps_api.delete_step(
                self.entity_type,
                int(entity_id),
                int(step_id),
            )
            return
        except TypeError:
            self.steps_api.delete_step(
                entity_type=self.entity_type,
                id=int(entity_id),
                subid=int(step_id),
            )
            return
        except (ApiException, AttributeError):
            response = _http.delete(
                self._url(entity_id, step_id),
                api_client=self.api_client,
                headers=self._headers,
            )
            response.raise_for_status()

    def replace(
        self,
        entity_id: int | str,
        step_bodies: Iterable[str | dict[str, Any]],
        *,
        delete_existing: bool = True,
    ) -> int:
        """Replace the Steps with the given list.

        Parameters
        ----------
        entity_id : int or str
            ID of the target Experiment, Resource, or Template.
        step_bodies : iterable of str or dict
            Steps to add. For a dict, body, finished, and ordering are used.
        delete_existing : bool, optional
            If True, delete the existing steps before adding.

        Returns
        -------
        int
            Number of steps added.
        """
        if delete_existing:
            existing_df = self.list(entity_id)
            for _, row in existing_df.iterrows():
                self.delete(entity_id, int(row["id"]))

        count = 0
        for index, step in enumerate(step_bodies, start=1):
            if isinstance(step, dict):
                create_body = _normalize_create_body(step)
                self.add(
                    entity_id,
                    create_body["body"],
                    finished=create_body.get("finished", 0),
                    ordering=create_body.get("ordering", index),
                )
            else:
                self.add(entity_id, str(step), ordering=index)
            count += 1

        return count

    def set_finished_by_body(
        self,
        entity_id: int | str,
        body_contains: str,
        finished: bool | int = True,
        *,
        exact: bool = False,
    ) -> list[int]:
        """Find steps by body text and update their finished state.

        Returns
        -------
        list of int
            IDs of the updated steps.
        """
        keyword = str(body_contains)
        steps_df = self.list(entity_id)
        updated_ids: list[int] = []

        for _, row in steps_df.iterrows():
            current_body = str(row["body"])
            matched = current_body == keyword if exact else keyword in current_body
            if not matched:
                continue
            step_id = int(row["id"])
            self.set_finished(entity_id, step_id, finished)
            updated_ids.append(step_id)

        if not updated_ids:
            raise ValueError(f"Matched step was not found: {body_contains}")

        return updated_ids

    def copy_to(
        self,
        source_entity_id: int | str,
        target_entity_id: int | str,
        *,
        target_entity_type: str = "experiments",
        reset_finished: bool = False,
    ) -> int:
        """Copy the Steps of this entity_type to another entity."""
        target_service = _Steps(
            self.api_client,
            entity_type=target_entity_type,
        )

        count = 0
        for step in self.raw(source_entity_id):
            create_body = _normalize_create_body(step)
            if reset_finished:
                create_body["finished"] = 0
            target_service.add(
                target_entity_id,
                create_body["body"],
                finished=create_body.get("finished", 0),
                ordering=create_body.get("ordering"),
            )
            count += 1

        return count


def steps(
    api_client: elabapi_python.ApiClient,
    entity_type: str = "experiments",
) -> _Steps:
    """Return a Steps service for any entity_type."""
    return _Steps(api_client, entity_type=entity_type)


def experiment_steps(api_client: elabapi_python.ApiClient) -> _Steps:
    """Return a Steps service for Experiments."""
    return _Steps(api_client, entity_type="experiments")


def item_steps(api_client: elabapi_python.ApiClient) -> _Steps:
    """Return a Steps service for Resources (Database items)."""
    return _Steps(api_client, entity_type="items")
