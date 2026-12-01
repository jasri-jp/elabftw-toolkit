"""
test_item_files_upload.py

Upload files to a Resource / Database item.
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

def split_csv_env(value: str) -> list[str]:
    """
    Convert a comma-separated environment variable to a list.
    """
    return [
        item.strip()
        for item in value.split(",")
        if item.strip()
    ]


def main():
  
    loaded = load_dotenv()
    loaded_test = load_dotenv(".env.test", override=True)

    print("loaded .env =", loaded)
    print("loaded .env.test =", loaded_test)

    team_name = get_team_name()

    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    upload_files_text = os.getenv(
        "ELABFTW_UPLOAD_FILES",
        "./test_file/file_upload_test.txt",
    )
    upload_files = split_csv_env(upload_files_text)

    upload_comment = os.getenv("ELABFTW_UPLOAD_COMMENT", "Uploaded with APIv2")

    for file_path in upload_files:
        if not os.path.exists(file_path):
            raise FileNotFoundError(
                f"File to upload not found: {file_path}"
            )

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("upload_files =", upload_files)
    print("upload_comment =", upload_comment)

    elab.items.entry(item_id).files.upload(
        upload_files,
        comment=upload_comment,
        debug=True,
    )

    print("done")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()