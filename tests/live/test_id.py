"""
test_id.py

Check the initial setup.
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


def print_found_id(label, name, obj):
    """
    Print the ID of the object returned by find().
    """
    if obj is None:
        print(f"{label}: name/title = {name}, id = NOT FOUND")
        return

    print(f"{label}: name/title = {name}, id = {obj.id}")


def main():
  
    loaded = load_dotenv()
    loaded_test = load_dotenv(".env.test", override=True)

    print("loaded .env =", loaded)
    print("loaded .env.test =", loaded_test)

    team_name = get_team_name()

    exp_category_name = os.getenv("ELABFTW_EXP_CATEGORY_NAME", "計測")
    exp_status_name = os.getenv("ELABFTW_EXP_STATUS_NAME", "予定")

    item_category_name = os.getenv("ELABFTW_ITEM_CATEGORY_NAME", "実験課題")
    item_status_name = os.getenv("ELABFTW_ITEM_STATUS_NAME", "登録済")

    exp_title = os.getenv(
        "ELABFTW_EXPERIMENT_TITLE",
        "2026T0001-XAFS-test_sample-300K",
    )
    item_title = os.getenv("ELABFTW_ITEM_TITLE", "2026T0001")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)

    # get team_id
    team_id = elab.teams.current_id()
    print(f"team: name = {team_name}, id = {team_id}")

    # get exp_category_id
    exp_category_id = elab.experiments.categories.id(exp_category_name)
    print(f"exp_category: name = {exp_category_name}, id = {exp_category_id}")

    # get exp_status_id
    exp_status_id = elab.experiments.statuses.id(exp_status_name)
    print(f"exp_status: name = {exp_status_name}, id = {exp_status_id}")

    # get item_category_id
    item_category_id = elab.items.categories.id(item_category_name)
    print(f"item_category: name = {item_category_name}, id = {item_category_id}")

    # get item_status_id
    item_status_id = elab.items.statuses.id(item_status_name)
    print(f"item_status: name = {item_status_name}, id = {item_status_id}")

    # get exp_id
    exp = elab.experiments.find(
        exp_title,
        category_title=exp_category_name,
    )
    print_found_id("exp", exp_title, exp)

    # get item_id
    item = elab.items.find(
        item_title,
        category_title=item_category_name,
    )
    print_found_id("item", item_title, item)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()