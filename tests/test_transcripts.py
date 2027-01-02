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


# ── other AIs: Codex, Gemini CLI, role/content JSON, ChatGPT export ──────────

def _codex_rows():
    def r(t, kind, payload):
        return {"timestamp": t, "type": kind, "payload": payload}
    return [
        r("2026-12-07T06:00:00Z", "session_meta", {"id": "0190aaaa-0000-7000-8000-000000000002"}),
        r("2026-12-07T06:00:00Z", "response_item", {"type": "message", "role": "developer",
                                                    "content": [{"type": "input_text", "text": "<permissions instructions>x"}]}),
        r("2026-12-07T06:00:00Z", "response_item", {"type": "message", "role": "user",
                                                    "content": [{"type": "input_text", "text": "<environment_context>x</environment_context>"}]}),
        r("2026-12-07T06:00:01Z", "response_item", {"type": "message", "role": "user", "content": [
            {"type": "input_text", "text": "[$xanes](C:\\skills\\xanes\\SKILL.md) E0 を求めて"}]}),
        r("2026-12-07T06:00:01Z", "event_msg", {"type": "user_message", "message": "E0 を求めて"}),
        r("2026-12-07T06:00:02Z", "response_item", {"type": "reasoning", "summary": []}),
        r("2026-12-07T06:00:03Z", "response_item", {"type": "function_call", "name": "shell", "call_id": "c1",
                                                    "arguments": json.dumps({"command": ["bash", "-lc", "python fit.py"]})}),
        r("2026-12-07T06:00:04Z", "response_item", {"type": "function_call_output", "call_id": "c1",
                                                    "output": json.dumps({"output": "E0 = 7118.4", "metadata": {}})}),
        r("2026-12-07T06:00:05Z", "response_item", {"type": "custom_tool_call", "name": "apply_patch", "call_id": "c2",
                                                    "input": "*** Begin Patch\n*** Add File: C:\\w\\report.md\n+x\n*** End Patch"}),
        r("2026-12-07T06:00:06Z", "response_item", {"type": "function_call_output", "call_id": "c3", "output": [
            {"type": "input_text", "text": "screenshot"},
            {"type": "input_image", "image_url": "data:image/png;base64," + B64}]}),
        r("2026-12-07T06:00:07Z", "response_item", {"type": "message", "role": "assistant", "content": [
            {"type": "output_text", "text": "E0 は 7118.4 eV です。"}]}),
    ]


def test_read_codex_session(tmp_path):
    home = tmp_path / "codex"
    day = home / "sessions" / "2026" / "12" / "07"
    day.mkdir(parents=True)
    p = day / "rollout-2026-12-07T15-00-00-0190aaaa-0000-7000-8000-000000000002.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in _codex_rows()) + "\n", encoding="utf-8")
    (home / "session_index.jsonl").write_text(
        json.dumps({"id": "0190aaaa-0000-7000-8000-000000000002", "thread_name": "E0 の解析"}, ensure_ascii=False) + "\n",
        encoding="utf-8")

    tr = tx.read_codex(p, home=home)
    assert tr.title == "E0 の解析" and tr.assistant == "Codex"
    assert [m.role for m in tr.messages] == ["user", "assistant"]      # developer / environment are left out
    assert tr.messages[0].parts[0].text == "$xanes E0 を求めて"         # skill links lose their local path
    parts = tr.messages[1].parts
    tools = [p for p in parts if p.kind == "tool"]
    assert (tools[0].name, tools[0].text, tools[0].tool_result) == ("shell", "python fit.py", "E0 = 7118.4")
    assert (tools[1].name, tools[1].text) == ("apply_patch", "report.md")
    assert [p.kind for p in parts if p.kind != "tool"] == ["image", "text"]

    rows = tx.codex_sessions(home)
    assert rows[0]["id"] == "0190aaaa-0000-7000-8000-000000000002" and rows[0]["title"] == "E0 の解析"
    assert tx._find_session("latest", rows, "x") == p
    assert tx._find_session("0190", rows, "x") == p

    md = tx.to_markdown(tr, tmp_path / "img")
    assert "#### Codex" in md and "img-001.png" in md


