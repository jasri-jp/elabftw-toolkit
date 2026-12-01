"""
    test_exp_metadata.py

    Update metadata on an Experiment.
"""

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


def main():
    
    loaded = load_dotenv()
    loaded_test = load_dotenv(".env.test", override=True)

    print("loaded .env =", loaded)
    print("loaded .env.test =", loaded_test)

    team_name = get_team_name()
    experiment_id = int(os.getenv("ELABFTW_EXPERIMENT_ID", "99"))

    field_name = os.getenv("ELABFTW_METADATA_FIELD_NAME", "description")
    field_value = os.getenv(
        "ELABFTW_METADATA_FIELD_VALUE",
        "メタデータ更新",
    )

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("field_name =", field_name)
    print("field_value =", field_value)

    metadata = elab.experiments.entry(experiment_id).metadata.get()
    print("current_metadata =", metadata)

    metadata_for_update = {
        "extra_fields": {
            field_name: {
                "value": field_value,
            },
        }
    }

    elab.experiments.entry(experiment_id).metadata.update(metadata_for_update)

    print("--> metadata updated")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()