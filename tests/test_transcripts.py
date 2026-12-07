"""elabftw-log: reading Claude Code sessions, claude.ai exports and Markdown (made-up samples)."""
import base64
import json

import pytest
from bs4 import BeautifulSoup
from conftest import make_entry

from elabftw_toolkit import transcripts as tx

PNG = b"\x89PNG\r\n\x1a\n fake"
B64 = base64.b64encode(PNG).decode()


def _cc_records():
    """A short Claude Code session: a question, a tool call with a screenshot, an answer with a table."""
    return [
        {"type": "ai-title", "aiTitle": "XANES の解析", "sessionId": "s"},
        {"type": "user", "timestamp": "2026-12-07T05:00:00Z", "isMeta": True,
         "message": {"content": "<local-command-caveat>無視</local-command-caveat>"}},
        {"type": "user", "timestamp": "2026-12-07T05:00:01Z",
         "message": {"content": "FeO の E0 を求めて<system-reminder>内部の注意</system-reminder>"}},
        {"type": "assistant", "timestamp": "2026-12-07T05:00:05Z",
         "message": {"content": [{"type": "thinking", "thinking": "考え中"},
                                 {"type": "tool_use", "id": "t1", "name": "Bash",
                                  "input": {"command": "python fit.py", "description": "Fit the edge"}}]}},
        {"type": "user", "timestamp": "2026-12-07T05:00:09Z",
         "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": [
             {"type": "text", "text": "E0 = 7118.4"},
             {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": B64}}]}]}},
        {"type": "assistant", "timestamp": "2026-12-07T05:00:12Z",
         "message": {"content": [{"type": "text", "text": "## 結果\n\n| 試料 | E0 |\n|---|---|\n| FeO | 7118.4 |"}]}},
        {"type": "attachment", "timestamp": "2026-12-07T05:01:00Z",
         "attachment": {"type": "queued_command", "prompt": "Fe2O3 も", "humanTurn": True,
                        "timestamp": "2026-12-07T05:01:00Z"}},
        {"type": "attachment", "timestamp": "2026-12-07T05:01:01Z",
         "attachment": {"type": "total_tokens_reminder"}},
        {"type": "assistant", "timestamp": "2026-12-07T05:01:05Z", "isSidechain": True,
         "message": {"content": [{"type": "text", "text": "サブエージェントの話"}]}},
        {"type": "user", "timestamp": "2026-12-07T05:02:00Z", "isCompactSummary": True,
         "message": {"content": "これまでの要約"}},
        {"type": "custom-title", "customTitle": "Fe の価数", "sessionId": "s"},
    ]


@pytest.fixture
def session(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    p = d / "abc12345-0000.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in _cc_records()) + "\nnot json\n",
                 encoding="utf-8")
    return p


def test_read_claude_code_keeps_the_conversation_and_drops_the_noise(session):
    tr = tx.read_claude_code(session)
    assert tr.title == "Fe の価数"                      # custom-title wins over ai-title
    assert [m.role for m in tr.messages] == ["user", "assistant", "user"]
    q, a, follow = tr.messages
    assert [p.text for p in q.parts] == ["FeO の E0 を求めて"]
    assert [p.kind for p in a.parts] == ["tool", "image", "text"]
    assert a.parts[0].name == "Bash" and a.parts[0].text == "Fit the edge" and a.parts[0].tool_result == "E0 = 7118.4"
    assert a.parts[1].data == PNG
    assert follow.parts[0].text == "Fe2O3 も"
    text = json.dumps([p.text for m in tr.messages for p in m.parts], ensure_ascii=False)
    for noise in ("考え中", "内部の注意", "無視", "サブエージェント", "これまでの要約"):
        assert noise not in text
    assert "サブエージェントの話" in [p.text for m in tx.read_claude_code(session, include_sidechains=True).messages
                                for p in m.parts]


def test_to_markdown_saves_images_and_demotes_headings(session, tmp_path):
    tr = tx.read_claude_code(session)
    md = tx.to_markdown(tr, tmp_path / "img")
    assert (tmp_path / "img" / "img-001.png").read_bytes() == PNG
    assert "#### ユーザー · 2026-12-07" in md and "#### Claude · " in md
    assert "##### 結果" in md and "\n## 結果" not in md
    assert "*使ったツール: Bash（Fit the edge）*" in md and "![図 1](img-001.png)" in md
    full = tx.to_markdown(tr, tmp_path / "img2", tools="full")
    assert '"command": "python fit.py"' in full and "E0 = 7118.4" in full
    assert "使ったツール" not in tx.to_markdown(tr, tmp_path / "img3", tools="none")


def test_filter_last_and_since(session):
    tr = tx.read_claude_code(session)
    assert [m.parts[0].text for m in tx.filter_messages(tr, last=1).messages] == ["Fe2O3 も"]
    since = tr.messages[2].at
    assert len(tx.filter_messages(tr, since=since).messages) == 1


def test_sessions_and_find(session):
    rows = tx.claude_code_sessions(session.parent)
    assert rows[0]["id"] == "abc12345-0000" and rows[0]["title"] == "Fe の価数"
    assert tx.find_claude_code_session("latest", session.parent) == session
    assert tx.find_claude_code_session("abc1", session.parent) == session
    with pytest.raises(LookupError):
        tx.find_claude_code_session("zzz", session.parent)
    assert tx.claude_code_project_dir("C:/Data/My Work").name == "C--Data-My-Work"


@pytest.fixture
def export(tmp_path):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
    convs = [
        {"uuid": "aaaa-1", "name": "XANES の相談", "created_at": "2026-12-06T01:00:00Z",
         "updated_at": "2026-12-06T02:00:00Z", "chat_messages": [
             {"sender": "human", "created_at": "2026-12-06T01:00:00Z", "text": "E0 の決め方は？",
              "content": [{"type": "text", "text": "E0 の決め方は？"}],
              "attachments": [{"file_name": "spectrum.csv", "extracted_content": "e,mu"}], "files": []},
             {"sender": "assistant", "created_at": "2026-12-06T01:00:30Z", "text": "",
              "content": [{"type": "text", "text": "1 次微分の最大です。"},
                          {"type": "tool_use", "name": "artifacts",
                           "input": {"type": "image/svg+xml", "title": "図", "content": svg}},
                          {"type": "tool_use", "name": "artifacts",
                           "input": {"type": "application/vnd.ant.code", "language": "python",
                                     "title": "fit.py", "content": "print(1)"}}]},
         ]},
        {"uuid": "bbbb-2", "name": "別の話", "created_at": "2026-12-05T01:00:00Z", "updated_at": "2026-12-05T01:00:00Z",
         "chat_messages": [{"sender": "human", "text": "古い形（content なし）", "created_at": "2026-12-05T01:00:00Z"}]},
    ]
    p = tmp_path / "conversations.json"
    p.write_text(json.dumps(convs, ensure_ascii=False), encoding="utf-8")
    return p


def test_claude_ai_export(export, tmp_path):
    assert [c["name"] for c in tx.list_claude_ai(export)] == ["XANES の相談", "別の話"]
    tr = tx.read_claude_ai(export, "XANES")
    assert tr.title == "XANES の相談"
    md = tx.to_markdown(tr, tmp_path / "img")
    assert "（添付: spectrum.csv）" in md and "1 次微分の最大です。" in md
    assert (tmp_path / "img" / "img-001.svg").read_text(encoding="utf-8").startswith("<svg")
    assert "```python\nprint(1)\n```" in md
    assert "古い形" in tx.to_markdown(tx.read_claude_ai(export, "bbbb"), tmp_path / "i2")
    with pytest.raises(LookupError):
        tx.read_claude_ai(export, "存在しない")


def test_cli_preview_writes_a_page_without_a_server(session, tmp_path, capsys):
    out = tmp_path / "pv" / "p.html"
    assert tx.main(["claude-code", "latest", "--project", str(session.parent), "--preview", str(out)]) == 0
    soup = BeautifulSoup(out.read_text(encoding="utf-8"), "html.parser")
    assert "Claude Code: Fe の価数" in soup.find("summary").get_text()
    img = soup.find("img")["src"]
    assert (out.parent / img).read_bytes() == PNG


def test_cli_summary_puts_the_summary_in_the_body_and_attaches_the_conversation(session, tmp_path):
    summary = tmp_path / "summary.md"
    summary.write_text("## まとめ\n\nFeO の E0 は 7118.4 eV", encoding="utf-8")
    out = tmp_path / "pv" / "p.html"
    tx.main(["claude-code", str(session), "--summary", str(summary), "--preview", str(out)])
    html = out.read_text(encoding="utf-8")
    assert "まとめ" in html and "会話に出てきた図" in html and "使ったツール" not in html
    conv_file = next(out.parent.glob("*_conversation.md"))
    conv = conv_file.read_text(encoding="utf-8")
    assert "FeO の E0 を求めて" in conv and "[図 1: img-001.png]" in conv
    links = [a["href"] for a in BeautifulSoup(html, "html.parser").find_all("a")]
    assert conv_file.name in links                       # 全文へのリンクが残る


def test_cli_appends_to_an_entry(fake, session, tmp_path, monkeypatch, capsys):
    elab, eln = fake
    eln.add("experiments", make_entry(42, "測定", "XAFS"))
    import elabftw_toolkit

    monkeypatch.setattr(elabftw_toolkit, "client", lambda team: elab)
    monkeypatch.setenv("ELABFTW_TEAM", "team")
    md = tmp_path / "chat.md"
    md.write_text("コピーした会話\n\n| a | b |\n|---|---|\n| 1 | 2 |", encoding="utf-8")
    assert tx.main(["markdown", str(md), "--experiment", "42", "--dry-run"]) == 0
    assert eln.writes == []
    assert tx.main(["markdown", str(md), "--experiment", "42", "--reason", "相談の記録"]) == 0
    assert [w[0] for w in eln.writes] == ["patch", "comment"]
    assert "AIログ" in eln.entries[("experiments", 42)]["body"] and "chat" in eln.entries[("experiments", 42)]["body"]
    assert tx.main(["claude-code", str(session), "--experiment", "42", "--corrects", "1999-01-01 00:00"]) == 1


def test_cli_needs_a_target(session):
    with pytest.raises(SystemExit):
        tx.main(["claude-code", str(session)])
