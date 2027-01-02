"""Set read and write permissions on Experiments and Resource items."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from enum import IntEnum
from typing import Any, Literal

import elabapi_python
import pandas as pd
from elabapi_python.rest import ApiException

from . import _compat, _http
from .common import _to_dict

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

__all__ = [
    "BasePermission",
    "PERMISSION_BASE",
    "BASE_PERMISSIONS",
    "experiment_permissions",
    "item_permissions",
]


class BasePermission(IntEnum):
    """eLabFTW base permissions.

    Passing this enum instead of a string helps avoid typos.
    """

    PUBLIC = 50
    ORGANIZATION = 40
    TEAM = 30
    OWNER_ADMIN = 20
    OWNER_ONLY = 10


class _PermissionBaseNamespace:
    """Namespace of base permissions, for use from the client with autocompletion.

    Examples
    --------
    ``elab.permission_base.owner_admin``
    ``elab.permission_base.team``
    """

    public = BasePermission.PUBLIC
    organization = BasePermission.ORGANIZATION
    team = BasePermission.TEAM
    owner_admin = BasePermission.OWNER_ADMIN
    owner_only = BasePermission.OWNER_ONLY


PERMISSION_BASE = _PermissionBaseNamespace()


# Matches the eLabFTW BasePermissions enum.
# Strings are also accepted for compatibility with existing code, but
# new code should use BasePermission or elab.permission_base.*.
BASE_PERMISSIONS: dict[str, int] = {
    "public": int(BasePermission.PUBLIC),
    "organization": int(BasePermission.ORGANIZATION),
    "team": int(BasePermission.TEAM),
    "team_members": int(BasePermission.TEAM),
    "owner_admin": int(BasePermission.OWNER_ADMIN),
    "owner_and_admin": int(BasePermission.OWNER_ADMIN),
    "owner_admins": int(BasePermission.OWNER_ADMIN),
    "owner": int(BasePermission.OWNER_ONLY),
    "owner_only": int(BasePermission.OWNER_ONLY),
}

BASE_PERMISSION_LABELS: dict[int, str] = {
    50: "Everyone including anonymous users",
    40: "Everyone with an account",
    30: "Only members of the team",
    20: "Only owner and admins",
    10: "Only owner",
}

OWNER_AND_ADMIN_BASE = int(BasePermission.OWNER_ADMIN)
BROAD_BASE_PERMISSIONS = {
    int(BasePermission.ORGANIZATION),
    int(BasePermission.PUBLIC),
}
ALLOW_BROAD_PERMISSIONS_ENV = "ELABFTW_ALLOW_BROAD_PERMISSIONS"
PermissionKind = Literal["read", "write"]


def _first_non_empty(mapping: dict[str, Any], keys: Iterable[str]) -> Any:
    """Return the first value among the candidate keys that is not None or empty."""
    for key in keys:
        if key not in mapping:
            continue
        value = mapping.get(key)
        if value is None:
            continue
        if isinstance(value, str) and value.strip() == "":
            continue
        return value
    return None


def _extract_usergroup_id(row: dict[str, Any]) -> int | None:
    """Extract the internal ID from a User Group row, as robustly as possible."""
    value = _first_non_empty(
        row,
        (
            "id",
            "subid",
            "teamgroup_id",
            "teamgroupid",
            "group_id",
            "groupid",
            "id_teamgroup",
            "team_group_id",
            "usergroup_id",
            "usergroupid",
        ),
    )
    if value is not None:
        try:
            return int(value)
        except (TypeError, ValueError):
            pass

    # Handle cases where the ID is in a nested dict, due to elabapi-python generated models or response differences.
    for nested_key in ("teamgroup", "usergroup", "group", "data", "value"):
        nested = row.get(nested_key)
        if isinstance(nested, dict):
            nested_id = _extract_usergroup_id(nested)
            if nested_id is not None:
                return nested_id
    return None


def _extract_usergroup_name(row: dict[str, Any]) -> str | None:
    """Extract the display name from a User Group row, as robustly as possible."""
    value = _first_non_empty(
        row,
        (
            "name",
            "title",
            "teamgroup_name",
            "group_name",
            "usergroup_name",
            "display_name",
        ),
    )
    if value is not None:
        return str(value)

    for nested_key in ("teamgroup", "usergroup", "group", "data", "value"):
        nested = row.get(nested_key)
        if isinstance(nested, dict):
            nested_name = _extract_usergroup_name(nested)
            if nested_name is not None:
                return nested_name
    return None


def _normalize_usergroup_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize User Group rows into DataFrame rows with id and name."""
    normalized: list[dict[str, Any]] = []
    for row in rows:
        source = _to_dict(row)
        group_id = _extract_usergroup_id(source)
        group_name = _extract_usergroup_name(source)

        # The TeamgroupsApi generated model sometimes returns only empty attributes.
        # Skip such rows here and leave them to the raw HTTP fallback that follows.
        if group_id is None and group_name is None:
            continue

        normalized_row = dict(source)
        normalized_row["id"] = group_id
        normalized_row["name"] = group_name
        normalized.append(normalized_row)
    return normalized

def _normalize_id_list(values: Iterable[int | str] | int | str | None) -> list[int]:
    """Normalize an int, str, or iterable into a list of int."""
    if values is None:
        return []
    if isinstance(values, (int, str)):
        return [int(values)]
    return [int(value) for value in values]


