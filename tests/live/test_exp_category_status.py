"""
test_exp_category_status.py

Read and update the category / status of an Experiment entry.

By default, this only reads them.
To test updates too, set the following in .env.test or similar.

    ELABFTW_UPDATE_CATEGORY_STATUS=true
    ELABFTW_EXP_NEW_CATEGORY_NAME=...
    ELABFTW_EXP_NEW_STATUS_NAME=...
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


def bool_env(name: str, default: bool = False) -> bool:
    """
    Interpret an environment variable as a bool.
    """
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def print_experiment_category_status(entry) -> None:
    """
    Print the category / status of an Experiment entry.
    """
    print("category =", entry.category())
    print("category_id =", entry.category_id())
    print("category_title =", entry.category_title())
    print("status =", entry.status())
    print("status_id =", entry.status_id())
    print("status_title =", entry.status_title())


def main():
    loaded = load_dotenv()
    loaded_test = load_dotenv(".env.test", override=True)

    print("loaded .env =", loaded)
    print("loaded .env.test =", loaded_test)

    team_name = get_team_name()
    experiment_id = int(os.getenv("ELABFTW_EXPERIMENT_ID", "99"))
    update_category_status = bool_env("ELABFTW_UPDATE_CATEGORY_STATUS", False)

    new_category_name = os.getenv("ELABFTW_EXP_NEW_CATEGORY_NAME", "")
    new_status_name = os.getenv("ELABFTW_EXP_NEW_STATUS_NAME", "")

    elab = elabftw_toolkit.client(team_name)
    entry = elab.experiments.entry(experiment_id)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("update_category_status =", update_category_status)

    print("\n--- current category/status ---")
    print_experiment_category_status(entry)

    if not update_category_status:
        print("\n--> Read only. To update, set ELABFTW_UPDATE_CATEGORY_STATUS=true.")
        return

    if new_category_name:
        print("\n--- update category ---")
        print("new_category_name =", new_category_name)
        entry.set_category(category_title=new_category_name, debug=True)
        print("updated category =", entry.category())

    if new_status_name:
        print("\n--- update status ---")
        print("new_status_name =", new_status_name)
        entry.set_status(status_title=new_status_name, debug=True)
        print("updated status =", entry.status())

    if not new_category_name and not new_status_name:
        print("\n--> No new category or status is set.")
        print("    Set ELABFTW_EXP_NEW_CATEGORY_NAME or ELABFTW_EXP_NEW_STATUS_NAME.")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
