"""
test_exp_templates.py

Test reading an Experiment template.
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
    exp_template_name = os.getenv("ELABFTW_EXP_TEMPLATE_NAME", "計測試験")

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("exp_template_name =", exp_template_name)

    templates_df = elab.experiments.templates.list(debug=True)
    print(templates_df)

    template_id = elab.experiments.templates.id(exp_template_name, debug=True)
    print(f"exp_template: name = {exp_template_name}, id = {template_id}")

    template = elab.experiments.templates.entry(template_id, debug=True)
    print("template =", template)

    template_raw = elab.experiments.templates.raw(template_id)
    template_metadata = elab.experiments.templates.metadata_from_raw(template_raw)
    print("template_metadata =", template_metadata)

    prepared_metadata = elab.experiments.templates.prepare_metadata(
        template_metadata,
        clear_values=True,
    )
    print("prepared_metadata =", prepared_metadata)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
