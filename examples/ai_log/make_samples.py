"""Write made-up conversations to try elabftw-log with (no real session or export needed).

    python make_samples.py     -> sample_claude_code.jsonl / sample_conversations.json / sample_codex.jsonl
                                  sample_gemini.json / sample_chat.jsonl / sample_chatgpt.json

Then, for example:
    elabftw-log claude-code sample_claude_code.jsonl --preview out/cc.html
    elabftw-log claude-ai sample_conversations.json --list
    elabftw-log claude-ai sample_conversations.json --conversation XANES --preview out/ai.html
    elabftw-log codex sample_codex.jsonl --preview out/codex.html
    elabftw-log gemini sample_gemini.json --preview out/gemini.html
    elabftw-log json sample_chat.jsonl --assistant Kimi --preview out/chat.html
    elabftw-log json sample_chatgpt.json --preview out/chatgpt.html

They follow the shape of each tool's session file or export, as far as it is known (none is documented).
"""
import base64
import json
from pathlib import Path

here = Path(__file__).parent
png = base64.b64encode((here / "fe_k_xanes.png").read_bytes()).decode()
svg = (here / "fe_k_xanes.svg").read_text(encoding="utf-8")
table = ("| 試料 | E0 (eV) | Fe foil からのずれ (eV) |\n|---|--:|--:|\n"
         "| Fe foil | 7112.0 | 0.0 |\n| FeO | 7118.4 | +6.4 |\n| Fe2O3 | 7122.6 | +10.6 |")

