# 18. Keeping AI conversations (appending text, tables and plots to a notebook entry)

When you work with Claude or another AI through MCP during an experiment, analysis steps, tables, plots and
conclusions come up as you go. They are valuable know-how, but copying them into the notebook later takes time
and rarely happens. `append_log` takes the Markdown the AI wrote (text, tables, code, images) and **appends it
to the end of the body as one block**.

## Quick start

With the MCP server registered in Claude (Claude Desktop, Claude Code; see [chapter 16](16_mcp_server.md)),
just ask in the conversation. The MCP server only reads by default, so add these two settings:

| Variable | Meaning |
| --- | --- |
| `ELABFTW_ALLOW_WRITE=1` | enable writing (without it, only the `dry_run=true` preview works) |
| `ELABFTW_UPLOAD_DIR` | the folder for plots and data. Only files in it can be attached, and relative paths are resolved from it. Without it, logs can hold text and tables only |

When Claude saves a plot, ask it to save it in that folder.


```
"Keep this analysis and its plot in experiment 101"
```

Claude then:

1. saves the plot as PNG (matplotlib, etc.);
2. writes purpose, what was done, results (tables), plots and conclusions as Markdown;
3. shows what will be appended with `append_log(..., dry_run=true)`;
4. writes it with `append_log(..., reason="...")` once you agree.

From Python:

```python
import elabftw_toolkit

elab = elabftw_toolkit.client("your-team-name")
entry = elab.experiments.entry(101)

md = open("log.md", encoding="utf-8").read()
entry.append_log(md, title="Fe K-edge: valence and E0 shift", base_dir=".",
                 attachments=["make_plot.py"], record="analysis during the beamtime")
```

## What is appended

One block is added at the end of the body; nothing already in the body changes.

- Heading: `AIログ 2026-12-07 14:03 — title` (a collapsible `<details>`; change the first word with `label=`)
- Author (`ELABFTW_MCP_USER`) and time
- The Markdown as HTML
  - tables get borders; wide tables scroll sideways inside their own box
  - code blocks scroll inside their own box (up to 320 px high)
  - `- [ ]` / `- [x]` become check boxes (☐ / ☑)
  - raw HTML in the Markdown (`<script>` etc.) stays as text
- The whole log scrolls inside a box once it is taller than 600 px (`max_height=None` for no box)
- A list of the files passed in `attachments`

## Plots and data

Links in the Markdown to **files on this computer** are uploaded, and the links are rewritten to the uploads.

| Markdown | In the body |
| --- | --- |
| `![normalized spectra](fe_k_xanes.png)` | shown as an image (click for full size) |
| `[fe_k_xanes.csv](fe_k_xanes.csv)` | link to the attached file |
| `attachments=["make_plot.py", "plot.html"]` | linked in the attachment list |

- Relative paths are resolved from `base_dir` (default: the current folder). URLs such as `http://...` stay as they are.
- Uploads get time-stamped names such as `20261207-140300_fe_k_xanes.png`, so a later log never replaces the images of an earlier one.
- eLabFTW cleans the body HTML (scripts do not run). For interactive plots (Plotly etc.), attach the HTML file with `attachments` and show a PNG in the body.
- Attach the plotting script and the data (CSV) too, so the plot can be redrawn later.

## What to keep

A record written as a notebook entry is easier to reread than a pasted transcript. The MCP server asks Claude
to write: purpose; what was done (steps, conditions, code); results (tables, plots); conclusions and next steps.
Examples are in [examples/ai_log](https://github.com/jasri-jp/elabftw-toolkit/tree/main/examples/ai_log) (`log_design.md`, `log_xanes.md`).

## Reading earlier logs

`list_logs` returns the AI logs in an entry body, oldest first: for rereading know-how, or when you ask
"compare this with the last analysis".

```
"Show me the AI logs of experiment 101 and compare the last E0 with today's"
  → list_logs(kind="experiments", entry_id=101)
```

```python
for lg in entry.list_logs():
    print(lg["at"], lg["label"], lg["title"], lg["corrected_by"])
```

| Key | Contents |
| --- | --- |
| `at` | the log's ID (`2026-12-07T14:03:00+09:00`, the time shown under its heading) |
| `label` / `title` / `author` | heading word (`AIログ` / `訂正`), title, author |
| `text` | the log as plain text (tables as `a \| b` rows, images as `[画像: …]`); 2000 characters through MCP (`full_text=true` for all) |
| `files` | names of the attached files the log points to |
| `corrects` / `corrected_by` | the `at` of the log this one corrects / of the logs that correct it |

IDs are times to the second; a second log written in the same second is moved one second later.

## Corrections

A mistake in an earlier log is **never fixed by rewriting or deleting the body**: append a correction as a new
block. The earlier log stays as it is; the correction names its heading and ID (`訂正の対象: …`, orange border).

```
"The FeO E0 was 7118.6, not 7118.4. Please correct it"
  → list_logs to find the at of that log
  → append_log(..., corrects="2026-12-07T14:03:00+09:00", dry_run=true)
  → append_log(..., corrects="2026-12-07T14:03:00+09:00", reason="misread E0")
```

```python
entry.append_log("FeO E0 is 7118.6 eV (7118.4 was misread)", title="FeO E0",
                 corrects="2026-12-07 14:03", record="misread E0")
```

- `corrects` takes the `at`, or the minute (`2026-12-07 14:03`; use the `at` when two logs share the minute).
- When no log matches, nothing is written and an error is returned.
- In `list_logs`, a corrected log lists its corrections in `corrected_by`; the AI is told to read them before relying on it.
- MCP has no tool that rewrites or deletes logs. People can edit the body in eLabFTW (its revision history is kept).

## Checking how it looks (without eLabFTW)

`examples/ai_log/preview.py` writes the body with the two example logs and a correction appended as a local HTML page.

```
cd examples/ai_log
python make_plot.py      # example plot and data (needs numpy and matplotlib)
python preview.py        # open out/preview.html in a browser
```

eLabFTW cleans the body HTML and adds its own styles, so check the result on a real eLabFTW as well.

## Arguments

| Argument | Default | Meaning |
| --- | --- | --- |
| `markdown` | — | the record to append (Markdown) |
| `title` | `""` | title shown in the heading |
| `attachments` | none | files to attach as well (plotting script, CSV, Plotly HTML, ...) |
| `base_dir` | current folder (MCP: `ELABFTW_UPLOAD_DIR`) | where relative paths are resolved |
| `collapsed` | `False` | `True` appends the block closed |
| `corrects` | none | the `at` (or minute) of the log to correct; appends a correction |
| `max_height` | `600` | height of the log box (px); taller logs scroll inside it. `None` for no box (Python only) |
| `label` | `"AIログ"` | first word of the heading (Python only) |
| `dry_run` | `False` | write nothing; return the HTML and the planned uploads |
| `record` / `reason` | none | record the change as a comment on the entry ([chapter 15](15_validation_and_plans.md)) |
| `unlock` | `False` | unlock a locked entry for the write (MCP only; in Python use `with entry.unlocked():`) |

Entries whose body is Markdown (eLabFTW's Markdown editor) get the log appended as Markdown, not HTML.

## Notes

- Notebooks are confidential: the audit log (`ELABFTW_MCP_AUDIT=meta`) keeps only the length and hash of `markdown`.
- Logs add up. Keep long analyses closed (`collapsed=true`).
- AI summaries can be wrong. Check numbers and conclusions in the `dry_run=true` preview before appending.
