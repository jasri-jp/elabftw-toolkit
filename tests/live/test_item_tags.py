"""
test_item_tags.py

Update tags on a Resource / Database item.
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

    # Action to run:
    #   add   : add tags
    #   clear : remove all tags
    #   none  : do nothing; only check the settings
    action = os.getenv("ELABFTW_TAG_ACTION", "add")

    allowed_tags_file = os.getenv("ELABFTW_ALLOWED_TAGS_FILE", "test_allowed_tags.csv")

    tags_text = os.getenv(
        "ELABFTW_TAGS",
        "2026T,StandardSample,BL99XU,XAFS,Catalyst",
    )
    tags = split_csv_env(tags_text)

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("action =", action)
    print("allowed_tags_file =", allowed_tags_file)
    print("tags =", tags)

    if action == "add":
        allowed_tags = elab.tags.load_allowed(allowed_tags_file)

        elab.items.entry(item_id).tags.add(
            tags=tags,
            allowed_tags=allowed_tags,
        )

        print("--> tags added")

    elif action == "clear":
        elab.items.entry(item_id).tags.clear(
            confirm=True,
        )

        print("--> tags cleared")

    elif action == "none":
        print("--> no action")

    else:
        raise ValueError(
            "ELABFTW_TAG_ACTION must be "
            "'add', 'clear', or 'none': "
            f"{action}"
        )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()