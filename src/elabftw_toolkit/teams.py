"""Look up eLabFTW teams and their IDs."""

from __future__ import annotations

import elabapi_python
import pandas as pd

from . import _compat

try:
    from IPython.display import display
except ImportError:  # Fall back to print when IPython is not available
    display = print

from . import dataframe

__all__ = [
    "teams",
]

# Class definitions

class TeamService:
    """Internal service class for eLabFTW team information."""

    def __init__(self, 
                 api_client: elabapi_python.ApiClient,
                 *,
                default_team_name: str | None = None,
                ) -> None:
        self.api_client = api_client
        self.default_team_name = default_team_name
        self.teams_api = _compat.api_class("TeamsApi")(api_client)

    def list(self, *, debug: bool = False) -> pd.DataFrame:
        """Get the list of teams as a DataFrame.

        May require admin rights.
        """
        teams = self.teams_api.read_teams()
        teams_df = dataframe._objects_to_dataframe(teams)

        if "id" in teams_df.columns:
            teams_df["id"] = teams_df["id"].astype(int)

        if debug:
            display(teams_df)

        return teams_df

    def id(
        self,
        team_name: str,
        *,
        debug: bool = False,
        cutoff: float = 0.7,
    ) -> int:
        """Get a team ID from a team name.

        Mainly for admins. Requires permission to call read_teams().
        """
        teams_df = self.list(debug=debug)

        return dataframe.get_id_by_name(
            teams_df,
            team_name,
            label="team",
            cutoff=cutoff,
            debug=debug,
        )

    def current_id(
        self,
        *,
        expected_name: str | None = None,
        debug: bool = False,
    ) -> int:
        """Get the current team ID.

        If expected_name is given, check the team name against it.
        Otherwise use the default_team_name given when the TeamService was created.
        """
        expected_name = expected_name or self.default_team_name

        team = self.teams_api.read_team("current")

        if hasattr(team, "to_dict"):
            team_dict = team.to_dict()
        else:
            team_dict = dict(team)

        team_id = team_dict.get("id")
        detected_team_name = team_dict.get("name")

        if team_id is None:
            raise ValueError(
                "Current team information was obtained, but team_id was not found. "
                f"Returned data: {team_dict}"
            )

        if (
            expected_name is not None
            and detected_team_name != expected_name
        ):
            raise ValueError(
                f'Team name mismatch. Expected "{expected_name}", '
                f'but current team is "{detected_team_name}". '
                f"team_id = {team_id}"
            )

        if debug:
            print(
                f'Current team confirmed: "{detected_team_name}" '
                f"-> team_id = {team_id}"
            )

        return int(team_id)


# Factory functions

def teams(
    api_client: elabapi_python.ApiClient,
    *,
    default_team_name: str | None = None,
) -> TeamService:
    """Create a service for team operations."""
    return TeamService(
        api_client=api_client,
        default_team_name=default_team_name,
    )


