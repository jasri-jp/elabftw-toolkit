"""
test_item_templates.py

Test reading a Resource / Database item template.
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
    item_template_name = os.getenv("ELABFTW_ITEM_TEMPLATE_NAME", "実験課題情報")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_template_name =", item_template_name)

    templates_df = elab.items.templates.list(debug=True)
    print(templates_df)

    template_id = elab.items.templates.id(item_template_name, debug=True)
    print(f"item_template: name = {item_template_name}, id = {template_id}")

    template = elab.items.templates.entry(template_id, debug=True)
    print("template =", template)

    template_metadata = elab.items.templates.metadata_from_raw(template)
    print("template_metadata =", template_metadata)

    prepared_metadata = elab.items.templates.prepare_metadata(
        template_metadata,
        clear_values=True,
    )
    print("prepared_metadata =", prepared_metadata)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
