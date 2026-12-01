"""
test_item_structured_metadata.py

Update structured metadata on a Resource / Database item.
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

    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    # Action to run:
    #   update : update the structured metadata
    #   delete : delete the structured metadata
    #   none   : only print the current structured metadata
    action = os.getenv("ELABFTW_STRUCTURED_METADATA_ACTION", "update")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("action =", action)

    metadata = elab.items.entry(item_id).metadata.structured()
    print("current_structured_metadata =", metadata)

    if action == "update":
        structured_metadata = {
            "schema_name": os.getenv(
                "ELABFTW_SCHEMA_NAME",
                "example_experiment_metadata",
            ),
            "schema_version": os.getenv("ELABFTW_SCHEMA_VERSION", "0.1.0"),
            "proposal": {
                "id": os.getenv("ELABFTW_PROPOSAL_ID", "2026T0001"),
            },
            "measurement": {
                "beamline": os.getenv("ELABFTW_BEAMLINE", "BL99XU"),
                "technique": os.getenv("ELABFTW_TECHNIQUE", "XAFS"),
            },
            "sample": {
                "id": os.getenv("ELABFTW_SAMPLE_ID", "sample-001"),
            },
        }

        print("structured_metadata for update =", structured_metadata)

        elab.items.entry(item_id).metadata.update_structured(structured_metadata)
        print("--> updated structured_metadata")

    elif action == "delete":
        elab.items.entry(item_id).metadata.delete_structured()
        print("--> deleted structured_metadata")

    elif action == "none":
        print("--> no action")

    else:
        raise ValueError(
            "ELABFTW_STRUCTURED_METADATA_ACTION must be "
            "'update', 'delete', or 'none': "
            f"{action}"
        )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
