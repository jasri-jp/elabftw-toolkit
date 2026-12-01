"""Check structured metadata (metadata.all.yml) against the BENTEN metadata schema (optional).

BENTEN is SPring-8's research data platform. Its metadata schema (metadata_schema-*.xlsx) defines
the sections data_info / facility / sample / measurement / instrument / dataset / system. A copy
exported to JSON ships with this package (data/benten_schema.json), so no Excel is needed.

Key names in the schema look like "@data_info@identifier@pid" ("@" = dict, "." = array element:
"@sample.chemical_formula" is chemical_formula of each element of the sample array). Internally
they are normalized to paths like "data_info.identifier.pid" and "sample[].chemical_formula".

    from elabftw_toolkit import benten_schema as bs

    schema = bs.load_schema()                      # bundled JSON (or a path to .json / .xlsx)
    problems = bs.validate(metadata_dict, schema)  # [{kind, path, key, value, detail}, ...]
    rows = bs.flatten_at(metadata_dict)            # [("@data_info@facility", "SPring-8"), ...]
    back = bs.unflatten_at(rows)                   # and back to the nested dict
    bs.path_of("@sample.0@chemical_formula")       # "sample[].chemical_formula" (the schema's path)

Problem kinds (KINDS):
    unknown   key not in the schema
    local     not in the schema but under the top-level "local:" (facility-specific; allowed)
    required  required item (option = required) missing; inside an array, checked per element
    type      wrong type (double/long/integer = number, date = date string, keyword/text = string)
    enum      value not in the enum list
    array     array shape mismatch (schema says array but value is not a list, or the reverse)

Command line:
    python -m elabftw_toolkit.benten_schema check <folder or metadata.all.yml> [--schema x.json] [--json out.json] [--xlsx out.xlsx]
    python -m elabftw_toolkit.benten_schema export-json <metadata_schema-*.xlsx> -o benten_schema.json
    python -m elabftw_toolkit.benten_schema export-xlsx [schema.json] -o schema.xlsx     (default: the bundled schema)
    python -m elabftw_toolkit.benten_schema export-jsonschema [schema.json|.xlsx] -o x.schema.json [--loose]  (for VS Code)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_JSON", "KINDS", "load_schema", "load_xlsx", "write_xlsx_schema", "key_to_path", "validate",
    "flatten_at", "unflatten_at", "path_of", "find_files", "check_files", "summarize", "write_report_xlsx",
    "to_json_schema",
]

DEFAULT_JSON = Path(__file__).resolve().parent / "data" / "benten_schema.json"
SHEETS = ["data_info", "facility", "sample", "measurement", "instrument", "dataset", "system"]
LOCAL_ROOTS = {"local"}
NUMBER_TYPES = {"double", "float"}
INT_TYPES = {"long", "integer", "int"}
STR_TYPES = {"keyword", "text", "string"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?(Z|[+-]\d{2}:?\d{2})?$")
# Obvious mistakes in the Excel schema: the JSON keeps them as in Excel, load_schema fixes them
SCHEMA_FIXES = {"instrument.xafs.I2.element[].amp_gain": {"type": "double"}}
# Required items that the original BENTEN tools filled in when missing
DEFAULTS = {"data_info.data_origin": "experiment"}
KINDS = {"unknown": "スキーマに無いキー", "local": "local（許す）", "required": "必須の欠け",
         "type": "型の違い", "enum": "列挙に無い値", "array": "配列の形"}


# ---------------------------------------------------------------- schema
def key_to_path(key: str) -> str:
    """'@sample.element.name' → 'sample[].element[].name', '@data_info@date@create_time' → 'data_info.date.create_time'."""
    out = ""
    for sep, name in re.findall(r"([@.])([^@.]+)", key.strip()):
        name = name.strip()
        if not out:
            out = name
        elif sep == ".":
            out += "[]." + name
        else:
            out += "." + name
    return out


def _is_schema_sheet(ws) -> bool:
    first = next(ws.iter_rows(max_row=1, values_only=True), ())
    return bool(first) and str(first[0] or "").strip().lower() == "key name"


def load_xlsx(xlsx: str | Path) -> dict:
    """Read metadata_schema-*.xlsx (needs openpyxl).

    Reads the BENTEN section sheets (SHEETS) first, then any other sheet whose A1 is "Key name"
    (a section you added). Sheets such as README are skipped.
    """
    import openpyxl

    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    items, dups = {}, []
    extra = [s for s in wb.sheetnames if s not in SHEETS and _is_schema_sheet(wb[s])]
    for sheet in [s for s in SHEETS if s in wb.sheetnames] + extra:
        for i, row in enumerate(wb[sheet].iter_rows(values_only=True)):
            if i == 0 or not row or not row[0]:
                continue

            def cell(n, row=row):
                return str(row[n]).strip() if len(row) > n and row[n] is not None else ""

            key = cell(0)
            path = key_to_path(key)
            if path in items:
                dups.append(key)
                continue
            items[path] = {
                "key": key, "category": sheet, "option": cell(1).lower(), "type": cell(2).lower(),
                "description_ja": cell(3), "description": cell(4), "example": cell(5), "misc": cell(6),
                "enum": [s.strip() for s in cell(7).split(",") if s.strip()],
                "scope": cell(8).lower() or "primary",
            }
    return {"source": Path(xlsx).name, "items": items, "duplicates": dups}


XLSX_COLUMNS = ["Key name", "Option", "Data type", "Description (ja)", "Description", "Example", "Misc", "Enum", "Scope"]
README_ROWS = [
    ("メタデータスキーマ / metadata schema", ""),
    ("", "1 シート = 1 セクション（トップのキー）。1 行 = 1 項目。シートを足すときは A1 を「Key name」にする（README は読まない）"),
    ("", "One sheet per section (top-level key), one row per item. A sheet you add needs \"Key name\" in A1; README is not read."),
    ("Key name", "@ は辞書、. は配列の要素: @sample.chemical_formula = sample 配列の各要素の chemical_formula"),
    ("Option", "required（必須）/ optional / automatic"),
    ("Data type", "keyword・text・string（文字列）、double（数値）、integer・long（整数）、date（2026-12-02 10:30:00）、array"),
    ("Enum", "選べる値をカンマ区切りで（空なら問わない）/ allowed values, comma separated"),
    ("使い方 / usage", "python -m elabftw_toolkit.benten_schema check <フォルダ> --schema この.xlsx --xlsx 結果.xlsx"),
    ("", "JSON にする / to JSON: python -m elabftw_toolkit.benten_schema export-json この.xlsx -o my_schema.json"),
    ("", "解説 / guide: elabftw-toolkit のドキュメントサイト「BENTEN のメタデータとスキーマ」"),
]


def write_xlsx_schema(schema: dict, path: str | Path) -> Path:
    """Write a schema back to the Excel layout that load_xlsx reads (one sheet per section). Needs openpyxl."""
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    readme = wb.active
    readme.title = "README"
    for row in README_ROWS:
        readme.append(list(row))
    readme["A1"].font = Font(bold=True, size=14)
    readme.append([])
    readme.append(["source", schema.get("source", ""), f"{len(schema['items'])} items"])
    readme.column_dimensions["A"].width = 22
    readme.column_dimensions["B"].width = 110
    by_sheet: dict[str, list[dict]] = {}
    for it in schema["items"].values():
        by_sheet.setdefault(it.get("category") or "data_info", []).append(it)
    for sheet in SHEETS + sorted(set(by_sheet) - set(SHEETS)):
        if sheet not in by_sheet:
            continue
        ws = wb.create_sheet(sheet)
        ws.append(XLSX_COLUMNS)
        for c in ws[1]:
            c.font = Font(bold=True)
        for it in by_sheet[sheet]:
            ws.append([it.get("key", ""), it.get("option", ""), it.get("type", ""), it.get("description_ja", ""),
                       it.get("description", ""), it.get("example", ""), it.get("misc", ""),
                       ", ".join(it.get("enum") or []), it.get("scope", "")])
        for col, w in zip("ABCDEFGHI", (46, 10, 10, 40, 40, 24, 16, 20, 10)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "B2"
    path = Path(path)
    wb.save(path)
    return path


class _Node:
    def __init__(self) -> None:
        self.item: dict | None = None             # the schema definition at this path (if any)
        self.children: dict[str, _Node] = {}      # object properties
        self.elem: _Node | None = None            # array element (path[])


def _tree(items: dict) -> _Node:
    root = _Node()
    for path, it in items.items():
        cur = root
        segs = path.split(".")
        for i, seg in enumerate(segs):
            arr = seg.endswith("[]")
            node = cur.children.setdefault(seg[:-2] if arr else seg, _Node())
            if i == len(segs) - 1:
                node.item = it
            if arr:
                node.elem = node.elem or _Node()
                cur = node.elem
            else:
                cur = node
    return root


def _describe(it: dict | None) -> dict:
    if not it:
        return {}
    d = {}
    ja, en = it.get("description_ja"), it.get("description")
    if ja or en:                                  # editors show the title as the heading of the hover
        d["title"] = ja or en
    kind = " · ".join(x for x in (it.get("option") or "optional", it.get("type")) if x)
    d["description"] = f"{en} ({kind})" if ja and en else f"({kind})"
    if it.get("example"):
        d["examples"] = [it["example"]]
    return d


def _required_inside(node: _Node) -> bool:
    """Whether a required item sits below this object (not crossing an array)."""
    return any((c.item and c.item.get("option") == "required" and c.item.get("type") != "array"
                and not _is_default(c.item)) or (c.elem is None and _required_inside(c))
               for c in node.children.values())


def _is_default(it: dict) -> bool:
    return key_to_path(it.get("key", "")) in DEFAULTS


def _leaf(it: dict, strict: bool) -> dict:
    t = it.get("type", "")
    required = it.get("option") == "required" and not _is_default(it)
    date = {"type": "string", "pattern": DATE_RE.pattern}
    if t in NUMBER_TYPES:
        s: dict = {"type": ["number"] if strict else ["number", "string"]}
    elif t in INT_TYPES:
        s = {"type": ["integer"] if strict else ["integer", "string"]}
    elif t == "date":
        s = {"anyOf": [date]} if strict else {"anyOf": [date, {"type": "string"}]}
    elif t in STR_TYPES:
        s = {"type": ["string"] if strict else ["string", "number"]}
    else:
        s = {}
    if not (strict and required):                 # an empty "key:" is allowed unless strict and required
        if "type" in s:
            s["type"] = [*s["type"], "null"]
        elif "anyOf" in s:
            s["anyOf"] = [*s["anyOf"], {"type": "null"}]
    if it.get("enum"):
        s["enum"] = list(it["enum"]) + ([] if strict and required else [None])
    if "type" in s and len(s["type"]) == 1:
        s["type"] = s["type"][0]
    return {**_describe(it), **s}


def _render(node: _Node, strict: bool, top: bool = False) -> dict:
    t = (node.item or {}).get("type", "")
    if node.elem is not None or t == "array":
        elem = node.elem
        items = _render(elem, strict) if elem is not None and elem.children else {}
        return {**_describe(node.item), "type": "array", "items": items}
    if node.item is not None and not node.children:
        return _leaf(node.item, strict)
    props = {k: _render(c, strict) for k, c in node.children.items()}
    required = [k for k, c in node.children.items()
                if (c.item and c.item.get("option") == "required" and not _is_default(c.item))
                or (c.item is None and c.elem is None and _required_inside(c))]
    out: dict = {**_describe(node.item), "type": "object", "properties": props}
    if required:
        out["required"] = required
    if strict:
        out["additionalProperties"] = False
    if top:
        for root in LOCAL_ROOTS:
            props[root] = {"type": "object", "description": "施設ごとの独自項目（スキーマの外。自由に書ける） / facility-specific items"}
    return out


def to_json_schema(schema: dict, *, strict: bool = True, title: str | None = None) -> dict:
    """Convert a schema (load_schema) to a JSON Schema (draft-07) for editors such as VS Code's YAML extension.

    strict=True : check types, report keys that are not in the schema (except under local:), empty values
                  only for optional items.
    strict=False: numbers and strings are not told apart, unknown keys and empty values are allowed.
    Required items inside arrays apply to each element. BENTEN's data_origin rule (DEFAULTS) is kept.
    """
    out = _render(_tree(schema["items"]), strict, top=True)
    return {"$schema": "http://json-schema.org/draft-07/schema#",
            "title": title or f"Metadata schema ({schema.get('source') or 'custom'}{'' if strict else ', loose'})",
            **out}


def load_schema(src: str | Path | None = None, *, raw: bool = False) -> dict:
    """Read the schema from .xlsx or JSON (default: the bundled data/benten_schema.json).

    Returns {"source", "items": {path: item}, "fixes": [...]}. Each item has key (the original
    Key name), option (required / optional / automatic), type, enum, description_ja, description.
    raw=True skips SCHEMA_FIXES.
    """
    src = Path(src) if src else DEFAULT_JSON
    if src.suffix.lower() in (".xlsx", ".xlsm"):
        schema = load_xlsx(src)
    else:
        schema = json.loads(src.read_text(encoding="utf-8"))
    schema["fixes"] = []
    if not raw:
        for path, fix in SCHEMA_FIXES.items():
            it = schema["items"].get(path)
            if it and any(it.get(k) != v for k, v in fix.items()):
                schema["fixes"].append(f"{it['key']}: " + ", ".join(f"{k} {it.get(k)} → {v}" for k, v in fix.items()))
                it.update(fix)
    return schema


def _arrays_with_children(items: dict) -> set[str]:
    """Array paths whose elements are defined in the schema (other arrays may hold anything)."""
    return {p.rsplit("[].", 1)[0] for p in items if "[]." in p}


# ---------------------------------------------------------------- flatten
def flatten_at(obj: Any, prefix: str = "") -> list[tuple[str, Any]]:
    """{'a': {'b': [{'c': 1}]}} → [('@a@b.0@c', 1)] (the "@" key form used in BENTEN entry bodies)."""
    out: list[tuple[str, Any]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += flatten_at(v, f"{prefix}@{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += flatten_at(v, f"{prefix}.{i}")
    else:
        out.append((prefix, "" if obj is None else obj))
    return out


_AT_TOKEN = re.compile(r"([@.])([^@.]+)")


def unflatten_at(rows: Iterable[tuple[str, Any]] | dict[str, Any]) -> dict:
    """The inverse of flatten_at: [('@a@b.0@c', 1)] (or {'@a@b.0@c': 1}) → {'a': {'b': [{'c': 1}]}}.

    "@name" is a dict key and ".N" an array index. flatten_at writes None as "", so None does not come back.
    """
    items = rows.items() if isinstance(rows, dict) else rows
    root: dict = {}
    for key, value in items:
        toks = _AT_TOKEN.findall(key)
        if not toks or toks[0][0] != "@" or "".join(s + n for s, n in toks) != key:
            raise ValueError(f"not an @ key: {key!r}")
        cur: Any = root
        for i, (_sep, name) in enumerate(toks):
            last = i == len(toks) - 1
            nxt_is_index = not last and toks[i + 1][0] == "."
            if isinstance(cur, list):
                idx = int(name)
                while len(cur) <= idx:
                    cur.append(None)
                if last:
                    cur[idx] = value
                else:
                    if cur[idx] is None:
                        cur[idx] = [] if nxt_is_index else {}
                    cur = cur[idx]
            else:
                if last:
                    cur[name] = value
                else:
                    cur = cur.setdefault(name, [] if nxt_is_index else {})
    return root


def path_of(at_key: str) -> str:
    """'@sample.0@chemical_formula' → 'sample[].chemical_formula' (the path used in the schema and in problems)."""
    out = ""
    for sep, name in _AT_TOKEN.findall(at_key):
        if sep == "." and name.isdigit():
            out += "[]"
        else:
            out += ("." if out else "") + name
    return out


def _walk(obj: Any, path: str = ""):
    """Yield (path, value). Dicts go down; a list yields itself and then its elements (path[])."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        yield path, obj
        for v in obj:
            yield from _walk(v, path + "[]")
    else:
        yield path, obj