def _normalize_name_list(values: Iterable[str] | str | None) -> list[str]:
    """Normalize a str, iterable[str], or None into a list of str."""
    if values is None:
        return []
    if isinstance(values, str):
        return [values]
    return [str(value) for value in values]


def _env_flag_is_true(name: str) -> bool:
    """Return whether the environment variable is explicitly set to a true value."""
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _assert_base_permission_allowed(base_value: int) -> None:
    """Reject broad permissions unless the environment variable allows them."""
    if base_value not in BROAD_BASE_PERMISSIONS:
        return
    if _env_flag_is_true(ALLOW_BROAD_PERMISSIONS_ENV):
        return

    label = BASE_PERMISSION_LABELS.get(base_value, str(base_value))
    raise ValueError(
        "organization / public are not allowed by default because they expose the entry too broadly."
        f" requested={base_value} ({label}). "
        f"Only if you really need it, set the environment variable {ALLOW_BROAD_PERMISSIONS_ENV}=1 "
        "and run again."
    )


def _normalize_base_permission(base: BasePermission | int | str) -> int:
    """Convert a base permission into the eLabFTW base permission number.

    Parameters
    ----------
    base : BasePermission, int, or str
        Preferably a BasePermission such as ``elab.permission_base.owner_admin``.
        For compatibility with existing code, the numbers 10, 20, 30, 40, 50
        and strings such as ``owner_admin`` are also accepted.
    """
    if isinstance(base, BasePermission):
        value = int(base)
        _assert_base_permission_allowed(value)
        return value

    if isinstance(base, int):
        if base not in BASE_PERMISSION_LABELS:
            raise ValueError(
                f"Unknown base permission value: {base}. "
                f"Allowed values: {sorted(BASE_PERMISSION_LABELS)}"
            )
        _assert_base_permission_allowed(base)
        return base

    key = str(base).strip().lower().replace("-", "_").replace(" ", "_")
    if key not in BASE_PERMISSIONS:
        raise ValueError(
            "Unknown base permission: "
            f"{base!r}. Allowed names: {sorted(BASE_PERMISSIONS)}"
        )
    value = BASE_PERMISSIONS[key]
    _assert_base_permission_allowed(value)
    return value


def _permission_dict(
    *,
    usergroups: Iterable[int | str] | int | str | None = None,
    teamgroups: Iterable[int | str] | int | str | None = None,
    teams: Iterable[int | str] | int | str | None = None,
    users: Iterable[int | str] | int | str | None = None,
) -> dict[str, Any]:
    """Build the permission dict for eLabFTW canread / canwrite.

    Notes
    -----
    In the eLabFTW API, the base permission is in ``canread_base`` / ``canwrite_base``
    and the lists of individual grants are in ``canread`` / ``canwrite``.
    So this dict does not include ``base``.
    In the API, User Groups are given with the ``teamgroups`` key.
    """
    group_values = usergroups if usergroups is not None else teamgroups
    return {
        "teams": _normalize_id_list(teams),
        "teamgroups": _normalize_id_list(group_values),
        "users": _normalize_id_list(users),
    }


def _permission_json(
    *,
    usergroups: Iterable[int | str] | int | str | None = None,
    teamgroups: Iterable[int | str] | int | str | None = None,
    teams: Iterable[int | str] | int | str | None = None,
    users: Iterable[int | str] | int | str | None = None,
) -> str:
    """Build the permission JSON string to send to the eLabFTW API."""
    return json.dumps(
        _permission_dict(
            usergroups=usergroups,
            teamgroups=teamgroups,
            teams=teams,
            users=users,
        )
    )


def _loads_permission_value(value: Any) -> dict[str, Any]:
    """Normalize an eLabFTW permission value into a dict.

    Depending on the environment, the permissions a template sets for entries created from it
    may be returned as a JSON string, a dict, or a generated model object.
    """
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if hasattr(value, "to_dict"):
        converted = value.to_dict()
        return converted if isinstance(converted, dict) else {}
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return {}
        parsed = json.loads(text)
        if parsed is None:
            return {}
        if not isinstance(parsed, dict):
            raise TypeError(f"Permission JSON must decode to dict, got {type(parsed)}")
        return parsed
    return _to_dict(value)


def _extract_base_from_template_raw(
    template_raw: dict[str, Any],
    key: str,
) -> int:
    """Get the base permission for entries created from a template, from the template raw dict.

    In eLabFTW, the lists of individual grants for entries created from a template are in
    ``canread_target`` / ``canwrite_target``, and the base permission is in
    the separate fields ``canread_target_base`` / ``canwrite_target_base``.
    So it is normal for the ``canread_target`` / ``canwrite_target`` JSON
    to have no ``base``.
    """
    if key not in template_raw or template_raw.get(key) in (None, ""):
        raise ValueError(
            "Could not get the base permission the template sets for entries created from it."
            f" missing={key}. "
            "The template's own canread_base/canwrite_base are not used as a fallback."
        )
    return _normalize_base_permission(int(template_raw.get(key)))


