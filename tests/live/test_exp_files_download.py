"""
    test_exp_files_download.py

    Download files attached to an Experiment.   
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
    experiment_id = int(os.getenv("ELABFTW_EXPERIMENT_ID", "99"))
    output_dir = os.getenv("ELABFTW_OUTPUT_DIR", "output")

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("output_dir =", output_dir)

    saved_files = elab.experiments.entry(experiment_id).files.download_all(output_dir)
    print("downloaded files =", saved_files)

    output_zip = Path(output_dir) / f"experiment_{experiment_id}_files.zip"
    zip_path = elab.experiments.entry(experiment_id).files.download_all_zip(
        output_zip,
        overwrite=True,
        include_manifest=True,
        debug=True,
    )
    print("zip_path =", zip_path)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()