"""
    test_exp_init.py

    Create an Experiment.    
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
    exp_category_name = os.getenv("ELABFTW_EXP_CATEGORY_NAME", "計測")
    exp_status_name = os.getenv("ELABFTW_EXP_STATUS_NAME", "予定")
    exp_template_name = os.getenv("ELABFTW_EXP_TEMPLATE_NAME", "計測試験")

    proposal_id = os.getenv("ELABFTW_PROPOSAL_ID", "2026T0001")
    sample_context = os.getenv("ELABFTW_SAMPLE_CONTEXT", "XAFS-test_sample-300K")

    tags_text = os.getenv("ELABFTW_TAGS", "")
    tags = split_csv_env(tags_text)

    allowed_tags_file = os.getenv("ELABFTW_ALLOWED_TAGS_FILE", "")
    require_existing_tags = bool_env("ELABFTW_REQUIRE_EXISTING_TAGS", True)

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("exp_category_name =", exp_category_name)
    print("exp_status_name =", exp_status_name)
    print("exp_template_name =", exp_template_name)
    print("proposal_id =", proposal_id)
    print("sample_context =", sample_context)
    print("tags =", tags)
    print("allowed_tags_file =", allowed_tags_file)
    print("require_existing_tags =", require_existing_tags)

    allowed_tags = None
    if tags and allowed_tags_file:
        allowed_tags = elab.tags.load_allowed(allowed_tags_file)
        print("allowed_tags count =", len(allowed_tags))

    # Experiment category ID
    exp_category_id = elab.experiments.categories.id(exp_category_name)
    print(
        f"exp_category: name = {exp_category_name}, "
        f"id = {exp_category_id}"
    )

    # Experiment status ID
    exp_status_id = elab.experiments.statuses.id(exp_status_name)
    print(
        f"exp_status: name = {exp_status_name}, "
        f"id = {exp_status_id}"
    )

    # Experiment title
    title = elabftw_toolkit.make_experiment_title(
        proposal_id=proposal_id,
        sample_context=sample_context,
    )

    print("title =", title)

    # Create the Experiment
    new_experiment_id = elab.experiments.init(
        title=title,
        category_id=exp_category_id,
        template_name=exp_template_name,
        status_id=exp_status_id,
        tags=tags or None,
        allowed_tags=allowed_tags,
        require_existing_tags=require_existing_tags,
        debug=True,
    )

    print("experiment_id =", new_experiment_id)


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()