# ---------------------------------------------------------------- validate
def _type_problem(t: str, v: Any) -> str | None:
    if v is None or v == "":
        return None
    if t in NUMBER_TYPES:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return "数値でない"
    elif t in INT_TYPES:
        if isinstance(v, bool) or not isinstance(v, int):
            return "整数でない"
    elif t == "date":
        if isinstance(v, (dt.date, dt.datetime)):
            return None
        if not isinstance(v, str) or not DATE_RE.match(v.strip()):
            return "日付の形でない"
    elif t in STR_TYPES:
        if not isinstance(v, str):
            return "文字列でない（数値など）"
    return None


def _values_at(md: dict, path: str) -> list[Any]:
    """All values at a path (with []). Missing dict levels give None; a missing or empty array
    gives nothing, so required items inside an absent optional array are not reported."""
    cur: list[Any] = [md]
    for part in path.split("."):
        arr = part.endswith("[]")
        name = part[:-2] if arr else part
        nxt: list[Any] = []
        for c in cur:
            v = c.get(name) if isinstance(c, dict) else None
            if arr:
                if isinstance(v, list):
                    nxt.extend(v)
            else:
                nxt.append(v)
        cur = nxt
    return cur


def validate(md: dict, schema: dict) -> list[dict]:
    """Return the problems as [{kind, path, key, value, detail}] (kind is a key of KINDS)."""
    items = schema["items"]
    with_children = schema.get("_array_with_children") or _arrays_with_children(items)
    probs: list[dict] = []

    def add(kind, path, value=None, detail=""):
        probs.append({"kind": kind, "path": path, "key": items.get(path, {}).get("key", ""),
                      "value": value, "detail": detail})

    if not isinstance(md, dict):
        return [{"kind": "array", "path": "", "key": "", "value": type(md).__name__, "detail": "トップが辞書でない"}]

    free: set[str] = set()       # arrays without element definitions (contents not checked)
    reported: set[str] = set()   # paths already reported (their children are skipped)
    for path, v in _walk(md):
        if not path or any(path.startswith(f + "[]") for f in free):
            continue
        if any(path == r or path.startswith(r + ".") or path.startswith(r + "[]") for r in reported):
            continue
        it = items.get(path)
        if it is None:
            parts = path.split(".")
            parent = next((".".join(parts[:n]) for n in range(1, len(parts))
                           if items.get(".".join(parts[:n]), {}).get("type") not in (None, "")), None)
            if parent is not None:
                # A value defined as a leaf (or array) in the schema holds a dict
                reported.add(parent)
                t = items[parent]["type"]
                if t == "array":
                    add("array", parent, None, "スキーマは配列なのに辞書")
                else:
                    add("type", parent, None, f"{t}: 文字列などでなく入れ子（辞書）")
                continue
            root = path.split(".", 1)[0].split("[", 1)[0]
            if root in LOCAL_ROOTS:
                top = ".".join(path.split(".")[:2]).split("[", 1)[0]
                reported.add(top)
                add("local", top, None if top != path or isinstance(v, (dict, list)) else v)
                continue
            # Report at the highest key that the schema does not know
            top = path
            for n in range(1, len(parts) + 1):
                pre = ".".join(parts[:n])
                if not any(p == pre or p.startswith(pre + ".") or p.startswith(pre + "[]") for p in items):
                    top = pre[:-2] if pre.endswith("[]") else pre
                    break
            if top != path and any(p.startswith(path + "[]") for p in items):
                continue
            reported.add(top)
            add("unknown", top, None if top != path or isinstance(v, (dict, list)) else v)
            continue
        t = it["type"]
        if isinstance(v, list):
            if t != "array":
                add("array", path, f"list({len(v)})", f"スキーマは {t} なのに配列")
                reported.add(path)
            elif path not in with_children:
                free.add(path)
            continue
        if t == "array":
            if v is not None:
                add("array", path, v, "スキーマは配列なのに配列でない")
            continue
        why = _type_problem(t, v)
        if why:
            add("type", path, v, f"{t}: {why}")
        if it.get("enum") and v not in (None, "") and str(v) not in it["enum"]:
            add("enum", path, v, "列挙: " + ", ".join(it["enum"]))
    for path, it in items.items():
        if it.get("option") != "required" or path in DEFAULTS:
            continue
        if any(v in (None, "", [], {}) for v in _values_at(md, path)):
            add("required", path, None, it.get("description_ja") or "")
    return probs


