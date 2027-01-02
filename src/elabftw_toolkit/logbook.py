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

__all__ = ["LogBlock", "append_log", "build_log", "find_log", "list_logs", "markdown_to_html", "parse_logs"]

DEFAULT_LABEL = "AIログ"
CORRECTION_LABEL = "訂正"
TARGET_PREFIX = "訂正の対象: "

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
STYLE_TARGET = "background:#fff4e5; border:1px solid #f0c08a; padding:4px 8px;"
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


def _inside(path: Path, dirs: Iterable[str | Path]) -> bool:
    """True if path is in one of dirs (links and ".." followed) and not under a hidden name such as .env or .ssh."""
    path = path.resolve()
    for d in dirs:
        try:
            rest = path.relative_to(Path(d).resolve())
        except ValueError:
            continue
        if not any(part.startswith(".") for part in rest.parts):
            return True
    return False


def _refused(ref: str, base_dir: Path, allowed_dirs: Iterable[str | Path] | None) -> bool:
    """True if ref points to a local file that must not be attached because it is not in allowed_dirs."""
    if allowed_dirs is None or not ref or _URL.match(ref):
        return False
    p = Path(unquote(ref))
    # \\server\share は、あるか調べるだけで相手のサーバーにつなぎに行くので、先に文字だけで断る
    if str(p).startswith(("\\\\", "//")) and not any(str(p).lower().startswith(str(d).lower()) for d in allowed_dirs):
        return True
    found = _local_file(ref, base_dir)
    return found is not None and not _inside(found, allowed_dirs)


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
    skipped: list[str] = field(default_factory=list)         # references left out because of allowed_dirs

    def to_dict(self) -> dict[str, Any]:
        out = {"title": self.title, "at": self.at.isoformat(timespec="seconds"),
               "uploads": {str(k): v for k, v in self.uploads.items()}, "html_length": len(self.html)}
        return {**out, "skipped": list(self.skipped)} if self.skipped else out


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
    corrects: dict[str, Any] | None = None,
    allowed_dirs: Iterable[str | Path] | None = None,
) -> LogBlock:
    """Build the block to append (nothing is uploaded or written).

    urls maps upload names to their eLabFTW URLs; references without one keep a placeholder URL
    (as in a dry run or a local preview).
    max_height (px) makes the whole log scroll inside its own box; None lets it grow with its content.
    corrects is the earlier log this one corrects (an item of list_logs / parse_logs): the block is
    headed 訂正 and names that log; the earlier log itself is left as it is.
    allowed_dirs limits the files the Markdown itself can attach to those in these folders (hidden names such
    as .env never); the others stay as text and are listed in skipped. Use it for text you did not write, such
    as a conversation. None (default) attaches every local file the Markdown points to. attachments is not limited.
    """
    allowed_dirs = None if allowed_dirs is None else list(allowed_dirs)
    if corrects is not None and label == DEFAULT_LABEL:
        label = CORRECTION_LABEL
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
    # リンクを先に、画像をあとに（画像に付けるリンクを、ここで外さないように）
    for tag, attr in (("a", "href"), ("img", "src")):
        for el in soup.find_all(tag):
            ref = el.get(attr, "")
            if _refused(ref, base, allowed_dirs):
                if ref not in block.skipped:
                    block.skipped.append(ref)
                if tag == "a":
                    el.unwrap()
                else:
                    el.replace_with(f"[画像: {el.get('alt') or ''}（添付していない）]")
                continue
            p = _local_file(ref, base)
            if p is None:
                # この PC の外では開けないリンク（無いファイル、file.py:12 など）は文字だけ残す
                if tag == "a" and not _URL.match(ref):
                    el.unwrap()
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
    target = ""
    if corrects is not None:
        target = f"{TARGET_PREFIX}{corrects['heading']}（{corrects['at']}）"
        p_target = soup.new_tag("p", style=STYLE_TARGET)
        p_target.string = target
        soup.insert(0, p_target)
    body_style = f"max-height:{int(max_height)}px; overflow:auto;" if max_height else ""
    block_style = STYLE_BLOCK.replace("#6a8fd8", "#d9822b") if corrects is not None else STYLE_BLOCK
    block.html = (
        f'<details{"" if collapsed else " open"} style="{block_style}">'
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
    if target:
        md = f"> {target}\n\n{md}"
    block.markdown = f"\n\n---\n\n### {head}\n\n*{meta}*\n\n{md}\n"
    return block


# ── reading the logs back ────────────────────────────────────────────────────

_HEAD = re.compile(r"^(?P<label>.+?) (?P<when>\d{4}-\d\d-\d\d \d\d:\d\d)(?: — (?P<title>.*))?$")
_ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:[+-]\d\d:\d\d|Z)?")
_TARGET = re.compile(re.escape(TARGET_PREFIX) + r"(?P<heading>.+?)（(?P<at>[^）]+)）")
_FILE = re.compile(r"download\.php\?name=([^&\"'\s)]+)")


