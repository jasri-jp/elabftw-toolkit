"""Look up Experiment / Resource item statuses by name."""

import elabapi_python
import pandas as pd

from . import _compat

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

from . import dataframe

__all__ = [
    "experiment_statuses",
    "item_statuses",
]

# Class definitions

class _ExperimentStatuses:
    """Internal client for Experiment status operations."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)
        self._api = _compat.api_class("ExperimentStatusApi")(api_client)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Experiment statuses as a DataFrame."""
        statuses = self._api.read_team_experiments_status(self.team_id)
        df = dataframe.objects_to_dataframe(statuses)

        if "id" in df.columns:
            df["id"] = df["id"].astype(int)

        if debug:
            display(df)

        return df

    def id(
        self,
        status_name: str,
        *,
        debug: bool = False,
        cutoff: float = 0.7,
    ) -> int:
        """Get a status ID from an Experiment status name."""
        statuses_df = self.list(debug=debug)

        return dataframe.get_id_by_name(
            statuses_df,
            status_name,
            label="experiment status",
            cutoff=cutoff,
            debug=debug,
        )


class _ItemStatuses:
    """Internal client for Resource / Database item status operations."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)
        self._api = _compat.api_class("ResourceStatusApi")(api_client)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Resource / Database item statuses as a DataFrame."""
        statuses = self._api.read_team_items_status(self.team_id)

        df = dataframe.objects_to_dataframe(statuses)

        if "id" in df.columns:
            df["id"] = df["id"].astype(int)

        if debug:
            display(df)

        return df

    def id(
        self,
        status_name: str,
        *,
        debug: bool = False,
        cutoff: float = 0.7,
    ) -> int:
        """Get a status ID from a Resource / Database item status name."""
        statuses_df = self.list(debug=debug)

        return dataframe.get_id_by_name(
            statuses_df,
            status_name,
            label="item status",
            cutoff=cutoff,
            debug=debug,
        )


# Factory functions

def experiment_statuses(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
) -> _ExperimentStatuses:
    """Create a client for Experiment status operations."""
    return _ExperimentStatuses(
        api_client=api_client,
        team_id=team_id,
    )

def item_statuses(
    api_client: elabapi_python.ApiClient,
    team_id: int | str,
) -> _ItemStatuses:
    """Create a client for Resource / Database item status operations."""
    return _ItemStatuses(
        api_client=api_client,
        team_id=team_id,
    )
