# 18. Keeping AI conversations (appending text, tables and plots to a notebook entry)

When you work with an AI (Claude, ChatGPT, Codex, Gemini, Kimi, ...) during an experiment, analysis steps, tables,
plots and conclusions come up as you go. They are valuable know-how, but copying them into the notebook later takes
time and rarely happens. What this chapter describes **appends the conversation to the end of an entry's body as
one block**; the body already there is never rewritten.

![An appended AI log: the table and the plot are shown in the body](/screenshots/ai-log-xanes.png)

## Which to use

| Situation | Use | Section |
| --- | --- | --- |
| You talk to an AI with the eLabFTW MCP server connected (Claude Desktop, Claude Code, Codex, Gemini CLI, ...) | ask in the conversation: "save this result to experiment 101" | Keeping it through MCP |
| You use an AI's chat page without MCP (claude.ai, ChatGPT, Gemini, Kimi, ...) | copy the reply as Markdown, `elabftw-log markdown` | Importing conversations |
| You want a whole Claude Code, Codex or Gemini CLI session | `elabftw-log claude-code` / `codex` / `gemini` | Importing conversations |
| You have a claude.ai or ChatGPT export, or a conversation log in JSON | `elabftw-log claude-ai` / `json` | Importing conversations |
| You want to read earlier logs or correct one | `list_logs`, appending a correction | Reading back and correcting |

Whichever way it comes in, the result is the same kind of block, and reading back and correcting work on all of them.

## Keeping it through MCP

### Setup

Register the MCP server in your AI app ([chapter 16](16_mcp_server.md); besides Claude Desktop it shows Codex,
Gemini CLI and others). The server only reads by default, so add these two settings:

| Variable | Meaning |
| --- | --- |
| `ELABFTW_ALLOW_WRITE=1` | enables writing (without it only `dry_run=true` previews) |
| `ELABFTW_UPLOAD_DIR` | the folder for plots and data. Only files in it can be attached, and relative paths are looked up there. Without it only text and tables can be kept |

When the AI saves a plot, ask it to save it in that folder.

### Asking

```
"Save this analysis and its plot to experiment 101"
```

The AI then (the MCP server tells it these steps):

1. saves the plot as a PNG (matplotlib etc.)
2. sums up purpose, what was done, results (tables), plots and discussion in Markdown
3. shows what would be appended with `append_log(..., dry_run=true)`
4. writes it with `append_log(..., reason="…")` once you agree

From Python:

```python
import elabftw_toolkit

elab = elabftw_toolkit.client("your-team-name")
entry = elab.experiments.entry(101)

md = open("log.md", encoding="utf-8").read()
entry.append_log(md, title="Fe K-edge: valence and E0 shift", base_dir=".",
                 attachments=["make_plot.py"], record="analysis during the beamtime")
```

### What is appended

One block is added at the end of the body:

- a heading `AIログ 2026-12-07 14:03 — title` (click to fold)
- who wrote it (`ELABFTW_MCP_USER`) and when
- the Markdown as HTML
  - tables get borders; a wide table scrolls sideways inside its frame
  - code blocks scroll inside their frame (up to 320 px high)
  - `- [ ]` / `- [x]` become check boxes (☐ / ☑)
  - raw HTML in the Markdown (`<script>` etc.) stays as text
- the whole log also scrolls inside its frame above 600 px (`max_height=None` for no frame)
- the list of files passed in `attachments`