def test_read_codex_compressed(tmp_path):
    zstandard = pytest.importorskip("zstandard")
    raw = ("\n".join(json.dumps(r, ensure_ascii=False) for r in _codex_rows()) + "\n").encode()
    p = tmp_path / "rollout-2026-12-07T15-00-00-0190aaaa-0000-7000-8000-000000000002.jsonl.zst"
    p.write_bytes(zstandard.ZstdCompressor().compress(raw))
    tr = tx.read_codex(p, home=tmp_path)
    assert tr.messages[-1].parts[-1].text == "E0 は 7118.4 eV です。"
    assert tr.title == "$xanes E0 を求めて"                              # no index: the first question


def test_read_codex_falls_back_to_the_shown_messages(tmp_path):
    p = tmp_path / "rollout-x.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"timestamp": "2026-12-07T06:00:00Z", "type": "event_msg", "payload": {"type": "user_message", "message": "やあ"}},
        {"timestamp": "2026-12-07T06:00:01Z", "type": "event_msg", "payload": {"type": "agent_message", "message": "どうも"}},
    ]), encoding="utf-8")
    tr = tx.read_codex(p, home=tmp_path)
    assert [(m.role, m.parts[0].text) for m in tr.messages] == [("user", "やあ"), ("assistant", "どうも")]


def _gemini_session():
    return {
        "sessionId": "8c1d", "projectHash": "0" * 64, "startTime": "2026-12-07T07:00:00Z",
        "messages": [
            {"id": "m1", "timestamp": "2026-12-07T07:00:00Z", "type": "user",
             "content": [{"text": "プロットを作って\n--- Content from referenced files ---\n長いファイル"}]},
            {"id": "m0", "timestamp": "2026-12-07T07:00:01Z", "type": "info", "content": ""},
            {"id": "m2", "timestamp": "2026-12-07T07:00:10Z", "type": "gemini", "content": "作ります。",
             "thoughts": [{"subject": "計画", "description": "考え中"}],
             "toolCalls": [{"id": "tc1", "name": "run_shell_command", "args": {"command": "python plot.py"},
                            "displayName": "Shell", "status": "success",
                            "result": [{"functionResponse": {"id": "tc1", "name": "run_shell_command",
                                                             "response": {"output": "wrote plot.png"}}}]}]},
            {"id": "m3", "timestamp": "2026-12-07T07:00:30Z", "type": "gemini", "content": "できました。"},
        ]}


def test_read_gemini_session(tmp_path):
    chats = tmp_path / ".gemini" / "tmp" / "myproject" / "chats"
    chats.mkdir(parents=True)
    p = chats / "session-2026-12-07T16-00-8c1d0000.json"
    p.write_text(json.dumps(_gemini_session(), ensure_ascii=False), encoding="utf-8")

    tr = tx.read_gemini(p)
    assert tr.assistant == "Gemini" and tr.title == "プロットを作って"
    assert [m.role for m in tr.messages] == ["user", "assistant"]
    assert tr.messages[0].parts[0].text.startswith("プロットを作って") and "長いファイル" not in tr.messages[0].parts[0].text
    texts = [p.text for p in tr.messages[1].parts if p.kind == "text"]
    assert texts == ["作ります。", "できました。"]                        # thoughts are left out
    tool = next(p for p in tr.messages[1].parts if p.kind == "tool")
    assert (tool.name, tool.text, tool.tool_result) == ("Shell", "python plot.py", "wrote plot.png")

    rows = tx.gemini_sessions(tmp_path / ".gemini")
    assert rows[0]["id"] == "2026-12-07T16-00-8c1d0000" and rows[0]["title"] == "プロットを作って"


def test_read_gemini_checkpoint(tmp_path):
    p = tmp_path / "checkpoint-xanes.json"
    p.write_text(json.dumps([
        {"role": "user", "parts": [{"text": "E0 は？"}]},
        {"role": "model", "parts": [{"text": "調べます"}, {"functionCall": {"name": "read_file", "args": {"path": "a.csv"}}}]},
        {"role": "user", "parts": [{"functionResponse": {"name": "read_file", "response": {"output": "7118.4"}}}]},
        {"role": "model", "parts": [{"thought": True, "text": "考え中"}, {"text": "7118.4 eV です"},
                                    {"inlineData": {"mimeType": "image/png", "data": B64}}]},
    ], ensure_ascii=False), encoding="utf-8")
    tr = tx.read_gemini(p)
    assert [m.role for m in tr.messages] == ["user", "assistant"]
    parts = tr.messages[1].parts
    assert [p.kind for p in parts] == ["text", "tool", "text", "image"]
    assert parts[1].tool_result == "7118.4" and parts[1].text == "a.csv"


