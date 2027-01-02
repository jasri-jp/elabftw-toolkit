"""Upload, download, and delete attachments on Experiments and Resource items."""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import re
import tempfile
import zipfile
from collections.abc import Iterable
from pathlib import Path

import elabapi_python
from elabapi_python.rest import ApiException

from . import _compat
from .common import _normalize_entity_type

logger = logging.getLogger("elabftw_toolkit")


__all__ = [
    "experiment_files",
    "item_files",
    "entity_files",
]

# Internal functions

def _normalize_upload_files(
    upload_files: str | Path | Iterable[str | Path] | None,
) -> list[str]:
    """Normalize the upload file argument to list[str]."""
    if upload_files is None:
        return []

    if isinstance(upload_files, (str, Path)):
        upload_files = [upload_files]

    normalized_files = [
        str(upload_file)
        for upload_file in upload_files
        if str(upload_file).strip()
    ]

    return normalized_files


def _get_upload_id(upload) -> int | str:
    """Get the upload ID from an eLabFTW upload object."""
    upload_id = getattr(upload, "id", None)

    if upload_id is None:
        upload_id = getattr(upload, "upload_id", None)

    if upload_id is None:
        raise ValueError(
            f"Could not determine upload id from upload object: {upload!r}"
        )

    return upload_id


def _get_upload_filename(upload) -> str | None:
    """Get the file name from an eLabFTW upload object."""
    # eLabFTW usually stores the attachment file name in real_name.
    # Fall back to name in case it differs by version or generated client.
    return getattr(upload, "real_name", None) or getattr(upload, "name", None)


def _list_uploads(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
) -> list:
    """List the uploads attached to an entity."""
    entity_id = int(entity_id)
    uploads_api = _compat.api_class("UploadsApi")(api_client)

    return uploads_api.read_uploads(
        entity_type=entity_type,
        id=entity_id,
    )




_WINDOWS_RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)\s*(\.|$)", re.IGNORECASE)


def _safe_filename(filename: str | None, upload_id: int | str, *, windows: bool = os.name == "nt") -> str:
    """Turn an attachment name into a plain file name.

    Anyone who can edit the entry can set the name on the server, so it may hold a path
    ("../x", "C:\\x"). Only the last part is kept; what Windows cannot use in a file name
    becomes "_" there. Falls back to the upload ID if nothing is left.
    """
    name = re.split(r"[/\\]", str(filename or ""))[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "_", name)
    if windows:
        name = re.sub(r'[<>:"|?*]', "_", name).rstrip(". ")
        if _WINDOWS_RESERVED.match(name):
            name = "_" + name
    if not name.strip() or name in (".", ".."):
        return str(upload_id)
    return name


def _manifest_row(upload, *, saved_as: str) -> dict[str, str]:
    """Build one row of the zip manifest."""
    upload_id = _get_upload_id(upload)
    filename = _get_upload_filename(upload) or str(upload_id)

    return {
        "upload_id": str(upload_id),
        "filename": str(filename),
        "saved_as": str(saved_as),
        "hash_algorithm": _get_upload_hash_algorithm(upload) or "",
        "hash": _get_upload_hash(upload) or "",
    }


