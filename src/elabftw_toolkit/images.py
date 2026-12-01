"""Attach images and embed them in the body of Experiments and Resource items."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Literal

try:
    from PIL import Image
except ImportError:  # Pillow is only used to calculate image sizes
    Image = None
import elabapi_python
from bs4 import BeautifulSoup

from . import _compat, files
from .common import _normalize_entity_type, _patch_entity_body
from .files import _find_uploads_by_name, _get_upload_filename

EntityType = Literal["experiments", "items"]


__all__ = [
    "entity_images",
    "experiment_images",
    "item_images",
]


# Internal functions

def _normalize_image_captions(
    image_captions: str | Iterable[str] | None,
    *,
    image_count: int,
) -> list[str | None]:
    """Normalize the image caption argument to list[str | None]."""
    if image_captions is None:
        return [None] * image_count

    if isinstance(image_captions, str):
        return [image_captions] * image_count

    captions = [
        str(caption) if caption is not None else None
        for caption in image_captions
    ]

    if len(captions) != image_count:
        raise ValueError(
            "Number of image_captions must match number of image_files. "
            f"image_captions={len(captions)}, image_files={image_count}."
        )

    return captions


def _normalize_image_files(
    image_files: str | Path | Iterable[str | Path] | None,
) -> list[str]:
    """Normalize the image file argument to list[str]."""
    if image_files is None:
        return []

    if isinstance(image_files, (str, Path)):
        image_files = [image_files]

    return [
        str(image_file)
        for image_file in image_files
        if str(image_file).strip()
    ]


def _get_upload_long_name(upload) -> str:
    """Get the eLabFTW internal file name (long_name) from an upload object."""
    long_name = getattr(upload, "long_name", None)

    if not long_name:
        raise ValueError(f"Could not determine long_name from upload object: {upload!r}")

    return str(long_name)


def _get_entity_body(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int,
) -> str:
    """Get the body of an Experiment or Item."""
    if entity_type == "experiments":
        api = _compat.api_class("ExperimentsApi")(api_client)
        entity = api.get_experiment(entity_id)

    elif entity_type == "items":
        api = _compat.api_class("ItemsApi")(api_client)
        entity = api.get_item(entity_id)

    else:
        raise ValueError(f"Unsupported entity_type: {entity_type!r}")

    return entity.body or ""


def _get_latest_upload_by_name(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    filename: str,
):
    """Get the latest upload whose file name matches the given name."""
    matched_uploads = _find_uploads_by_name(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=filename,
    )

    if not matched_uploads:
        raise FileNotFoundError(
            f'Uploaded file was not found in eLabFTW uploads: "{filename}"'
        )

    return matched_uploads[-1]


def _remove_existing_image_tags(
    soup: BeautifulSoup,
    image_file_names: Iterable[str],
) -> None:
    """Remove <p><img ...></p> tags for images with the same names from the body."""
    image_file_names = set(image_file_names)

    for img_tag in soup.find_all("img"):
        src = img_tag.get("src", "")
        alt = img_tag.get("alt", "")

        matched_by_src = any(
            f"name={file_name}" in src
            for file_name in image_file_names
        )
        matched_by_alt = alt in image_file_names

        if not (matched_by_src or matched_by_alt):
            continue

        parent_p = img_tag.find_parent("p")

        if parent_p:
            parent_p.decompose()
        else:
            img_tag.decompose()


def _calculate_display_size(
    image_path: str | Path,
    *,
    image_width: int | None = None,
    image_height: int | None = None,
    image_scale: float | None = None,
) -> tuple[int, int]:
    """Calculate the display size of an image."""
    if Image is None:
        raise ImportError(
            "Pillow is required to calculate image sizes (pip install pillow)."
        )

    with Image.open(image_path) as image:
        original_width, original_height = image.size

    aspect_ratio = original_width / original_height

    if image_width:
        width = int(image_width)

        if image_height:
            height = int(image_height)
        else:
            height = int(width / aspect_ratio)

    elif image_height:
        height = int(image_height)
        width = int(height * aspect_ratio)

    elif image_scale:
        width = int(original_width * image_scale)
        height = int(original_height * image_scale)

    else:
        width = original_width
        height = original_height

    return width, height


def _create_image_paragraph_tag(
    soup: BeautifulSoup,
    *,
    uploaded_file_name: str,
    uploaded_long_name: str,
    image_path: str | Path,
    image_width: int | None = None,
    image_height: int | None = None,
    image_scale: float | None = None,
    image_align: str | None = None,
    image_style: str | None = None,
    image_caption: str | None = None,
    image_caption_style: str | None = "font-size:90%; color:#555;",
):
    """Create the <p><img ...></p> tag to embed in the body."""
    width, height = _calculate_display_size(
        image_path,
        image_width=image_width,
        image_height=image_height,
        image_scale=image_scale,
    )

    img_tag = soup.new_tag(
        "img",
        height=str(height),
        width=str(width),
        alt=image_caption or uploaded_file_name,
        title=image_caption or uploaded_file_name,
        src=f"app/download.php?name={uploaded_file_name}&f={uploaded_long_name}",
    )

    if image_style:
        img_tag["style"] = image_style

    p_tag = soup.new_tag("p")

    if image_align:
        p_tag["style"] = f"text-align:{image_align}"

    p_tag.append(img_tag)

    if image_caption:
        br_tag = soup.new_tag("br")
        caption_tag = soup.new_tag("span")

        if image_caption_style:
            caption_tag["style"] = image_caption_style

        caption_tag.string = str(image_caption)

        p_tag.append(br_tag)
        p_tag.append(caption_tag)

    return p_tag


def _upload_image_and_create_tag(
    api_client: elabapi_python.ApiClient,
    soup: BeautifulSoup,
    *,
    entity_type: EntityType,
    entity_id: int | str,
    image_file: str | Path,
    image_width: int | None = None,
    image_height: int | None = None,
    image_scale: float | None = 0.5,
    image_align: str | None = "center",
    image_style: str | None = "border:1pt solid black",
    image_caption: str | None = None,
    image_caption_style: str | None = "font-size:90%; color:#555;",
    upload_comment: str = "Uploaded with APIv2",
    overwrite: bool = True,
    skip_if_same: bool = True,
    verify_after_upload: bool = True,
    debug: bool = False,
):
    """Upload an image through files.py and create the tag to embed in the body."""
    image_path = Path(image_file)
    image_name = image_path.name

    # Delegate the image upload to files.py.
    files.entity_files(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    ).upload(
        image_path,
        comment=upload_comment,
        overwrite=overwrite,
        skip_if_same=skip_if_same,
        verify_after_upload=verify_after_upload,
        debug=debug,
    )

    # Even if the upload was skipped, an upload with the same name should already exist.
    upload = _get_latest_upload_by_name(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=image_name,
    )

    uploaded_file_name = _get_upload_filename(upload)
    uploaded_long_name = _get_upload_long_name(upload)

    if uploaded_file_name is None:
        raise ValueError(f"Could not determine uploaded file name: {upload!r}")

    p_tag = _create_image_paragraph_tag(
        soup,
        uploaded_file_name=uploaded_file_name,
        uploaded_long_name=uploaded_long_name,
        image_path=image_path,
        image_width=image_width,
        image_height=image_height,
        image_scale=image_scale,
        image_align=image_align,
        image_style=image_style,
        image_caption=image_caption,
        image_caption_style=image_caption_style,
    )

    if debug:
        print(
            f'Prepared image tag for "{uploaded_file_name}" '
            f"in {entity_type}/{entity_id}."
        )

    return p_tag, uploaded_file_name


def _append_images_to_entity_body(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    image_files: str | Path | Iterable[str | Path] | None,
    image_width: int | None = None,
    image_height: int | None = None,
    image_scale: float | None = 0.5,
    image_align: str | None = "center",
    image_style: str | None = "border:1pt solid black",
    remove_existing: bool = True,
    upload_comment: str = "Uploaded with APIv2",
    overwrite: bool = True,
    skip_if_same: bool = True,
    verify_after_upload: bool = True,
    image_captions: str | Iterable[str] | None = None,
    image_caption_style: str | None = "font-size:90%; color:#555;",
    debug: bool = False,
) -> list[str]:
    """Append one or more images to the end of an Experiment or Item body."""
    normalized_entity_type = _normalize_entity_type(entity_type)
    normalized_entity_id = int(entity_id)

    image_files = _normalize_image_files(image_files)
    image_captions = _normalize_image_captions(
        image_captions,
        image_count=len(image_files),
    )

    if not image_files:
        if debug:
            print("No image to append.")
        return []

    body = _get_entity_body(
        api_client=api_client,
        entity_type=normalized_entity_type,
        entity_id=normalized_entity_id,
    )
    soup = BeautifulSoup(body, "html.parser")

    image_file_names = [
        Path(image_file).name
        for image_file in image_files
    ]

    if remove_existing:
        _remove_existing_image_tags(
            soup=soup,
            image_file_names=image_file_names,
        )

    uploaded_file_names: list[str] = []
    image_tags = []

    for image_file, image_caption in zip(image_files, image_captions):
        p_tag, uploaded_file_name = _upload_image_and_create_tag(
            api_client=api_client,
            soup=soup,
            entity_type=normalized_entity_type,
            entity_id=normalized_entity_id,
            image_file=image_file,
            image_width=image_width,
            image_height=image_height,
            image_scale=image_scale,
            image_align=image_align,
            image_style=image_style,
            image_caption=image_caption,
            image_caption_style=image_caption_style,
            upload_comment=upload_comment,
            overwrite=overwrite,
            skip_if_same=skip_if_same,
            verify_after_upload=verify_after_upload,
            debug=debug,
        )

        image_tags.append(p_tag)
        uploaded_file_names.append(uploaded_file_name)

    for tag in image_tags:
        soup.append(tag)

    _patch_entity_body(
        api_client=api_client,
        entity_type=normalized_entity_type,
        entity_id=normalized_entity_id,
        body=str(soup),
    )

    if debug:
        print(f"{normalized_entity_type}/{normalized_entity_id} updated successfully.")

    return uploaded_file_names


# Classes

class _EntityImages:
    """Service for embedding images in Experiment and Item bodies."""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_type: str,
        entity_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.entity_type = _normalize_entity_type(entity_type)
        self.entity_id = int(entity_id)

    def append(
        self,
        image_files: str | Path | Iterable[str | Path] | None,
        *,
        image_width: int | None = None,
        image_height: int | None = None,
        image_scale: float | None = 0.5,
        image_align: str | None = "center",
        image_style: str | None = "border:1pt solid black",
        image_captions: str | Iterable[str] | None = None,
        image_caption_style: str | None = "font-size:90%; color:#555;",
        remove_existing: bool = True,
        upload_comment: str = "Uploaded with APIv2",
        overwrite: bool = True,
        skip_if_same: bool = True,
        verify_after_upload: bool = True,
        debug: bool = False,
    ) -> list[str]:
        """Append one or more images to the end of the body."""
        return _append_images_to_entity_body(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            image_files=image_files,
            image_width=image_width,
            image_height=image_height,
            image_scale=image_scale,
            image_align=image_align,
            image_style=image_style,
            image_captions=image_captions,
            image_caption_style=image_caption_style,
            remove_existing=remove_existing,
            upload_comment=upload_comment,
            overwrite=overwrite,
            skip_if_same=skip_if_same,
            verify_after_upload=verify_after_upload,
            debug=debug,
        )


# Factory functions

def entity_images(
    api_client: elabapi_python.ApiClient,
    entity_type: str,
    entity_id: int | str,
) -> _EntityImages:
    """Create a service for embedding images in Experiment or Item bodies."""
    return _EntityImages(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )


def experiment_images(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
) -> _EntityImages:
    """Create a service for embedding images in Experiment bodies."""
    return entity_images(
        api_client=api_client,
        entity_type="experiments",
        entity_id=experiment_id,
    )


def item_images(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
) -> _EntityImages:
    """Create a service for embedding images in Item bodies.

    The eLabFTW API treats Resources as Items, so use this function
    to add images to a Resource as well.
    """
    return entity_images(
        api_client=api_client,
        entity_type="items",
        entity_id=item_id,
    )