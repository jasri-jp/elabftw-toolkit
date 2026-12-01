"""
test_item_image.py

Upload images to a Resource / Database item.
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

    item_id = int(os.getenv("ELABFTW_ITEM_ID", "99"))

    image_files_text = os.getenv(
        "ELABFTW_IMAGE_FILES",
        "./test_file/images/test_image1.png,./test_file/images/test_image2.png",
    )
    image_files = split_csv_env(image_files_text)

    image_captions_text = os.getenv("ELABFTW_IMAGE_CAPTIONS", "image1,image2")
    image_captions = split_csv_env(image_captions_text)

    image_scale = float(os.getenv("ELABFTW_IMAGE_SCALE", "1.0"))

    if len(image_files) != len(image_captions):
        raise ValueError(
            "The number of image files does not match the number of captions: "
            f"image_files={len(image_files)}, "
            f"image_captions={len(image_captions)}"
        )

    for image_file in image_files:
        if not os.path.exists(image_file):
            raise FileNotFoundError(
                f"Image file to upload not found: {image_file}"
            )

    elab = elabftw_toolkit.client(team_name)

    print("team_name =", team_name)
    print("item_id =", item_id)
    print("image_files =", image_files)
    print("image_captions =", image_captions)
    print("image_scale =", image_scale)

    elab.items.entry(item_id).images.append(
        image_files,
        image_captions=image_captions,
        image_scale=image_scale,
        debug=True,
    )

    print("done")


if __name__ == "__main__":
    # Resolve relative paths such as .env.test, test_file/, and output/ from this folder
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()