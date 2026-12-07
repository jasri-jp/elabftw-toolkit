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


def test_links_that_only_work_on_this_pc_become_text(files):
    md = "[コード](src/a.py:12) [サイト](https://example.org) [見出し](#x) [データ](spectrum.csv) ![図](fig.png)"
    soup = BeautifulSoup(build_log(md, base_dir=files, at=AT, urls={"20261207-140305_fig.png": "f.png"}).html,
                         "html.parser")
    hrefs = [a["href"] for a in soup.find_all("a")]
    assert "src/a.py:12" not in hrefs and "コード" in soup.get_text()
    assert "https://example.org" in hrefs and "#x" in hrefs
    assert "f.png" in hrefs                                  # 画像に付けたリンクは残る
    assert any("spectrum.csv" in h for h in hrefs)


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


LATER = AT + dt.timedelta(hours=2)


@pytest.mark.parametrize("content_type", [1, 2])
def test_list_logs_reads_back_text_tables_and_files(fake, files, content_type):
    elab, eln = fake
    e = make_entry(7, "測定", "XAFS")
    e.update(body="<p>本文</p>" if content_type == 1 else "# 本文", content_type=content_type)
    eln.add("experiments", e)
    entry = elab.experiments.entry(7)
    entry.append_log(LOG, title="規格化", base_dir=files, at=AT, author="松本")
    entry.append_log("短いメモ", at=LATER)
    logs = entry.list_logs()
    assert [lg["at"] for lg in logs] == ["2026-12-07T14:03:05+09:00", "2026-12-07T16:03:05+09:00"]
    first = logs[0]
    assert first["title"] == "規格化" and first["author"] == "松本" and first["label"] == "AIログ"
    assert "20261207-140305_fig.png" in first["files"] and "20261207-140305_spectrum.csv" in first["files"]
    if content_type == 1:
        assert "Fe foil | 7112.0 | 1.00" in first["text"]      # 表は行ごとの文字に
        assert "[画像: 規格化したスペクトル (20261207-140305_fig.png)]" in first["text"]
    assert "norm = (mu - pre) / jump" in first["text"]
    assert logs[1]["title"] == "" and logs[1]["text"] == "短いメモ"


@pytest.mark.parametrize("content_type", [1, 2])
def test_correction_names_the_earlier_log_and_leaves_it_unchanged(fake, files, content_type):
    elab, eln = fake
    e = make_entry(8, "測定", "XAFS")
    e.update(body="", content_type=content_type)
    eln.add("experiments", e)
    entry = elab.experiments.entry(8)
    entry.append_log(LOG, title="規格化", base_dir=files, at=AT)
    before = eln.entries[("experiments", 8)]["body"]
    out = entry.append_log("FeO の E0 は 7118.6 eV（7118.4 は読み違い）", corrects="2026-12-07 14:03",
                           at=LATER, record="E0 の読み違い")
    body = eln.entries[("experiments", 8)]["body"]
    assert body.startswith(before)                              # 前のログはそのまま
    assert out["corrects"] == "2026-12-07T14:03:05+09:00"
    assert "訂正の対象: AIログ 2026-12-07 14:03 — 規格化（2026-12-07T14:03:05+09:00）" in body
    logs = entry.list_logs()
    assert logs[1]["label"] == "訂正" and logs[1]["correction"]
    assert logs[1]["corrects"] == logs[0]["at"] and logs[0]["corrected_by"] == [logs[1]["at"]]
    assert "訂正の対象: AIログ 2026-12-07 14:03 — 規格化" in eln.writes[-1][2]


def test_correction_target_must_exist_and_be_unique(fake):
    elab, eln = fake
    eln.add("items", make_entry(9, "ZnO", "原料"))
    entry = elab.items.entry(9)
    with pytest.raises(LookupError, match="no AI logs"):
        entry.append_log("x", corrects="2026-12-07 14:03")
    entry.append_log("a", at=AT)
    entry.append_log("b", at=AT + dt.timedelta(seconds=20))
    with pytest.raises(LookupError, match="Several"):
        entry.append_log("x", corrects="2026-12-07 14:03", dry_run=True)
    assert entry.append_log("x", corrects="2026-12-07T14:03:25+09:00", dry_run=True)["corrects"]


def test_logs_in_the_same_second_get_different_ids(fake):
    elab, eln = fake
    eln.add("items", make_entry(10, "ZnO", "原料"))
    entry = elab.items.entry(10)
    assert entry.append_log("a", at=AT)["at"] == "2026-12-07T14:03:05+09:00"
    assert entry.append_log("b", at=AT)["at"] == "2026-12-07T14:03:06+09:00"


def test_parse_logs_ignores_other_details_blocks():
    from elabftw_toolkit.logbook import parse_logs

    body = "<details><summary>手順</summary><p>メモ</p></details>" + build_log("本文", at=AT).html
    assert [lg["at"] for lg in parse_logs(body)] == ["2026-12-07T14:03:05+09:00"]
