"""Append an AI conversation log (Markdown with tables, code and plots) to an entry body.

    elab = elabftw_toolkit.client("team")
    entry = elab.experiments.entry(42)
    logbook.append_log(entry, open("log.md", encoding="utf-8").read(),
                       title="Fe K-edge: normalization check", base_dir=".")

What it does:

- converts the Markdown (headings, lists, tables, code blocks, links, images) to HTML;
- uploads every local file the Markdown points to (``![plot](fig.png)``, ``[data](spectrum.csv)``)
  under a time-stamped name, so later logs never replace the files of earlier ones,
  and rewrites the links to the uploaded files;
- appends the log at the end of the body as one block (``<details>``, open) with a date and a title;
  nothing already in the body is changed. Long logs, code and wide tables scroll inside their own box.

Entries whose body is Markdown (eLabFTW content_type 2) get the Markdown appended as Markdown.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import shutil
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from bs4 import BeautifulSoup

__all__ = ["LogBlock", "append_log", "build_log", "markdown_to_html"]

DEFAULT_LABEL = "AIログ"

# eLabFTW の本文は HTMLPurifier を通るので、見た目はインライン style だけで付ける
STYLE_BLOCK = "border-left:4px solid #6a8fd8; padding:2px 0 2px 10px; margin:16px 0;"
STYLE_SUMMARY = "cursor:pointer; color:#2c4a8a;"
STYLE_META = "font-size:85%; color:#666;"
STYLE_TABLE_WRAP = "overflow-x:auto; max-width:100%;"
STYLE_TABLE = "border-collapse:collapse; margin:4px 0;"
STYLE_CELL = "border:1px solid #bbb; padding:2px 8px;"
STYLE_TH = STYLE_CELL + " background:#eef2f8;"
STYLE_PRE = ("max-height:320px; overflow:auto; background:#f6f8fa; border:1px solid #ddd; "
             "padding:6px 8px; font-size:90%; white-space:pre;")
STYLE_IMG = "max-width:100%; height:auto; border:1px solid #ccc; box-sizing:border-box;"


def _markdown_it():
    try:
        from markdown_it import MarkdownIt
    except ImportError as exc:  # pragma: no cover
        raise ImportError("markdown-it-py is required: pip install markdown-it-py") from exc
    # 生の HTML は通さない（ログに紛れた <script> などを文字として残す）
    return MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"])


def markdown_to_html(markdown: str) -> str:
    """Convert Markdown (CommonMark + tables) to HTML styled for an eLabFTW body (no file handling)."""
    soup = BeautifulSoup(_markdown_it().render(markdown or ""), "html.parser")
    _style(soup)
    return str(soup)


def _style(soup: BeautifulSoup) -> None:
    for table in soup.find_all("table"):
        table["style"] = STYLE_TABLE
        wrap = soup.new_tag("div", style=STYLE_TABLE_WRAP)
        table.wrap(wrap)
    for th in soup.find_all("th"):
        th["style"] = (th.get("style", "") + "; " if th.get("style") else "") + STYLE_TH
    for td in soup.find_all("td"):
        td["style"] = (td.get("style", "") + "; " if td.get("style") else "") + STYLE_CELL
    for pre in soup.find_all("pre"):
        pre["style"] = STYLE_PRE
    for img in soup.find_all("img"):
        img["style"] = STYLE_IMG
    for li in soup.find_all("li"):  # - [ ] / - [x] のチェックリスト
        first = li.contents[0] if li.contents else None
        if first is not None and first.name == "p":
            first = first.contents[0] if first.contents else None
        if isinstance(first, str):
            m = re.match(r"\[( |x|X)\]\s", first)
            if m:
                first.replace_with(("☑ " if m.group(1).strip() else "☐ ") + first[m.end():])


# ── local files referenced by the Markdown ───────────────────────────────────

_URL = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]+:|^#|^//")  # C:/... はドライブ名なので 2 文字以上の scheme だけ URL


def _local_file(ref: str, base_dir: Path) -> Path | None:
    if not ref or _URL.match(ref):
        return None
    p = Path(unquote(ref))
    if not p.is_absolute():
        p = base_dir / p
    return p if p.is_file() else None


def _stamp(at: dt.datetime) -> str:
    return at.strftime("%Y%m%d-%H%M%S")


def download_url(real_name: str, long_name: str) -> str:
    """The URL eLabFTW uses in bodies for an uploaded file (same form as images.py)."""
    return f"app/download.php?name={quote(real_name)}&f={long_name}"


@dataclass
class LogBlock:
    """A log ready to append: its HTML / Markdown and the files to upload (local path → upload name)."""

    html: str
    markdown: str
    title: str
    at: dt.datetime
    uploads: dict[Path, str] = field(default_factory=dict)   # local path -> name in eLabFTW
    refs: dict[str, Path] = field(default_factory=dict)      # reference in the Markdown -> local path

    def to_dict(self) -> dict[str, Any]:
        return {"title": self.title, "at": self.at.isoformat(timespec="seconds"),
                "uploads": {str(k): v for k, v in self.uploads.items()}, "html_length": len(self.html)}


def build_log(
    markdown: str,
    *,
    title: str = "",
    attachments: Iterable[str | Path] = (),
    base_dir: str | Path | None = None,
    at: dt.datetime | None = None,
    label: str = DEFAULT_LABEL,
    author: str = "",
    urls: dict[str, str] | None = None,
    max_height: int | None = 600,
    collapsed: bool = False,
) -> LogBlock:
    """Build the block to append (nothing is uploaded or written).

    urls maps upload names to their eLabFTW URLs; references without one keep a placeholder URL
    (as in a dry run or a local preview).
    max_height (px) makes the whole log scroll inside its own box; None lets it grow with its content.
    """
    at = (at or dt.datetime.now().astimezone()).replace(microsecond=0)
    base = Path(base_dir) if base_dir else Path.cwd()
    stamp = _stamp(at)
    urls = urls or {}
    block = LogBlock(html="", markdown=markdown or "", title=title, at=at)

    def upload_name(p: Path) -> str:
        p = p.resolve()
        if p not in block.uploads:
            names = set(block.uploads.values())
            name = f"{stamp}_{p.name}"
            n = 2
            while name in names:
                name = f"{stamp}_{n}_{p.name}"
                n += 1
            block.uploads[p] = name
        return block.uploads[p]

    def url_for(p: Path) -> str:
        name = upload_name(p)
        return urls.get(name, f"app/download.php?name={quote(name)}&f=(after-upload)")

    soup = BeautifulSoup(_markdown_it().render(block.markdown), "html.parser")
    _style(soup)
    for tag, attr in (("img", "src"), ("a", "href")):
        for el in soup.find_all(tag):
            ref = el.get(attr, "")
            p = _local_file(ref, base)
            if p is None:
                continue
            block.refs[ref] = p.resolve()
            el[attr] = url_for(p)
            if tag == "img":  # クリックで原寸を開けるようにする
                el.wrap(soup.new_tag("a", href=el[attr]))

    extra = [Path(a) if Path(a).is_absolute() else base / a for a in attachments]
    missing = [str(p) for p in extra if not p.is_file()]
    if missing:
        raise FileNotFoundError("Attachment not found: " + ", ".join(missing))
    if extra:
        ul = soup.new_tag("ul")
        for p in extra:
            li = soup.new_tag("li")
            a = soup.new_tag("a", href=url_for(p))
            a.string = p.name
            li.append(a)
            ul.append(li)
        p_tag = soup.new_tag("p")
        p_tag.append(soup.new_tag("strong"))
        p_tag.strong.string = "添付"
        soup.append(p_tag)
        soup.append(ul)

    when = at.strftime("%Y-%m-%d %H:%M")
    head = f"{label} {when}" + (f" — {title}" if title else "")
    meta = f"{author} · {at.isoformat(timespec='seconds')}" if author else at.isoformat(timespec="seconds")
    body_style = f"max-height:{int(max_height)}px; overflow:auto;" if max_height else ""
    block.html = (
        f'<details{"" if collapsed else " open"} style="{STYLE_BLOCK}">'
        f'<summary style="{STYLE_SUMMARY}"><strong>{html.escape(head)}</strong></summary>'
        f'<p style="{STYLE_META}">{html.escape(meta)}</p>'
        f'<div style="{body_style}">{soup}</div>'
        "</details>"
    )

    # Markdown の本文向け（content_type 2）: 参照をアップロード先に書き換え、添付を足す
    md = block.markdown
    for ref, p in block.refs.items():
        md = md.replace(f"]({ref})", f"]({url_for(p)})")
    if extra:
        md += "\n\n**添付**\n\n" + "\n".join(f"- [{p.name}]({url_for(p)})" for p in extra)
    block.markdown = f"\n\n---\n\n### {head}\n\n{md}\n"
    return block


# ── writing to an entry ──────────────────────────────────────────────────────

def _is_markdown(raw: dict) -> bool:
    return str(raw.get("content_type") or "1") == "2"


def append_log(
    entry,
    markdown: str,
    *,
    title: str = "",
    attachments: Iterable[str | Path] = (),
    base_dir: str | Path | None = None,
    label: str = DEFAULT_LABEL,
    author: str = "",
    max_height: int | None = 600,
    collapsed: bool = False,
    comment: str = "AI log",
    dry_run: bool = False,
    record=None,
    at: dt.datetime | None = None,
) -> dict[str, Any]:
    """Append a log to the end of an entry body (entry: elab.experiments.entry(id) or elab.items.entry(id)).

    Local files referenced by the Markdown and the files in attachments are uploaded first under
    time-stamped names. With dry_run=True nothing is uploaded or written; the result has the HTML to be
    appended and the planned uploads. record (ChangeRecord / reason) adds a comment to the entry.
    """
    attachments = list(attachments)
    kw = dict(title=title, attachments=attachments, base_dir=base_dir, label=label, author=author,
              max_height=max_height, collapsed=collapsed, at=at)
    block = build_log(markdown, **kw)
    raw = entry.raw()
    as_md = _is_markdown(raw)
    before = raw.get("body") or ""
    if dry_run:
        return {"dry_run": True, **block.to_dict(), "body_format": "markdown" if as_md else "html",
                "body_length_before": len(before),
                "append": block.markdown if as_md else block.html}

    urls: dict[str, str] = {}
    if block.uploads:
        with tempfile.TemporaryDirectory() as tmp:
            for src, name in block.uploads.items():
                dst = Path(tmp) / name
                shutil.copyfile(src, dst)
                entry.files.upload(dst, comment=comment, overwrite=False, skip_if_same=False)
        uploads = (entry.raw().get("uploads") or [])
        for name in block.uploads.values():
            hits = [u for u in uploads if u.get("real_name") == name and u.get("long_name")]
            if not hits:
                raise RuntimeError(f"Uploaded file not found on the entry: {name}")
            urls[name] = download_url(name, hits[-1]["long_name"])
        block = build_log(markdown, urls=urls, **{**kw, "at": block.at})

    added = block.markdown if as_md else block.html
    entry.patch(body=before + ("" if as_md else "\n") + added)

    from .record import as_record

    rec = as_record(record)
    if rec is not None:
        rec.extra.setdefault("追記", f"{label} {block.at.strftime('%Y-%m-%d %H:%M')} {title}".strip())
        if block.uploads:
            rec.extra.setdefault("添付", ", ".join(block.uploads.values()))
        entry.comments.add(rec.format())
    return {"appended": True, **block.to_dict(), "body_format": "markdown" if as_md else "html",
            "files": urls, "recorded": rec is not None}
