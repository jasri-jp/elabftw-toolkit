"""Create, read, and remove links between Experiments and Resource items."""

from __future__ import annotations

from typing import Any

import elabapi_python
from elabapi_python.rest import ApiException

from . import _compat

__all__ = [
    "experiment_links",
    "item_links",
]

# Internal functions

def _call_api_method(obj, method_names: list[str], **kwargs):
    """Call the first of the candidate method names that exists."""
    for method_name in method_names:
        method = getattr(obj, method_name, None)
        if method is not None:
            return method(**kwargs)

    available_methods = [
        name for name in dir(obj)
        if not name.startswith("_")
    ]

    raise AttributeError(
        "None of the expected API methods were found. "
        f"Expected one of: {method_names}. "
        f"Available methods: {available_methods}"
    )


def _raise_link_error(
    exc: ApiException,
    *,
    action: str,
    source_entity_type: str,
    source_id: int,
    target_entity_type: str | None = None,
    target_id: int | None = None,
) -> None:
    """Convert an ApiException from a link operation into a readable RuntimeError."""
    target_text = ""

    if target_entity_type is not None and target_id is not None:
        target_text = f" -> {target_entity_type}/{target_id}"

    raise RuntimeError(
        f"Failed to {action}: "
        f"{source_entity_type}/{source_id}{target_text}. "
        f"status={getattr(exc, 'status', None)}, "
        f"reason={getattr(exc, 'reason', None)}, "
        f"body={getattr(exc, 'body', None)}"
    ) from exc


def _add_experiment_link(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
    target_experiment_id: int | str,
    debug: bool = False,
) -> Any:
    """Add an Experiment link to the given entity (internal)."""
    source_id = int(source_id)
    target_experiment_id = int(target_experiment_id)

    links_api = _compat.api_class("LinksToExperimentsApi")(api_client)

    try:
        response = links_api.post_entity_experiments_links(
            entity_type=source_entity_type,
            id=source_id,
            subid=target_experiment_id,
        )

        if debug:
            print(
                "Experiment link added: "
                f"{source_entity_type}/{source_id} -> "
                f"experiments/{target_experiment_id}"
            )

        return response

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="add experiment link",
            source_entity_type=source_entity_type,
            source_id=source_id,
            target_entity_type="experiments",
            target_id=target_experiment_id,
        )
    

def _add_item_link(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
    target_item_id: int | str,
    debug: bool = False,
) -> Any:
    """Add a Resource / Database item link to the given entity (internal)."""
    source_id = int(source_id)
    target_item_id = int(target_item_id)

    links_api = _compat.api_class("LinksToItemsApi")(api_client)

    try:
        response = links_api.post_entity_items_links(
            entity_type=source_entity_type,
            id=source_id,
            subid=target_item_id,
        )

        if debug:
            print(
                "Item link added: "
                f"{source_entity_type}/{source_id} -> "
                f"items/{target_item_id}"
            )

        return response

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="add item link",
            source_entity_type=source_entity_type,
            source_id=source_id,
            target_entity_type="items",
            target_id=target_item_id,
        )


def _read_experiment_links(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
) -> Any:
    """Get the Experiment links on the given entity (internal)."""
    source_id = int(source_id)

    links_api = _compat.api_class("LinksToExperimentsApi")(api_client)

    try:
        return links_api.read_entity_experiments_links(
            entity_type=source_entity_type,
            id=source_id,
        )

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="read experiment links",
            source_entity_type=source_entity_type,
            source_id=source_id,
        )


def _read_item_links(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
) -> Any:
    """Get the Resource / Database item links on the given entity (internal)."""
    source_id = int(source_id)

    links_api = _compat.api_class("LinksToItemsApi")(api_client)

    try:
        return links_api.read_entity_items_links(
            entity_type=source_entity_type,
            id=source_id,
        )

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="read item links",
            source_entity_type=source_entity_type,
            source_id=source_id,
        )


def _unlink_experiment_link(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
    target_experiment_id: int | str,
    debug: bool = False,
) -> None:
    """Remove an Experiment link from the given entity (internal)."""
    source_id = int(source_id)
    target_experiment_id = int(target_experiment_id)

    links_api = _compat.api_class("LinksToExperimentsApi")(api_client)

    try:
        links_api.delete_entity_experiments_link(
            entity_type=source_entity_type,
            id=source_id,
            subid=target_experiment_id,
        )

        if debug:
            print(
                "Experiment link unlinked: "
                f"{source_entity_type}/{source_id} -> "
                f"experiments/{target_experiment_id}"
            )

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="unlink experiment link",
            source_entity_type=source_entity_type,
            source_id=source_id,
            target_entity_type="experiments",
            target_id=target_experiment_id,
        )