def _files_in(text: str) -> list[str]:
    seen: list[str] = []
    for m in _FILE.finditer(text):
        name = unquote(html.unescape(m.group(1)))
        if name not in seen:
            seen.append(name)
    return seen


def _html_text(el) -> str:
    """Plain text of a log body: tables as "a | b" rows, images as [画像: ...]."""
    soup = BeautifulSoup(str(el), "html.parser")
    for table in soup.find_all("table"):
        rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"]))
                for tr in table.find_all("tr")]
        table.replace_with("\n" + "\n".join(rows) + "\n")
    for img in soup.find_all("img"):
        names = _files_in(str(img))
        img.replace_with(f"[画像: {img.get('alt') or ''}{' (' + names[0] + ')' if names else ''}]")
    for pre in soup.find_all("pre"):
        pre.replace_with("\n```\n" + pre.get_text() + "\n```\n")
    text = soup.get_text("\n")
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _log_dict(label, when, title, meta, heading, text, files, corrects) -> dict[str, Any]:
    at = _ISO.search(meta).group(0)
    author = meta.split(" · ")[0].strip() if " · " in meta else ""
    return {"at": at, "when": when, "label": label, "title": title or "", "author": author,
            "heading": heading, "correction": corrects is not None, "corrects": corrects,
            "corrected_by": [], "files": files, "text": text}


def parse_logs(body: str, *, markdown: bool = False) -> list[dict[str, Any]]:
    """Find the logs append_log added to a body (oldest first).

    Each log: at (its ID, e.g. 2026-12-07T14:03:00+09:00), when, label, title, author, heading,
    correction / corrects (the at of the log it corrects) / corrected_by, files (upload names), text.
    """
    logs: list[dict[str, Any]] = []
    if markdown:
        pat = re.compile(r"\n---\n\n### (?P<head>[^\n]+)\n\n\*(?P<meta>[^\n]*)\*\n\n(?P<body>.*?)"
                         r"(?=\n\n---\n\n### |\Z)", re.S)
        for m in pat.finditer("\n" + (body or "")):
            h = _HEAD.match(m.group("head").strip())
            if not h or not _ISO.search(m.group("meta")):
                continue
            text = m.group("body").strip()
            t = _TARGET.search(text)
            logs.append(_log_dict(h["label"], h["when"], h["title"], m.group("meta"), m.group("head").strip(),
                                  text, _files_in(text), t["at"] if t else None))
    else:
        soup = BeautifulSoup(body or "", "html.parser")
        for det in soup.find_all("details"):
            summary = det.find("summary")
            meta = det.find("p")
            if summary is None or meta is None:
                continue
            heading = summary.get_text(" ", strip=True)
            h = _HEAD.match(heading)
            if not h or not _ISO.search(meta.get_text()):
                continue
            content = det.find("div") or det
            t = _TARGET.search(content.get_text())
            logs.append(_log_dict(h["label"], h["when"], h["title"], meta.get_text(" ", strip=True), heading,
                                  _html_text(content), _files_in(str(content)), t["at"] if t else None))
    by_at = {lg["at"]: lg for lg in logs}
    for lg in logs:
        if lg["corrects"] in by_at:
            by_at[lg["corrects"]]["corrected_by"].append(lg["at"])
    return logs