An entry whose body is Markdown (written with eLabFTW's Markdown editor) gets the block as Markdown, not HTML.

### Plots and data

When the Markdown points to **a file on this computer**, that file is attached and the link is rewritten to the attachment.

| Markdown | In the body |
| --- | --- |
| `![normalized spectra](fe_k_xanes.png)` | shown as an image (click for full size) |
| `[fe_k_xanes.csv](fe_k_xanes.csv)` | link to the attached file |
| `attachments=["make_plot.py", "plot.html"]` | links in the attachment list |

- Relative paths are looked up from `base_dir` (default: the current folder; `ELABFTW_UPLOAD_DIR` through MCP). URLs such as `http://` stay as they are
- Attached files get a time prefix, such as `20261207-140300_fe_k_xanes.png`, so a plot saved again under the same name never replaces the image of an earlier log
- eLabFTW sanitizes the body's HTML (no scripts run). For interactive plots (Plotly etc.) attach the HTML file with `attachments` and show a PNG in the body
- Attach the plotting script and the source data (CSV) too, so the plot can be redrawn later

### What to keep

A record summed up so it reads as a notebook entry is easier to read later than the raw conversation.
The MCP server asks the AI to write it like this:

| Heading | Content |
| --- | --- |
| Purpose | what you wanted to find out |
| What was done | steps, conditions, the code used |
| Results | numbers in tables, figures as plots |
| Discussion, next steps | what was learned, open questions |

Examples are in [examples/ai_log](https://github.com/jasri-jp/elabftw-toolkit/tree/main/examples/ai_log) (`log_design.md`, `log_xanes.md`).

### append_log arguments

| Argument | Default | Meaning |
| --- | --- | --- |
| `markdown` | — | the record to append (Markdown) |
| `title` | `""` | title in the heading |
| `attachments` | none | files to attach as well (plotting script, CSV, Plotly HTML, ...) |
| `base_dir` | current folder (`ELABFTW_UPLOAD_DIR` through MCP) | where relative paths are looked up |
| `collapsed` | `False` | `True` appends the block closed |
| `corrects` | none | the `at` of the log to correct (or `2026-12-07 14:03`); appends a correction |
| `max_height` | `600` | height of the log's frame (px); taller logs scroll inside it. `None` for no frame (Python only) |
| `label` | `"AIログ"` | first word of the heading (Python only) |
| `dry_run` | `False` | write nothing; return the HTML and the planned uploads |
| `record` / `reason` | none | record the change as a comment on the entry ([chapter 15](15_validation_and_plans.md)) |
| `unlock` | `False` | unlock a locked entry for the write (MCP only; in Python use `with entry.unlocked():`) |

## Importing conversations (elabftw-log)

Conversations held where the MCP server is not connected are imported with the `elabftw-log` command.
It turns the conversation into Markdown (each turn under a heading such as "ユーザー" or "Codex") and appends it as the same kind of block.

![A Codex session imported (made-up sample)](/screenshots/ai-log-import.png)

| Source | Command |
| --- | --- |
| Markdown copied from a chat (any AI) | `elabftw-log markdown chat.md --experiment 101` |
| Markdown on the clipboard (Windows) | `Get-Clipboard -Raw \| elabftw-log markdown - --experiment 101` |
| A Claude Code session | `elabftw-log claude-code latest --experiment 101` |
| A Codex session | `elabftw-log codex latest --experiment 101` |
| A Gemini CLI session | `elabftw-log gemini latest --experiment 101` |
| A claude.ai conversation | `elabftw-log claude-ai conversations.json --conversation "XANES" --experiment 101` |
| A ChatGPT conversation (export) | `elabftw-log json conversations.json --conversation "XANES" --experiment 101` |
| A conversation log in JSON (role and content) | `elabftw-log json chat.jsonl --assistant Kimi --experiment 101` |

Check first with `--preview out.html` (writes nothing to eLabFTW; writes how it looks to an HTML file) or `--dry-run`.

### Markdown copied from a chat (any AI)

The surest way. Copy the reply in the AI's page (many have a "copy as Markdown" button) and save it to a file or pass the clipboard.
Images are attached when the Markdown points to a saved image file, `![figure](plot.png)`.

Some AIs export a whole conversation as Markdown:

| AI | How |
| --- | --- |
| Kimi Code CLI | `/export-md` (`/export`) |
| Gemini CLI | `/chat share conversation.md` |

### Claude Code sessions

Claude Code keeps conversations in `~/.claude/projects/<project folder name>/<session id>.jsonl`.
Run the command in the project folder to find its sessions (or point to another with `--project`).

```
elabftw-log claude-code --list                       # sessions, newest first
elabftw-log claude-code latest --preview out.html    # check how the newest session will look
elabftw-log claude-code 3fdd9cb6 --experiment 101 --dry-run
elabftw-log claude-code 3fdd9cb6 --experiment 101 --reason "analysis record"
```

Subagent conversations are left out (`--sidechains` includes them).

### Codex sessions

Codex (app and CLI) keeps conversations in `~/.codex/sessions/YYYY/MM/DD/rollout-…-<session id>.jsonl`
(the app compresses them to `.jsonl.zst`; both are read). They are not split by project, so the list shows every
session, newest first. The title is the conversation's name in Codex.

```
elabftw-log codex --list
elabftw-log codex latest --preview out.html
elabftw-log codex 019eeb9f --experiment 101 --dry-run
```

The preamble Codex adds (working folder, permissions) is left out.

### Gemini CLI sessions

Gemini CLI keeps conversations in `~/.gemini/tmp/<project>/chats/session-….json` (deleted after 30 days by default).
A conversation saved with `/chat save name` (`checkpoint-name.json`) is read when you pass its path.

```
elabftw-log gemini --list
elabftw-log gemini latest --preview out.html
elabftw-log gemini ~/.gemini/tmp/myproject/checkpoint-xanes.json --experiment 101 --dry-run
```

The contents of files Gemini read with `@file` are replaced by "（参照したファイルの中身は省略）".

### claude.ai conversations

Pick one conversation from `conversations.json` in the zip that claude.ai's Settings → Privacy → Export data sends you.

```
elabftw-log claude-ai conversations.json --list
elabftw-log claude-ai conversations.json --conversation "XANES" --experiment 101 --dry-run
```

- `--conversation` takes part of the conversation's name or the start of its uuid
- SVG artifacts come in as images, code artifacts as titled code blocks
- Files attached to the conversation appear only as "（添付: name）". Their contents and plot images may not be in the export: download what you need and add it with `--attach`

### ChatGPT exports and conversation logs in JSON

`elabftw-log json` reads a conversation in JSON / JSON Lines, telling the shape from its contents.

| Shape | Example |
| --- | --- |
| A ChatGPT export (`conversations.json` from Settings → Data controls → Export data) | `--list` to list, `--conversation` to pick one |
| `role` (user / assistant / tool) and `content` | OpenAI-style API logs, logs of many tools such as Kimi |
| Gemini `role` (user / model) and `parts` | Gemini API logs |
| claude.ai, Codex and Gemini CLI records | handed to their own readers |

```
elabftw-log json conversations.json --list
elabftw-log json conversations.json --conversation "XANES" --preview out.html
elabftw-log json chat.jsonl --assistant Kimi --preview out.html
```

- The AI's heading comes from the source (ChatGPT, Codex, Gemini, ...); when it cannot be told it is "AI". `--assistant Kimi` changes it
- A ChatGPT export does not hold the images made in the conversation (they appear as "（画像。書き出しには入っていない）"): save what you need and add it with `--attach`

### What comes in and what does not

| Comes in | Left out |
| --- | --- |
| your messages (also those sent while the AI was working) | the AI's thinking / reasoning |
| the AI's replies (tables and code as they are) | system notices, preambles the app adds |
| images returned by tools (plots, screenshots; `--no-tool-images` leaves them out) | the summaries made when a long conversation is compacted |
| tool calls (name and gist on one line) | |

- `--tools full` shows each call's input and the first 40 lines of its result, `--tools none` hides them
- Narrow long sessions with `--since 14:00` (from that time) or `--last 3` (from the last three questions on)

### Summary in the body, the whole conversation attached

A whole conversation makes a long body. With `--summary` (a Markdown summary):

- body: the summary, the figures from the conversation, and a link to the whole conversation
- attachments: the whole conversation (`conversation.md`) and the figures

A good summary is the AI's own: at the end of the original conversation, ask it to sum up purpose, what was done,
results and discussion for the notebook, and save the reply. `elabftw-log` does not call an AI itself.

### Which files are attached

AI replies often link to files that were only talked about, such as settings or keys. So links in the text attach only the following.

| Source | What is attached |
| --- | --- |
| conversations (claude-code, claude-ai, codex, gemini, json) | the images in the conversation only, not the files it links to |
| `markdown`, `--summary` | files in the same folder as that Markdown (the current folder for standard input) |

- Files and folders whose name starts with `.` (`.env`, `.ssh`, ...) are never attached through a link
- Links left out stay as text, and are listed on the screen
- Name the files you need with `--attach`, or their folder with `--attach-from`

In Python, `append_log` attaches every file the Markdown points to. For text you did not write, limit it with `allowed_dirs=[folder]`.

### elabftw-log options

| Option | Meaning |
| --- | --- |
| `--experiment ID` / `--item ID` | the entry to append to |
| `--team` | team name (default: `ELABFTW_TEAM`); host and key come from `ELABFTW_HOST_URL` / `ELABFTW_API_KEY` (a `.env` in the current folder is read) |
| `--title` | heading title (default: the conversation's title) |
| `--summary FILE` | summary for the body; the whole conversation is attached |
| `--attach FILE…` | files to attach as well |
| `--attach-from DIR…` | also attach files in these folders when the text links to them |
| `--author` | author (default: `ELABFTW_LOG_AUTHOR` or `ELABFTW_MCP_USER`) |
| `--assistant NAME` | the name in the AI's headings |
| `--collapsed` | append the block closed |
| `--corrects AT` | append as a correction of an earlier log |
| `--reason` | record the change as a comment on the entry |
| `--dry-run` | write nothing; show the gist of what would be appended |
| `--preview out.html` | write nothing to eLabFTW; write how it looks to an HTML file |
| `--list` | list sessions or conversations |
| `--since` / `--last` / `--tools` | what part to import, and how tool calls are shown |

Made-up conversations to try it with are in [examples/ai_log](https://github.com/jasri-jp/elabftw-toolkit/tree/main/examples/ai_log):
`python make_samples.py` writes samples for Claude Code, claude.ai, Codex, Gemini CLI, ChatGPT and JSON.

## Reading back and correcting

### Reading earlier logs

`list_logs` returns the AI logs in an entry's body, oldest first. Use it to read the know-how back, or when you ask "compare with the last analysis".

```
"Show the AI logs of experiment 101 and compare the last E0 with this one"
  → list_logs(kind="experiments", entry_id=101)
```

```python
for lg in entry.list_logs():
    print(lg["at"], lg["label"], lg["title"], lg["corrected_by"])
```

| Key | Content |
| --- | --- |
| `at` | the log's ID (`2026-12-07T14:03:00+09:00`, the time shown under the heading) |
| `label` / `title` / `author` | the heading's word (`AIログ` / `訂正`), title, author |
| `text` | the body as text (tables as `a \| b` rows, images as `[画像: …]`); 2000 characters through MCP (`full_text=true` for all) |
| `files` | names of the attachments the log points to |
| `corrects` / `corrected_by` | the `at` of the log this one corrects / of the logs that correct this one |

The ID is a time to the second; a second log in the same second is moved one second later.

### Correcting

A mistake in an earlier log is **never fixed by rewriting or deleting the body**: the correction is appended as a new block.
The earlier log stays; the correction carries "訂正の対象: …" with the earlier log's heading and ID (and an orange border).

![A correction block; the earlier log stays as it was](/screenshots/ai-log-correction.png)

```
"The FeO E0 was 7118.6, not 7118.4. Please correct it"
  → list_logs to find the log's at
  → append_log(..., corrects="2026-12-07T14:03:00+09:00", dry_run=true)
  → append_log(..., corrects="2026-12-07T14:03:00+09:00", reason="misread E0")
```

```python
entry.append_log("FeO E0 is 7118.6 eV (7118.4 was misread)", title="FeO E0",
                 corrects="2026-12-07 14:03", record="misread E0")
```

From the command line: `elabftw-log markdown fix.md --experiment 101 --corrects "2026-12-07 14:03"`.

- `corrects` takes the `at`, or the time to the minute (`2026-12-07 14:03`; use the `at` when two logs share a minute)
- When no log matches, nothing is written and an error is returned
- In `list_logs`, a corrected log's `corrected_by` holds the correction's `at`. The AI is told to read the correction before using a corrected log
- The MCP server has no tool to rewrite or delete a log. A person who wants to fix one edits it in eLabFTW (the body's revision history is kept)

## How it looks, and cautions

### Checking how it looks (without eLabFTW)

`elabftw-log` shows how it looks with `--preview out.html`.
`examples/ai_log/preview.py` writes the body with two sample logs and a correction to a local HTML file.

```
cd examples/ai_log
python make_plot.py      # sample plot and data (needs numpy and matplotlib)
python preview.py        # open out/preview.html in a browser
```

eLabFTW sanitizes the body's HTML and applies its own styles, so check in eLabFTW itself at the end.

### Cautions

- AI summaries can contain mistakes. Check numbers and conclusions before appending (in the `dry_run` preview)
- Conversations may hold passwords, unrelated talk or long tool output: check with `--preview` or `--dry-run` before importing
- Notebooks are confidential, so the audit log (`ELABFTW_MCP_AUDIT=meta`) keeps only the length and hash of `markdown`, not its content
- Appending again and again makes the body long. Keep long analyses folded (`collapsed=true`, `--collapsed`)
- The AIs' session files and exports have no published format and can change with new versions. When one cannot be read, nothing is written and an error is shown; then import Markdown copied from the chat instead
