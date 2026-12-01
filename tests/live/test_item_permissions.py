"""
test_item_permissions.py

Test read / write permissions on a Resource / Database item.

By default this is a dry run: it only prints the current permissions and the planned changes.
To actually change permissions, set the following in .env.test or similar.

ELABFTW_APPLY_PERMISSION_TEST=1

Example settings
----------
ELABFTW_TEAM_NAME=your-team-name
ELABFTW_ITEM_ID=1
ELABFTW_READ_BASE=owner_admin
ELABFTW_WRITE_BASE=owner_admin
ELABFTW_USERGROUP_NAMES=group-a,group-b
# For a single group, ELABFTW_USERGROUP_NAME=group-a also works
# Set IDs directly only if the API cannot resolve names
# ELABFTW_USERGROUP_IDS=1,2
ELABFTW_USER_NAMES=Full Name,user@example.org
# Set IDs directly only if the API cannot resolve user names
# ELABFTW_USER_IDS=1,2

For safety, this test script does not allow public / organization.
"""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

import elabftw_toolkit


def get_team_name() -> str:
    team_name = os.getenv("ELABFTW_TEAM_NAME", "your-team-name")
    if team_name == "your-team-name":
        raise RuntimeError(
            "ELABFTW_TEAM_NAME is not set."
            " Set your actual team name in .env.test or similar."
        )
    return team_name


def get_item_id(elab) -> int:
    item_id = os.getenv("ELABFTW_ITEM_ID")
    if item_id:
        return int(item_id)

    items_service = elab.items
    if hasattr(items_service, "latest_id"):
        return int(items_service.latest_id(debug=True))

    raise RuntimeError(
        "ELABFTW_ITEM_ID is not set."
        " Set the target item id in .env.test or similar."
    )


def should_apply() -> bool:
    value = os.getenv("ELABFTW_APPLY_PERMISSION_TEST", "0").strip().lower()
    return value in {"1", "true", "yes", "on"}


def split_names(value: str | None) -> list[str]:
    if not value:
        return []
    return [name.strip() for name in value.split(",") if name.strip()]


def split_ids(value: str | None) -> list[int]:
    if not value:
        return []
    return [int(part.strip()) for part in value.split(",") if part.strip()]


def first_env_value(names: list[str]) -> tuple[str | None, str | None]:
    """Return the first of the candidate environment variables that has a value."""
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return name, value
    return None, None


def get_usergroup_names() -> tuple[list[str], str | None]:
    """Read User Group names from .env.test.

    The standard names are ELABFTW_USERGROUP_NAMES / ELABFTW_USERGROUP_NAME.
    To make typos easier to track down, the test script also accepts
    USER_GROUP and GROUP spellings as aliases.
    """
    source, value = first_env_value(
        [
            "ELABFTW_USERGROUP_NAMES",
            "ELABFTW_USERGROUP_NAME",
        ]
    )
    return split_names(value), source


def get_usergroup_ids() -> tuple[list[int], str | None]:
    """Read internal User Group IDs from .env.test.

    Normally use User Group names. Only where the API cannot list names,
    use ELABFTW_USERGROUP_IDS as a workaround.
    """
    source, value = first_env_value(
        [
            "ELABFTW_USERGROUP_IDS",
        ]
    )
    return split_ids(value), source


def get_user_names() -> tuple[list[str], str | None]:
    """Read the user names, full names, or email addresses to grant access to from .env.test."""
    source, value = first_env_value(
        [
            "ELABFTW_USER_NAMES",
            "ELABFTW_USER_NAME",
            "ELABFTW_USER_EMAILS",
            "ELABFTW_USER_EMAIL",
        ]
    )
    return split_names(value), source


def get_user_ids() -> tuple[list[int], str | None]:
    """Read the internal IDs of users to grant access to from .env.test."""
    source, value = first_env_value(
        [
            "ELABFTW_USER_IDS",
            "ELABFTW_USER_ID",
        ]
    )
    return split_ids(value), source


