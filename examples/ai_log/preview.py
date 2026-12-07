"""Preview how AI logs look when appended to an entry body, without an eLabFTW server.

    python make_plot.py                 # once: the demo plot and data
    python preview.py [out_dir]         # -> out_dir/preview.html (default: ./out)

The page shows an existing body followed by the two demo logs and a correction of the second,
as append_log would add them.
Uploaded files are stood in for by copies next to preview.html. eLabFTW cleans the body HTML
(HTMLPurifier) and adds its own styles, so check the result on a real server as well (live.py).
"""
import datetime as dt
import shutil
import sys
from pathlib import Path

from elabftw_toolkit.logbook import build_log, find_log, parse_logs

here = Path(__file__).parent
out = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "out"
out.mkdir(parents=True, exist_ok=True)

tz = dt.datetime.now().astimezone().tzinfo
logs = [
    ("log_design.md", "AI ログを実験ノートに残す仕組みの検討", [], dt.datetime(2026, 12, 7, 10, 12, tzinfo=tz)),
    ("log_xanes.md", "Fe K-edge: 価数と E0 のずれ", ["make_plot.py"], dt.datetime(2026, 12, 7, 14, 3, tzinfo=tz)),
]

blocks = []
for md_file, title, attachments, at in logs:
    md = (here / md_file).read_text(encoding="utf-8")
    plan = build_log(md, title=title, attachments=attachments, base_dir=here, at=at, author="松本")
    urls = {}
    for src, name in plan.uploads.items():
        shutil.copyfile(src, out / name)
        urls[name] = name
    blocks.append(build_log(md, title=title, attachments=attachments, base_dir=here, at=at,
                            author="松本", urls=urls).html)

# 訂正: 14:03 のログを指して、新しいまとまりとして足す（前のログはそのまま）
target = find_log(parse_logs("".join(blocks)), "2026-12-07 14:03")
blocks.append(build_log((here / "log_correction.md").read_text(encoding="utf-8"), title="FeO の E0",
                        at=dt.datetime(2026, 12, 7, 16, 40, tzinfo=tz), author="松本", corrects=target).html)

print("logs in the page:")
for lg in parse_logs("".join(blocks)):
    print(f"  {lg['at']}  {lg['label']}  {lg['title']}  corrected_by={lg['corrected_by']}")

page = f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><title>AI log preview</title>
<style>
body {{ font-family: "Segoe UI", "Noto Sans JP", sans-serif; margin: 0; background: #eef0f3; }}
.eln {{ max-width: 900px; margin: 24px auto; background: #fff; padding: 20px 28px;
        border-radius: 6px; box-shadow: 0 1px 4px rgba(0,0,0,.15); }}
.eln h1 {{ font-size: 1.3em; margin: 0 0 12px; }}
.note {{ font-size: 85%; color: #888; }}
</style></head>
<body><div class="eln">
<h1>実験 #42 Fe 酸化物の XANES（プレビュー）</h1>
<p class="note">eLabFTW の本文を模したページです。下の「既存の本文」のあとに AI ログが 2 つと、その訂正が 1 つ追記されています。</p>
<div class="body">
<h2>試料</h2><p>Fe foil、FeO、Fe2O3（いずれも BN で希釈したペレット）。</p>
<h2>測定条件</h2><p>透過法、Si(111)、7.0–7.4 keV。</p>
{"".join(blocks)}
</div></div></body></html>
"""
(out / "preview.html").write_text(page, encoding="utf-8")
print(out / "preview.html")
