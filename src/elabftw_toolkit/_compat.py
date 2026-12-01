"""Hide naming differences between elabapi_python versions (internal).

elabapi_python (the SDK generated from the eLabFTW OpenAPI spec) sometimes renames API
classes and methods between versions. For example, in 6.0:

    ExperimentsCategoriesApi → ExperimentCategoriesApi
    ResourcesCategoriesApi   → ResourceCategoriesApi
    ExperimentsStatusApi     → ExperimentStatusApi
    ResourcesStatusApi       → ResourceStatusApi

Inside the toolkit, do not write elabapi_python.XxxApi(api_client) directly; write

    _compat.api_class("ExperimentStatusApi")(api_client)
    _compat.call(links_api, "delete_entity_items_link", "delete_entitiy_items_link", **kw)

instead. api_class() tries the aliases registered in ALIASES in order (the lookup happens
at call time, so tests can replace elabapi_python.ItemsApi with a mock).

Use check_sdk() to confirm that the installed elabapi_python has every class and method
the toolkit uses (tests/test_compat.py relies on it).
"""
from __future__ import annotations

from collections.abc import Iterable
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version
from typing import Any

import elabapi_python

__all__ = ["ALIASES", "REQUIRED", "api_class", "api", "method", "call", "check_sdk", "sdk_version"]

# Aliases for the same class (current name first; append older names after it)
ALIASES: list[tuple[str, ...]] = [
    ("ExperimentCategoriesApi", "ExperimentsCategoriesApi"),
    ("ResourceCategoriesApi", "ResourcesCategoriesApi"),
    ("ExperimentStatusApi", "ExperimentsStatusApi"),
    ("ResourceStatusApi", "ResourcesStatusApi"),
]

# Classes and methods the toolkit uses. A tuple means "any one of these is enough".
REQUIRED: dict[str, list[str | tuple[str, ...]]] = {
    "ExperimentsApi": ["read_experiments", "get_experiment", "patch_experiment", "post_experiment_with_http_info"],
    "ItemsApi": ["read_items", "get_item", "patch_item", "post_item_with_http_info"],
    "ExperimentsTemplatesApi": ["read_experiments_templates", "get_experiment_template"],
    "ExperimentCategoriesApi": ["read_team_experiments_categories"],
    "ResourceCategoriesApi": ["read_team_resources_categories"],
    "ExperimentStatusApi": ["read_team_experiments_status"],
    "ResourceStatusApi": ["read_team_items_status"],
    "StepsApi": ["read_steps", "post_step", "patch_step", "delete_step"],
    "UploadsApi": ["read_uploads", "read_upload", "post_upload", "delete_upload"],
    "LinksToExperimentsApi": [
        "read_entity_experiments_links",
        "post_entity_experiments_links",
        "delete_entity_experiments_link",
    ],
    "LinksToItemsApi": [
        "read_entity_items_links",
        "post_entity_items_links",
        ("delete_entity_items_link", "delete_entitiy_items_link"),
    ],
    "TagsApi": ["post_tag", "delete_tag"],
    "TeamsApi": ["read_teams", "read_team"],
}


def _names(name: str) -> tuple[str, ...]:
    for group in ALIASES:
        if name in group:
            return group
    return (name,)


def sdk_version() -> str:
    """Return the installed elabapi_python version ("unknown" if it cannot be determined)."""
    try:
        return _version("elabapi-python")
    except PackageNotFoundError:  # pragma: no cover
        return getattr(elabapi_python, "__version__", "unknown")


def api_class(name: str, module: Any = None):
    """Return the API class for name (or one of its aliases); raise AttributeError if none exists."""
    module = module or elabapi_python
    names = _names(name)
    for n in names:
        cls = getattr(module, n, None)
        if cls is not None:
            return cls
    raise AttributeError(
        f"elabapi_python {sdk_version()} has no {' / '.join(names)}"
        " (add the new name to _compat.ALIASES)"
    )


def api(name: str, api_client):
    """Shorthand for api_class(name)(api_client)."""
    return api_class(name)(api_client)


def method(obj: Any, *names: str):
    """Return the first method in names that obj has."""
    for n in names:
        m = getattr(obj, n, None)
        if callable(m):
            return m
    raise AttributeError(
        f"{type(obj).__name__} has no {' / '.join(names)} (elabapi_python {sdk_version()})"
    )


def call(obj: Any, *names: str, **kwargs):
    """Shorthand for method(obj, *names)(**kwargs)."""
    return method(obj, *names)(**kwargs)


def check_sdk(module: Any = None, required: dict | None = None) -> list[str]:
    """Return the classes and methods the toolkit uses that are missing ([] if all are present)."""
    module = module or elabapi_python
    missing: list[str] = []
    for cls_name, methods in (required or REQUIRED).items():
        try:
            cls = api_class(cls_name, module)
        except AttributeError:
            missing.append(" / ".join(_names(cls_name)))
            continue
        have = set(dir(cls))
        for m in methods:
            alts: Iterable[str] = (m,) if isinstance(m, str) else m
            if not any(a in have for a in alts):
                missing.append(f"{cls.__name__}.{' / '.join(alts)}")
    return missing