def find_log(logs: list[dict[str, Any]], ref: str) -> dict[str, Any]:
    """Pick one log by its at (2026-12-07T14:03:00+09:00) or its minute (2026-12-07 14:03)."""
    ref = str(ref).strip()
    hits = [lg for lg in logs if lg["at"] == ref]
    if not hits:
        hits = [lg for lg in logs if lg["when"] == ref or lg["at"].startswith(ref)]
    if not hits:
        raise LookupError(f"No AI log at {ref} in this entry"
                          + (f" (logs: {', '.join(lg['at'] for lg in logs)})" if logs else " (it has no AI logs)"))
    if len(hits) > 1:
        raise LookupError(f"Several AI logs match {ref}: {', '.join(lg['at'] for lg in hits)}; give the full time")
    return hits[0]


def list_logs(entry) -> list[dict[str, Any]]:
    """The AI logs in an entry body, oldest first (see parse_logs)."""
    raw = entry.raw()
    return parse_logs(raw.get("body") or "", markdown=_is_markdown(raw))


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
    corrects: str | None = None,
    allowed_dirs: Iterable[str | Path] | None = None,
) -> dict[str, Any]:
    """Append a log to the end of an entry body (entry: elab.experiments.entry(id) or elab.items.entry(id)).

    Local files referenced by the Markdown and the files in attachments are uploaded first under
    time-stamped names. With dry_run=True nothing is uploaded or written; the result has the HTML to be
    appended and the planned uploads. record (ChangeRecord / reason) adds a comment to the entry.
    corrects (the at of an earlier log, see list_logs) appends a correction of that log; earlier logs
    are never changed.
    allowed_dirs limits which files the Markdown itself can attach (see build_log): give it when the text
    was not written by you, e.g. a conversation.
    """
    attachments = list(attachments)
    allowed_dirs = None if allowed_dirs is None else list(allowed_dirs)
    raw = entry.raw()
    as_md = _is_markdown(raw)
    before = raw.get("body") or ""
    existing = parse_logs(before, markdown=as_md)
    target = find_log(existing, corrects) if corrects else None
    # 時刻（秒まで）がログの ID なので、同じ秒に書いたログとは 1 秒ずらす
    at = (at or dt.datetime.now().astimezone()).replace(microsecond=0)
    taken = {lg["at"] for lg in existing}
    while at.isoformat(timespec="seconds") in taken:
        at += dt.timedelta(seconds=1)
    kw = dict(title=title, attachments=attachments, base_dir=base_dir, label=label, author=author,
              max_height=max_height, collapsed=collapsed, at=at, corrects=target, allowed_dirs=allowed_dirs)
    block = build_log(markdown, **kw)
    label = CORRECTION_LABEL if target is not None and label == DEFAULT_LABEL else label
    done = {"corrects": target["at"]} if target is not None else {}
    if dry_run:
        return {"dry_run": True, **block.to_dict(), "body_format": "markdown" if as_md else "html",
                "body_length_before": len(before), **done,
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
        if target is not None:
            rec.extra.setdefault("訂正の対象", f"{target['heading']}（{target['at']}）")
        if block.uploads:
            rec.extra.setdefault("添付", ", ".join(block.uploads.values()))
        entry.comments.add(rec.format())
    return {"appended": True, **block.to_dict(), "body_format": "markdown" if as_md else "html",
            "files": urls, "recorded": rec is not None, **done}
