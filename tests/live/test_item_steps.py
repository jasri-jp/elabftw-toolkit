"""
test_item_steps.py

Test Steps (checklist) operations on a Resource / Database item.
Adds and updates a step on an existing Item and toggles its check.

Before running, set the following in .env.test or similar.

ELABFTW_TEAM_NAME=your-team-name
ELABFTW_ITEM_ID=123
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


def get_item_id(elab) -> int:
    item_id = os.getenv("ELABFTW_ITEM_ID")
    if item_id:
        return int(item_id)

    # Use items.latest_id() where it is available.
    # Otherwise, require ELABFTW_ITEM_ID so the target is explicit.
    items_service = elab.items
    if hasattr(items_service, "latest_id"):
        return int(items_service.latest_id(debug=True))

    raise RuntimeError(
        "ELABFTW_ITEM_ID is not set."
        " Set the target item id in .env.test or similar."
    )


def main() -> None:
    load_dotenv()
    load_dotenv(".env.test", override=True)

    team_name = get_team_name()
    elab = elabftw_toolkit.client(team_name)

    item_id = get_item_id(elab)
    steps = elab.items.entry(item_id).steps

    print("item_id =", item_id)
    print("current steps:")
    steps.list(debug=True)

    print("add step")
    steps.add(
        "API から追加した item テスト step",
        finished=False,
    )

    steps_df = steps.list(debug=True)
    added = steps_df[steps_df["body"].str.contains("API から追加した item テスト step")]
    if added.empty:
        raise RuntimeError("The added item step was not found.")

    step_id = int(added.iloc[-1]["id"])

    print("set finished=True")
    steps.set_finished(step_id, True)
    steps.list(debug=True)

    print("update body")
    steps.update(
        step_id,
        body="API から追加・更新した item テスト step",
    )
    steps.list(debug=True)

    print("set finished=False by body")
    steps.set_finished_by_body(
                "API から追加・更新した item テスト step",
        finished=False,
    )
    steps.list(debug=True)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
