"""
test_item_lock.py

Test lock on a Resource / Database item.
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
    #   lock      : lock the Resource / Database item
    #   unlock    : unlock the Resource / Database item
    #   timestamp : add a timestamp
    #   none      : do nothing; only check the connection
    action = os.getenv("ELABFTW_ITEM_LOCK_ACTION", "none")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("action =", action)

    if action == "lock":
        elab.items.entry(item_id).lock()
        print("--> item locked")

    elif action == "unlock":
        elab.items.entry(item_id).unlock()
        print("--> item unlocked")

    elif action == "timestamp":
        elab.items.entry(item_id).timestamp()
        print("--> item timestamped")

    else:
        raise ValueError(
            "ELABFTW_ITEM_LOCK_ACTION must be "
            "'lock', 'unlock', 'timestamp', or 'none': "
            f"{action}"
        )

    print("done")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()