def _extract_permission_list_dict(permission_dict: dict[str, Any]) -> dict[str, Any]:
    """Build a dict of teams / teamgroups / users, without base."""
    return _permission_dict(
        teams=permission_dict.get("teams"),
        teamgroups=permission_dict.get("teamgroups"),
        users=permission_dict.get("users"),
    )


def _normalize_bool_int(value: Any) -> int:
    """Normalize a value to 0/1 for PATCH requests to eLabFTW."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return 1 if value else 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return 1
        if normalized in {"0", "false", "no", "off", ""}:
            return 0
    return 1 if value else 0


class _EntityPermissions:
    """Service for managing permissions on Experiments and Items."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_type: str,
    ) -> None:
        self.api_client = api_client
        self.entity_type = entity_type

        if entity_type == "experiments":
            self.entity_api = _compat.api_class("ExperimentsApi")(api_client)
            self._patch_method_name = "patch_experiment"
        elif entity_type == "items":
            self.entity_api = _compat.api_class("ItemsApi")(api_client)
            self._patch_method_name = "patch_item"
        else:
            raise ValueError("entity_type must be 'experiments' or 'items'.")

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

    def _url(self, entity_id: int | str | None = None) -> str:
        url = f"{self._base_url}/{self.entity_type}"
        if entity_id is not None:
            url = f"{url}/{int(entity_id)}"
        return url

    def base_permissions(
        self,
        *,
        include_broad: bool | None = None,
        debug: bool = False,
    ) -> pd.DataFrame:
        """Return the base permission names you can use and their eLabFTW internal values.

        To stay on the safe side, only ``team`` / ``owner_admin`` / ``owner_only``
        are shown by default. To show ``organization`` / ``public``, set
        ``include_broad=True`` or the environment variable
        ``ELABFTW_ALLOW_BROAD_PERMISSIONS=1``.
        """
        show_broad = (
            _env_flag_is_true(ALLOW_BROAD_PERMISSIONS_ENV)
            if include_broad is None
            else bool(include_broad)
        )
        rows = [
            {"name": "team", "value": 30, "label": BASE_PERMISSION_LABELS[30]},
            {"name": "owner_admin", "value": 20, "label": BASE_PERMISSION_LABELS[20]},
            {"name": "owner_only", "value": 10, "label": BASE_PERMISSION_LABELS[10]},
        ]
        if show_broad:
            rows.extend([
                {"name": "organization", "value": 40, "label": BASE_PERMISSION_LABELS[40]},
                {"name": "public", "value": 50, "label": BASE_PERMISSION_LABELS[50]},
            ])
        df = pd.DataFrame(rows)
        if debug:
            display(df)
        return df

    def _team_id_from_entity(self, entity_id: int | str) -> int | None:
        """Get the team id of the target entity."""
        entity = self.read(entity_id)
        team_id = entity.get("team")
        if team_id is None:
            return None
        return int(team_id)

    def _current_team_id(self) -> int | None:
        """Get the current team id of the API key."""
        response = _http.get(
            f"{self._base_url}/users/me",
            api_client=self.api_client,
            headers=self._headers,
        )
        response.raise_for_status()
        data = response.json()

        # The returned field name may differ by eLabFTW version and permissions.
        for key in ("team", "team_id", "current_team", "current_team_id"):
            value = data.get(key) if isinstance(data, dict) else None
            if value is not None:
                return int(value)
        return None

    def _teamgroups_from_api_client(self, team_id: int | str) -> list[dict[str, Any]]:
        """Try to list User Groups with the elabapi-python TeamgroupsApi."""
        teamgroups_api_class = getattr(elabapi_python, "TeamgroupsApi", None)
        if teamgroups_api_class is None:
            return []

        api = teamgroups_api_class(self.api_client)
        method_names = (
            "read_team_teamgroups",
            "read_teamgroups",
            "get_team_teamgroups",
        )
        for method_name in method_names:
            method = getattr(api, method_name, None)
            if method is None:
                continue
            try:
                response = method(int(team_id))
                return [_to_dict(row) for row in response]
            except (TypeError, ValueError):
                try:
                    response = method(team_id)
                    return [_to_dict(row) for row in response]
                except Exception:
                    continue
            except Exception:
                # On generated-client differences, missing permissions, or unsupported endpoints, leave it to the raw HTTP fallback.
                continue
        return []

    def _rows_from_teamgroups_response(self, data: Any) -> list[dict[str, Any]]:
        """Normalize a User Group API response into a list of rows.

        Depending on the environment, eLabFTW ``/teams/{id}/teamgroups`` may return
        a dict of dicts like this:

        ``{"1": {"id": 1, "name": "register"}, "3": {"id": 3, "name": "test_group"}}``

        This form is also converted to list[dict] so it can be passed to pandas.DataFrame.
        """
        if isinstance(data, list):
            return [_to_dict(row) for row in data]

        if isinstance(data, dict):
            for key in ("teamgroups", "usergroups", "groups", "items", "data", "results"):
                value = data.get(key)
                if isinstance(value, list):
                    return [_to_dict(row) for row in value]
                if isinstance(value, dict):
                    nested_rows = self._rows_from_teamgroups_response(value)
                    if nested_rows:
                        return nested_rows

            # eLabFTW may return a dict of dicts such as {"1": {...}, "3": {...}}.
            dict_values = [value for value in data.values() if isinstance(value, dict)]
            if dict_values:
                rows: list[dict[str, Any]] = []
                for key, value in data.items():
                    if not isinstance(value, dict):
                        continue
                    row = _to_dict(value)
                    # Keep the outer key as a candidate ID, just in case.
                    row.setdefault("id", key)
                    rows.append(row)
                return rows

            # Handle a response for a single group.
            if any(key in data for key in ("id", "name", "title")):
                return [_to_dict(data)]

        return []

    def _read_teamgroups_url(
        self,
        url: str,
        *,
        debug: bool = False,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Try to list User Groups from the given URL."""
        try:
            response = _http.get(url, headers=self._headers, api_client=self.api_client)
            if debug:
                print(f"GET {url} -> {response.status_code}")
            if response.status_code in (401, 403, 404, 405):
                return [], f"{response.status_code}: {response.text[:300]}"
            response.raise_for_status()
            rows = self._rows_from_teamgroups_response(response.json())
            return rows, None
        except Exception as exc:
            if debug:
                print(f"GET {url} failed: {exc}")
            return [], str(exc)

    def _rows_from_users_response(self, data: Any) -> list[dict[str, Any]]:
        """Normalize a Users API response into a list of rows."""
        if isinstance(data, list):
            return [_to_dict(row) for row in data]

        if isinstance(data, dict):
            for key in ("users", "items", "data", "results"):
                value = data.get(key)
                if isinstance(value, list):
                    return [_to_dict(row) for row in value]
                if isinstance(value, dict):
                    nested_rows = self._rows_from_users_response(value)
                    if nested_rows:
                        return nested_rows

            dict_values = [value for value in data.values() if isinstance(value, dict)]
            if dict_values:
                rows: list[dict[str, Any]] = []
                for key, value in data.items():
                    if not isinstance(value, dict):
                        continue
                    row = _to_dict(value)
                    row.setdefault("userid", key)
                    rows.append(row)
                return rows

            if any(key in data for key in ("userid", "id", "fullname", "email")):
                return [_to_dict(data)]

        return []

    def _normalize_user_rows(self, rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Normalize Users rows into rows with id, fullname, and email."""
        normalized: list[dict[str, Any]] = []
        for row in rows:
            source = _to_dict(row)
            user_id = _first_non_empty(
                source,
                ("userid", "user_id", "id", "id_user"),
            )
            try:
                normalized_id = int(user_id) if user_id is not None else None
            except (TypeError, ValueError):
                normalized_id = None

            firstname = source.get("firstname")
            lastname = source.get("lastname")
            fullname = _first_non_empty(source, ("fullname", "name", "display_name"))
            if fullname is None and (firstname or lastname):
                fullname = f"{firstname or ''} {lastname or ''}".strip()
            email = _first_non_empty(source, ("email", "mail"))

            if normalized_id is None and fullname is None and email is None:
                continue

            normalized_row = dict(source)
            normalized_row["id"] = normalized_id
            normalized_row["userid"] = normalized_id
            normalized_row["fullname"] = None if fullname is None else str(fullname)
            normalized_row["email"] = None if email is None else str(email)
            normalized.append(normalized_row)
        return normalized

    def users(
        self,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        current_team: bool = False,
        debug: bool = False,
    ) -> pd.DataFrame:
        """List the users you can grant permissions to.

        Uses the eLabFTW API ``/users`` endpoint, usually filtered by the team
        of the target entity.
        """
        params: dict[str, Any] = {}
        team_ref: str | None = None

        if team_id is None and entity_id is not None:
            team_id = self._team_id_from_entity(entity_id)
        if team_id is not None:
            team_ref = str(team_id).strip()
            if team_ref == "current":
                params["currentTeam"] = 1
            else:
                params["team"] = int(team_ref)
        elif current_team:
            params["currentTeam"] = 1

        response = _http.get(
            f"{self._base_url}/users",
            api_client=self.api_client,
            headers=self._headers,
            params=params or None,
        )
        if debug:
            print(f"GET {response.url} -> {response.status_code}")
        response.raise_for_status()

        rows = self._normalize_user_rows(
            self._rows_from_users_response(response.json())
        )
        users_df = pd.DataFrame(rows)
        if "id" in users_df.columns:
            users_df["id"] = pd.to_numeric(
                users_df["id"],
                errors="coerce",
            ).astype("Int64")
        if not users_df.empty:
            sort_columns = [col for col in ("fullname", "email", "id") if col in users_df.columns]
            if sort_columns:
                users_df = users_df.sort_values(sort_columns).reset_index(drop=True)

        if debug:
            if team_ref is not None:
                print(f"team_id = {team_ref}")
            display(users_df)

        return users_df

    def user_id(
        self,
        value: str,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> int:
        """Get the internal user ID from a user name, full name, or email address."""
        users_df = self.users(
            team_id=team_id,
            entity_id=entity_id,
            debug=debug,
        )
        if users_df.empty:
            raise ValueError(
                "The API returned an empty user list for the target team."
                " Pass user_ids=... directly, or check the permissions of the API key."
            )

        target = str(value)
        searchable_columns = [
            col for col in ("fullname", "email", "firstname", "lastname")
            if col in users_df.columns
        ]
        if not searchable_columns:
            raise ValueError(
                "No user name or email address column was found."
                f" columns={list(users_df.columns)}"
            )

        mask = pd.Series(False, index=users_df.index)
        for col in searchable_columns:
            series = users_df[col].astype(str)
            if exact:
                mask = mask | (series == target)
            else:
                mask = mask | series.str.contains(target, regex=False)

        matched = users_df[mask]
        if matched.empty:
            available_cols = [col for col in ("id", "fullname", "email") if col in users_df.columns]
            available = users_df[available_cols].to_dict("records")
            raise ValueError(
                f"User not found: {value}. "
                f"available={available}"
            )
        if len(matched) > 1:
            raise ValueError(
                f"More than one user matched: {value}\n{matched}"
            )

        matched_id = matched.iloc[0].get("id")
        if pd.isna(matched_id):
            raise ValueError(
                f"Could not get the user ID: {value}. "
                "Check the columns of users() with debug=True."
            )
        return int(matched_id)

    def user_ids(
        self,
        names: Iterable[str] | str | None,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> list[int]:
        """Get a list of internal user IDs from a list of user names, full names, or email addresses."""
        return [
            self.user_id(
                name,
                team_id=team_id,
                entity_id=entity_id,
                exact=exact,
                debug=debug,
            )
            for name in _normalize_name_list(names)
        ]


    def usergroups(
        self,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        debug: bool = False,
    ) -> pd.DataFrame:
        """List User Groups.

        Parameters
        ----------
        team_id : int or str, optional
            eLabFTW team ID. If omitted and ``entity_id`` is given, it is taken
            from the ``team`` of the target Experiment / Item.
        entity_id : int or str, optional
            ID of the target Experiment / Item. Passing this is the safe choice for tests and normal use.

        Returns
        -------
        pandas.DataFrame
            The User Groups. Usually includes ``id`` and ``name``.
        """
        if team_id is None and entity_id is not None:
            team_id = self._team_id_from_entity(entity_id)
        if team_id is None:
            team_id = self._current_team_id()
        if team_id is None:
            raise ValueError(
                "Could not determine the team id to list User Groups for."
                " Pass usergroups(entity_id=...) or usergroups(team_id=...)."
            )

        team_ref = str(team_id).strip()
        rows: list[dict[str, Any]] = []
        errors: list[str] = []

        # First use the official OpenAPI endpoint through elabapi-python.
        api_rows = self._teamgroups_from_api_client(team_ref)
        rows = _normalize_usergroup_rows(api_rows)
        has_usable_id = any(row.get("id") is not None for row in rows)
        if debug and api_rows:
            print(f"TeamgroupsApi returned {len(api_rows)} raw row(s).")
            if not rows or not has_usable_id:
                print(
                    "TeamgroupsApi rows did not contain usable id/name; "
                    "falling back to raw HTTP endpoints."
                )

        # To handle eLabFTW version differences, also try several candidates over raw HTTP.
        # /teams/{id}/teamgroups is the official OpenAPI path. Some environments also accept current.
        if not rows or not has_usable_id:
            candidate_urls = [f"{self._base_url}/teams/{team_ref}/teamgroups"]
            if team_ref != "current":
                candidate_urls.append(f"{self._base_url}/teams/current/teamgroups")
            for url in candidate_urls:
                candidate_rows, error = self._read_teamgroups_url(url, debug=debug)
                normalized_rows = _normalize_usergroup_rows(candidate_rows)
                if normalized_rows:
                    rows = normalized_rows
                    break
                if candidate_rows and debug:
                    print(
                        f"GET {url} returned rows, but no usable id/name was found."
                    )
                if error:
                    errors.append(f"{url}: {error}")

        usergroups_df = pd.DataFrame(rows)
        if "id" in usergroups_df.columns:
            usergroups_df["id"] = pd.to_numeric(
                usergroups_df["id"],
                errors="coerce",
            ).astype("Int64")

        if debug:
            print(f"team_id = {team_ref}")
            if errors:
                print("teamgroups endpoint notes:")
                for error in errors:
                    print(f"  - {error}")
            display(usergroups_df)

        return usergroups_df


    def usergroups_raw(
        self,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        debug: bool = True,
    ) -> dict[str, Any]:
        """Return raw information for troubleshooting User Group lookups.

        For normal use, call ``usergroups()``. This method is for diagnosis when
        User Groups appear in the Admin Panel but their names cannot be resolved through the API.
        It does not show the API key or the Authorization header.
        """
        if team_id is None and entity_id is not None:
            team_id = self._team_id_from_entity(entity_id)
        if team_id is None:
            team_id = self._current_team_id()
        if team_id is None:
            raise ValueError(
                "Could not determine the team id to list User Groups for."
                " Pass usergroups_raw(entity_id=...) or usergroups_raw(team_id=...)."
            )

        team_ref = str(team_id).strip()
        result: dict[str, Any] = {
            "team_id": team_ref,
            "teamgroups_api_rows": [],
            "http": [],
        }

        api_rows = self._teamgroups_from_api_client(team_ref)
        result["teamgroups_api_rows"] = api_rows

        candidate_urls = [f"{self._base_url}/teams/{team_ref}/teamgroups"]
        if team_ref != "current":
            candidate_urls.append(f"{self._base_url}/teams/current/teamgroups")

        for url in candidate_urls:
            item: dict[str, Any] = {"url": url}
            try:
                response = _http.get(url, headers=self._headers, api_client=self.api_client)
                item["status_code"] = response.status_code
                item["content_type"] = response.headers.get("Content-Type")
                try:
                    item["json"] = response.json()
                except Exception:
                    item["text"] = response.text[:1000]
            except Exception as exc:
                item["error"] = str(exc)
            result["http"].append(item)

        if debug:
            print("usergroups_raw diagnostics")
            print("team_id =", team_ref)
            print("TeamgroupsApi raw rows:")
            for idx, row in enumerate(api_rows):
                print(f"  [{idx}] {row!r}")
            if not api_rows:
                print("  []")
            print("HTTP endpoint raw responses:")
            for item in result["http"]:
                print("  url =", item.get("url"))
                print("  status_code =", item.get("status_code"))
                if "json" in item:
                    print("  json =", item.get("json"))
                if "text" in item:
                    print("  text =", item.get("text"))
                if "error" in item:
                    print("  error =", item.get("error"))

        return result

    def usergroup_id(
        self,
        name: str,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> int:
        """Get the internal ID from a User Group name.

        In normal use you do not need the ID: pass the User Group name
        to the permission methods.
        """
        usergroups_df = self.usergroups(
            team_id=team_id,
            entity_id=entity_id,
            debug=debug,
        )
        if usergroups_df.empty:
            hint_team = team_id
            if hint_team is None and entity_id is not None:
                hint_team = self._team_id_from_entity(entity_id)
            raise ValueError(
                "The API returned an empty User Group list for the target team."
                f" team_id={hint_team}. "
                "Check that the User Groups shown in the Admin Panel belong to this team, "
                "and that the API key user can read that team's User Groups."
                " As a workaround, if you know the internal User Group IDs, you can pass usergroup_ids=... "
                "or set ELABFTW_USERGROUP_IDS in .env.test."
            )

        name_columns = [col for col in ("name", "title") if col in usergroups_df.columns]
        if not name_columns:
            raise ValueError(
                "No User Group name column was found."
                f" columns={list(usergroups_df.columns)}"
            )

        name_column = name_columns[0]
        target = str(name)

        if exact:
            matched = usergroups_df[usergroups_df[name_column].astype(str) == target]
        else:
            matched = usergroups_df[
                usergroups_df[name_column].astype(str).str.contains(target, regex=False)
            ]

        if matched.empty:
            available = usergroups_df[name_column].astype(str).tolist()
            raise ValueError(
                f"User Group not found: {name}. "
                f"available={available}"
            )
        if len(matched) > 1:
            raise ValueError(
                f"More than one User Group matched: {name}\n{matched}"
            )

        matched_id = matched.iloc[0].get("id")
        if pd.isna(matched_id):
            raise ValueError(
                f"Could not get the User Group ID: {name}. "
                "Check the columns of the raw response with debug=True."
            )
        return int(matched_id)

    def usergroup_ids(
        self,
        names: Iterable[str] | str | None,
        *,
        team_id: int | str | None = None,
        entity_id: int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> list[int]:
        """Get a list of internal IDs from a list of User Group names."""
        return [
            self.usergroup_id(
                name,
                team_id=team_id,
                entity_id=entity_id,
                exact=exact,
                debug=debug,
            )
            for name in _normalize_name_list(names)
        ]

    # Backward compatible aliases. eLabFTW API internally calls User Groups
    # ``teamgroups``, but library users should prefer usergroups/usergroup_id.
    teamgroups = usergroups
    teamgroup_id = usergroup_id


    def read_template_raw(
        self,
        template_id: int | str,
        *,
        template_entity_type: str | None = None,
    ) -> dict[str, Any]:
        """Get an Experiment template or Item type as a raw dict."""
        if template_entity_type is None:
            template_entity_type = (
                "experiments_templates"
                if self.entity_type == "experiments"
                else "items_types"
            )

        response = _http.get(
            f"{self._base_url}/{template_entity_type}/{int(template_id)}",
            api_client=self.api_client,
            headers=self._headers,
        )
        response.raise_for_status()
        data = response.json()
        return _to_dict(data)

    def template_target_permissions_payload(
        self,
        template_id: int | str,
        *,
        template_entity_type: str | None = None,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Build a PATCH payload only from the permissions a template sets for entries created from it.

        Note: the template's own canread/canwrite are not used as a fallback.
        Read/write permission lockdown is not supported by this library, because the eLabFTW API cannot change it after creation.
        If canread_target / canwrite_target for created entries cannot be read,
        a ValueError is raised.
        """
        template_raw = self.read_template_raw(
            template_id,
            template_entity_type=template_entity_type,
        )

        if debug:
            print("template raw permission-related keys:")
            for key in sorted(template_raw):
                if "canread" in key or "canwrite" in key or "permission" in key:
                    print(f"  {key} = {template_raw.get(key)!r}")

        missing = [
            key
            for key in (
                "canread_target",
                "canwrite_target",
                "canread_target_base",
                "canwrite_target_base",
            )
            if key not in template_raw or template_raw.get(key) in (None, "")
        ]
        if missing:
            raise ValueError(
                "Could not get the permissions the template sets for entries created from it."
                f" missing={missing}. "
                "The template's own canread/canwrite are not used as a fallback."
            )

        read_target = _loads_permission_value(template_raw.get("canread_target"))
        write_target = _loads_permission_value(template_raw.get("canwrite_target"))

        payload: dict[str, Any] = {
            "canread_base": _extract_base_from_template_raw(
                template_raw,
                "canread_target_base",
            ),
            "canread": json.dumps(_extract_permission_list_dict(read_target)),
            "canwrite_base": _extract_base_from_template_raw(
                template_raw,
                "canwrite_target_base",
            ),
            "canwrite": json.dumps(_extract_permission_list_dict(write_target)),
        }

        if debug:
            print("template target permissions payload:")
            print(json.dumps(payload, ensure_ascii=False, indent=2))

        return payload

    def copy_template_target_permissions(
        self,
        *,
        template_id: int | str,
        entity_id: int | str,
        template_entity_type: str | None = None,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Copy the permissions a template sets for entries created from it to the target entry."""
        payload = self.template_target_permissions_payload(
            template_id,
            template_entity_type=template_entity_type,
            debug=debug,
        )
        return self.patch(entity_id, payload)

    def read(self, entity_id: int | str) -> dict[str, Any]:
        """Get the target entity as a raw dict."""
        response = _http.get(
            self._url(entity_id),
            api_client=self.api_client,
            headers=self._headers,
        )
        response.raise_for_status()
        return _to_dict(response.json())

    def patch(self, entity_id: int | str, payload: dict[str, Any]) -> dict[str, Any]:
        """Send a PATCH request to the target entity."""
        patch_method = getattr(self.entity_api, self._patch_method_name)

        try:
            # The elabapi-python version used in this project takes body, then id.
            response = patch_method(payload, int(entity_id))
            return _to_dict(response)
        except TypeError:
            try:
                # For other generated versions, also try id, then body.
                response = patch_method(int(entity_id), body=payload)
                return _to_dict(response)
            except TypeError:
                response = patch_method(id=int(entity_id), body=payload)
                return _to_dict(response)
        except (ApiException, AttributeError):
            response = _http.patch(
                self._url(entity_id),
                api_client=self.api_client,
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            if response.text.strip():
                return _to_dict(response.json())
            return {}

    def _set_permissions(
        self,
        entity_id: int | str,
        kind: PermissionKind,
        *,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        usergroup_names: Iterable[str] | str | None = None,
        usergroup_ids: Iterable[int | str] | int | str | None = None,
        team_ids: Iterable[int | str] | int | str | None = None,
        user_names: Iterable[str] | str | None = None,
        user_ids: Iterable[int | str] | int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Update canread or canwrite (shared implementation)."""
        resolved_usergroup_ids = _normalize_id_list(usergroup_ids)
        resolved_usergroup_ids.extend(
            self.usergroup_ids(
                usergroup_names,
                entity_id=entity_id,
                exact=exact,
                debug=debug,
            )
        )

        resolved_user_ids = _normalize_id_list(user_ids)
        resolved_user_ids.extend(
            self.user_ids(
                user_names,
                entity_id=entity_id,
                exact=exact,
                debug=debug,
            )
        )

        list_key = "canread" if kind == "read" else "canwrite"
        base_key = "canread_base" if kind == "read" else "canwrite_base"
        payload = {
            base_key: _normalize_base_permission(base),
            list_key: _permission_json(
                usergroups=resolved_usergroup_ids,
                teams=team_ids,
                users=resolved_user_ids,
            ),
        }
        return self.patch(entity_id, payload)

    def set_read_permissions(
        self,
        entity_id: int | str,
        *,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        usergroup_names: Iterable[str] | str | None = None,
        usergroup_ids: Iterable[int | str] | int | str | None = None,
        team_ids: Iterable[int | str] | int | str | None = None,
        user_names: Iterable[str] | str | None = None,
        user_ids: Iterable[int | str] | int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Update canread with the given settings.

        Parameters
        ----------
        base : int or str, optional
            Base permission. Common values are ``team`` (team members only),
            ``owner_admin`` (owner and admins only), and ``owner_only`` (owner only).
        usergroup_names : str or iterable of str, optional
            Names of User Groups to also give read access.
        """
        return self._set_permissions(
            entity_id,
            "read",
            base=base,
            usergroup_names=usergroup_names,
            usergroup_ids=usergroup_ids,
            team_ids=team_ids,
            user_names=user_names,
            user_ids=user_ids,
            exact=exact,
            debug=debug,
        )

    def set_write_permissions(
        self,
        entity_id: int | str,
        *,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        usergroup_names: Iterable[str] | str | None = None,
        usergroup_ids: Iterable[int | str] | int | str | None = None,
        team_ids: Iterable[int | str] | int | str | None = None,
        user_names: Iterable[str] | str | None = None,
        user_ids: Iterable[int | str] | int | str | None = None,
        exact: bool = True,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Update canwrite with the given settings.

        Parameters
        ----------
        base : int or str, optional
            Base permission. Common values are ``team`` (team members only),
            ``owner_admin`` (owner and admins only), and ``owner_only`` (owner only).
        usergroup_names : str or iterable of str, optional
            Names of User Groups to also give write access.
        """
        return self._set_permissions(
            entity_id,
            "write",
            base=base,
            usergroup_names=usergroup_names,
            usergroup_ids=usergroup_ids,
            team_ids=team_ids,
            user_names=user_names,
            user_ids=user_ids,
            exact=exact,
            debug=debug,
        )

    def set_read_base(
        self,
        entity_id: int | str,
        base: BasePermission | int | str,
    ) -> dict[str, Any]:
        """Set only the canread base permission, clearing User Groups and other grants."""
        return self.set_read_permissions(entity_id, base=base)

    def set_write_base(
        self,
        entity_id: int | str,
        base: BasePermission | int | str,
    ) -> dict[str, Any]:
        """Set only the canwrite base permission, clearing User Groups and other grants."""
        return self.set_write_permissions(entity_id, base=base)

    def restrict_read_to_usergroups(
        self,
        entity_id: int | str,
        usergroup_names: Iterable[str] | str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Also give read access to the named User Groups.

        The default is ``base='owner_admin'``, so only the owner, admins, and the given User Groups
        can read the entry.
        """
        return self.set_read_permissions(
            entity_id,
            base=base,
            usergroup_names=usergroup_names,
            team_ids=[],
            user_ids=[],
            exact=exact,
            debug=debug,
        )

    def restrict_write_to_usergroups(
        self,
        entity_id: int | str,
        usergroup_names: Iterable[str] | str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Also give write access to the named User Groups.

        The default is ``base='owner_admin'``, so only the owner, admins, and the given User Groups
        can edit the entry.
        """
        return self.set_write_permissions(
            entity_id,
            base=base,
            usergroup_names=usergroup_names,
            team_ids=[],
            user_ids=[],
            exact=exact,
            debug=debug,
        )

    def restrict_read_to_usergroup_name(
        self,
        entity_id: int | str,
        usergroup_name: str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Set canread for a single User Group name."""
        return self.restrict_read_to_usergroups(
            entity_id,
            usergroup_name,
            exact=exact,
            base=base,
            debug=debug,
        )

    def restrict_write_to_usergroup_name(
        self,
        entity_id: int | str,
        usergroup_name: str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Set canwrite for a single User Group name."""
        return self.restrict_write_to_usergroups(
            entity_id,
            usergroup_name,
            exact=exact,
            base=base,
            debug=debug,
        )

    def restrict_read_to_users(
        self,
        entity_id: int | str,
        user_names: Iterable[str] | str | None = None,
        *,
        user_ids: Iterable[int | str] | int | str | None = None,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Also give read access to individual users, by user name or user ID."""
        return self.set_read_permissions(
            entity_id,
            base=base,
            user_names=user_names,
            user_ids=user_ids,
            team_ids=[],
            usergroup_ids=[],
            exact=exact,
            debug=debug,
        )

    def restrict_write_to_users(
        self,
        entity_id: int | str,
        user_names: Iterable[str] | str | None = None,
        *,
        user_ids: Iterable[int | str] | int | str | None = None,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Also give write access to individual users, by user name or user ID."""
        return self.set_write_permissions(
            entity_id,
            base=base,
            user_names=user_names,
            user_ids=user_ids,
            team_ids=[],
            usergroup_ids=[],
            exact=exact,
            debug=debug,
        )


    def restrict_read_to_teamgroups(
        self,
        entity_id: int | str,
        teamgroup_ids: Iterable[int | str] | int | str,
        *,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
    ) -> dict[str, Any]:
        """Deprecated: restrict canread by internal User Group IDs.

        New code should use ``restrict_read_to_usergroups()``.
        """
        return self.set_read_permissions(
            entity_id,
            base=base,
            usergroup_ids=teamgroup_ids,
            team_ids=[],
            user_ids=[],
        )

    def restrict_write_to_teamgroups(
        self,
        entity_id: int | str,
        teamgroup_ids: Iterable[int | str] | int | str,
        *,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
    ) -> dict[str, Any]:
        """Deprecated: restrict canwrite by internal User Group IDs."""
        return self.set_write_permissions(
            entity_id,
            base=base,
            usergroup_ids=teamgroup_ids,
            team_ids=[],
            user_ids=[],
        )

    def restrict_read_to_teamgroup_name(
        self,
        entity_id: int | str,
        teamgroup_name: str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
    ) -> dict[str, Any]:
        """Deprecated: use ``restrict_read_to_usergroups()``."""
        return self.restrict_read_to_usergroups(
            entity_id,
            teamgroup_name,
            exact=exact,
            base=base,
        )

    def restrict_write_to_teamgroup_name(
        self,
        entity_id: int | str,
        teamgroup_name: str,
        *,
        exact: bool = True,
        base: BasePermission | int | str = BasePermission.OWNER_ADMIN,
    ) -> dict[str, Any]:
        """Deprecated: use ``restrict_write_to_usergroups()``."""
        return self.restrict_write_to_usergroups(
            entity_id,
            teamgroup_name,
            exact=exact,
            base=base,
        )


def experiment_permissions(api_client: elabapi_python.ApiClient) -> _EntityPermissions:
    """Return the permission service for Experiments."""
    return _EntityPermissions(api_client, entity_type="experiments")


def item_permissions(api_client: elabapi_python.ApiClient) -> _EntityPermissions:
    """Return the permission service for Resources (Database items)."""
    return _EntityPermissions(api_client, entity_type="items")
