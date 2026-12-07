"""Bring conversations held elsewhere into a notebook entry (the ``elabftw-log`` command).

Three sources, one result: each is turned into Markdown (text, tables, code, images) and appended
with logbook.append_log, so it looks the same as a log written through MCP and list_logs / corrections
work on it too.

    elabftw-log markdown   log.md        --experiment 101   # any chat: copy, save or pipe (-) the Markdown
    elabftw-log claude-code latest       --experiment 101   # a Claude Code session (~/.claude/projects)
    elabftw-log claude-ai  conversations.json --conversation "XANES" --experiment 101   # claude.ai export

Common options: --summary FILE puts that summary in the body and attaches the whole conversation as
a .md file; --dry-run shows what would be appended; --preview out.html writes a local page instead.

The Claude Code session files and the claude.ai export are not documented formats; the readers take
what they know and skip the rest (tool calls are shortened, Claude's thinking and system notices are left out).
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "Message", "Part", "Transcript", "claude_code_sessions", "list_claude_ai", "read_claude_ai",
    "read_claude_code", "to_markdown",
]

USER_LABEL = "ユーザー"
ASSISTANT_LABEL = "Claude"


@dataclass
class Part:
    kind: str                    # text / image / tool
    text: str = ""               # text, or a short summary of a tool call
    name: str = ""               # tool name
    data: bytes | None = None    # image bytes
    ext: str = "png"
    tool_input: Any = None
    tool_result: str = ""


@dataclass
class Message:
    role: str                    # user / assistant
    at: dt.datetime | None
    parts: list[Part] = field(default_factory=list)


@dataclass
class Transcript:
    title: str
    source: str
    messages: list[Message] = field(default_factory=list)

    @property
    def started_at(self) -> dt.datetime | None:
        return next((m.at for m in self.messages if m.at), None)

    def add(self, role: str, at: dt.datetime | None, parts: Iterable[Part]) -> None:
        parts = [p for p in parts if p.kind != "text" or p.text.strip()]
        if not parts:
            return
        if self.messages and self.messages[-1].role == role:
            self.messages[-1].parts.extend(parts)
        else:
            self.messages.append(Message(role, at, list(parts)))


def _ts(value: Any) -> dt.datetime | None:
    if not value:
        return None
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone() if t.tzinfo else t


_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/gif": "gif",
        "image/webp": "webp", "image/svg+xml": "svg"}


def _image(block: dict) -> Part | None:
    src = block.get("source") or {}
    if src.get("type") != "base64" or not src.get("data"):
        return None
    try:
        data = base64.b64decode(src["data"])
    except ValueError:
        return None
    return Part("image", data=data, ext=_EXT.get(str(src.get("media_type")), "png"))


# ── Claude Code ──────────────────────────────────────────────────────────────

_NOISE_TAGS = ("system-reminder", "task-notification", "local-command-caveat", "local-command-stdout",
               "local-command-stderr", "command-name", "command-message", "command-args",
               "side-sessions-event", "ci-monitor-event", "user-prompt-submit-hook")
_REMINDER = re.compile(r"<(system-reminder|user-prompt-submit-hook)>.*?</\1>", re.S)


def _clean(text: str) -> str:
    """A user's words without the notices the app adds (system reminders, command echoes, ...)."""
    text = _REMINDER.sub("", text or "").strip()
    m = re.match(r"<([a-zA-Z_-]+)>", text)
    if m and m.group(1) in _NOISE_TAGS:
        return ""
    return text


def _tool_summary(name: str, inp: Any) -> str:
    if isinstance(inp, dict):
        for key in ("description", "file_path", "path", "pattern", "url", "query", "command", "prompt",
                    "skill", "action", "title"):
            v = inp.get(key)
            if isinstance(v, str) and v.strip():
                if key in ("file_path", "path"):
                    return Path(v.strip()).name
                line = v.strip().splitlines()[0]
                return line if len(line) <= 80 else line[:79] + "…"
    return ""


def _short_tool_name(name: str) -> str:
    return name.split("__")[-1] if name.startswith("mcp__") else name


def _result_text(content: Any) -> tuple[str, list[Part]]:
    if isinstance(content, str):
        return content, []
    texts, images = [], []
    for b in content or []:
        if isinstance(b, dict) and b.get("type") == "text":
            texts.append(b.get("text") or "")
        elif isinstance(b, dict) and b.get("type") == "image":
            img = _image(b)
            if img:
                images.append(img)
    return "\n".join(texts), images


