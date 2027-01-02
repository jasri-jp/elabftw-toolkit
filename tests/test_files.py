"""Downloading attachments: the names come from the server, so they must not choose the folder."""
from __future__ import annotations

from types import SimpleNamespace
from unittest import mock

import pytest

from elabftw_toolkit import files


@pytest.mark.parametrize(("name", "expected"), [
    ("spectrum 1.csv", "spectrum 1.csv"),
    ("試料A.maiml", "試料A.maiml"),
    (".hidden", ".hidden"),
    ("a..b.txt", "a..b.txt"),
    ("../../x.txt", "x.txt"),
    ("..\\..\\x.txt", "x.txt"),
    ("C:\\Users\\you\\x.txt", "x.txt"),
    ("/etc/x", "x"),
    ("\\\\server\\share\\x", "x"),
    ("..", "7"), ("", "7"), (None, "7"), ("dir/", "7"), ("  ", "7"),
    ("a\nb\x00.txt", "a_b_.txt"),
])
@pytest.mark.parametrize("windows", [True, False])
def test_safe_filename(name, expected, windows):
    assert files._safe_filename(name, 7, windows=windows) == expected


@pytest.mark.parametrize(("name", "expected"), [
    ("C:x.txt", "C_x.txt"), ("a.txt:stream", "a.txt_stream"), ("nul", "_nul"), ("COM1.txt", "_COM1.txt"),
    ("console.txt", "console.txt"), ("x.txt. ", "x.txt"), ("...", "7"),
])
def test_safe_filename_on_windows(name, expected):
    assert files._safe_filename(name, 7, windows=True) == expected


@pytest.mark.parametrize("name", ["../x", "a/b", ".."])
def test_output_path_refuses_anything_but_a_plain_name(tmp_path, name):
    with pytest.raises(ValueError, match="plain file name"):
        files._safe_output_path(tmp_path / "out", name)


@pytest.mark.parametrize("overwrite", [True, False])
def test_download_all_stays_in_the_folder(tmp_path, overwrite):
    names = ["ok.txt", "..\\..\\up.txt", "../up2.txt", str(tmp_path / "abs.txt")]
    uploads = [SimpleNamespace(id=i, real_name=n) for i, n in enumerate(names)]
    api = mock.Mock()
    api.read_upload.return_value = SimpleNamespace(data=b"x")
    out = tmp_path / "a" / "b" / "out"
    with mock.patch.object(files, "_list_uploads", return_value=uploads), \
            mock.patch.object(files._compat, "api_class", return_value=lambda c: api):
        saved = files._download_all_uploads(mock.Mock(), entity_type="items", entity_id=1, output_dir=out,
                                            overwrite=overwrite, verify_after_download=False)
        by_name = files._download_upload_by_name(mock.Mock(), entity_type="items", entity_id=1, filename=names[1],
                                                 output_dir=out, verify_after_download=False)
    assert [p.name for p in saved] == ["ok.txt", "up.txt", "up2.txt", "abs.txt"]
    assert by_name.parent == out
    assert {p.parent for p in tmp_path.rglob("*.txt")} == {out}