def _unlink_item_link(
    api_client: elabapi_python.ApiClient,
    *,
    source_entity_type: str,
    source_id: int | str,
    target_item_id: int | str,
    debug: bool = False,
) -> None:
    """Remove a Resource / Database item link from the given entity (internal)."""
    source_id = int(source_id)
    target_item_id = int(target_item_id)

    links_api = _compat.api_class("LinksToItemsApi")(api_client)

    try:
        _call_api_method(
            links_api,
            [
                "delete_entity_items_link",
                "delete_entitiy_items_link",
            ],
            entity_type=source_entity_type,
            id=source_id,
            subid=target_item_id,
        )

        if debug:
            print(
                "Item link unlinked: "
                f"{source_entity_type}/{source_id} -> "
                f"items/{target_item_id}"
            )

    except ApiException as exc:
        _raise_link_error(
            exc,
            action="unlink item link",
            source_entity_type=source_entity_type,
            source_id=source_id,
            target_entity_type="items",
            target_id=target_item_id,
        )
    except AttributeError as exc:
        raise RuntimeError(
            "Failed to unlink item link because no compatible "
            "LinksToItemsApi delete method was found."
        ) from exc



# Classes

class _EntityLinks:
    """Base class for link operations with an Experiment or Resource item as the source.

    Subclasses set entity_type and entity_label.
    """

    entity_type: str = ""
    entity_label: str = ""

    def __init__(self, api_client, entity_id: int | str) -> None:
        self.api_client = api_client
        self.entity_id = int(entity_id)

    def add_experiment(
        self,
        target_experiment_id: int | str,
        *,
        debug: bool = False,
    ) -> Any:
        """Add an Experiment link to this entity."""
        return _add_experiment_link(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
            target_experiment_id=target_experiment_id,
            debug=debug,
        )

    def add_item(
        self,
        target_item_id: int | str,
        *,
        debug: bool = False,
    ) -> Any:
        """Add a Resource / Database item link to this entity."""
        return _add_item_link(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
            target_item_id=target_item_id,
            debug=debug,
        )

    def experiment_list(self) -> Any:
        """Get the Experiment links on this entity."""
        return _read_experiment_links(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
        )

    def item_list(self) -> Any:
        """Get the Resource / Database item links on this entity."""
        return _read_item_links(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
        )

    def unlink_experiment(
        self,
        target_experiment_id: int | str,
        *,
        debug: bool = False,
    ) -> None:
        """Remove an Experiment link from this entity."""
        _unlink_experiment_link(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
            target_experiment_id=target_experiment_id,
            debug=debug,
        )

    def unlink_item(
        self,
        target_item_id: int | str,
        *,
        debug: bool = False,
    ) -> None:
        """Remove a Resource / Database item link from this entity."""
        _unlink_item_link(
            api_client=self.api_client,
            source_entity_type=self.entity_type,
            source_id=self.entity_id,
            target_item_id=target_item_id,
            debug=debug,
        )


class _ExperimentLinks(_EntityLinks):
    """Link operations with an Experiment as the source."""

    entity_type = "experiments"
    entity_label = "Experiment"

    def __init__(self, api_client, experiment_id: int | str) -> None:
        super().__init__(api_client, experiment_id)

    @property
    def experiment_id(self) -> int:
        """Alias for entity_id (for backward compatibility)."""
        return self.entity_id

    @experiment_id.setter
    def experiment_id(self, value: int | str) -> None:
        self.entity_id = int(value)


class _ItemLinks(_EntityLinks):
    """Link operations with a Resource / Database item as the source."""

    entity_type = "items"
    entity_label = "Item"

    def __init__(self, api_client, item_id: int | str) -> None:
        super().__init__(api_client, item_id)

    @property
    def item_id(self) -> int:
        """Alias for entity_id (for backward compatibility)."""
        return self.entity_id

    @item_id.setter
    def item_id(self, value: int | str) -> None:
        self.entity_id = int(value)

# Factory functions

def experiment_links(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
) -> _ExperimentLinks:
    """Create an object for Experiment link operations."""
    return _ExperimentLinks(
        api_client=api_client,
        experiment_id=experiment_id,
    )


def item_links(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
) -> _ItemLinks:
    """Create an object for Resource / Database item link operations."""
    return _ItemLinks(
        api_client=api_client,
        item_id=item_id,
    )
    