def read_claude_code(path: str | os.PathLike, *, include_sidechains: bool = False,
                     tool_images: bool = True) -> Transcript:
    """Read a Claude Code session file (~/.claude/projects/<project>/<session>.jsonl)."""
    path = Path(path)
    tr = Transcript(title="", source=f"Claude Code {path.stem}")
    custom = ai = ""
    tools: dict[str, Part] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = r.get("type")
            if t == "custom-title":
                custom = r.get("customTitle") or custom
                continue
            if t == "ai-title":
                ai = r.get("aiTitle") or ai
                continue
            if r.get("isSidechain") and not include_sidechains:
                continue
            at = _ts(r.get("timestamp"))
            if t == "user":
                if r.get("isMeta") or r.get("isCompactSummary"):
                    continue
                content = (r.get("message") or {}).get("content")
                if isinstance(content, str):
                    tr.add("user", at, [Part("text", _clean(content))])
                    continue
                for b in content or []:
                    bt = b.get("type")
                    if bt == "text":
                        tr.add("user", at, [Part("text", _clean(b.get("text") or ""))])
                    elif bt == "image":
                        img = _image(b)
                        if img:
                            tr.add("user", at, [img])
                    elif bt == "tool_result":
                        text, images = _result_text(b.get("content"))
                        part = tools.get(b.get("tool_use_id") or "")
                        if part is not None:
                            part.tool_result = text
                        if images and tool_images:
                            tr.add("assistant", at, images)
            elif t == "attachment":
                a = r.get("attachment") or {}
                if a.get("type") == "queued_command" and a.get("humanTurn") and not a.get("isMeta"):
                    tr.add("user", _ts(a.get("timestamp")) or at, [Part("text", _clean(a.get("prompt") or ""))])
            elif t == "assistant":
                for b in (r.get("message") or {}).get("content") or []:
                    bt = b.get("type")
                    if bt == "text":
                        tr.add("assistant", at, [Part("text", b.get("text") or "")])
                    elif bt == "tool_use":
                        name = b.get("name") or "tool"
                        part = Part("tool", _tool_summary(name, b.get("input")), name=_short_tool_name(name),
                                    tool_input=b.get("input"))
                        tools[b.get("id") or ""] = part
                        tr.add("assistant", at, [part])
    tr.title = custom or ai or path.stem
    return tr


def claude_code_project_dir(cwd: str | os.PathLike | None = None) -> Path:
    """The folder Claude Code keeps a project's sessions in (~/.claude/projects/<cwd with - for symbols>)."""
    cwd = str(Path(cwd or os.getcwd()).resolve())
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd)


