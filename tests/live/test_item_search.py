"""
test_item_search.py

Test Resource / Database item search.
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

    elab = elabftw_toolkit.client(team_name)

    # ----------------------------------------
    # Search conditions
    # ----------------------------------------
    title_contains = os.getenv("ELABFTW_ITEM_SEARCH_TITLE_CONTAINS", "2026T")
    item_category_name = os.getenv("ELABFTW_ITEM_CATEGORY_NAME", "実験課題")
    item_status_name = os.getenv("ELABFTW_ITEM_STATUS_NAME", "登録済")

    tags_text = os.getenv("ELABFTW_ITEM_SEARCH_TAGS", "2026T,BL99XU")
    tags = split_csv_env(tags_text)
    if not tags:
        tags = None

    tag_match = os.getenv("ELABFTW_ITEM_SEARCH_TAG_MATCH", "all")

    owner = os.getenv("ELABFTW_ITEM_SEARCH_OWNER")
    if owner == "":
        owner = None

    print("team_name =", team_name)
    print("title_contains =", title_contains)
    print("item_category_name =", item_category_name)
    print("item_status_name =", item_status_name)
    print("tags =", tags)
    print("tag_match =", tag_match)
    print("owner =", owner)

    item_category_id = elab.items.categories.id(item_category_name)
    item_status_id = elab.items.statuses.id(item_status_name)

    # ----------------------------------------
    # Run the search
    # ----------------------------------------
    items_df = elab.items.query.search(
        title_contains=title_contains,
        # category_title=item_category_name,
        # status_title=item_status_name,
        category_id=item_category_id,
        status_id=item_status_id,
        owner=owner,
        tags=tags,
        tag_match=tag_match,
        debug=True,
    )

    print("matched items =", len(items_df))

    if items_df.empty:
        print("No Resource / Database items match the conditions.")
        return

    # ----------------------------------------
    # Show only the needed columns
    # ----------------------------------------
    display_columns = [
        "id",
        "title",
        "_date",
        "category_title",
        "status_title",
        "fullname",
        "tags",
    ]

    existing_columns = [
        col for col in display_columns
        if col in items_df.columns
    ]

    print(items_df[existing_columns])


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
