"""
    test_exp_download.py

    Download an Experiment.   
"""

import os
from pathlib import Path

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

    experiment_id = int(os.getenv("ELABFTW_EXPERIMENT_ID","99"))

    elab =  elabftw_toolkit.client(team_name)

    experiment_title = "test_experiment"
    file_path = os.getenv("ELABFTW_OUTPUT_DIR", "output")

    Path(file_path).mkdir(parents=True, exist_ok=True)

    saved_files = elab.experiments.entry(experiment_id).download(
        experiment_title=experiment_title,
        file_path=file_path,
    )

    print("saved_files = ", saved_files)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
