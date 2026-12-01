"""
test_exp_steps.py

Test Steps (checklist) operations on an Experiment.
Adds and updates a step on an existing Experiment and toggles its check.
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


def get_experiment_id(elab) -> int:
    experiment_id = os.getenv("ELABFTW_EXPERIMENT_ID")
    if experiment_id:
        return int(experiment_id)
    return int(elab.experiments.latest_id(debug=True))


def main() -> None:
    load_dotenv()
    load_dotenv(".env.test", override=True)

    team_name = get_team_name()
    elab = elabftw_toolkit.client(team_name)

    experiment_id = get_experiment_id(elab)
    steps = elab.experiments.entry(experiment_id).steps

    print("experiment_id =", experiment_id)
    print("current steps:")
    steps.list(debug=True)

    print("add step")
    steps.add(
        "API から追加したテスト step",
        finished=False,
    )

    steps_df = steps.list(debug=True)
    added = steps_df[steps_df["body"].str.contains("API から追加したテスト step")]
    if added.empty:
        raise RuntimeError("The added step was not found.")

    step_id = int(added.iloc[-1]["id"])

    print("set finished=True")
    steps.set_finished(step_id, True)
    steps.list(debug=True)

    print("update body")
    steps.update(
        step_id,
        body="API から追加・更新したテスト step",
    )
    steps.list(debug=True)

    print("set finished=False by body")
    steps.set_finished_by_body(
                "API から追加・更新したテスト step",
        finished=False,
    )
    steps.list(debug=True)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