def get_permission_base(elab, env_name: str, default_attr: str):
    """Get elab.permission_base.* from an environment variable.

    .env can only hold strings, but the permissions API is given
    an enum value, not the raw string.
    """
    attr = os.getenv(env_name, default_attr).strip().lower()
    attr = attr.replace("-", "_").replace(" ", "_")

    allowed = ["team", "owner_admin", "owner_only"]
    blocked = ["public", "organization"]

    if attr in blocked:
        raise ValueError(
            f"{env_name}={attr!r} exposes the entry too widely,"
            " so the test script does not allow it."
            f" allowed={allowed}"
        )

    if attr not in allowed or not hasattr(elab.permission_base, attr):
        raise ValueError(
            f"{env_name}={attr!r} is not supported."
            f" allowed={allowed}"
        )

    return getattr(elab.permission_base, attr)


def parse_permission(value: Any) -> Any:
    """Parse canread / canwrite for display."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def print_current_permissions(permissions, item_id: int, label: str) -> None:
    entity = permissions.read()
    print(label)
    print("canread_base =", entity.get("canread_base"))
    print("canread =", parse_permission(entity.get("canread")))
    print("canwrite_base =", entity.get("canwrite_base"))
    print("canwrite =", parse_permission(entity.get("canwrite")))


def main() -> None:
    load_dotenv()
    load_dotenv(".env.test", override=True)

    team_name = get_team_name()
    elab = elabftw_toolkit.client(team_name)

    item_id = get_item_id(elab)
    permissions = elab.items.entry(item_id).permissions

    read_base = get_permission_base(elab, "ELABFTW_READ_BASE", "owner_admin")
    write_base = get_permission_base(elab, "ELABFTW_WRITE_BASE", "owner_admin")
    usergroup_names, usergroup_names_source = get_usergroup_names()
    usergroup_ids, usergroup_ids_source = get_usergroup_ids()
    user_names, user_names_source = get_user_names()
    user_ids, user_ids_source = get_user_ids()
    apply_changes = should_apply()

    print("item_id =", item_id)
    print("available base permissions:")
    permissions.base_permissions(debug=True)

    print("available user groups:")
    permissions.usergroups(debug=True)

    print("available users:")
    permissions.users(debug=True)

    print_current_permissions(permissions, item_id, "current permissions:")

    print("planned read_base =", read_base)
    print("planned write_base =", write_base)
    print("planned usergroup_names =", usergroup_names)
    print("planned usergroup_names_source =", usergroup_names_source)
    print("planned usergroup_ids =", usergroup_ids)
    print("planned usergroup_ids_source =", usergroup_ids_source)
    print("planned user_names =", user_names)
    print("planned user_names_source =", user_names_source)
    print("planned user_ids =", user_ids)
    print("planned user_ids_source =", user_ids_source)
    if not usergroup_names and usergroup_ids:
        print("User Groups are given by ID. Name lookup can be skipped.")
    if not user_names and user_ids:
        print("Users are given by ID. Name lookup can be skipped.")
    print("apply_changes =", apply_changes)

    if not apply_changes:
        print(
            "Dry run: permissions are not changed."
            " To apply the changes, set ELABFTW_APPLY_PERMISSION_TEST=1."
        )
        return

    print("set read permissions")
    permissions.set_read_permissions(
                base=read_base,
        usergroup_names=usergroup_names or None,
        usergroup_ids=usergroup_ids or None,
        user_names=user_names or None,
        user_ids=user_ids or None,
        debug=True,
    )

    print("set write permissions")
    permissions.set_write_permissions(
                base=write_base,
        usergroup_names=usergroup_names or None,
        usergroup_ids=usergroup_ids or None,
        user_names=user_names or None,
        user_ids=user_ids or None,
        debug=True,
    )

    print_current_permissions(permissions, item_id, "updated permissions:")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
