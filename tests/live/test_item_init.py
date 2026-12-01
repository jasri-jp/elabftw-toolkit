"""
test_item_init.py

Create a Resource / Database item.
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


def bool_env(name: str, default: bool = False) -> bool:
    """
    Interpret an environment variable as a bool.
    """
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def main():
  
    loaded = load_dotenv()
    loaded_test = load_dotenv(".env.test", override=True)

    print("loaded .env =", loaded)
    print("loaded .env.test =", loaded_test)

    team_name = get_team_name()

    item_category_name = os.getenv("ELABFTW_ITEM_CATEGORY_NAME", "実験課題")
    item_status_name = os.getenv("ELABFTW_ITEM_STATUS_NAME", "登録済")
    item_template_name = os.getenv("ELABFTW_ITEM_TEMPLATE_NAME", "実験課題情報")

    proposal_id = os.getenv("ELABFTW_PROPOSAL_ID", "2026T0001")

    tags_text = os.getenv("ELABFTW_TAGS", "")
    tags = split_csv_env(tags_text)

    allowed_tags_file = os.getenv("ELABFTW_ALLOWED_TAGS_FILE", "")
    require_existing_tags = bool_env("ELABFTW_REQUIRE_EXISTING_TAGS", True)

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_category_name =", item_category_name)
    print("item_status_name =", item_status_name)
    print("item_template_name =", item_template_name)
    print("proposal_id =", proposal_id)
    print("tags =", tags)
    print("allowed_tags_file =", allowed_tags_file)
    print("require_existing_tags =", require_existing_tags)
    print("copy_template_permissions = not used for items")

    allowed_tags = None
    if tags and allowed_tags_file:
        allowed_tags = elab.tags.load_allowed(allowed_tags_file)
        print("allowed_tags count =", len(allowed_tags))

    # Item category ID
    item_category_id = elab.items.categories.id(item_category_name)
    print(
        f"item_category: name = {item_category_name}, "
        f"id = {item_category_id}"
    )

    # Item status ID
    item_status_id = elab.items.statuses.id(item_status_name)
    print(
        f"item_status: name = {item_status_name}, "
        f"id = {item_status_id}"
    )

    # Item title
    title = proposal_id

    print("title =", title)

    # Create the Resource / Database item
    new_item_id = elab.items.init(
        title=title,
        category_id=item_category_id,
        template_name=item_template_name,
        status_id=item_status_id,
        tags=tags or None,
        allowed_tags=allowed_tags,
        require_existing_tags=require_existing_tags,
        debug=True,
    )

    print("item_id =", new_item_id)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()