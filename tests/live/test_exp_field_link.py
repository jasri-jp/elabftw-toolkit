"""
    test_exp_field_link.py

    Update metadata link fields on an Experiment.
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

    proposal_number = os.getenv("ELABFTW_PROPOSAL_NUMBER", "2026T0001")
    linked_experiment_title = os.getenv("ELABFTW_LINKED_EXPERIMENT_TITLE", "テスト実験")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("experiment_id =", experiment_id)
    print("update proposal_number =", proposal_number)
    print("linked_experiment_title =", linked_experiment_title)

    # Example: link to a proposal item
    elab.experiments.entry(experiment_id).set_item_field_and_link(
        field_name="proposal_number",
        item_title=proposal_number,
        item_category_title="実験課題",
        # expected_group_name="some_group",
    )

    # Example: link to an Experiment
    elab.experiments.entry(experiment_id).set_experiment_field_and_link(
        field_name="related_exp",
        experiment_title=linked_experiment_title,
        # experiment_category_title="計測",
        # expected_group_name="some_group",
    )


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()