def test_read_chat_json_role_and_content(tmp_path):
    p = tmp_path / "chat.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"role": "system", "content": "be nice"},
        {"role": "user", "content": "E0 は？"},
        {"role": "assistant", "content": [{"type": "think", "think": "..."}, {"type": "text", "text": "調べます"}],
         "tool_calls": [{"id": "k1", "type": "function",
                         "function": {"name": "read_csv", "arguments": "{\"path\": \"a.csv\"}"}}]},
        {"role": "tool", "tool_call_id": "k1", "content": "7118.4"},
        {"role": "assistant", "content": "7118.4 eV です"},
        {"role": "_checkpoint", "id": 1},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + B64}}]},
    ]), encoding="utf-8")
    tr = tx.read_chat_json(p, assistant="Kimi")
    assert tr.assistant == "Kimi" and tr.title == "E0 は？"
    assert [m.role for m in tr.messages] == ["user", "assistant", "user"]
    parts = tr.messages[1].parts
    assert [p.kind for p in parts] == ["text", "tool", "text"]
    assert parts[1].tool_result == "7118.4" and parts[1].text == "a.csv"
    assert tr.messages[2].parts[0].kind == "image"

    wrapped = tmp_path / "wrapped.json"
    wrapped.write_text(json.dumps({"title": "題", "messages": [{"role": "user", "content": "a"},
                                                               {"role": "assistant", "content": "b"}]}), encoding="utf-8")
    assert tx.read_chat_json(wrapped).title == "題"

    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"foo": 1}), encoding="utf-8")
    with pytest.raises(LookupError):
        tx.read_chat_json(empty)


def _chatgpt_conv(cid, title, question):
    def node(nid, parent, role, text, t, hidden=False):
        return nid, {"id": nid, "parent": parent, "children": [],
                     "message": {"author": {"role": role}, "create_time": t,
                                 "metadata": {"is_visually_hidden_from_conversation": hidden},
                                 "content": {"content_type": "text", "parts": [text]}}}
    mapping = dict([node("a", None, "system", "", 1796360400, True),
                    node("b", "a", "user", question, 1796360401),
                    node("x", "b", "assistant", "古い答え（枝分かれ）", 1796360405),
                    node("c", "b", "assistant", "新しい答え", 1796360410)])
    return {"id": cid, "title": title, "create_time": 1796360400, "update_time": 1796360410,
            "current_node": "c", "mapping": mapping}


def test_read_chatgpt_export(tmp_path):
    p = tmp_path / "conversations.json"
    p.write_text(json.dumps([_chatgpt_conv("6f00", "XANES の規格化", "手順は？"),
                             _chatgpt_conv("7a11", "別の話", "やあ")], ensure_ascii=False), encoding="utf-8")
    rows = tx.list_conversations(p)
    assert {r["name"] for r in rows} == {"XANES の規格化", "別の話"}
    with pytest.raises(LookupError):
        tx.read_chat_json(p)                                             # several: choose one
    tr = tx.read_chat_json(p, conversation="XANES")
    assert tr.assistant == "ChatGPT" and tr.title == "XANES の規格化"
    assert [(m.role, m.parts[0].text) for m in tr.messages] == [("user", "手順は？"), ("assistant", "新しい答え")]
    assert tx.read_chat_json(p, conversation="7a").title == "別の話"


def test_read_chat_json_hands_known_shapes_to_their_readers(tmp_path):
    g = tmp_path / "g.json"
    g.write_text(json.dumps(_gemini_session(), ensure_ascii=False), encoding="utf-8")
    assert tx.read_chat_json(g).assistant == "Gemini"
    c = tmp_path / "c.jsonl"
    c.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in _codex_rows()), encoding="utf-8")
    assert tx.read_chat_json(c).assistant == "Codex"


def test_tool_lines_keep_windows_paths(tmp_path):
    tr = tx.Transcript("t", "s", assistant="Codex")
    tr.add("assistant", None, [tx.Part("tool", "Get-Content C:\\Users\\me\\.agents\\a_b*.md", name="shell")])
    md = tx.to_markdown(tr, tmp_path)
    html = BeautifulSoup(__import__("elabftw_toolkit.logbook", fromlist=["x"]).markdown_to_html(md), "html.parser")
    assert "C:\\Users\\me\\.agents\\a_b*.md" in html.get_text()


