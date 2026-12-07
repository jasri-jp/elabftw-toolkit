"""Append the two example logs to a real experiment, to check how eLabFTW shows them.

    python make_plot.py                                  # once: the example plot and data
    python live.py TEAM EXPERIMENT_ID                    # dry run: shows what would be appended
    python live.py TEAM EXPERIMENT_ID --write            # appends the logs and a correction, uploads the files

Connection settings come from .env (ELABFTW_HOST_URL, ELABFTW_API_KEY), as for elabftw_toolkit.client().
Use a test experiment: the logs and files stay in its history.
"""
import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

import elabftw_toolkit

here = Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("team")
ap.add_argument("experiment_id", type=int)
ap.add_argument("--write", action="store_true", help="really append (default: dry run)")
args = ap.parse_args()

load_dotenv()
elab = elabftw_toolkit.client(args.team)
entry = elab.experiments.entry(args.experiment_id)

for md_file, title, attachments in [
    ("log_design.md", "AI ログを実験ノートに残す仕組みの検討", []),
    ("log_xanes.md", "Fe K-edge: 価数と E0 のずれ", ["make_plot.py"]),
]:
    md = (here / md_file).read_text(encoding="utf-8")
    out = entry.append_log(md, title=title, attachments=attachments, base_dir=here,
                           dry_run=not args.write, record=None if not args.write else "append_log の表示確認")
    out.pop("append", None)
    print(json.dumps(out, ensure_ascii=False, indent=2))

if not args.write:
    print("dry run: nothing was written. Add --write to append.")
else:
    # 訂正: いま足した Fe K-edge のログを指して、新しいまとまりとして足す（前のログはそのまま）
    md = (here / "log_correction.md").read_text(encoding="utf-8")
    out = entry.append_log(md, title="FeO の E0", corrects=out["at"], record="append_log の訂正の表示確認")
    print(json.dumps({k: out[k] for k in ("at", "corrects")}, ensure_ascii=False))
    print("AI logs in the entry:")
    for lg in entry.list_logs():
        print(f"  {lg['at']}  {lg['label']}  {lg['title']}  corrected_by={lg['corrected_by']}")
