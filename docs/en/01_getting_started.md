# 1. Getting started (connection, API key, SSL)

This page covers creating a client that connects to eLabFTW. The `elab` object created here is used on every other page.

## The short version

```python
import elabftw_toolkit

# Set ELABFTW_HOST_URL and ELABFTW_API_KEY (or ELABFTW_KEY_FILE) as environment variables first
elab = elabftw_toolkit.client("your-team-name", check=True)
```

With `check=True`, the client checks right away that the API is reachable and that the team name is correct.

## Requirements

- Python 3.10 or later
- An eLabFTW API key
- The URL of the eLabFTW API v2

Tested with eLabFTW 6.0.x (6.0.6). With other versions, locks and some other behavior may differ ([chapter 8](08_lock_and_timestamp.md), [chapter 12](12_troubleshooting.md)).

Dependencies are listed in `pyproject.toml` (`elabapi-python`, `pandas`, `python-dotenv`, `requests`, `beautifulsoup4`, `pillow`, `urllib3`, `ipython`). The package can be imported without IPython and Pillow (display falls back to print; only image size calculation needs Pillow).

## Installation

```bash
python -m pip install elabftw-toolkit            # basic
python -m pip install "elabftw-toolkit[maiml]"   # also install pymaiml for MaiML export
python -m pip install "elabftw-toolkit[mcp]"     # also for the MCP server (chapter 16)
python -m pip install "elabftw-toolkit[benten]"  # also for BENTEN metadata (YAML, Excel)
```

To pin a version, write `elabftw-toolkit==0.2.0`.

### From source (for development)

```bash
git clone https://github.com/jasri-jp/elabftw-toolkit.git
cd elabftw-toolkit
python -m pip install -e .            # for development (editable install)
python -m pip install -e ".[maiml]"   # also install pymaiml for MaiML export
```

To install it as a plain local package, `python -m pip install .` also works.

### Command line

You can also use these commands without writing Python. Every command lists its arguments with `--help`. If a command is not found (the folder where pip puts commands is not on your PATH), `python -m elabftw_toolkit.maiml`, `python -m elabftw_toolkit.benten_schema`, `python -m elabftw_toolkit.mcp_server` and `python -m elabftw_toolkit.transcripts` work the same way.

| Command | What it does | More |
| --- | --- | --- |
| `elabftw-mcp` | Start the MCP server (needs `[mcp]`) | [Chapter 16](16_mcp_server.md) |
| `elabftw-maiml check <folders…>` | Check MaiML files and the links between them (needs `[maiml]`) | [Chapter 10](10_maiml_export.md) |
| `elabftw-maiml graph <folders…>` | Draw the links between MaiML files in several places as a Mermaid diagram | [Chapter 10](10_maiml_export.md) |
| `elabftw-benten check <folder>` | Check BENTEN metadata (`metadata.all.yml`) against the schema (needs `[benten]`) | [Chapter 16](16_mcp_server.md) |
| `elabftw-log <source> …` | Append an AI conversation (Markdown, a Claude Code, Codex or Gemini CLI session, a claude.ai or ChatGPT export) to the end of an entry's body | [Chapter 18](18_ai_conversation_log.md) |

## Host and key settings

When not given as arguments, these environment variables are read:

```bash
ELABFTW_HOST_URL="https://your-elabftw.example.jp"   # /api/v2 may be omitted (added when the URL has no path)
ELABFTW_API_KEY="your-api-key"
# To keep the key in a file, use this instead of ELABFTW_API_KEY
ELABFTW_KEY_FILE="/path/to/elabftw_api_key.txt"      # a text file containing only the key
```

The API key is looked up in this order:

1. the `api_key` argument
2. the `key_file` argument
3. the `ELABFTW_API_KEY` environment variable
4. the `ELABFTW_KEY_FILE` environment variable

The key value is never printed (errors only show the file location).

### Passing arguments

```python
elab = elabftw_toolkit.client(
    "your-team-name",
    host_url="https://your-elabftw.example.jp/api/v2",
    api_key="your-api-key",
    verify_ssl=True,
    check=True,
)

# Read the key from a file (host_url may also be the second positional argument)
elab = elabftw_toolkit.client(
    "your-team-name",
    "https://your-elabftw.example.jp",
    key_file="~/.elabftw/api_key.txt",
)
```

