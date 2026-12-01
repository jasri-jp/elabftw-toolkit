"""
test_item_link.py

Test links on a Resource / Database item.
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
    experiment_id = int(os.getenv("ELABFTW_EXPERIMENT_ID", "99"))

    # Action to run:
    #   add    : link an Experiment to the Item
    #   list   : print the Experiment links on the Item
    #   unlink : remove an Experiment link from the Item
    action = os.getenv("ELABFTW_LINK_ACTION", "add")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("experiment_id =", experiment_id)
    print("action =", action)

    item_links = elab.items.entry(item_id).links

    if action == "add":
        item_links.add_experiment(experiment_id)
        print("--> experiment linked")

    elif action == "list":
        experiment_links = item_links.experiment_list()
        print("experiment_links =", experiment_links)

    elif action == "unlink":
        item_links.unlink_experiment(experiment_id)
        print("--> experiment unlinked")

    else:
        raise ValueError(
            "ELABFTW_LINK_ACTION must be "
            "'add', 'list', or 'unlink': "
            f"{action}"
        )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()