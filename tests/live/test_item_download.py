"""
test_item_download.py

Download a Resource / Database item.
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

    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    item_title = os.getenv("ELABFTW_ITEM_TITLE", "test_item")
    file_path = os.getenv("ELABFTW_OUTPUT_DIR", "output")

    Path(file_path).mkdir(parents=True, exist_ok=True)

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("item_title =", item_title)
    print("file_path =", file_path)

    saved_files = elab.items.entry(item_id).download(
        item_title=item_title,
        file_path=file_path,
    )

    print("saved_files =", saved_files)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()