session = [
    {"type": "ai-title", "aiTitle": "Fe K-edge の E0 を求める", "sessionId": "sample"},
    {"type": "user", "timestamp": "2026-12-07T05:00:00Z",
     "message": {"content": "3 試料の XANES を規格化して、E0 を表にして。プロットも見せて"}},
    {"type": "assistant", "timestamp": "2026-12-07T05:00:04Z",
     "message": {"content": [{"type": "text", "text": "規格化して、1 次微分の最大を E0 とします。"},
                             {"type": "tool_use", "id": "t1", "name": "Bash",
                              "input": {"command": "python normalize.py *.dat", "description": "Normalize and find E0"}}]}},
    {"type": "user", "timestamp": "2026-12-07T05:00:10Z",
     "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": [
         {"type": "text", "text": "Fe foil 7112.0\nFeO 7118.4\nFe2O3 7122.6"},
         {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": png}}]}]}},
    {"type": "assistant", "timestamp": "2026-12-07T05:00:15Z",
     "message": {"content": [{"type": "text", "text": "## 結果\n\n" + table +
                              "\n\n価数が 1 上がると、E0 はおよそ 4〜6 eV 高エネルギー側にずれます。"}]}},
    {"type": "user", "timestamp": "2026-12-07T05:02:00Z", "message": {"content": "ありがとう。混合価数の試料は次回"}},
]
(here / "sample_claude_code.jsonl").write_text(
    "\n".join(json.dumps(r, ensure_ascii=False) for r in session) + "\n", encoding="utf-8")

conversations = [{
    "uuid": "5a3f0c2e-0000-4000-8000-000000000001", "name": "XANES の E0 の決め方",
    "created_at": "2026-12-06T01:00:00Z", "updated_at": "2026-12-06T01:05:00Z",
    "chat_messages": [
        {"sender": "human", "created_at": "2026-12-06T01:00:00Z", "text": "",
         "content": [{"type": "text", "text": "XANES の E0 はどう決めるのがよい？"}],
         "attachments": [{"file_name": "fe_k_xanes.csv", "extracted_content": "energy_eV,..."}], "files": []},
        {"sender": "assistant", "created_at": "2026-12-06T01:00:20Z", "text": "",
         "content": [{"type": "text", "text": "よく使うのは次の 3 つです。\n\n| 決め方 | 長所 | 短所 |\n|---|---|---|\n"
                      "| 1 次微分の最大 | 簡単 | プリエッジの山を拾うことがある |\n"
                      "| 規格化後の 0.5 の位置 | ノイズに強い | 規格化に左右される |\n"
                      "| 参照試料に合わせる | 比べやすい | 参照が要る |"},
                     {"type": "tool_use", "name": "artifacts",
                      "input": {"type": "image/svg+xml", "title": "Fe K-edge XANES", "content": svg}}]},
    ]}]
(here / "sample_conversations.json").write_text(json.dumps(conversations, ensure_ascii=False, indent=1),
                                                encoding="utf-8")

# Codex（~/.codex/sessions/.../rollout-*.jsonl と同じ形）
def codex(t, kind, payload):
    return {"timestamp": t, "type": kind, "payload": payload}


codex_rows = [
    codex("2026-12-07T06:00:00Z", "session_meta", {"id": "0190aaaa-0000-7000-8000-000000000002", "cwd": "C:\\work\\xanes"}),
    codex("2026-12-07T06:00:00Z", "response_item", {"type": "message", "role": "developer",
                                                    "content": [{"type": "input_text", "text": "<permissions instructions>..."}]}),
    codex("2026-12-07T06:00:00Z", "response_item", {"type": "message", "role": "user",
                                                    "content": [{"type": "input_text", "text": "<environment_context>...</environment_context>"}]}),
    codex("2026-12-07T06:00:01Z", "response_item", {"type": "message", "role": "user",
                                                    "content": [{"type": "input_text", "text": "fe_k_xanes.csv の E0 を表にして"}]}),
    codex("2026-12-07T06:00:01Z", "event_msg", {"type": "user_message", "message": "fe_k_xanes.csv の E0 を表にして"}),
    codex("2026-12-07T06:00:03Z", "response_item", {"type": "reasoning", "summary": [], "content": None}),
    codex("2026-12-07T06:00:04Z", "response_item", {"type": "function_call", "name": "shell_command", "call_id": "c1",
                                                    "arguments": json.dumps({"command": "python e0.py fe_k_xanes.csv"})}),
    codex("2026-12-07T06:00:06Z", "response_item", {"type": "function_call_output", "call_id": "c1",
                                                    "output": "Fe foil 7112.0\nFeO 7118.4\nFe2O3 7122.6"}),
    codex("2026-12-07T06:00:08Z", "response_item", {"type": "message", "role": "assistant", "phase": "final_answer",
                                                    "content": [{"type": "output_text", "text": "## E0\n\n" + table}]}),
]
(here / "sample_codex.jsonl").write_text(
    "\n".join(json.dumps(r, ensure_ascii=False) for r in codex_rows) + "\n", encoding="utf-8")

# Gemini CLI（~/.gemini/tmp/<project>/chats/session-*.json と同じ形）
gemini = {
    "sessionId": "8c1d0000-0000-4000-8000-000000000003", "projectHash": "0" * 64,
    "startTime": "2026-12-07T07:00:00Z", "lastUpdated": "2026-12-07T07:00:30Z",
    "messages": [
        {"id": "m1", "timestamp": "2026-12-07T07:00:00Z", "type": "user",
         "content": [{"text": "プロットを作って、Fe2O3 のプリエッジを見せて"}]},
        {"id": "m2", "timestamp": "2026-12-07T07:00:10Z", "type": "gemini", "content": "プロットを作ります。",
         "thoughts": [{"subject": "計画", "description": "matplotlib で描く", "timestamp": "2026-12-07T07:00:05Z"}],
         "toolCalls": [{"id": "tc1", "name": "run_shell_command", "args": {"command": "python make_plot.py"},
                        "status": "success", "displayName": "Shell", "description": "python make_plot.py",
                        "result": [{"functionResponse": {"id": "tc1", "name": "run_shell_command",
                                                         "response": {"output": "wrote fe_k_xanes.png"}}}]}]},
        {"id": "m3", "timestamp": "2026-12-07T07:00:30Z", "type": "gemini",
         "content": "fe_k_xanes.png に書きました。Fe2O3 は 7114 eV 付近に小さなプリエッジがあります。"},
    ]}
(here / "sample_gemini.json").write_text(json.dumps(gemini, ensure_ascii=False, indent=1), encoding="utf-8")

# role と content の並び（OpenAI 形式。Kimi など多くのツールのログもこの形に近い）
chat = [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Fe の価数と E0 の関係を一言で"},
    {"role": "assistant", "content": [{"type": "think", "think": "..."},
                                      {"type": "text", "text": "価数が 1 上がると E0 はおよそ 4〜6 eV 上がります。"}]},
    {"role": "user", "content": [{"type": "text", "text": "このプロットも説明して"},
                                 {"type": "image_url", "image_url": {"url": "data:image/png;base64," + png}}]},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "k1", "type": "function",
                                                        "function": {"name": "read_csv", "arguments": "{\"path\": \"fe_k_xanes.csv\"}"}}]},
    {"role": "tool", "tool_call_id": "k1", "content": "energy_eV,Fe foil,FeO,Fe2O3 ..."},
    {"role": "assistant", "content": "3 本の吸収端が、価数の順に右へずれています。"},
]
(here / "sample_chat.jsonl").write_text(
    "\n".join(json.dumps(r, ensure_ascii=False) for r in chat) + "\n", encoding="utf-8")

# ChatGPT の書き出し（conversations.json。発言は mapping の木）
def node(nid, parent, role, text, t):
    return nid, {"id": nid, "parent": parent, "children": [],
                 "message": {"author": {"role": role}, "create_time": t,
                             "content": {"content_type": "text", "parts": [text]}}}


nodes = dict([node("n0", None, "system", "", 1796360400),
              node("n1", "n0", "user", "XANES の規格化の手順を箇条書きで", 1796360401),
              node("n2", "n1", "assistant", "1. プリエッジを直線で引く\n2. ポストエッジを多項式で引く\n3. 段差を 1 にそろえる",
                   1796360410)])
chatgpt = [{"id": "6f00cafe-0000-4000-8000-000000000004", "title": "XANES の規格化", "create_time": 1796360400,
            "update_time": 1796360410, "current_node": "n2", "mapping": nodes}]
(here / "sample_chatgpt.json").write_text(json.dumps(chatgpt, ensure_ascii=False, indent=1), encoding="utf-8")

print("wrote sample_claude_code.jsonl / sample_conversations.json / sample_codex.jsonl / sample_gemini.json"
      " / sample_chat.jsonl / sample_chatgpt.json")
