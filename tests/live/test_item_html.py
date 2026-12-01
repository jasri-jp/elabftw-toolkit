"""
test_item_html.py

Update HTML tables in a Resource / Database item.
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

    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    proposal_number = os.getenv("ELABFTW_PROPOSAL_NUMBER", "2026T0001")
    sample_id = os.getenv("ELABFTW_SAMPLE_ID", "99")
    note = os.getenv("ELABFTW_NOTE", "テーブル更新")

    test_key = os.getenv("ELABFTW_TEST_KEY", "テスト項目")
    test_value = os.getenv("ELABFTW_TEST_VALUE", "テスト値")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)

    tables = elab.items.entry(item_id).tables

    table_list = tables.list(debug=True)
    print("table_list =", table_list)

    # Example: show the table collapsed if needed
    # tables.set_collapsible(
    #     table_index=0,
    #     summary_text="Measurement conditions",
    #     open=False,
    # )

    update_content = {
        "課題番号": proposal_number,
        "試料ID": sample_id,
        "備考": note,
    }
    update_contents = [update_content]

    print("update_content =", update_content)

    # Update the horizontal table
    tables.update_horizontal(
        update_contents,
        debug=True,
        table_index=0,
        target_row_index=1,
    )

    # Update the vertical table
    tables.update_vertical(
        update_contents,
        debug=True,
        table_index=1,
        value_col_index=1,
    )

    # Example: update the vertical table and allow new keys
    update_content[test_key] = test_value

    tables.update_vertical(
        update_contents,
        debug=True,
        table_index=1,
        value_col_index=1,
        allow_new_keys=True,
    )

    # Read table values
    value0 = tables.get_horizontal(table_index=0)
    print("value0 =", value0)

    value1 = tables.get_vertical(table_index=1, value_col_index=1)
    print("value1 =", value1)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()