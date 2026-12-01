"""
test_exp_search.py

Test Experiment search.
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
    title_contains = os.getenv("ELABFTW_SEARCH_TITLE_CONTAINS", "XAFS")
    exp_category_name = os.getenv("ELABFTW_EXP_CATEGORY_NAME", "計測")
    exp_status_name = os.getenv("ELABFTW_EXP_STATUS_NAME", "予定")

    tags_text = os.getenv("ELABFTW_SEARCH_TAGS", "2026T,BL99XU")
    tags = split_csv_env(tags_text)

    tag_match = os.getenv("ELABFTW_SEARCH_TAG_MATCH", "all")

    owner = os.getenv("ELABFTW_SEARCH_OWNER")
    if owner == "":
        owner = None

    print("team_name =", team_name)
    print("title_contains =", title_contains)
    print("exp_category_name =", exp_category_name)
    print("exp_status_name =", exp_status_name)
    print("tags =", tags)
    print("tag_match =", tag_match)
    print("owner =", owner)

    exp_category_id = elab.experiments.categories.id(exp_category_name)
    exp_status_id = elab.experiments.statuses.id(exp_status_name)

    # ----------------------------------------
    # Run the search
    # ----------------------------------------
    experiments_df = elab.experiments.query.search(
        title_contains=title_contains,
        # category_title=exp_category_name,
        # status_title=exp_status_name,
        category_id=exp_category_id,
        status_id=exp_status_id,
        owner=owner,
        tags=tags,
        tag_match=tag_match,
        debug=True,
    )

    print("matched experiments =", len(experiments_df))

    if experiments_df.empty:
        print("No Experiments match the conditions.")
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
        if col in experiments_df.columns
    ]

    print(experiments_df[existing_columns])


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()