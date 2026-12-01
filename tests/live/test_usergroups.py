"""
test_usergroups.py

Diagnose problems listing User Groups.
If User Groups show in the Admin Panel but permissions.usergroups()
returns nothing, this prints the actual responses from TeamgroupsApi and the raw HTTP endpoint.
"""

from __future__ import annotations

import os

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


def get_experiment_id(elab) -> int | None:
    experiment_id = os.getenv("ELABFTW_EXPERIMENT_ID")
    if experiment_id:
        return int(experiment_id)
    return None


def get_item_id() -> int | None:
    item_id = os.getenv("ELABFTW_ITEM_ID")
    if item_id:
        return int(item_id)
    return None


def main() -> None:
    load_dotenv()
    load_dotenv(".env.test", override=True)

    team_name = get_team_name()
    elab = elabftw_toolkit.client(team_name)

    experiment_id = get_experiment_id(elab)
    item_id = get_item_id()

    if experiment_id is not None:
        print("=== Experiment usergroups diagnostics ===")
        print("experiment_id =", experiment_id)
        permissions = elab.experiments.entry(experiment_id).permissions
        print("normalized usergroups:")
        permissions.usergroups(debug=True)
        print("raw diagnostics:")
        permissions.usergroups_raw(entity_id=experiment_id, debug=True)

    if item_id is not None:
        print("=== Item usergroups diagnostics ===")
        print("item_id =", item_id)
        permissions = elab.items.entry(item_id).permissions
        print("normalized usergroups:")
        permissions.usergroups(debug=True)
        print("raw diagnostics:")
        permissions.usergroups_raw(entity_id=item_id, debug=True)

    if experiment_id is None and item_id is None:
        raise RuntimeError(
            "Set at least one of ELABFTW_EXPERIMENT_ID or ELABFTW_ITEM_ID."
        )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