def test_cli_codex_and_json_preview(tmp_path, capsys):
    p = tmp_path / "rollout-2026-12-07T15-00-00-0190aaaa-0000-7000-8000-000000000002.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in _codex_rows()), encoding="utf-8")
    out = tmp_path / "out" / "codex.html"
    assert tx.main(["codex", str(p), "--home", str(tmp_path), "--preview", str(out)]) == 0
    soup = BeautifulSoup(out.read_text(encoding="utf-8"), "html.parser")
    assert "Codex: $xanes E0 を求めて" in soup.get_text()

    q = tmp_path / "chat.json"
    q.write_text(json.dumps([{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]), encoding="utf-8")
    out2 = tmp_path / "out" / "chat.html"
    assert tx.main(["json", str(q), "--assistant", "Kimi", "--preview", str(out2)]) == 0
    text = BeautifulSoup(out2.read_text(encoding="utf-8"), "html.parser").get_text()
    assert "Kimi: a" in text and "Kimi" in text
    assert tx.main(["json", str(q), "--list"]) == 0
    assert "1 つだけ" in capsys.readouterr().out


# -- which files links in the text may attach

@pytest.fixture
def secret(tmp_path):
    d = tmp_path / "home"
    d.mkdir()
    (d / "project.env").write_text("TOKEN=made-up", encoding="utf-8")
    return d / "project.env"


def _linking_session(tmp_path, path):
    p = tmp_path / "s.jsonl"
    rows = [{"type": "user", "message": {"role": "user", "content": "設定を直して"}},
            {"type": "assistant", "message": {"content": [
                {"type": "text", "text": f"[project.env](<{path.as_posix()}>) を直しました ![図](<{path.as_posix()}>)"}]}}]
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return p


def test_cli_does_not_attach_files_a_conversation_links_to(tmp_path, secret, capsys):
    out = tmp_path / "pv" / "p.html"
    s = _linking_session(tmp_path, secret)
    assert tx.main(["claude-code", str(s), "--preview", str(out)]) == 0
    assert [p.name for p in out.parent.iterdir()] == ["p.html"]
    assert "project.env" in out.read_text(encoding="utf-8")          # 文字は残る
    assert "project.env" in capsys.readouterr().err                  # 添付しなかったことを知らせる


@pytest.mark.parametrize("option", ["--attach", "--attach-from"])
def test_cli_attaches_what_the_user_names(tmp_path, secret, option):
    out = tmp_path / "pv" / "p.html"
    s = _linking_session(tmp_path, secret)
    target = secret if option == "--attach" else secret.parent
    assert tx.main(["claude-code", str(s), "--preview", str(out), option, str(target)]) == 0
    assert len(list(out.parent.glob("*_project.env"))) == 1


def test_cli_markdown_attaches_only_from_its_own_folder(tmp_path, secret):
    d = tmp_path / "notes"
    (d / ".ssh").mkdir(parents=True)
    (d / "fig.png").write_bytes(PNG)
    (d / ".env").write_text("x", encoding="utf-8")
    (d / ".ssh" / "id").write_text("x", encoding="utf-8")
    md = d / "log.md"
    md.write_text(f"![図](fig.png) [a](../home/project.env) [b](<{secret.as_posix()}>) [c](.env) [d](.ssh/id)",
                  encoding="utf-8")
    out = tmp_path / "pv" / "p.html"
    assert tx.main(["markdown", str(md), "--preview", str(out)]) == 0
    assert sorted(p.name.split("_", 1)[-1] for p in out.parent.iterdir()) == ["fig.png", "p.html"]


def test_cli_summary_does_not_copy_files_from_outside_its_folder(tmp_path, session, secret, capsys):
    d = tmp_path / "notes"
    d.mkdir()
    (d / "fig.png").write_bytes(PNG)
    summary = d / "summary.md"
    summary.write_text("![図](fig.png) [a](../home/project.env)", encoding="utf-8")
    out = tmp_path / "pv" / "p.html"
    assert tx.main(["claude-code", str(session), "--summary", str(summary), "--preview", str(out)]) == 0
    names = [p.name for p in out.parent.iterdir()]
    assert not [n for n in names if "project.env" in n]
    assert len([n for n in names if n.endswith("_fig.png")]) == 1
    assert "../home/project.env" in capsys.readouterr().err


def test_network_paths_are_refused_without_looking_them_up(tmp_path, monkeypatch):
    from pathlib import Path

    from elabftw_toolkit import logbook

    def fail(self):
        raise AssertionError(f"looked up {self}")

    monkeypatch.setattr(Path, "is_file", fail)
    assert logbook._refused("%5C%5Cserver.invalid%5Cshare%5Cx.png", tmp_path, [tmp_path])
