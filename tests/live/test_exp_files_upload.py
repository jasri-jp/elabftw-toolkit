"""
    test_exp_files_upload.py

    Upload files to an Experiment.   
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

    upload_files_text = os.getenv(
        "ELABFTW_UPLOAD_FILES",
        "./test_file/file_upload_test.txt",
    )
    upload_files = [
        file_path.strip()
        for file_path in upload_files_text.split(",")
        if file_path.strip()
    ]

    upload_comment = os.getenv("ELABFTW_UPLOAD_COMMENT", "Uploaded with APIv2")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("upload_files =", upload_files)
    print("upload_comment =", upload_comment)

    elab.experiments.entry(experiment_id).files.upload(
        upload_files,
        comment=upload_comment,
        debug=True,
    )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()