def _write_manifest_files(
    manifest_rows: list[dict[str, str]],
    *,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Write manifest.csv and manifest.json to a temporary folder."""
    output_dir = Path(output_dir)
    csv_path = output_dir / "manifest.csv"
    json_path = output_dir / "manifest.json"

    fieldnames = [
        "upload_id",
        "filename",
        "saved_as",
        "hash_algorithm",
        "hash",
    ]

    with open(csv_path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(manifest_rows)

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(manifest_rows, file, ensure_ascii=False, indent=2)

    return csv_path, json_path

def _safe_output_path(
    output_dir: str | Path,
    filename: str,
    *,
    overwrite: bool = False,
) -> Path:
    """Build the output path, avoiding clashes with existing files if needed.

    filename must be a plain name (see _safe_filename); anything that leaves output_dir is refused.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / filename
    if filename in ("", ".", "..") or output_path.parent != output_dir or output_path.name != filename:
        raise ValueError(f"Not a plain file name: {filename!r}")

    if overwrite or not output_path.exists():
        return output_path

    stem = output_path.stem
    suffix = output_path.suffix

    index = 1
    while True:
        candidate = output_dir / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1



def _find_uploads_by_name(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    filename: str,
) -> list:
    """List the uploads whose file name matches the given name."""
    uploads = _list_uploads(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    return [
        upload
        for upload in uploads
        if _get_upload_filename(upload) == filename
    ]


def _find_upload_by_id(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_id: int | str,
):
    """Get the upload with the given upload ID."""
    uploads = _list_uploads(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    upload_id = str(upload_id)

    for upload in uploads:
        if str(_get_upload_id(upload)) == upload_id:
            return upload

    raise FileNotFoundError(
        f"Upload id={upload_id} was not found in {entity_type}/{entity_id}."
    )


def _calculate_file_hash(
    file_path: str | Path,
    *,
    algorithm: str = "sha256",
    chunk_size: int = 1024 * 1024,
) -> str:
    """Calculate the hash of a local file."""
    hash_obj = hashlib.new(algorithm)

    with open(file_path, "rb") as file:
        for chunk in iter(lambda: file.read(chunk_size), b""):
            hash_obj.update(chunk)

    return hash_obj.hexdigest()


def _get_upload_hash(upload) -> str | None:
    """Get the hash from an eLabFTW upload object."""
    upload_hash = getattr(upload, "hash", None)

    if upload_hash is None:
        return None

    return str(upload_hash)


def _get_upload_hash_algorithm(upload) -> str | None:
    """Get the hash algorithm from an eLabFTW upload object."""
    algorithm = getattr(upload, "hash_algorithm", None)

    if algorithm is None:
        return None

    return str(algorithm).lower()


def _verify_uploaded_file_hash(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_file: str | Path,
    debug: bool = False,
):
    """Check after upload that the local file and the eLabFTW upload have the same hash.

    Returns
    -------
    upload object
        The verified upload object.
    """
    entity_id = int(entity_id)
    upload_path = Path(upload_file)
    filename = upload_path.name

    local_hash = _calculate_file_hash(upload_path, algorithm="sha256")

    matched_uploads = _find_uploads_by_name(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=filename,
    )

    if not matched_uploads:
        raise RuntimeError(
            f'Uploaded file "{filename}" was not found after upload '
            f"in {entity_type}/{entity_id}."
        )

    # With overwrite=True there should normally be only one upload with this name.
    # To be safe, use the last one rather than sorting by created_at.
    uploaded = matched_uploads[-1]

    upload_id = _get_upload_id(uploaded)
    remote_hash = _get_upload_hash(uploaded)
    remote_algorithm = _get_upload_hash_algorithm(uploaded)

    if remote_hash is None:
        raise RuntimeError(
            f'Uploaded file "{filename}" has no hash in {entity_type}/{entity_id} '
            f"(upload_id={upload_id})."
        )

    if remote_algorithm != "sha256":
        raise RuntimeError(
            f'Uploaded file "{filename}" uses unsupported hash algorithm '
            f'"{remote_algorithm}" in {entity_type}/{entity_id} '
            f"(upload_id={upload_id})."
        )

    if local_hash != remote_hash:
        raise RuntimeError(
            f'Hash mismatch after upload for "{filename}" in {entity_type}/{entity_id}. '
            f"local sha256={local_hash}, remote sha256={remote_hash}, "
            f"upload_id={upload_id}"
        )

    if debug:
        print(
            f'Verified uploaded file "{filename}" with sha256={local_hash} '
            f"in {entity_type}/{entity_id} (upload_id={upload_id})."
        )

    return uploaded


def _verify_downloaded_file_hash(
    *,
    upload,
    downloaded_path: str | Path,
    debug: bool = False,
) -> None:
    """Check after download that the saved file has the same hash as the eLabFTW upload."""
    downloaded_path = Path(downloaded_path)

    upload_id = _get_upload_id(upload)
    remote_hash = _get_upload_hash(upload)
    remote_algorithm = _get_upload_hash_algorithm(upload)

    if remote_hash is None:
        raise RuntimeError(
            f"Downloaded upload has no hash "
            f"(upload_id={upload_id}, path={downloaded_path})."
        )

    if remote_algorithm != "sha256":
        raise RuntimeError(
            f"Downloaded upload uses unsupported hash algorithm "
            f'"{remote_algorithm}" '
            f"(upload_id={upload_id}, path={downloaded_path})."
        )

    local_hash = _calculate_file_hash(downloaded_path, algorithm="sha256")

    if local_hash != remote_hash:
        raise RuntimeError(
            f"Hash mismatch after download "
            f"(upload_id={upload_id}, path={downloaded_path}). "
            f"local sha256={local_hash}, remote sha256={remote_hash}"
        )

    if debug:
        print(
            f'Verified downloaded file "{downloaded_path}" '
            f"with sha256={local_hash} "
            f"(upload_id={upload_id})."
        )


def _delete_upload(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_id: int | str,
    debug: bool = False,
):
    """Delete the upload with the given upload ID."""
    entity_id = int(entity_id)

    uploads_api = _compat.api_class("UploadsApi")(api_client)

    response = uploads_api.delete_upload(
        entity_type,
        entity_id,
        upload_id,
    )

    if debug:
        print(
            f"Deleted upload_id={upload_id} "
            f"from {entity_type}/{entity_id}."
        )

    return response


def _delete_uploads_by_name(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    filename: str,
    allow_multiple: bool = False,
    debug: bool = False,
) -> list:
    """Delete uploads by file name."""
    entity_id = int(entity_id)

    matched_uploads = _find_uploads_by_name(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=filename,
    )

    if not matched_uploads:
        raise FileNotFoundError(
            f'No upload named "{filename}" was found in {entity_type}/{entity_id}.'
        )

    if len(matched_uploads) > 1 and not allow_multiple:
        upload_ids = [_get_upload_id(upload) for upload in matched_uploads]
        raise ValueError(
            f'Multiple uploads named "{filename}" were found. '
            f"upload_ids={upload_ids}. "
            "Specify upload_id directly or set allow_multiple=True."
        )

    deleted_uploads = []

    for upload in matched_uploads:
        upload_id = _get_upload_id(upload)

        _delete_upload(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_id=upload_id,
            debug=debug,
        )

        deleted_uploads.append(upload)

    return deleted_uploads


def _prepare_same_named_uploads_for_overwrite(
    uploads_api: elabapi_python.UploadsApi,
    *,
    entity_type: str,
    entity_id: int,
    upload_file: str | Path,
    skip_if_same: bool = True,
    debug: bool = False,
) -> bool:
    """Check for uploads with the same name and delete them if needed.

    Returns
    -------
    bool
        True to continue with the upload.
        False to skip the upload because an identical file already exists.
    """
    upload_path = Path(upload_file)
    filename = upload_path.name
    local_hash = _calculate_file_hash(upload_path)

    existing_uploads = uploads_api.read_uploads(
        entity_type=entity_type,
        id=entity_id,
    )

    for upload in existing_uploads:
        existing_filename = _get_upload_filename(upload)

        if existing_filename != filename:
            continue

        upload_id = _get_upload_id(upload)
        remote_hash = _get_upload_hash(upload)
        remote_algorithm = _get_upload_hash_algorithm(upload)

        if (
            skip_if_same
            and remote_hash is not None
            and remote_algorithm == "sha256"
            and local_hash == remote_hash
        ):
            if debug:
                print(
                    f'Skipped upload because "{filename}" already exists '
                    f"with the same sha256 hash in {entity_type}/{entity_id} "
                    f"(upload_id={upload_id})."
                )
            return False

        uploads_api.delete_upload(
            entity_type,
            entity_id,
            upload_id,
        )

        if debug:
            print(
                f'Deleted existing upload "{existing_filename}" '
                f"from {entity_type}/{entity_id} "
                f"(upload_id={upload_id})."
            )

    return True


def _upload_file(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_file: str | Path | None,
    comment: str = "Uploaded with APIv2",
    overwrite: bool = True,
    skip_if_same: bool = True,
    verify_after_upload: bool = True,
    debug: bool = False,
):
    """Upload one file to an entity (internal).

    Parameters
    ----------
    api_client : elabapi_python.ApiClient
        eLabFTW API client.
    entity_type : str
        Target entity type: "experiments" or "items".
    entity_id : int | str
        Target entity ID.
    upload_file : str | Path | None
        Path of the file to upload.
    comment : str, optional
        Comment attached to the upload.
    overwrite : bool, optional
        If True, delete any existing file with the same name before uploading.
        Default is True.
    debug : bool, optional
        If True, print progress to standard output.
    """
    entity_id = int(entity_id)

    if not upload_file:
        if debug:
            print("No file to upload.")
        return None

    upload_path = Path(upload_file)
    upload_file = str(upload_path)

    uploads_api = _compat.api_class("UploadsApi")(api_client)

    try:
        if overwrite:
            should_upload = _prepare_same_named_uploads_for_overwrite(
                uploads_api,
                entity_type=entity_type,
                entity_id=entity_id,
                upload_file=upload_file,
                skip_if_same=skip_if_same,
                debug=debug,
            )
            if not should_upload:
                return None

        uploads_api.post_upload(
            entity_type=entity_type,
            id=entity_id,
            file=upload_file,
            comment=comment,
        )

        if verify_after_upload:
            upload_result = _verify_uploaded_file_hash(
                api_client=api_client,
                entity_type=entity_type,
                entity_id=entity_id,
                upload_file=upload_file,
                debug=debug,
            )
        else:
            matched = _find_uploads_by_name(
                api_client=api_client,
                entity_type=entity_type,
                entity_id=entity_id,
                filename=upload_path.name,
            )
            upload_result = matched[-1] if matched else None

        if debug:
            print(
                f'File "{upload_file}" has been uploaded to '
                f"{entity_type}/{entity_id}."
            )

        return upload_result

    except ApiException as exc:
        logger.debug(f"Exception when calling UploadsApi: {exc}")
        if hasattr(exc, "body") and exc.body:
            logger.debug(f"Error details: {exc.body}")
        raise

    except Exception as exc:
        logger.debug(f"An error occurred while uploading file: {exc}")
        raise


def _upload_files(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_files: str | Path | Iterable[str | Path] | None,
    comment: str = "Uploaded with APIv2",
    overwrite: bool = True,
    skip_if_same: bool = True,
    verify_after_upload: bool = True,
    debug: bool = False,
) -> list:
    """Upload multiple files to an entity (internal)."""
    normalized_files = _normalize_upload_files(upload_files)

    responses = []

    for upload_file in normalized_files:
        response = _upload_file(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_file=upload_file,
            comment=comment,
            overwrite=overwrite,
            skip_if_same=skip_if_same,
            verify_after_upload=verify_after_upload,
            debug=debug,
        )
        if response is not None:
            responses.append(_get_upload_filename(response))

    return responses


def _download_upload(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    upload_id: int | str,
    output_path: str | Path,
    expected_upload=None,
    verify_after_download: bool = True,
    debug: bool = False,
) -> Path:
    """Download the upload with the given upload ID."""
    entity_id = int(entity_id)

    if verify_after_download and expected_upload is None:
        expected_upload = _find_upload_by_id(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_id=upload_id,
        )

    uploads_api = _compat.api_class("UploadsApi")(api_client)

    response = uploads_api.read_upload(
        entity_type,
        entity_id,
        upload_id,
        format="binary",
        _preload_content=False,
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "wb") as file:
        file.write(response.data)

    if verify_after_download and expected_upload is not None:
        _verify_downloaded_file_hash(
            upload=expected_upload,
            downloaded_path=output_path,
            debug=debug,
        )

    if debug:
        print(
            f'Downloaded upload_id={upload_id} from '
            f"{entity_type}/{entity_id} to {output_path}."
        )

    return output_path


def _download_upload_by_name(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    filename: str,
    output_dir: str | Path = ".",
    overwrite: bool = False,
    allow_multiple: bool = False,
    verify_after_download: bool = True,
    debug: bool = False,
) -> Path | list[Path]:
    """Download uploads by file name."""
    matched_uploads = _find_uploads_by_name(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
        filename=filename,
    )

    if not matched_uploads:
        raise FileNotFoundError(
            f'No upload named "{filename}" was found in {entity_type}/{entity_id}.'
        )

    if len(matched_uploads) > 1 and not allow_multiple:
        upload_ids = [_get_upload_id(upload) for upload in matched_uploads]
        raise ValueError(
            f'Multiple uploads named "{filename}" were found. '
            f"upload_ids={upload_ids}. "
            "Specify upload_id directly or set allow_multiple=True."
        )

    downloaded_paths = []

    for upload in matched_uploads:
        upload_id = _get_upload_id(upload)
        upload_filename = _safe_filename(_get_upload_filename(upload), upload_id)

        output_path = _safe_output_path(
            output_dir,
            upload_filename,
            overwrite=overwrite,
        )

        downloaded_path = _download_upload(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_id=upload_id,
            output_path=output_path,
            expected_upload=upload,
            verify_after_download=verify_after_download,
            debug=debug,
        )
        downloaded_paths.append(downloaded_path)

    if allow_multiple:
        return downloaded_paths

    return downloaded_paths[0]


def _download_all_uploads(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    output_dir: str | Path,
    overwrite: bool = False,
    verify_after_download: bool = True,
    debug: bool = False,
) -> list[Path]:
    """Download all uploads attached to an entity."""
    uploads = _list_uploads(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    downloaded_paths = []

    for upload in uploads:
        upload_id = _get_upload_id(upload)
        filename = _safe_filename(_get_upload_filename(upload), upload_id)

        output_path = _safe_output_path(
            output_dir,
            filename,
            overwrite=overwrite,
        )

        downloaded_path = _download_upload(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_id=upload_id,
            output_path=output_path,
            expected_upload=upload,
            verify_after_download=verify_after_download,
            debug=debug,
        )
        downloaded_paths.append(downloaded_path)

    return downloaded_paths




def _download_all_uploads_zip(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    output_zip: str | Path,
    overwrite: bool = False,
    verify_after_download: bool = True,
    include_manifest: bool = True,
    debug: bool = False,
) -> Path:
    """Save all uploads attached to an entity into one zip file."""
    entity_id = int(entity_id)
    output_zip = Path(output_zip)
    output_zip.parent.mkdir(parents=True, exist_ok=True)

    if output_zip.exists() and not overwrite:
        raise FileExistsError(
            f"Output zip already exists: {output_zip}. "
            "Set overwrite=True to replace it."
        )

    uploads = _list_uploads(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    with tempfile.TemporaryDirectory() as temporary_dir:
        temporary_dir = Path(temporary_dir)
        attachments_dir = temporary_dir / "attachments"
        attachments_dir.mkdir(parents=True, exist_ok=True)

        manifest_rows: list[dict[str, str]] = []
        downloaded_paths: list[Path] = []

        for upload in uploads:
            upload_id = _get_upload_id(upload)
            filename = _safe_filename(_get_upload_filename(upload), upload_id)

            output_path = _safe_output_path(
                attachments_dir,
                filename,
                overwrite=False,
            )

            downloaded_path = _download_upload(
                api_client=api_client,
                entity_type=entity_type,
                entity_id=entity_id,
                upload_id=upload_id,
                output_path=output_path,
                expected_upload=upload,
                verify_after_download=verify_after_download,
                debug=debug,
            )
            downloaded_paths.append(downloaded_path)

            archive_name = Path("attachments") / downloaded_path.name
            manifest_rows.append(
                _manifest_row(
                    upload,
                    saved_as=str(archive_name).replace("\\", "/"),
                )
            )

        manifest_paths: tuple[Path, Path] | tuple[()] = ()
        if include_manifest:
            manifest_paths = _write_manifest_files(
                manifest_rows,
                output_dir=temporary_dir,
            )

        compression = zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(output_zip, "w", compression=compression) as zip_file:
            for downloaded_path in downloaded_paths:
                archive_name = Path("attachments") / downloaded_path.name
                zip_file.write(
                    downloaded_path,
                    arcname=str(archive_name).replace("\\", "/"),
                )

            for manifest_path in manifest_paths:
                zip_file.write(manifest_path, arcname=manifest_path.name)

    if debug:
        print(
            f"Downloaded {len(uploads)} upload(s) from "
            f"{entity_type}/{entity_id} into zip: {output_zip}"
        )

    return output_zip

def _delete_all_uploads(
    api_client: elabapi_python.ApiClient,
    *,
    entity_type: str,
    entity_id: int | str,
    confirm: bool = False,
    debug: bool = False,
) -> list:
    """Delete all uploads attached to an entity."""
    entity_id = int(entity_id)

    if not confirm:
        raise ValueError(
            "delete_all requires confirm=True because it deletes all attached files."
        )

    uploads = _list_uploads(
        api_client=api_client,
        entity_type=entity_type,
        entity_id=entity_id,
    )

    deleted_uploads = []

    for upload in uploads:
        upload_id = _get_upload_id(upload)

        _delete_upload(
            api_client=api_client,
            entity_type=entity_type,
            entity_id=entity_id,
            upload_id=upload_id,
            debug=debug,
        )

        deleted_uploads.append(upload)

    return deleted_uploads


# Classes

class _EntityFiles:
    """Base class for attachment operations on Experiments and Resource items.

    Subclasses set entity_type.
    """

    entity_type: str = ""

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        entity_id: int | str,
    ) -> None:
        self.api_client = api_client
        self.entity_id = int(entity_id)

    def list(self) -> list:
        """List the uploads attached to the entity."""
        return _list_uploads(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
        )

    def upload(
        self,
        upload_files: str | Path | Iterable[str | Path] | None,
        *,
        comment: str = "Uploaded with APIv2",
        overwrite: bool = True,
        skip_if_same: bool = True,
        verify_after_upload: bool = True,
        debug: bool = False,
    ) -> list:
        """Upload one or more files to the entity.

        By default, if a file with the same name already exists, it is deleted
        before the new file is uploaded.
        """
        return _upload_files(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            upload_files=upload_files,
            comment=comment,
            overwrite=overwrite,
            skip_if_same=skip_if_same,
            verify_after_upload=verify_after_upload,
            debug=debug,
        )

    def download(
        self,
        upload_id: int | str,
        output_path: str | Path,
        *,
        verify_after_download: bool = True,
        debug: bool = False,
    ) -> Path:
        """Download an attachment of the entity by upload ID."""
        return _download_upload(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            upload_id=upload_id,
            output_path=output_path,
            verify_after_download=verify_after_download,
            debug=debug,
        )

    def download_by_name(
        self,
        filename: str,
        *,
        output_dir: str | Path = ".",
        overwrite: bool = False,
        allow_multiple: bool = False,
        verify_after_download: bool = True,
        debug: bool = False,
    ) -> Path | list[Path]:
        """Download attachments of the entity by file name."""
        return _download_upload_by_name(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            filename=filename,
            output_dir=output_dir,
            overwrite=overwrite,
            allow_multiple=allow_multiple,
            verify_after_download=verify_after_download,
            debug=debug,
        )

    def download_all(
        self,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
        verify_after_download: bool = True,
        debug: bool = False,
    ) -> list[Path]:
        """Download all attachments of the entity."""
        return _download_all_uploads(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            output_dir=output_dir,
            overwrite=overwrite,
            verify_after_download=verify_after_download,
            debug=debug,
        )

    def download_all_zip(
        self,
        output_zip: str | Path,
        *,
        overwrite: bool = False,
        verify_after_download: bool = True,
        include_manifest: bool = True,
        debug: bool = False,
    ) -> Path:
        """Save all attachments of the entity into one zip file."""
        return _download_all_uploads_zip(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            output_zip=output_zip,
            overwrite=overwrite,
            verify_after_download=verify_after_download,
            include_manifest=include_manifest,
            debug=debug,
        )

    def delete(
        self,
        upload_id: int | str,
        *,
        debug: bool = False,
    ):
        """Delete an attachment of the entity by upload ID."""
        return _delete_upload(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            upload_id=upload_id,
            debug=debug,
        )

    def delete_by_name(
        self,
        filename: str,
        *,
        allow_multiple: bool = False,
        debug: bool = False,
    ) -> list:
        """Delete attachments of the entity by file name."""
        return _delete_uploads_by_name(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            filename=filename,
            allow_multiple=allow_multiple,
            debug=debug,
        )

    def delete_all(
        self,
        *,
        confirm: bool = False,
        debug: bool = False,
    ) -> list:
        """Delete all attachments of the entity."""
        return _delete_all_uploads(
            api_client=self.api_client,
            entity_type=self.entity_type,
            entity_id=self.entity_id,
            confirm=confirm,
            debug=debug,
        )


class _ExperimentFiles(_EntityFiles):
    """Service for Experiment attachments."""

    entity_type = "experiments"

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        experiment_id: int | str,
    ) -> None:
        super().__init__(api_client, experiment_id)

    @property
    def experiment_id(self) -> int:
        """Alias for entity_id."""
        return self.entity_id

    @experiment_id.setter
    def experiment_id(self, value: int | str) -> None:
        self.entity_id = int(value)


class _ItemFiles(_EntityFiles):
    """Service for Resource (Database item) attachments."""

    entity_type = "items"

    def __init__(
        self,
        api_client: elabapi_python.ApiClient,
        item_id: int | str,
    ) -> None:
        super().__init__(api_client, item_id)

    @property
    def item_id(self) -> int:
        """Alias for entity_id."""
        return self.entity_id

    @item_id.setter
    def item_id(self, value: int | str) -> None:
        self.entity_id = int(value)


# Factory functions

def experiment_files(
    api_client: elabapi_python.ApiClient,
    experiment_id: int | str,
) -> _ExperimentFiles:
    """Create a service for Experiment attachments."""
    return _ExperimentFiles(
        api_client=api_client,
        experiment_id=experiment_id,
    )


def item_files(
    api_client: elabapi_python.ApiClient,
    item_id: int | str,
) -> _ItemFiles:
    """Create a service for Resource (Database item) attachments."""
    return _ItemFiles(
        api_client=api_client,
        item_id=item_id,
    )

def entity_files(
    api_client: elabapi_python.ApiClient,
    entity_type: str,
    entity_id: int | str,
):
    """Create a service for Experiment or Item attachments."""
    normalized_entity_type = _normalize_entity_type(entity_type)

    if normalized_entity_type == "experiments":
        return experiment_files(
            api_client=api_client,
            experiment_id=entity_id,
        )

    if normalized_entity_type == "items":
        return item_files(
            api_client=api_client,
            item_id=entity_id,
        )

    raise ValueError(f"Unsupported entity_type: {entity_type!r}")