# ---------------------------------------------------------------- files
def find_files(target: str | Path) -> list[Path]:
    target = Path(target)
    return [target] if target.is_file() else sorted(target.rglob("metadata.all.yml"))


def check_files(files: Iterable[str | Path], schema: dict) -> list[dict]:
    """validate() each metadata.all.yml (needs PyYAML). Each problem gets "file"; unreadable files give kind "read"."""
    import yaml

    out = []
    for f in map(Path, files):
        try:
            md = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        except Exception as ex:  # noqa: BLE001
            out.append({"kind": "read", "path": "", "key": "", "value": None,
                        "detail": f"読めない: {ex}"[:300], "file": str(f)})
            continue
        for p in validate(md, schema):
            p["file"] = str(f)
            out.append(p)
    return out


def summarize(probs: list[dict], n_files: int) -> list[dict]:
    """Group by (kind, path): count, number of datasets, frequent values, an example file."""
    order = list(KINDS)
    g: dict = collections.OrderedDict()
    for p in sorted(probs, key=lambda p: (order.index(p["kind"]) if p["kind"] in order else 99, p["path"])):
        r = g.setdefault((p["kind"], p["path"]), {
            "kind": p["kind"], "path": p["path"], "key": p["key"], "count": 0, "files": set(),
            "values": collections.Counter(), "detail": p["detail"], "example_file": p.get("file", "")})
        r["count"] += 1
        r["files"].add(p.get("file", ""))
        if p["value"] is not None:
            r["values"][repr(p["value"])[:80]] += 1
    return [{**{k: r[k] for k in ("kind", "path", "key", "count", "detail", "example_file")},
             "datasets": len(r["files"]), "of": n_files,
             "values": ", ".join(f"{v}×{c}" for v, c in r["values"].most_common(5))}
            for r in g.values()]


