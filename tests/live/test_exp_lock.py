"""
    test_exp_lock.py

    Test lock on an Experiment.    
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

    # Action to run:
    #   lock      : lock the Experiment
    #   unlock    : unlock the Experiment
    #   timestamp : add a timestamp
    action = os.getenv("ELABFTW_LOCK_ACTION", "lock")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("action =", action)

    if action == "lock":
        elab.experiments.entry(experiment_id).lock()

    elif action == "unlock":
        elab.experiments.entry(experiment_id).unlock()

    elif action == "timestamp":
        elab.experiments.entry(experiment_id).timestamp()

    else:
        raise ValueError(
            "ELABFTW_LOCK_ACTION must be "
            "'lock', 'unlock', or 'timestamp': "
            f"{action}"
        )

    print("done")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
