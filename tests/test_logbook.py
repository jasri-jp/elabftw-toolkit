import datetime as dt

import pytest
from bs4 import BeautifulSoup
from conftest import make_entry

from elabftw_toolkit import ChangeRecord
from elabftw_toolkit.logbook import build_log, markdown_to_html

AT = dt.datetime(2026, 12, 7, 14, 3, 5, tzinfo=dt.timezone(dt.timedelta(hours=9)))

LOG = """## Fe K-edge の規格化

| 試料 | E0 (eV) | ジャンプ |
|---|--:|--:|
| Fe foil | 7112.0 | 1.00 |
| FeO | 7118.4 | 0.83 |

![規格化したスペクトル](fig.png)

元データ: [spectrum.csv](spectrum.csv)

```python
norm = (mu - pre) / jump
```

<script>alert(1)</script>
"""


@pytest.fixture
def files(tmp_path):
    (tmp_path / "fig.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "spectrum.csv").write_text("e,mu\n7100,0.1\n", encoding="utf-8")
    (tmp_path / "plot.html").write_text("<html></html>", encoding="utf-8")
    return tmp_path


def test_markdown_tables_and_code_are_styled_and_raw_html_is_escaped():
    soup = BeautifulSoup(markdown_to_html(LOG), "html.parser")
    table = soup.find("table")
    assert "overflow-x:auto" in table.parent["style"]          # 横に広い表は枠の中でスクロール
    assert [th.get_text() for th in table.find_all("th")] == ["試料", "E0 (eV)", "ジャンプ"]
    assert "max-height" in soup.find("pre")["style"]            # 長いコードも枠の中でスクロール
    assert soup.find("script") is None and "<script>" in soup.get_text()


def test_build_log_links_local_files_under_timestamped_names(files):
    b = build_log(LOG, title="規格化", attachments=["plot.html"], base_dir=files, at=AT)
    assert sorted(b.uploads.values()) == ["20261207-140305_fig.png", "20261207-140305_plot.html",
                                          "20261207-140305_spectrum.csv"]
    soup = BeautifulSoup(b.html, "html.parser")
    assert soup.find("details").has_attr("open")
    assert "AIログ 2026-12-07 14:03 — 規格化" in soup.find("summary").get_text()
    assert "20261207-140305_fig.png" in soup.find("img")["src"]
    assert soup.find("img").parent.name == "a"                  # クリックで原寸
    assert "max-height:600px" in b.html
    assert "20261207-140305_spectrum.csv" in b.markdown and "](fig.png)" not in b.markdown


def test_missing_attachment_is_an_error(files):
    with pytest.raises(FileNotFoundError):
        build_log("x", attachments=["nope.csv"], base_dir=files)


def test_append_log_uploads_then_appends_without_touching_the_body(fake, files):
    elab, eln = fake
    e = make_entry(42, "測定", "XAFS")
    e["body"] = "<p>既存の本文</p>"
    eln.add("experiments", e)
    out = elab.experiments.entry(42).append_log(LOG, title="規格化", attachments=["plot.html"],
                                                base_dir=files, at=AT,
                                                record=ChangeRecord(by="松本", reason="測定中の解析"))
    assert [w[0] for w in eln.writes] == ["upload", "upload", "upload", "patch", "comment"]
    body = eln.entries[("experiments", 42)]["body"]
    assert body.startswith("<p>既存の本文</p>")
    assert "f=ab/20261207-140305_fig.png.bin" in body           # アップロード後の実際の名前に書き換わる
    assert out["appended"] and out["recorded"] and len(out["files"]) == 3
    assert "追記: AIログ 2026-12-07 14:03 規格化" in eln.writes[-1][2]


def test_append_log_dry_run_writes_nothing(fake, files):
    elab, eln = fake
    eln.add("items", make_entry(5, "ZnO", "原料"))
    out = elab.items.entry(5).append_log(LOG, base_dir=files, dry_run=True, at=AT)
    assert out["dry_run"] and "<details" in out["append"] and len(out["uploads"]) == 2
    assert eln.writes == []


def test_markdown_bodies_get_markdown(fake, files):
    elab, eln = fake
    e = make_entry(6, "md", "原料")
    e.update(body="# メモ", content_type=2)
    eln.add("items", e)
    elab.items.entry(6).append_log(LOG, title="t", base_dir=files, at=AT)
    body = eln.entries[("items", 6)]["body"]
    assert body.startswith("# メモ\n\n---\n\n### AIログ 2026-12-07 14:03 — t")
    assert "<details" not in body and "(app/download.php?name=20261207-140305_fig.png&f=ab/" in body


def test_task_lists_become_check_boxes():
    html = markdown_to_html("- [ ] まだ\n- [x] 済み\n- ふつう")
    assert "☐ まだ" in html and "☑ 済み" in html and "ふつう" in html
