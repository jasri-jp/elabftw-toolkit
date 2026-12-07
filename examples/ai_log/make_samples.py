"""Write made-up conversations to try elabftw-log with (no real session or export needed).

    python make_samples.py     -> sample_claude_code.jsonl / sample_conversations.json

Then, for example:
    elabftw-log claude-code sample_claude_code.jsonl --preview out/cc.html
    elabftw-log claude-ai sample_conversations.json --list
    elabftw-log claude-ai sample_conversations.json --conversation XANES --preview out/ai.html

They follow the shape of a Claude Code session file and of a claude.ai export (conversations.json).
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
print("wrote sample_claude_code.jsonl / sample_conversations.json")
