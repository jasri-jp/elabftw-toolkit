"""Bring conversations held elsewhere into a notebook entry (the ``elabftw-log`` command).

Many sources, one result: each is turned into Markdown (text, tables, code, images) and appended
with logbook.append_log, so it looks the same as a log written through MCP and list_logs / corrections
work on it too.

    elabftw-log markdown   log.md        --experiment 101   # any AI: copy, save or pipe (-) the Markdown
    elabftw-log claude-code latest       --experiment 101   # a Claude Code session (~/.claude/projects)
    elabftw-log claude-ai  conversations.json --conversation "XANES" --experiment 101   # claude.ai export
    elabftw-log codex      latest        --experiment 101   # a Codex session (~/.codex/sessions)
    elabftw-log gemini     latest        --experiment 101   # a Gemini CLI session (~/.gemini/tmp/*/chats)
    elabftw-log json       chat.json     --experiment 101   # role/content JSON(L), a ChatGPT export, ...

Common options: --summary FILE puts that summary in the body and attaches the whole conversation as
a .md file; --dry-run shows what would be appended; --preview out.html writes a local page instead.

None of these session files and exports is a documented format; the readers take what they know and
skip the rest (tool calls are shortened, the AI's thinking and system notices are left out).
"""
from __future__ import annotations

import base64
import datetime as dt
import io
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
    "Message", "Part", "Transcript", "claude_code_sessions", "codex_sessions", "gemini_sessions",
    "list_claude_ai", "list_conversations", "read_chat_json", "read_claude_ai", "read_claude_code",
    "read_codex", "read_gemini", "to_markdown",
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
    call_id: str = ""            # to match a tool's result to its call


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
    assistant: str = ASSISTANT_LABEL   # the AI's name in the speaker headings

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
    if isinstance(value, (int, float)):   # epoch seconds (or milliseconds)
        try:
            return dt.datetime.fromtimestamp(value / 1000 if value > 1e11 else value).astimezone()
        except (OverflowError, OSError, ValueError):
            return None
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone() if t.tzinfo else t


_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/gif": "gif",
        "image/webp": "webp", "image/svg+xml": "svg"}


def _b64_image(data: Any, mime: Any) -> Part | None:
    if not data or not isinstance(data, str):
        return None
    try:
        raw = base64.b64decode(data)
    except ValueError:
        return None
    return Part("image", data=raw, ext=_EXT.get(str(mime), "png"))


def _image(block: dict) -> Part | None:
    src = block.get("source") or {}
    if src.get("type") != "base64":
        return None
    return _b64_image(src.get("data"), src.get("media_type"))


def _data_uri_image(url: Any) -> Part | None:
    if isinstance(url, dict):
        url = url.get("url")
    m = re.match(r"data:([\w/+.-]+);base64,(.*)", url or "", re.S) if isinstance(url, str) else None
    return _b64_image(m.group(2), m.group(1)) if m else None


def _first_line(text: Any, width: int = 80) -> str:
    line = next((s.strip() for s in str(text or "").splitlines() if s.strip()), "")
    return line if len(line) <= width else line[:width - 1] + "…"


def _first_user(tr: Transcript) -> str:
    for m in tr.messages:
        if m.role == "user":
            for p in m.parts:
                if p.kind == "text" and p.text.strip():
                    return _first_line(p.text, 40)
    return ""


def _choose(items: list[dict], ref: str, id_key: str, name_key: str, what: str) -> dict:
    """One item by the start of its id or a part of its name (LookupError if none or several)."""
    ref = (ref or "").strip()
    hits = [c for c in items if ref and str(c.get(id_key, "")).startswith(ref)]
    if not hits:
        hits = [c for c in items if ref.lower() in str(c.get(name_key) or "").lower()]
    if len(hits) != 1:
        names = ", ".join(f"{c.get(name_key)!r} ({str(c.get(id_key))[:8]})" for c in hits[:10])
        raise LookupError(f"{'No' if not hits else 'Several'} {what} match {ref!r}" + (f": {names}" if hits else ""))
    return hits[0]


def _load_json_or_lines(path: str | os.PathLike) -> Any:
    """A JSON document, or the objects of a JSON Lines file (also .zst-compressed)."""
    p = Path(path)
    raw = p.read_bytes()
    if p.suffix == ".zst":
        raw = _unzstd(raw)
    text = raw.decode("utf-8-sig")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(r, dict):
                rows.append(r)
    if not rows:
        raise LookupError(f"{p.name}: JSON でも JSON Lines でもない")
    return rows