def claude_code_sessions(project_dir: str | os.PathLike) -> list[dict[str, Any]]:
    """Sessions in a project folder, newest first: id, title, modified, size, path."""
    out = []
    for p in Path(project_dir).glob("*.jsonl"):
        title = ""
        with open(p, encoding="utf-8") as f:
            for line in f:
                if '"custom-title"' in line or '"ai-title"' in line:
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    title = r.get("customTitle") or r.get("aiTitle") or title
        st = p.stat()
        out.append({"id": p.stem, "title": title, "path": str(p), "size": st.st_size,
                    "modified": dt.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")})
    return sorted(out, key=lambda s: s["modified"], reverse=True)


def find_claude_code_session(ref: str, project_dir: str | os.PathLike) -> Path:
    """A session file from a path, "latest", or the start of a session id."""
    p = Path(ref)
    if p.suffix == ".jsonl" and p.is_file():
        return p
    sessions = claude_code_sessions(project_dir)
    if not sessions:
        raise FileNotFoundError(f"No Claude Code sessions in {project_dir}")
    if ref == "latest":
        return Path(sessions[0]["path"])
    hits = [s for s in sessions if s["id"].startswith(ref)]
    if len(hits) != 1:
        raise LookupError(f"{'No' if not hits else 'Several'} sessions start with {ref!r} in {project_dir}")
    return Path(hits[0]["path"])


# ── claude.ai export (Settings → Privacy → Export data → conversations.json) ─

def _load_claude_ai(path: str | os.PathLike) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("conversations") or [data]
    return [c for c in data if isinstance(c, dict)]


def list_claude_ai(path: str | os.PathLike) -> list[dict[str, Any]]:
    """Conversations in a claude.ai export, newest first: uuid, name, created_at, updated_at, messages."""
    out = [{"uuid": c.get("uuid", ""), "name": c.get("name") or "", "created_at": c.get("created_at", ""),
            "updated_at": c.get("updated_at", ""), "messages": len(c.get("chat_messages") or [])}
           for c in _load_claude_ai(path)]
    return sorted(out, key=lambda c: str(c["updated_at"] or c["created_at"]), reverse=True)


_LANG = {"application/vnd.ant.code": "", "text/html": "html", "application/vnd.ant.mermaid": "mermaid",
         "application/vnd.ant.react": "jsx", "text/markdown": "markdown"}


def _artifact(inp: dict) -> Part | None:
    content = inp.get("content")
    if not content:
        return None
    if inp.get("type") == "image/svg+xml":
        return Part("image", data=str(content).encode("utf-8"), ext="svg")
    lang = inp.get("language") or _LANG.get(str(inp.get("type")), "")
    head = f"**{inp.get('title') or 'Artifact'}**\n\n"
    if inp.get("type") == "text/markdown":
        return Part("text", head + str(content))
    return Part("text", f"{head}```{lang}\n{content}\n```")


def read_claude_ai(path: str | os.PathLike, conversation: str) -> Transcript:
    """Read one conversation of a claude.ai export, chosen by the start of its uuid or a part of its name."""
    convs = _load_claude_ai(path)
    ref = conversation.strip()
    hits = [c for c in convs if str(c.get("uuid", "")).startswith(ref)] if ref else []
    if not hits:
        hits = [c for c in convs if ref.lower() in str(c.get("name") or "").lower()]
    if len(hits) != 1:
        names = ", ".join(f"{c.get('name')!r} ({str(c.get('uuid'))[:8]})" for c in hits[:10])
        raise LookupError(f"{'No' if not hits else 'Several'} conversations match {ref!r}" + (f": {names}" if hits else ""))
    c = hits[0]
    tr = Transcript(title=c.get("name") or str(c.get("uuid", "")), source=f"claude.ai {str(c.get('uuid', ''))[:8]}")
    for m in c.get("chat_messages") or []:
        role = "user" if m.get("sender") == "human" else "assistant"
        at = _ts(m.get("created_at"))
        parts: list[Part] = []
        blocks = m.get("content") or []
        for b in blocks:
            bt = b.get("type")
            if bt == "text":
                parts.append(Part("text", b.get("text") or ""))
            elif bt == "image":
                img = _image(b)
                if img:
                    parts.append(img)
            elif bt == "tool_use":
                inp = b.get("input") or {}
                art = _artifact(inp) if b.get("name") == "artifacts" and isinstance(inp, dict) else None
                if art is not None:
                    parts.append(art)
                else:
                    name = b.get("name") or "tool"
                    parts.append(Part("tool", _tool_summary(name, inp), name=name, tool_input=inp))
            elif bt == "tool_result" and parts and parts[-1].kind == "tool":
                parts[-1].tool_result, _ = _result_text(b.get("content"))
        if not blocks and m.get("text"):
            parts.append(Part("text", m["text"]))
        for a in (m.get("attachments") or []) + (m.get("files") or []):
            name = a.get("file_name") or a.get("name")
            if name:
                parts.append(Part("text", f"（添付: {name}）"))
        tr.add(role, at, parts)
    return tr


# ── to Markdown ──────────────────────────────────────────────────────────────

def _trim(text: str, lines: int) -> str:
    rows = (text or "").rstrip().splitlines()
    return "\n".join(rows[:lines] + ([f"…（ほか {len(rows) - lines} 行）"] if len(rows) > lines else []))


def _demote(text: str) -> str:
    """Headings inside a message become the smallest heading, below the speaker headings (####)."""
    out, fence = [], None
    for line in text.splitlines():
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if m:
            mark = m.group(1)[0] * 3
            fence = None if fence == mark else (fence or mark)
        elif fence is None:
            line = re.sub(r"^#{1,6}(\s)", r"#####\1", line)
        out.append(line)
    return "\n".join(out)


def _fence(text: str, lang: str = "") -> str:
    ticks = "```"
    while ticks in text:
        ticks += "`"
    return f"{ticks}{lang}\n{text}\n{ticks}"


def filter_messages(tr: Transcript, *, since: dt.datetime | None = None, last: int | None = None) -> Transcript:
    """Keep the messages from since on, and/or from the last-th from last user message on."""
    msgs = tr.messages
    if since is not None:
        msgs = [m for m in msgs if m.at is None or m.at >= since]
    if last:
        users = [i for i, m in enumerate(msgs) if m.role == "user"]
        if len(users) > last:
            msgs = msgs[users[-last]:]
    return Transcript(tr.title, tr.source, msgs)


def to_markdown(tr: Transcript, image_dir: str | os.PathLike, *, tools: str = "brief",
                image_names: list[str] | None = None) -> str:
    """Write the conversation as Markdown; images are saved in image_dir and linked by file name.

    tools: "none" leaves tool calls out, "brief" (default) lists them in one line per run of calls,
    "full" shows each call's input and the first lines of its result.
    """
    image_dir = Path(image_dir)
    image_dir.mkdir(parents=True, exist_ok=True)
    names = image_names if image_names is not None else []
    out: list[str] = []
    last_day = None
    for m in tr.messages:
        when = ""
        if m.at:
            day = m.at.date()
            when = m.at.strftime("%H:%M") if day == last_day else m.at.strftime("%Y-%m-%d %H:%M")
            last_day = day
        label = USER_LABEL if m.role == "user" else ASSISTANT_LABEL
        out.append(f"#### {label}" + (f" · {when}" if when else ""))
        run: list[Part] = []

        def flush():
            if not run:
                return
            if tools == "brief":
                items = [p.name + (f"（{p.text}）" if p.text else "") for p in run[:6]]
                more = f" ほか {len(run) - 6} 件" if len(run) > 6 else ""
                out.append("*使ったツール: " + "、".join(items) + more + "*")
            elif tools == "full":
                for p in run:
                    out.append(f"**ツール: {p.name}**" + (f" — {p.text}" if p.text else ""))
                    if p.tool_input not in (None, {}, ""):
                        inp = json.dumps(p.tool_input, ensure_ascii=False, indent=1)
                        out.append(_fence(_trim(inp, 40), "json"))
                    if p.tool_result.strip():
                        out.append(_fence(_trim(p.tool_result, 40)))
            run.clear()

        for p in m.parts:
            if p.kind == "tool":
                if tools != "none":
                    run.append(p)
                continue
            flush()
            if p.kind == "image":
                name = f"img-{len(names) + 1:03d}.{p.ext}"
                (image_dir / name).write_bytes(p.data or b"")
                names.append(name)
                out.append(f"![図 {len(names)}]({name})")
            else:
                out.append(_demote(p.text.strip()))
        flush()
    return "\n\n".join(out) + "\n"


# ── the command ──────────────────────────────────────────────────────────────

def _parse_since(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    v = value.strip()
    if re.fullmatch(r"\d{1,2}:\d\d", v):
        h, mi = map(int, v.split(":"))
        return dt.datetime.now().astimezone().replace(hour=h, minute=mi, second=0, microsecond=0)
    t = dt.datetime.fromisoformat(v)
    return t if t.tzinfo else t.astimezone()


def _preview_page(block_html: str, out: Path, title: str) -> None:
    import html as _html

    out.write_text(
        "<!DOCTYPE html>\n<html lang=\"ja\"><head><meta charset=\"utf-8\">"
        f"<title>{_html.escape(title)}</title><style>"
        "body{font-family:'Segoe UI','Noto Sans JP',sans-serif;margin:0;background:#eef0f3}"
        ".eln{max-width:900px;margin:24px auto;background:#fff;padding:20px 28px;border-radius:6px;"
        "box-shadow:0 1px 4px rgba(0,0,0,.15)}.note{font-size:85%;color:#888}</style></head><body>"
        "<div class=\"eln\"><p class=\"note\">elabftw-log --preview: entry の本文の末尾に追記されるまとまりの見本です"
        "（添付は同じフォルダの写し）。</p>"
        f"{block_html}</div></body></html>\n", encoding="utf-8")


def _build_markdown(args, work: Path) -> tuple[str, str, Path, list[str]]:
    """(markdown for the body, default title, base_dir, extra attachments)."""
    if args.source == "markdown":
        if args.file == "-":
            text = sys.stdin.read()
            base = Path.cwd()
            title = ""
        else:
            p = Path(args.file)
            text = p.read_text(encoding="utf-8")
            base = p.parent.resolve()
            title = p.stem
        return text, title, base, []

    if args.source == "claude-code":
        path = find_claude_code_session(args.session, args.project or claude_code_project_dir())
        tr = read_claude_code(path, include_sidechains=args.sidechains, tool_images=not args.no_tool_images)
        title = f"Claude Code: {tr.title}"
    else:
        tr = read_claude_ai(args.export, args.conversation or "")
        title = f"claude.ai: {tr.title}"
    tr = filter_messages(tr, since=_parse_since(args.since), last=args.last)
    if not tr.messages:
        raise LookupError("No messages left to import (check --since / --last)")
    names: list[str] = []
    full = to_markdown(tr, work, tools=args.tools, image_names=names)
    if not args.summary:
        return full, title, work, []

    # 要約を本文に、会話の全文は .md で添付（全文の図は本文の「会話に出てきた図」に出す）
    summary_path = Path(args.summary)
    summary = summary_path.read_text(encoding="utf-8")
    transcript = work / "conversation.md"
    text_only = re.sub(r"!\[(図 \d+)\]\((img-\d+\.\w+)\)", r"[\1: \2]", full)
    transcript.write_text(f"# {title}\n\n{text_only}", encoding="utf-8")
    body = summary.rstrip() + "\n"
    if names:
        body += "\n#### 会話に出てきた図\n\n" + "\n\n".join(f"![図 {i + 1}]({n})" for i, n in enumerate(names)) + "\n"
    body += "\n会話の全文: [conversation.md](conversation.md)\n"
    # 要約が指す図などは要約のフォルダから探すので、work に写す
    for ref in re.findall(r"\]\(([^)\s]+)\)", summary):
        src = (summary_path.parent / ref)
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]+:", ref) and src.is_file() and not (work / ref).exists():
            (work / ref).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, work / ref)
    return body, title, work, []


def main(argv: list[str] | None = None, *, prog: str = "elabftw-log") -> int:
    import argparse

    ap = argparse.ArgumentParser(prog=prog, description="ほかの場所での AI との会話を eLabFTW の entry の本文に追記する")
    sub = ap.add_subparsers(dest="source", required=True)

    def common(p):
        g = p.add_mutually_exclusive_group()
        g.add_argument("--experiment", type=int, metavar="ID", help="追記する実験ノート（Experiment）の ID")
        g.add_argument("--item", type=int, metavar="ID", help="追記する Resource item の ID")
        p.add_argument("--team", default=None, help="チーム名（既定: 環境変数 ELABFTW_TEAM）")
        p.add_argument("--title", default=None, help="見出しに付ける題（既定: 会話の題）")
        p.add_argument("--summary", metavar="FILE", help="本文に載せる要約（Markdown）。会話の全文は .md で添付する")
        p.add_argument("--attach", nargs="*", default=[], metavar="FILE", help="一緒に添付するファイル")
        p.add_argument("--author", default=None, help="書いた人（既定: 環境変数 ELABFTW_LOG_AUTHOR か ELABFTW_MCP_USER）")
        p.add_argument("--collapsed", action="store_true", help="閉じた状態で追記する")
        p.add_argument("--corrects", metavar="AT", help="訂正として追記する（前のログの日時。list_logs の at）")
        p.add_argument("--reason", help="変更の記録として entry のコメントに残す理由")
        p.add_argument("--dry-run", action="store_true", help="書かずに、追記する中身の要点を出す")
        p.add_argument("--preview", metavar="HTML", help="eLabFTW に書かず、見え方をこの HTML に書き出す")

    def conv(p):
        p.add_argument("--tools", choices=["none", "brief", "full"], default="brief",
                       help="ツールの呼び出しの出し方（既定 brief: 名前と要点を 1 行に）")
        p.add_argument("--since", help="この時刻からの会話だけ（例 14:00、2026-12-07T14:00）")
        p.add_argument("--last", type=int, help="最後の N 回の質問からの会話だけ")

    m = sub.add_parser("markdown", help="Markdown のファイル（- で標準入力。チャットからコピーしたもの）")
    m.add_argument("file", help="Markdown のファイル、または -")
    common(m)

    c = sub.add_parser("claude-code", help="Claude Code のセッションの記録")
    c.add_argument("session", nargs="?", default="latest", help="セッション: latest（既定）、ID の頭、.jsonl のパス")
    c.add_argument("--project", help="セッションのフォルダ（既定: いまのフォルダの ~/.claude/projects/...）")
    c.add_argument("--list", action="store_true", help="セッションの一覧を出す")
    c.add_argument("--sidechains", action="store_true", help="サブエージェントのやりとりも入れる")
    c.add_argument("--no-tool-images", action="store_true", help="ツールが返した画像（スクリーンショットなど）を入れない")
    conv(c)
    common(c)

    a = sub.add_parser("claude-ai", help="claude.ai の書き出し（conversations.json）")
    a.add_argument("export", help="conversations.json")
    a.add_argument("--conversation", help="会話: uuid の頭、または名前の一部")
    a.add_argument("--list", action="store_true", help="会話の一覧を出す")
    conv(a)
    common(a)

    args = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")

    if getattr(args, "list", False):
        if args.source == "claude-code":
            rows = claude_code_sessions(args.project or claude_code_project_dir())
            for r in rows:
                print(f"{r['id'][:8]}  {r['modified']}  {r['size'] // 1024:>7} KB  {r['title']}")
        else:
            for r in list_claude_ai(args.export):
                print(f"{r['uuid'][:8]}  {str(r['updated_at'])[:19]}  {r['messages']:>4} 件  {r['name']}")
        return 0
    if args.source == "claude-ai" and not args.conversation:
        ap.error("--conversation で会話を選ぶ（--list で一覧）")
    if not (args.experiment or args.item or args.preview):
        ap.error("--experiment / --item で追記先を、または --preview で書き出し先を指定する")

    from .logbook import append_log, build_log

    author = args.author or os.environ.get("ELABFTW_LOG_AUTHOR") or os.environ.get("ELABFTW_MCP_USER") or ""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        try:
            md, default_title, base, _ = _build_markdown(args, work)
        except (LookupError, FileNotFoundError, json.JSONDecodeError) as ex:
            print(f"{prog}: {ex}", file=sys.stderr)
            return 1
        title = args.title if args.title is not None else default_title
        attachments = [str(Path(p).resolve()) for p in args.attach]

        if args.preview:
            out = Path(args.preview)
            out.parent.mkdir(parents=True, exist_ok=True)
            plan = build_log(md, title=title, attachments=attachments, base_dir=base, author=author,
                             collapsed=args.collapsed)
            urls = {}
            for src, name in plan.uploads.items():
                shutil.copyfile(src, out.parent / name)
                urls[name] = name
            block = build_log(md, title=title, attachments=attachments, base_dir=base, author=author,
                              collapsed=args.collapsed, urls=urls, at=plan.at)
            _preview_page(block.html, out, title)
            print(f"preview: {out}  ({len(md)} 文字、添付 {len(plan.uploads)} 件)")
            if not (args.experiment or args.item):
                return 0

        from dotenv import load_dotenv

        import elabftw_toolkit

        load_dotenv()
        team = args.team or os.environ.get("ELABFTW_TEAM")
        if not team:
            print(f"{prog}: --team か環境変数 ELABFTW_TEAM でチーム名を指定する", file=sys.stderr)
            return 1
        elab = elabftw_toolkit.client(team)
        entry = elab.experiments.entry(args.experiment) if args.experiment else elab.items.entry(args.item)
        record = None
        if args.reason:
            from .record import ChangeRecord

            record = ChangeRecord(by=author, reason=args.reason, extra={"経由": prog})
        try:
            res = append_log(entry, md, title=title, attachments=attachments, base_dir=base, author=author,
                             collapsed=args.collapsed, corrects=args.corrects, dry_run=args.dry_run,
                             record=record, comment=f"via {prog}")
        except LookupError as ex:
            print(f"{prog}: {ex}", file=sys.stderr)
            return 1
        res.pop("append", None)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if args.dry_run:
            print("dry run: 何も書いていません。--dry-run を外すと追記します。")
    return 0


def cli() -> int:
    """The ``elabftw-log`` command (pyproject.toml [project.scripts])."""
    return main()


if __name__ == "__main__":
    raise SystemExit(cli())
