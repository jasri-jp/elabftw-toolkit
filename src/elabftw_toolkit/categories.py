"""Look up Experiment / Resource item categories by name."""

import elabapi_python
import pandas as pd

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

from . import dataframe

__all__ = [
    "experiment_categories",
    "item_categories",
]

# Class definitions


def _api_class(*names):
    """Class names differ between elabapi_python versions (ExperimentCategoriesApi / ResourceCategoriesApi in 6.0, plural in older versions).

    The name differences now live in _compat.ALIASES (this is kept for existing callers).
    """
    from . import _compat

    for n in names:
        try:
            return _compat.api_class(n)
        except AttributeError:
            pass
    raise AttributeError(f"elabapi_python has no {' / '.join(names)}.")

class ExperimentCategoryClient:
    """Internal client for Experiment category operations."""
    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)
        self._api = _api_class("ExperimentCategoriesApi", "ExperimentsCategoriesApi")(api_client)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Experiment categories as a DataFrame."""
        categories = self._api.read_team_experiments_categories(self.team_id)
        df = dataframe.objects_to_dataframe(categories)

        if "id" in df.columns:
            df["id"] = df["id"].astype(int)

        if debug:
            display(df)

        return df

    def id(
        self,
        category_name: str,
        *,
        debug: bool = False,
        cutoff: float = 0.7,
    ) -> int:
        """Get a category ID from an Experiment category name."""
        categories_df = self.list(debug=debug)

        return dataframe.get_id_by_name(
            categories_df,
            category_name,
            label="experiment category",
            cutoff=cutoff,
            debug=debug,
        )


class ItemCategoryClient:
    """Internal client for Resource / Database item category operations."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        team_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.team_id = int(team_id)
        self._api = _api_class("ResourceCategoriesApi", "ResourcesCategoriesApi")(api_client)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of Resource / Database item categories as a DataFrame."""
        categories = self._api.read_team_resources_categories(self.team_id)

        df = dataframe.objects_to_dataframe(categories)

        if "id" in df.columns:
            df["id"] = df["id"].astype(int)

        if debug:
            display(df)

        return df

    def id(
        self,
        category_name: str,
        *,
        debug: bool = False,
        cutoff: float = 0.7,
    ) -> int:
        """Get a category ID from a Resource / Database item category name."""
        categories_df = self.list(debug=debug)

        return dataframe.get_id_by_name(
            categories_df,
            category_name,
            label="item category",
            cutoff=cutoff,
            debug=debug,
        )
    

# Factory functions

def experiment_categories(api_client, team_id) -> ExperimentCategoryClient:
    """Create a client for Experiment category operations."""
    return ExperimentCategoryClient(
        api_client=api_client, 
        team_id=team_id
    )


def item_categories(api_client, team_id) -> ItemCategoryClient:
    """Create a client for Resource / Database item category operations."""
    return ItemCategoryClient(
        api_client=api_client, 
        team_id=team_id
    )