def _unzstd(raw: bytes) -> bytes:
    try:
        from compression import zstd  # Python 3.14+
        return zstd.decompress(raw)
    except ImportError:
        pass
    try:
        import zstandard
    except ImportError as ex:
        raise LookupError("圧縮された記録（.zst）を読むには zstandard が要る: pip install zstandard") from ex
    return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)).read()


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


def _basename(path: str) -> str:
    """The file name of a path written for Windows or POSIX (whichever OS reads it)."""
    return re.split(r"[\\/]", path.strip().rstrip("\\/"))[-1]


def _tool_summary(name: str, inp: Any) -> str:
    if isinstance(inp, dict):
        for key in ("description", "file_path", "path", "pattern", "url", "query", "command", "prompt",
                    "skill", "action", "title"):
            v = inp.get(key)
            if isinstance(v, str) and v.strip():
                if key in ("file_path", "path"):
                    return _basename(v)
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
    cwd = str(cwd or os.getcwd())
    if not re.match(r"^[A-Za-z]:[\\/]", cwd):   # a Windows path stays as it is on any OS
        cwd = str(Path(cwd).resolve())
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


# ── session files kept in folders (Codex, Gemini CLI) ────────────────────────

def _session_rows(paths: Iterable[Path], titles: dict[str, str], id_of) -> list[dict[str, Any]]:
    out = []
    for p in paths:
        st = p.stat()
        sid = id_of(p)
        out.append({"id": sid, "title": titles.get(sid, ""), "path": str(p), "size": st.st_size,
                    "modified": dt.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")})
    return sorted(out, key=lambda s: s["modified"], reverse=True)


def _find_session(ref: str, sessions: list[dict[str, Any]], where: str) -> Path:
    """A session file from a path, "latest", or the start of a session id."""
    p = Path(ref)
    if p.is_file():
        return p
    if not sessions:
        raise FileNotFoundError(f"No sessions in {where}")
    if ref == "latest":
        return Path(sessions[0]["path"])
    hits = [s for s in sessions if s["id"].startswith(ref)]
    if len(hits) != 1:
        raise LookupError(f"{'No' if not hits else 'Several'} sessions start with {ref!r} in {where}")
    return Path(hits[0]["path"])


# ── Codex (~/.codex/sessions/YYYY/MM/DD/rollout-...-<id>.jsonl[.zst]) ─────────

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# 利用者の発言として記録されるが、アプリが足した前置き（環境・指示・権限など）
_CODEX_NOISE = re.compile(
    r"^\s*(<(environment_context|user_instructions|permissions instructions|app-context|collaboration_mode|"
    r"apps_instructions|user_shell_command|turn_aborted|skill)>|# AGENTS\.md instructions)")
_SKILL_LINK = re.compile(r"\[\$([\w.:-]+)\]\([^)]*\)")


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def _codex_id(path: Path) -> str:
    found = _UUID.findall(path.name)
    return found[-1] if found else path.name.split(".")[0]


def _codex_titles(home: Path) -> dict[str, str]:
    titles: dict[str, str] = {}
    index = home / "session_index.jsonl"
    if index.is_file():
        for line in index.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(r, dict) and r.get("id") and r.get("thread_name"):
                titles[r["id"]] = r["thread_name"]
    return titles


def codex_sessions(home: str | os.PathLike | None = None) -> list[dict[str, Any]]:
    """Codex sessions, newest first: id, title, modified, size, path."""
    home = Path(home) if home else codex_home()
    paths = [p for sub in ("sessions", "archived_sessions") for pat in ("rollout-*.jsonl", "rollout-*.jsonl.zst")
             for p in (home / sub).rglob(pat)]
    return _session_rows(paths, _codex_titles(home), _codex_id)


def _codex_content(content: Any) -> list[Part]:
    if isinstance(content, str):
        return [Part("text", content)]
    parts = []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t in ("input_text", "output_text", "text"):
            parts.append(Part("text", b.get("text") or ""))
        elif t in ("input_image", "image"):
            img = _data_uri_image(b.get("image_url"))
            if img:
                parts.append(img)
    return parts


def _codex_tool(p: dict) -> Part:
    kind = str(p.get("type") or "tool")
    name = p.get("name") or kind.removesuffix("_call")
    raw = p.get("arguments") if "arguments" in p else p.get("input", p.get("action"))
    inp = raw
    if isinstance(raw, str):
        try:
            inp = json.loads(raw)
        except json.JSONDecodeError:
            inp = raw
    summary = ""
    if isinstance(inp, dict):
        cmd = inp.get("command") or inp.get("cmd")
        if isinstance(cmd, list):   # ["bash", "-lc", "..."] → the script
            cmd = cmd[-1] if len(cmd) >= 3 and cmd[1] in ("-lc", "-c", "-Command") else " ".join(map(str, cmd))
            inp = {**inp, "command": cmd}
        summary = _tool_summary(name, inp)
    elif isinstance(inp, str):     # apply_patch など: 触ったファイルの名前
        files = re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", inp, re.M)
        summary = "、".join(_basename(f) for f in files[:3]) if files else _first_line(inp)
    return Part("tool", summary, name=name, tool_input=inp, call_id=str(p.get("call_id") or p.get("id") or ""))


def _codex_output(out: Any) -> tuple[str, list[Part]]:
    if isinstance(out, str):
        try:
            j = json.loads(out)
        except json.JSONDecodeError:
            return out, []
        if isinstance(j, dict) and isinstance(j.get("output"), str):   # 古い形: {"output": ..., "metadata": ...}
            return j["output"], []
        return out, []
    parts = _codex_content(out if isinstance(out, list) else [])
    return ("\n".join(p.text for p in parts if p.kind == "text"),
            [p for p in parts if p.kind == "image"])


def _codex_user_text(text: str) -> str:
    return "" if _CODEX_NOISE.match(text or "") else _SKILL_LINK.sub(r"$\1", text or "")


def read_codex(path: str | os.PathLike, *, tool_images: bool = True, home: str | os.PathLike | None = None) -> Transcript:
    """Read a Codex session file (rollout-*.jsonl, or .jsonl.zst as the Codex app writes them)."""
    path = Path(path)
    rows = _load_json_or_lines(path)
    rows = rows if isinstance(rows, list) else [rows]
    tr = Transcript(title="", source=f"Codex {_codex_id(path)[:8]}", assistant="Codex")
    tools: dict[str, Part] = {}
    events: list[tuple[str, dt.datetime | None, str]] = []
    have_items = False
    for r in rows:
        if not isinstance(r, dict):
            continue
        p = r["payload"] if isinstance(r.get("payload"), dict) else r
        kind, pt = r.get("type"), p.get("type")
        at = _ts(r.get("timestamp") or p.get("timestamp"))
        if kind == "event_msg":
            if pt in ("user_message", "agent_message"):
                events.append((pt, at, str(p.get("message") or "")))
            continue
        if kind in ("session_meta", "turn_context", "compacted"):
            continue
        if pt == "message":
            role = p.get("role")
            if role not in ("user", "assistant"):
                continue
            have_items = True
            parts = _codex_content(p.get("content"))
            if role == "user":
                parts = [Part("text", _codex_user_text(q.text)) if q.kind == "text" else q for q in parts]
            tr.add(role, at, parts)
        elif pt in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            text, images = _codex_output(p.get("output"))
            part = tools.get(str(p.get("call_id") or ""))
            if part is not None:
                part.tool_result = text
            if images and tool_images:
                tr.add("assistant", at, images)
        elif isinstance(pt, str) and pt.endswith("_call"):
            part = _codex_tool(p)
            tools[part.call_id] = part
            tr.add("assistant", at, [part])
    if not have_items:   # 記録に応答の項目がない形では、画面に出たやりとり（event_msg）を使う
        for pt, at, msg in events:
            if pt == "user_message":
                tr.add("user", at, [Part("text", _codex_user_text(msg))])
            else:
                tr.add("assistant", at, [Part("text", msg)])
    tr.title = _codex_titles(Path(home) if home else codex_home()).get(_codex_id(path)) or _first_user(tr) or path.name
    return tr


# ── Gemini CLI (~/.gemini/tmp/<project>/chats/session-*.json) ────────────────

_GEMINI_FILES = "--- Content from referenced files ---"


def gemini_home() -> Path:
    return Path(os.environ.get("GEMINI_CLI_HOME") or Path.home()) / ".gemini"


def gemini_sessions(home: str | os.PathLike | None = None) -> list[dict[str, Any]]:
    """Gemini CLI sessions (all projects), newest first: id, title, modified, size, path."""
    home = Path(home) if home else gemini_home()
    paths = [p for pat in ("*.json", "*.jsonl") for p in (home / "tmp").glob(f"*/chats/{pat}")]
    def sid(p: Path) -> str:
        return p.stem.removeprefix("session-")

    titles = {}
    for p in paths:
        try:
            titles[sid(p)] = read_gemini(p).title
        except (LookupError, ValueError, OSError):
            titles[sid(p)] = ""
    return _session_rows(paths, titles, sid)


def _gemini_parts(content: Any) -> list[Part]:
    """Text and images of a Gemini content (a string, a Part or a list of Parts)."""
    if isinstance(content, str):
        return [Part("text", content)]
    if isinstance(content, dict):
        content = [content]
    parts = []
    for b in content or []:
        if isinstance(b, str):
            parts.append(Part("text", b))
        elif isinstance(b, dict) and not b.get("thought"):
            if isinstance(b.get("text"), str):
                parts.append(Part("text", b["text"]))
            elif isinstance(b.get("inlineData"), dict):
                img = _b64_image(b["inlineData"].get("data"), b["inlineData"].get("mimeType"))
                if img:
                    parts.append(img)
    return parts


def _response_text(resp: Any) -> str:
    if isinstance(resp, dict) and isinstance(resp.get("output"), str):
        return resp["output"]
    if isinstance(resp, str):
        return resp
    return json.dumps(resp, ensure_ascii=False) if resp not in (None, {}) else ""


def _gemini_result(result: Any) -> str:
    texts = []
    for r in result if isinstance(result, list) else [result]:
        if isinstance(r, dict) and isinstance(r.get("functionResponse"), dict):
            texts.append(_response_text(r["functionResponse"].get("response")))
        elif isinstance(r, dict) and isinstance(r.get("text"), str):
            texts.append(r["text"])
        elif isinstance(r, str):
            texts.append(r)
    return "\n".join(t for t in texts if t)


def _gemini_records(records: list, tr: Transcript) -> None:
    for m in records:
        if not isinstance(m, dict):
            continue
        at = _ts(m.get("timestamp"))
        t = m.get("type")
        if t == "user":
            parts = _gemini_parts(m.get("content"))
            for p in parts:
                if p.kind == "text" and _GEMINI_FILES in p.text:
                    p.text = p.text.split(_GEMINI_FILES)[0].rstrip() + "\n\n（参照したファイルの中身は省略）"
            tr.add("user", at, parts)
        elif t in ("gemini", "model", "assistant"):
            parts = _gemini_parts(m.get("content"))
            for c in m.get("toolCalls") or []:
                if not isinstance(c, dict):
                    continue
                name = c.get("name") or "tool"
                args = c.get("args") or {}
                result = _gemini_result(c.get("result"))
                if not result and isinstance(c.get("resultDisplay"), str):
                    result = c["resultDisplay"]
                parts.append(Part("tool", c.get("description") or _tool_summary(name, args),
                                  name=c.get("displayName") or name, tool_input=args, tool_result=result))
            tr.add("assistant", at, parts)


def read_gemini(path: str | os.PathLike) -> Transcript:
    """Read a Gemini CLI session (chats/session-*.json) or a /chat save checkpoint (checkpoint-*.json)."""
    path = Path(path)
    data = _load_json_or_lines(path)
    tr = Transcript(title="", source=f"Gemini {path.stem.removeprefix('session-')}", assistant="Gemini")
    if isinstance(data, dict):
        _gemini_records(data.get("messages") or [], tr)
        tr.title = str(data.get("summary") or data.get("title") or "")
    elif data and isinstance(data[0], dict) and "parts" in data[0]:   # checkpoint: [{"role", "parts"}]
        _generic_messages(data, tr)
    else:   # JSON Lines: one record per line
        _gemini_records(data, tr)
    tr.title = tr.title or _first_user(tr) or path.stem
    return tr


# ── JSON in general: role/content messages, a ChatGPT export, ... ────────────

_ROLE = {"user": "user", "human": "user", "assistant": "assistant", "model": "assistant", "gemini": "assistant",
         "ai": "assistant", "bot": "assistant"}
_TOOL_ROLES = {"tool", "function", "tool_result", "ipython"}
_THINKING = {"think", "thinking", "reasoning", "redacted_thinking"}


def _args(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _generic_blocks(content: Any) -> tuple[list[Part], list[tuple[str, str]], list[Part]]:
    """(parts, tool results as (call id, text), images returned by tools) of one message's content."""
    if content is None:
        return [], [], []
    if isinstance(content, str):
        return [Part("text", content)], [], []
    if isinstance(content, dict):
        content = [content]
    parts: list[Part] = []
    results: list[tuple[str, str]] = []
    images: list[Part] = []
    for b in content if isinstance(content, list) else []:
        if isinstance(b, str):
            parts.append(Part("text", b))
            continue
        if not isinstance(b, dict) or b.get("thought") is True:
            continue
        t = b.get("type")
        if t in _THINKING:
            continue
        if t in ("text", "input_text", "output_text") or (t is None and isinstance(b.get("text"), str)):
            parts.append(Part("text", b.get("text") or ""))
        elif t in ("image_url", "input_image", "image"):
            img = _image(b) or _data_uri_image(b.get("image_url") or b.get("url"))
            if img:
                parts.append(img)
        elif isinstance(b.get("inlineData"), dict):
            img = _b64_image(b["inlineData"].get("data"), b["inlineData"].get("mimeType"))
            if img:
                parts.append(img)
        elif t == "tool_use":
            name = b.get("name") or "tool"
            parts.append(Part("tool", _tool_summary(name, b.get("input")), name=_short_tool_name(name),
                              tool_input=b.get("input"), call_id=str(b.get("id") or "")))
        elif t == "tool_result":
            text, imgs = _result_text(b.get("content"))
            results.append((str(b.get("tool_use_id") or ""), text))
            images.extend(imgs)
        elif isinstance(b.get("functionCall"), dict):
            fc = b["functionCall"]
            name = fc.get("name") or "tool"
            args = fc.get("args") or {}
            parts.append(Part("tool", _tool_summary(name, args), name=name, tool_input=args,
                              call_id=str(fc.get("id") or name)))
        elif isinstance(b.get("functionResponse"), dict):
            fr = b["functionResponse"]
            results.append((str(fr.get("id") or fr.get("name") or ""), _response_text(fr.get("response"))))
    return parts, results, images


def _generic_messages(messages: list, tr: Transcript) -> None:
    """Messages with a role (user / assistant / model / tool ...) and content (or Gemini parts)."""
    tools: dict[str, Part] = {}
    pending: list[Part] = []

    def give(cid: str, text: str) -> None:
        part = tools.get(cid) or next((p for p in pending if not p.tool_result), None)
        if part is not None:
            part.tool_result = text
            if part in pending:
                pending.remove(part)

    for m in messages:
        if not isinstance(m, dict):
            continue
        role = m.get("role") or m.get("sender") or (m.get("author") or {}).get("role") or m.get("type")
        role = str(role or "").lower()
        at = _ts(m.get("timestamp") or m.get("created_at") or m.get("create_time") or m.get("time"))
        content = m["content"] if "content" in m else m.get("parts", m.get("text"))
        if role in _TOOL_ROLES:
            if isinstance(content, str):
                text, imgs = content, []
            else:
                text, imgs = _result_text(content)
            give(str(m.get("tool_call_id") or m.get("name") or ""), text)
            if imgs:
                tr.add("assistant", at, imgs)
            continue
        who = _ROLE.get(role)
        if who is None:
            continue
        parts, results, images = _generic_blocks(content)
        for tc in m.get("tool_calls") or []:
            if isinstance(tc, dict):
                fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                name = fn.get("name") or "tool"
                args = _args(fn.get("arguments", fn.get("args")))
                parts.append(Part("tool", _tool_summary(name, args), name=name, tool_input=args,
                                  call_id=str(tc.get("id") or "")))
        for cid, text in results:
            give(cid, text)
        for p in parts:
            if p.kind == "tool":
                tools[p.call_id or p.name] = p
                pending.append(p)
        if images:
            tr.add("assistant", at, images)
        tr.add(who, at, parts)


def _chatgpt_conversation(conv: dict) -> Transcript:
    """One conversation of a ChatGPT export (conversations.json; messages in a tree under "mapping")."""
    mapping = conv.get("mapping") or {}
    chain, node, seen = [], conv.get("current_node"), set()
    while node in mapping and node not in seen:
        seen.add(node)
        chain.append(mapping[node])
        node = mapping[node].get("parent")
    chain.reverse()
    if not chain:
        chain = sorted(mapping.values(), key=lambda n: (n.get("message") or {}).get("create_time") or 0)
    tr = Transcript(title=conv.get("title") or "", source=f"ChatGPT {str(conv.get('id') or '')[:8]}",
                    assistant="ChatGPT")
    for n in chain:
        m = n.get("message") or {}
        role = (m.get("author") or {}).get("role")
        if role not in ("user", "assistant") or (m.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
            continue
        c = m.get("content") or {}
        ct = c.get("content_type")
        parts = []
        if ct in ("text", "multimodal_text"):
            for x in c.get("parts") or []:
                if isinstance(x, str):
                    parts.append(Part("text", x))
                elif isinstance(x, dict) and "image" in str(x.get("content_type", "")):
                    parts.append(Part("text", "（画像。書き出しには入っていない）"))
        elif ct == "code":
            parts.append(Part("tool", _first_line(c.get("text")), name="code", tool_input=c.get("text")))
        tr.add(role, _ts(m.get("create_time")), parts)
    tr.title = tr.title or _first_user(tr)
    return tr


def _json_kind(data: Any) -> str:
    items = data if isinstance(data, list) else [data]
    first = next((x for x in items if isinstance(x, dict)), {})
    if "mapping" in first:
        return "chatgpt"
    if "chat_messages" in first:
        return "claude-ai"
    if any(isinstance(x, dict) and (x.get("type") == "session_meta" or isinstance(x.get("payload"), dict))
           for x in items[:20]):
        return "codex"
    if isinstance(data, dict) and isinstance(data.get("messages"), list) and any(
            isinstance(x, dict) and x.get("type") in ("user", "gemini") and "role" not in x for x in data["messages"]):
        return "gemini"
    return "messages"


def list_conversations(path: str | os.PathLike) -> list[dict[str, Any]]:
    """Conversations in an export with several (ChatGPT, claude.ai), newest first: id, name, updated, messages."""
    data = _load_json_or_lines(path)
    kind = _json_kind(data)
    if kind == "claude-ai":
        return [{"id": c["uuid"], "name": c["name"], "updated": str(c["updated_at"] or c["created_at"]),
                 "messages": c["messages"]} for c in list_claude_ai(path)]
    if kind != "chatgpt":
        return []
    convs = data if isinstance(data, list) else [data]
    def iso(value: Any) -> str:
        t = _ts(value)
        return t.isoformat(timespec="seconds") if t else ""

    out = [{"id": str(c.get("id") or c.get("conversation_id") or ""), "name": c.get("title") or "",
            "updated": iso(c.get("update_time") or c.get("create_time")),
            "messages": sum(1 for n in (c.get("mapping") or {}).values() if n.get("message"))}
           for c in convs if isinstance(c, dict)]
    return sorted(out, key=lambda c: str(c["updated"]), reverse=True)


def read_chat_json(path: str | os.PathLike, *, conversation: str | None = None,
                   assistant: str | None = None) -> Transcript:
    """Read a conversation kept as JSON / JSON Lines, whichever of the shapes below it has.

    - messages with role and content (OpenAI style, also many CLI tools' logs; "tool" messages are
      matched to the calls), or a {"messages": [...]} wrapper
    - Gemini contents ({"role": "user"/"model", "parts": [...]}) and Anthropic content blocks
    - a ChatGPT export (conversations.json; pick one with conversation=)
    - a claude.ai export, a Codex session, a Gemini CLI session (handed to their own readers)
    """
    path = Path(path)
    data = _load_json_or_lines(path)
    kind = _json_kind(data)
    if kind == "claude-ai":
        if not conversation:
            raise LookupError("会話がいくつもある書き出し: --conversation で選ぶ（--list で一覧）")
        tr = read_claude_ai(path, conversation)
    elif kind == "codex":
        tr = read_codex(path)
    elif kind == "gemini":
        tr = read_gemini(path)
    elif kind == "chatgpt":
        convs = [c for c in (data if isinstance(data, list) else [data]) if isinstance(c, dict)]
        if len(convs) > 1 or conversation:
            for c in convs:
                c.setdefault("id", c.get("conversation_id") or "")
            if not conversation:
                raise LookupError("会話がいくつもある書き出し: --conversation で選ぶ（--list で一覧）")
            convs = [_choose(convs, conversation, "id", "title", "conversations")]
        tr = _chatgpt_conversation(convs[0])
    else:
        msgs = data.get("messages") if isinstance(data, dict) else data
        if not isinstance(msgs, list):
            raise LookupError(f"{path.name}: 会話（role と content の並び）が見つからない")
        tr = Transcript(title=str(data.get("title") or "") if isinstance(data, dict) else "",
                        source=f"JSON {path.name}", assistant="AI")
        _generic_messages(msgs, tr)
        tr.title = tr.title or _first_user(tr) or path.stem
    if assistant:
        tr.assistant = assistant
    if not tr.messages:
        raise LookupError(f"{path.name}: 読める発言がない（形が違うのかもしれない）")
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


def _md_escape(text: str) -> str:
    """Plain text inside Markdown (Windows paths keep their backslashes, * and _ stay as they are)."""
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text)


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
    return Transcript(tr.title, tr.source, msgs, assistant=tr.assistant)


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
        label = USER_LABEL if m.role == "user" else (tr.assistant or ASSISTANT_LABEL)
        out.append(f"#### {label}" + (f" · {when}" if when else ""))
        run: list[Part] = []

        def flush():
            if not run:
                return
            if tools == "brief":
                items = [_md_escape(p.name + (f"（{p.text}）" if p.text else "")) for p in run[:6]]
                more = f" ほか {len(run) - 6} 件" if len(run) > 6 else ""
                out.append("*使ったツール: " + "、".join(items) + more + "*")
            elif tools == "full":
                for p in run:
                    out.append(f"**ツール: {_md_escape(p.name)}**" + (f" — {_md_escape(p.text)}" if p.text else ""))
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


def _build_markdown(args, work: Path) -> tuple[str, str, Path, list[Path], list[str]]:
    """(markdown for the body, default title, base_dir, folders it may attach from, references left out).

    A conversation often links to files on this computer that were only talked about (settings, keys), so its
    links are not attached: only the images saved in work are. --attach-from adds folders.
    """
    from .logbook import _refused

    allowed = [Path(d) for d in args.attach_from]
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
        return text, title, base, [base, *allowed], []

    if args.source == "claude-code":
        path = find_claude_code_session(args.session, args.project or claude_code_project_dir())
        tr = read_claude_code(path, include_sidechains=args.sidechains, tool_images=not args.no_tool_images)
        title = f"Claude Code: {tr.title}"
    elif args.source == "claude-ai":
        tr = read_claude_ai(args.export, args.conversation or "")
        title = f"claude.ai: {tr.title}"
    elif args.source == "codex":
        home = Path(args.home) if args.home else codex_home()
        path = _find_session(args.session, codex_sessions(home), str(home / "sessions"))
        tr = read_codex(path, tool_images=not args.no_tool_images, home=home)
        title = f"Codex: {tr.title}"
    elif args.source == "gemini":
        home = Path(args.home) if args.home else gemini_home()
        path = _find_session(args.session, gemini_sessions(home), str(home / "tmp"))
        tr = read_gemini(path)
        title = f"Gemini: {tr.title}"
    else:
        tr = read_chat_json(args.file, conversation=args.conversation)
        title = f"{args.assistant or tr.assistant}: {tr.title}"
    if args.assistant:
        tr.assistant = args.assistant
    tr = filter_messages(tr, since=_parse_since(args.since), last=args.last)
    if not tr.messages:
        raise LookupError("No messages left to import (check --since / --last)")
    names: list[str] = []
    full = to_markdown(tr, work, tools=args.tools, image_names=names)
    if not args.summary:
        return full, title, work, [work, *allowed], []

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
    allowed.append(summary_path.parent)
    skipped: list[str] = []
    for ref in re.findall(r"\]\(([^)\s]+)\)", summary):
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]+:", ref):
            continue
        if _refused(ref, summary_path.parent, allowed):
            skipped.append(ref)
            continue
        src, dst = summary_path.parent / ref, work / ref
        # ../ などで work の外になるものは写さない
        if src.is_file() and work.resolve() in dst.resolve().parents and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    return body, title, work, [work, *allowed], skipped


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
        p.add_argument("--attach-from", nargs="*", default=[], metavar="DIR",
                       help="会話や Markdown の中のリンク・図のうち、このフォルダの中のファイルも添付する")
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
        p.add_argument("--assistant", metavar="NAME", help="AI の発言の見出しに出す名前（既定: 読み元から。例 Kimi）")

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

    x = sub.add_parser("codex", help="Codex のセッションの記録（~/.codex/sessions）")
    x.add_argument("session", nargs="?", default="latest", help="セッション: latest（既定）、ID の頭、ファイルのパス")
    x.add_argument("--home", help="Codex のフォルダ（既定: 環境変数 CODEX_HOME か ~/.codex）")
    x.add_argument("--list", action="store_true", help="セッションの一覧を出す")
    x.add_argument("--no-tool-images", action="store_true", help="ツールが返した画像（スクリーンショットなど）を入れない")
    conv(x)
    common(x)

    g = sub.add_parser("gemini", help="Gemini CLI のセッションの記録（~/.gemini/tmp/*/chats）")
    g.add_argument("session", nargs="?", default="latest", help="セッション: latest（既定）、ID の頭、ファイルのパス")
    g.add_argument("--home", help="Gemini CLI のフォルダ（既定: ~/.gemini）")
    g.add_argument("--list", action="store_true", help="セッションの一覧を出す")
    conv(g)
    common(g)

    j = sub.add_parser("json", help="JSON / JSON Lines の会話（role と content の並び、ChatGPT の書き出しなど）")
    j.add_argument("file", help="JSON / JSON Lines のファイル")
    j.add_argument("--conversation", help="会話がいくつもある書き出しで: id の頭、または題の一部")
    j.add_argument("--list", action="store_true", help="書き出しの中の会話の一覧を出す")
    conv(j)
    common(j)

    args = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")

    if getattr(args, "list", False):
        try:
            if args.source in ("claude-code", "codex", "gemini"):
                if args.source == "claude-code":
                    rows = claude_code_sessions(args.project or claude_code_project_dir())
                elif args.source == "codex":
                    rows = codex_sessions(args.home)
                else:
                    rows = gemini_sessions(args.home)
                for r in rows:
                    print(f"{r['id'][:8]}  {r['modified']}  {r['size'] // 1024:>7} KB  {r['title']}")
            elif args.source == "claude-ai":
                for r in list_claude_ai(args.export):
                    print(f"{r['uuid'][:8]}  {str(r['updated_at'])[:19]}  {r['messages']:>4} 件  {r['name']}")
            else:
                rows = list_conversations(args.file)
                if not rows:
                    print("会話は 1 つだけの形（--conversation は要らない）")
                for r in rows:
                    print(f"{r['id'][:8]}  {str(r['updated'])[:19]}  {r['messages']:>4} 件  {r['name']}")
        except (LookupError, FileNotFoundError, json.JSONDecodeError) as ex:
            print(f"{prog}: {ex}", file=sys.stderr)
            return 1
        return 0
    if args.source == "claude-ai" and not args.conversation:
        ap.error("--conversation で会話を選ぶ（--list で一覧）")
    if not (args.experiment or args.item or args.preview):
        ap.error("--experiment / --item で追記先を、または --preview で書き出し先を指定する")

    for d in args.attach_from:
        if not Path(d).is_dir():
            ap.error(f"--attach-from のフォルダが無い: {d}")

    from .logbook import append_log, build_log

    author = args.author or os.environ.get("ELABFTW_LOG_AUTHOR") or os.environ.get("ELABFTW_MCP_USER") or ""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        try:
            md, default_title, base, allowed, skipped = _build_markdown(args, work)
        except (LookupError, FileNotFoundError, json.JSONDecodeError) as ex:
            print(f"{prog}: {ex}", file=sys.stderr)
            return 1
        title = args.title if args.title is not None else default_title
        attachments = [str(Path(p).resolve()) for p in args.attach]
        plan = build_log(md, title=title, attachments=attachments, base_dir=base, author=author,
                         collapsed=args.collapsed, allowed_dirs=allowed)
        skipped += [r for r in plan.skipped if r not in skipped]
        if skipped:
            print(f"{prog}: 文中のリンクのうち、次の {len(skipped)} 件は添付しません"
                  "（要るものは --attach か --attach-from で指定する）:", file=sys.stderr)
            for r in skipped:
                print(f"  {r}", file=sys.stderr)

        if args.preview:
            out = Path(args.preview)
            out.parent.mkdir(parents=True, exist_ok=True)
            urls = {}
            for src, name in plan.uploads.items():
                shutil.copyfile(src, out.parent / name)
                urls[name] = name
            block = build_log(md, title=title, attachments=attachments, base_dir=base, author=author,
                              collapsed=args.collapsed, urls=urls, at=plan.at, allowed_dirs=allowed)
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
                             record=record, comment=f"via {prog}", allowed_dirs=allowed)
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