def write_report_xlsx(path: str | Path, rows: list[dict], probs: list[dict], n_files: int, schema: dict,
                      target: str | Path, proposals: list[dict] | None = None) -> Path:
    """Write check results to Excel (sheets: まとめ, 問題の一覧, 詳細, スキーマ). Needs openpyxl.

    rows = summarize(probs, n_files); probs = check_files(...). proposals: optional [{kind, path, count, proposal, done}].
    """
    import openpyxl
    from openpyxl.styles import Alignment, Font

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "まとめ"
    bold = Font(bold=True)
    ws.append(["スキーマ確認"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append(["作成", dt.datetime.now().isoformat(timespec="seconds")])
    ws.append(["スキーマ", schema.get("source", ""), f"項目 {len(schema['items'])}（必須 "
               f"{sum(1 for i in schema['items'].values() if i.get('option') == 'required')}）"])
    for f in schema.get("fixes", []):
        ws.append(["スキーマの誤記", f, "読むときに直した"])
    ws.append(["対象", str(target), f"metadata {n_files} 件"])
    by_kind = collections.Counter(p["kind"] for p in probs)
    files_kind = collections.defaultdict(set)
    for p in probs:
        files_kind[p["kind"]].add(p.get("file", ""))
    ws.append([])
    ws.append(["問題の種類", "件数", "データセット数", "項目の種類"])
    for c in ws[ws.max_row]:
        c.font = bold
    for k, name in [*KINDS.items(), ("read", "読めない")]:
        if k == "read" and not by_kind.get(k):
            continue
        ws.append([name, by_kind.get(k, 0), len(files_kind.get(k, ())), sum(1 for r in rows if r["kind"] == k)])
    if proposals:
        ws.append([])
        ws.append(["項目ごとの直し方の案"])
        ws.cell(ws.max_row, 1).font = bold
        ws.append(["問題", "項目", "件数", "案", "直したか"])
        for c in ws[ws.max_row]:
            c.font = bold
        for p in proposals:
            ws.append([p.get("kind", ""), p.get("path", ""), p.get("count", ""), p.get("proposal", ""), p.get("done", "")])
            ws.cell(ws.max_row, 4).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDE", (22, 46, 14, 90, 16)):
        ws.column_dimensions[col].width = w

    ws2 = wb.create_sheet("問題の一覧")
    ws2.append(["問題", "項目（パス）", "スキーマの Key name", "件数", "データセット数", "全体", "内容", "値（多い順）", "例"])
    for c in ws2[1]:
        c.font = bold
    for r in rows:
        ws2.append([KINDS.get(r["kind"], r["kind"]), r["path"], r["key"], r["count"], r["datasets"], r["of"],
                    r["detail"], r["values"], r["example_file"]])
    for col, w in zip("ABCDEFGHI", (18, 52, 46, 8, 12, 8, 40, 50, 80)):
        ws2.column_dimensions[col].width = w
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = ws2.dimensions

    ws3 = wb.create_sheet("詳細")
    ws3.append(["問題", "項目（パス）", "値", "内容", "ファイル"])
    for c in ws3[1]:
        c.font = bold
    for p in probs[:200000]:
        ws3.append([KINDS.get(p["kind"], p["kind"]), p["path"], "" if p["value"] is None else str(p["value"])[:200],
                    p["detail"], p.get("file", "")])
    ws3.freeze_panes = "A2"
    ws3.auto_filter.ref = ws3.dimensions

    ws4 = wb.create_sheet("スキーマ")
    ws4.append(["項目（パス）", "Key name", "カテゴリ", "Option", "Data type", "Enum", "説明"])
    for c in ws4[1]:
        c.font = bold
    for p, it in schema["items"].items():
        ws4.append([p, it.get("key", ""), it.get("category", ""), it.get("option", ""), it.get("type", ""),
                    ",".join(it.get("enum") or []), it.get("description_ja", "")])
    path = Path(path)
    wb.save(path)
    return path


# ---------------------------------------------------------------- command line
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m elabftw_toolkit.benten_schema",
                                 description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check metadata.all.yml files")
    c.add_argument("target", help="a metadata.all.yml or a folder (all metadata.all.yml below it)")
    c.add_argument("--schema", help="schema .json or .xlsx (default: bundled benten_schema.json)")
    c.add_argument("--raw", action="store_true", help="do not apply SCHEMA_FIXES")
    c.add_argument("--examples", type=int, default=3, help="example files per kind")
    c.add_argument("--json", help="write the summary to this JSON file")
    c.add_argument("--xlsx", help="write the results to this Excel file (needs openpyxl)")
    e = sub.add_parser("export-json", help="convert the Excel schema to JSON")
    e.add_argument("xlsx")
    e.add_argument("-o", "--out", required=True)
    x = sub.add_parser("export-xlsx", help="write a JSON schema (default: the bundled one) as Excel")
    x.add_argument("json", nargs="?", help="schema JSON (default: bundled benten_schema.json)")
    x.add_argument("-o", "--out", required=True)
    j = sub.add_parser("export-jsonschema", help="write a JSON Schema for editors (VS Code YAML extension)")
    j.add_argument("schema", nargs="?", help="schema .json or .xlsx (default: bundled benten_schema.json)")
    j.add_argument("-o", "--out", required=True)
    j.add_argument("--loose", action="store_true", help="do not tell numbers and strings apart, allow unknown keys")
    a = ap.parse_args(argv)

    if a.cmd == "export-jsonschema":
        js = to_json_schema(load_schema(a.schema), strict=not a.loose)
        Path(a.out).write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
        print(a.out)
        return 0
    if a.cmd == "export-xlsx":
        print(write_xlsx_schema(load_schema(a.json, raw=True), a.out))
        return 0
    if a.cmd == "export-json":
        s = load_xlsx(a.xlsx)
        Path(a.out).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{a.out}: {len(s['items'])} items")
        if s["duplicates"]:
            print("  duplicate Key names (first one used):", ", ".join(s["duplicates"]))
        return 0

    schema = load_schema(a.schema, raw=a.raw)
    files = find_files(a.target)
    probs = check_files(files, schema)
    rows = summarize(probs, len(files))
    print(f"schema {schema.get('source', '')} ({len(schema['items'])} items)  metadata.all.yml {len(files)} files")
    for f in schema["fixes"]:
        print("  schema fix applied:", f)
    by_kind = collections.Counter(p["kind"] for p in probs)
    for k, name in [*KINDS.items(), ("read", "読めない")]:
        rs = [r for r in rows if r["kind"] == k]
        if not rs:
            continue
        print(f"\n[{name}] {by_kind[k]} ({len({p['file'] for p in probs if p['kind'] == k})} datasets, {len(rs)} items)")
        for r in rs:
            vals = f"  values {r['values']}" if r["values"] else ""
            print(f"  {r['path']}  {r['datasets']}/{len(files)}  {r['detail']}{vals}")
        for p in [p for p in probs if p["kind"] == k][:a.examples]:
            print(f"    e.g. {p['file']}")
    if not probs:
        print("no problems")
    if a.json:
        Path(a.json).write_text(json.dumps({"files": len(files), "summary": rows}, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    if a.xlsx:
        print("\n=>", write_report_xlsx(a.xlsx, rows, probs, len(files), schema, a.target))
    return 1 if any(p["kind"] != "local" for p in probs) else 0


if __name__ == "__main__":
    sys.exit(main())
