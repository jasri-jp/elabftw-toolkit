"""
    test_exp_link.py

    Test links on an Experiment.    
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
    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("item_id =", item_id)

    # Link a Resource / Item to the Experiment
    elab.experiments.entry(experiment_id).links.add_item(item_id)

    # Example: read the Resource / Item links on the Experiment
    # item_links = elab.experiments.entry(experiment_id).links.item_list()
    # print("item_links =", item_links)

    # Example: remove a Resource / Item link from the Experiment
    # elab.experiments.entry(experiment_id).links.unlink_item(item_id)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()