### Using a `.env` file

The library does not load `.env` automatically. If you use one, load it explicitly in your program, for example with `python-dotenv`.

```python
from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()
elab = elabftw_toolkit.client("your-team-name")
```

You can copy `.env.example` from the repository as a starting point.

## SSL certificate verification (verify_ssl)

By default the server certificate is checked. Without the check, someone on the network path could read your API key.

If a self-signed or internal-CA certificate stops you from connecting, choose one of these. The environment variable is enough; no code change is needed.

| What you want | Environment variable | Argument |
| --- | --- | --- |
| Check (default) | `ELABFTW_VERIFY_SSL=1`, or leave it out | `verify_ssl=True` |
| Check against your internal CA (recommended) | `ELABFTW_VERIFY_SSL=/path/to/ca.pem` | `verify_ssl="/path/to/ca.pem"` |
| Do not check (only on a network you trust) | `ELABFTW_VERIFY_SSL=0` | `verify_ssl=False` |

The argument takes precedence over the environment variable. Each client keeps its own setting.
Without the check, a warning is shown once per server.

With `verify_ssl=False`, a warnings filter is registered so that urllib3's `InsecureRequestWarning` is not shown (limited to that category and to warnings raised by urllib3; the filter applies to the whole process).

## What the client offers

```python
elab.check_connection()       # check the connection later
api_client = elab.api_client  # the underlying elabapi_python.ApiClient (property)
team_id = elab.team_id        # ID of the team given when creating the client (property)
```

`elab.api_client` and `elab.team_id` are properties, not methods.

### Calling APIs without a dedicated function (elab.get / elab.patch)

APIs that the toolkit has no dedicated function for can be called directly with `elab.get()` / `elab.patch()`. They use the client's host, key, `verify_ssl`, and timeout, and GET requests are retried up to 4 times with a pause on temporary failures (connection errors, timeouts, 429, 5xx).

```python
me = elab.get("/users/me")
item_types = elab.get("/items_types")
elab.patch("/items_types/3", {"title": "New name"})
```

### Holding the kind in a variable (elab.entry)

When the kind (`"experiments"` / `"items"`) is in a variable, use `elab.entry(kind, id)` (same as `elab.items.entry(5)`).

```python
for kind, entry_id in [("experiments", 12), ("items", 5)]:
    print(elab.entry(kind, entry_id).raw()["title"])
```

## Looking up team / category / status IDs

```python
team_id = elab.teams.current_id()
exp_category_id = elab.experiments.categories.id("Measurement")
exp_status_id = elab.experiments.statuses.id("Planned")
item_category_id = elab.items.categories.id("Sample")
item_status_id = elab.items.statuses.id("To check")

print(team_id, exp_category_id, exp_status_id, item_category_id, item_status_id)
```

Lists are available as a `DataFrame` from `elab.teams.list()`, `elab.experiments.categories.list()`, `elab.items.statuses.list()`, and so on. To get a team ID from its name, use `elab.teams.id(team_name)`.

Because the team name is given in `client(team_name=...)`, you can usually omit `team_id` for `experiments.categories`, `experiments.statuses`, `items.categories`, and `items.statuses` (to look at another team, use the `*_for(team_id)` variants such as `elab.items.categories_for(team_id)`).

## The basic pattern

Create a client with `elabftw_toolkit.client()` and work through `elab.experiments` (lab notebook entries) and `elab.items` (Resource / Database items). Operations on a single entry start from `entry(id)`.

```python
elab.experiments.init(...)                  # create an Experiment
elab.experiments.entry(experiment_id).metadata
elab.items.entry(item_id).files
elab.items.entry(item_id).fields["purity"]
```

Experiments and Resource items are written the same way for almost every operation.

## Notes

- The API key is a secret. Handle `.env`, `tests/live/.env.test`, log output, and shared zip files with care.
- This is an unofficial eLabFTW toolkit. Behavior may differ depending on the eLabFTW version and server settings. Try it on test entries before using it in production.

Next: [2. Entries and fields](02_entries_and_fields.md).
