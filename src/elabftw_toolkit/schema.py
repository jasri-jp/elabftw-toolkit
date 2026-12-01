r"""Check that an entry's fields (metadata.extra_fields) follow a schema.

    from elabftw_toolkit.schema import Schema

    schema = Schema.load("eln_schema.json")         # JSON or Excel (if openpyxl is installed)
    result = schema.validate({"purity": "99.9", "mass": "abc"}, category="原料")
    result.ok          # True if there are no errors (warnings are allowed)
    result.errors      # list of error Issues
    result.to_frame()  # as a table

    elab.items.entry(5).fields.validate(schema)     # check the entry's current fields

What is checked (following eLabFTW's extra field types):
  必須   : a required ("required" / True) field is missing or empty
  型     : text / number / date / datetime-local / time / select / radio / checkbox /
           url / email / items / experiments / users (items, experiments and users are numeric IDs;
           "link" is treated as items)
  列挙   : a value outside enum ("a|b" or ["a", "b"])
  規則   : rules ("range:0-100; regex:^Q\d+$" or ["range:0-100", ...])
  定義   : when the entry's extra_fields (with definitions) are passed, also check the ELN type, unit and options
  リンク : for items / experiments fields with target_category (enum in the BENTEN format),
           check the category of the linked entry when resolve is passed

Built-in rules (no domain knowledge such as chemistry; add what you need with register_rule()):
  range:lo-hi  regex:pattern  date  datetime  doi  email  no_placeholder  pair:other_field

Custom rules:
    def cas(value, arg, ctx):           # return a string (or a list of strings) if there is a problem
        if not re.fullmatch(r"\d{2,7}-\d{2}-\d", value):
            return "not a CAS number"
    schema.register_rule("cas", cas)

Severity: an error stops the write. A warning is only reported.
A field's severity ("誤り"/"注意"/"error"/"warning") applies to problems found by rules and enum.
Missing required fields and wrong types are always errors.
"""
from __future__ import annotations

import datetime as dt
import inspect
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "ERROR",
    "WARNING",
    "Issue",
    "ValidationResult",
    "SchemaError",
    "FieldSpec",
    "CategorySchema",
    "Schema",
    "RuleContext",
    "ELAB_FIELD_TYPES",
    "LINK_TYPES",
]

ERROR = "error"
WARNING = "warning"
_SEVERITY = {
    "error": ERROR, "err": ERROR, "誤り": ERROR, "エラー": ERROR,
    "warning": WARNING, "warn": WARNING, "注意": WARNING, "警告": WARNING,
}
SEVERITY_LABEL_JA = {ERROR: "誤り", WARNING: "注意"}

ELAB_FIELD_TYPES = {
    "text", "number", "date", "datetime-local", "time", "select", "radio", "checkbox",
    "url", "email", "items", "experiments", "users",
}
LINK_TYPES = {"items", "experiments", "users"}
_TYPE_ALIASES = {"link": "items", "item": "items", "experiment": "experiments", "datetime": "datetime-local"}

PLACEHOLDERS = {"-", "－", "--", "---", "ー", "無し", "なし", "None", "none", "N/A", "n/a", "?", "不明"}

# Excel column name -> schema key (the Japanese and English column names of BENTEN's eln_schema.xlsx)
EXCEL_COLUMNS = {
    "項目名": "name", "必須": "required", "型": "type", "単位": "unit", "列挙": "enum",
    "確かめ": "rules", "規則": "rules", "重さ": "severity", "リンク先のカテゴリ": "target_category",
    "説明（日本語）": "desc_ja", "説明（英語）": "desc_en", "例": "example", "公開": "public",
}
EXCEL_CATEGORY_COLUMNS = {
    "シート": "sheet", "ELN のカテゴリ": "category", "種類": "kind", "テンプレート": "template",
    "テンプレート ID": "template_id",
}


def severity_of(value: Any, default: str = ERROR) -> str:
    """Convert "誤り" / "注意" / "error" / "warning" and similar to ERROR / WARNING."""
    if value is None or str(value).strip() == "":
        return default
    s = str(value).strip().lower()
    if s not in _SEVERITY:
        raise ValueError(f"Unknown severity: {value!r} (use error/warning or 誤り/注意)")
    return _SEVERITY[s]


def normalize_type(t: Any) -> str:
    """Lowercase a field type name and map aliases to the canonical name (text if omitted)."""
    t = str(t or "text").strip().lower()
    return _TYPE_ALIASES.get(t, t)


def _s(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or v == [] or v == {}


def _split(v: Any, sep: str) -> list[str]:
    if v is None:
        return []
    if isinstance(v, (list, tuple, set)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v).split(sep) if x.strip()]


# -----------------------------------------------------------------------------
# Results
# -----------------------------------------------------------------------------

@dataclass
class Issue:
    """One problem found."""

    field: str
    kind: str          # 必須 / 型 / 列挙 / rule name / 定義 / リンク先, etc.
    severity: str      # ERROR / WARNING
    message: str
    value: Any = None
    category: str | None = None
    entry: str | None = None   # e.g. "items/5" (used when checking a Plan)

    @property
    def severity_ja(self) -> str:
        """Return the severity in Japanese (誤り / 注意)."""
        return SEVERITY_LABEL_JA.get(self.severity, self.severity)

    def to_dict(self) -> dict[str, Any]:
        """Return as a dict."""
        return asdict(self)

    def __str__(self) -> str:
        where = f"{self.entry} " if self.entry else ""
        val = f" (value: {self.value!r})" if self.value not in (None, "") else ""
        return f"[{self.severity}] {where}{self.field}: {self.message}{val}"


class ValidationResult(list):
    """A list of Issues, with ok, errors, warnings, to_frame() and more."""

    @property
    def errors(self) -> list[Issue]:
        """List of errors (ERROR) only."""
        return [i for i in self if i.severity == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        """List of warnings (WARNING) only."""
        return [i for i in self if i.severity == WARNING]

    @property
    def ok(self) -> bool:
        """True if there are no errors (warnings are allowed)."""
        return not self.errors

    def to_records(self) -> list[dict[str, Any]]:
        """Return the problems as a list of dicts."""
        return [i.to_dict() for i in self]

    def to_frame(self):
        """Return the problems as a pandas DataFrame."""
        import pandas as pd

        cols = ["entry", "category", "field", "severity", "kind", "message", "value"]
        return pd.DataFrame(self.to_records(), columns=cols)

    def raise_for_errors(self) -> ValidationResult:
        """Raise SchemaError if there are errors; otherwise return self."""
        if self.errors:
            raise SchemaError(self)
        return self

    def __str__(self) -> str:
        if not self:
            return "no problems"
        return "\n".join(str(i) for i in self)


class SchemaError(ValueError):
    """Schema validation found errors (the write was stopped). The result is in issues."""

    def __init__(self, issues: ValidationResult) -> None:
        self.issues = issues
        errors = issues.errors
        head = f"Schema validation found {len(errors)} error(s) (nothing was written)"
        super().__init__(head + "\n" + "\n".join(str(i) for i in errors[:20]))


# -----------------------------------------------------------------------------
# Schema
# -----------------------------------------------------------------------------

@dataclass
class FieldSpec:
    """The rules for one field."""

    name: str
    type: str = "text"
    required: bool = False
    unit: str = ""
    enum: list[str] = field(default_factory=list)
    enum_ref: str = ""            # an enum the toolkit does not know, such as "vocab:xxx" (checked by a rule)
    rules: list[str] = field(default_factory=list)
    severity: str = ERROR
    target_category: str = ""     # category of the linked entry for items / experiments fields
    automatic: bool = False       # filled in automatically (not reported as missing even if required)
    extra: dict[str, Any] = field(default_factory=dict)  # kept as is: descriptions, public flag, etc.

    @classmethod
    def from_dict(cls, name: str, d: Mapping[str, Any]) -> FieldSpec:
        """Create from one field (dict) of a schema file."""
        d = dict(d)
        t = normalize_type(d.get("type"))
        req = d.get("required", False)
        automatic = False
        if isinstance(req, str):
            r = req.strip().lower()
            automatic = r == "automatic"
            req = r in ("required", "true", "yes", "1", "必須", "○")
        enum_raw = d.get("enum", d.get("options", ""))
        target = _s(d.get("target_category"))
        enum: list[str] = []
        enum_ref = ""
        if t in LINK_TYPES and enum_raw and not target:
            target = _s(enum_raw)   # BENTEN format: the "enum" of a link field is the target category
        elif isinstance(enum_raw, str) and ":" in enum_raw and "|" not in enum_raw:
            enum_ref = enum_raw.strip()
        else:
            enum = _split(enum_raw, "|")
        rules = _split(d.get("rules", ""), ";")
        if d.get("min") is not None or d.get("max") is not None:
            rules.append(f"range:{_s(d.get('min'))}-{_s(d.get('max'))}")
        if d.get("pattern"):
            rules.append(f"regex:{d['pattern']}")
        known = {"name", "type", "required", "unit", "enum", "options", "rules", "severity",
                 "target_category", "min", "max", "pattern"}
        return cls(
            name=name,
            type=t,
            required=bool(req),
            unit=_s(d.get("unit")),
            enum=enum,
            enum_ref=enum_ref,
            rules=rules,
            severity=severity_of(d.get("severity")),
            target_category=target,
            automatic=automatic,
            extra={k: v for k, v in d.items() if k not in known},
        )


@dataclass
class CategorySchema:
    """The field rules for one category (template)."""

    name: str
    category: str = ""            # ELN category name (category_title)
    kind: str = ""                # items / experiments
    fields: dict[str, FieldSpec] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)
    strict: bool = False          # if True, fields not in the schema are reported as warnings

    @classmethod
    def from_dict(cls, name: str, d: Mapping[str, Any]) -> CategorySchema:
        """Create from one category (dict) of a schema file."""
        fields = d.get("fields") or {}
        if isinstance(fields, list):
            fields = {f["name"]: f for f in fields}
        known = {"fields", "category", "kind", "strict"}
        return cls(
            name=name,
            category=_s(d.get("category")) or name,
            kind=_s(d.get("kind")),
            fields={k: FieldSpec.from_dict(k, v) for k, v in fields.items()},
            extra={k: v for k, v in d.items() if k not in known},
            strict=bool(d.get("strict", True)),
        )


@dataclass
class RuleContext:
    """What is passed to a custom rule."""

    field: str
    spec: FieldSpec
    values: dict[str, Any]        # {field name: value} of the same entry
    category: CategorySchema
    resolve: Callable | None = None
    context: dict[str, Any] = field(default_factory=dict)

    def value_of(self, name: str) -> Any:
        """Return the value of another field of the same entry (None if absent)."""
        return self.values.get(name)

    def lookup(self, entity_id: Any, kind: str = "items") -> dict | None:
        """Read the linked entry (dict). Only works when resolve was passed; otherwise None."""
        return _call_resolve(self.resolve, entity_id, kind)


RuleFunc = Callable[[Any, str, RuleContext], Any]


def _call_resolve(resolve: Callable | None, entity_id: Any, kind: str = "items") -> dict | None:
    """Call resolve whether it takes (id) or (id, kind)."""
    if resolve is None or not str(entity_id).strip().isdigit():
        return None
    try:  # call with (id, kind) if it has 2+ parameters without defaults (a 1-parameter form like dict.get gets id only)
        n = len([p for p in inspect.signature(resolve).parameters.values()
                 if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty])
    except (TypeError, ValueError):
        n = 1
    try:
        got = resolve(int(entity_id), kind) if n >= 2 else resolve(int(entity_id))
    except Exception:  # if it cannot be read, treat it as missing
        return None
    return got if isinstance(got, Mapping) else None


# -- Built-in rules (general ones, without domain knowledge)

def _rule_range(v, arg, ctx):
    lo, _, hi = arg.partition("-")
    if arg.startswith("-"):   # basic support for a negative lower bound such as "-5-10"
        m = re.fullmatch(r"(-?[\d.eE+]*)-(-?[\d.eE+]*)", arg)
        lo, hi = (m.group(1), m.group(2)) if m else (lo, hi)
    try:
        x = float(str(v).strip())
    except ValueError:
        return None
    if (lo and x < float(lo)) or (hi and x > float(hi)):
        return f"outside the range ({arg})"
    return None


def _rule_regex(v, arg, ctx):
    if not re.search(arg, str(v).strip()):
        return f"does not match the required pattern ({arg})"
    return None


def _rule_date(v, arg, ctx):
    try:
        d = dt.date.fromisoformat(str(v).strip())
    except ValueError:
        return "not a valid date (YYYY-MM-DD)"
    if arg:
        lo, _, hi = arg.partition("~")
        today = dt.date.today().isoformat()
        lo = today if lo == "today" else lo
        hi = today if hi == "today" else hi
        if (lo and d < dt.date.fromisoformat(lo)) or (hi and d > dt.date.fromisoformat(hi)):
            return f"{lo or '…'} to {hi or '…'}: date out of range"
    return None


def _rule_datetime(v, arg, ctx):
    s = str(v).strip()
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt.datetime.strptime(s, f)
            return None
        except ValueError:
            pass
    return "not a date and time (such as YYYY-MM-DD HH:MM:SS)"


def _rule_doi(v, arg, ctx):
    if not re.fullmatch(r"https://doi\.org/10\.\d{4,9}/\S+", str(v).strip()):
        return "not in the form https://doi.org/10.…/…"
    return None


def _rule_email(v, arg, ctx):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(v).strip()):
        return "not in the form of an email address"
    return None


def _rule_no_placeholder(v, arg, ctx):
    s = str(v).strip()
    if s in PLACEHOLDERS:
        return f'"{s}" is a placeholder for an empty value (leave it empty)'
    return None


def _rule_pair(v, arg, ctx):
    if _empty(v) != _empty(ctx.value_of(arg)):
        return f"{ctx.field} and {arg}: only one of the two is filled in"
    return None


_rule_pair.check_empty = True  # called even when the value is empty

BUILTIN_RULES: dict[str, RuleFunc] = {
    "range": _rule_range,
    "regex": _rule_regex,
    "date": _rule_date,
    "datetime": _rule_datetime,
    "doi": _rule_doi,
    "email": _rule_email,
    "no_placeholder": _rule_no_placeholder,
    "pair": _rule_pair,
}


def _check_type(t: str, v: Any, spec: FieldSpec) -> str | None:
    """Return the reason if the value does not match the type."""
    if isinstance(v, list):
        if t not in ("select", "users"):
            return "value is a list (only select allows multiple values)"
        bad = [x for x in v if _check_type(t, x, spec)]
        return _check_type(t, bad[0], spec) if bad else None
    s = str(v).strip()
    if t == "number":
        try:
            float(s)
        except ValueError:
            return "not a number"
    elif t == "date":
        try:
            dt.date.fromisoformat(s)
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
                raise ValueError
        except ValueError:
            return "not a date (YYYY-MM-DD)"
    elif t == "datetime-local":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?", s):
            return "not a date and time (YYYY-MM-DDTHH:MM)"
    elif t == "time":
        if not re.fullmatch(r"\d{2}:\d{2}(:\d{2})?", s):
            return "not a time (HH:MM)"
    elif t == "url":
        if not re.match(r"https?://\S+$", s):
            return "not a URL"
    elif t == "email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", s):
            return "not an email address"
    elif t == "checkbox":
        if s not in ("on", "off", ""):
            return "not a checkbox value (on)"
    elif t in LINK_TYPES:
        if not re.fullmatch(r"\d+", s):
            return f"{t} link expected (a numeric ID)"
    return None


class Schema:
    """Field rules (per category) and validation rules."""

    def __init__(self, categories: Mapping[str, CategorySchema] | None = None, *, source: str = "") -> None:
        self.categories: dict[str, CategorySchema] = dict(categories or {})
        self.source = source
        self.rules: dict[str, RuleFunc] = dict(BUILTIN_RULES)
        self.enum_resolvers: dict[str, Callable[[str], Any]] = {}

    def __repr__(self) -> str:
        return f"Schema({', '.join(self.categories)}{' from ' + self.source if self.source else ''})"

    # -- Create and load

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], *, source: str = "") -> Schema:
        """Create a schema from a dict.

        Two forms:
          Multiple categories (same as BENTEN's eln_schema.json):
            {"categories": {"原料": {"category": "XAFS標準試料・原料", "kind": "items",
                                    "fields": {"name": {"required": "required", "type": "text", ...}}}}}
          A single category:
            {"fields": {"purity": {"type": "number", "min": 0, "max": 100}}}
        """
        if "categories" in d:
            cats = {k: CategorySchema.from_dict(k, v) for k, v in (d["categories"] or {}).items()}
        elif "fields" in d:
            name = _s(d.get("name") or d.get("category")) or "default"
            cats = {name: CategorySchema.from_dict(name, d)}
        else:
            raise ValueError("The schema has neither categories nor fields")
        return cls(cats, source=source or _s(d.get("source")))

    @classmethod
    def load(cls, path: str | Path) -> Schema:
        """Load a schema from JSON (.json) or Excel (.xlsx; requires openpyxl)."""
        path = Path(path)
        if path.suffix.lower() in (".xlsx", ".xlsm"):
            return cls.from_excel(path)
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")), source=path.name)

    @classmethod
    def from_excel(cls, path: str | Path) -> Schema:
        """Load a schema from Excel.

        If there is a "category" sheet, read the sheet named in each of its rows (シート, ELN のカテゴリ,
        種類, ...) (the format of BENTEN's eln_schema.xlsx). Otherwise, the first sheet is one category.
        Row 1 of each sheet holds the column names (項目名, 必須, 型, 単位, 列挙, 確かめ, 重さ, ... or
        name / required / type / unit / enum / rules / severity / target_category).
        """
        try:
            import openpyxl
        except ImportError as exc:  # pragma: no cover
            raise ImportError("Reading an Excel schema requires openpyxl (pip install openpyxl)") from exc

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

        def rows_of(ws, columns):
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                return []
            head = [_s(h) for h in rows[0]]
            keys = [columns.get(h, h if h in columns.values() else None) for h in head]
            out = []
            for r in rows[1:]:
                rec = {k: _s(v) for k, v in zip(keys, r) if k}
                if any(rec.values()):
                    out.append(rec)
            return out

        cats: dict[str, dict] = {}
        if "category" in wb.sheetnames:
            for rec in rows_of(wb["category"], EXCEL_CATEGORY_COLUMNS):
                if rec.get("sheet"):
                    cats[rec["sheet"]] = {**rec, "fields": {}}
        else:
            ws = wb[wb.sheetnames[0]]
            cats[ws.title] = {"sheet": ws.title, "fields": {}}
        for sheet, cat in cats.items():
            for rec in rows_of(wb[sheet], EXCEL_COLUMNS):
                if rec.get("name"):
                    cat["fields"][rec["name"]] = rec
        return cls.from_dict({"categories": cats}, source=Path(path).name)

    # -- Rules

    def register_rule(self, name: str, func: RuleFunc, *, check_empty: bool = False) -> Schema:
        """Add a custom rule (replaces a built-in rule of the same name).

        func(value, arg, ctx): value is the field value, arg is the arg of "name:arg" ("" if none),
        and ctx is a RuleContext (other field values, reading linked entries, etc.).
        Return None (or "" / False) if there is no problem, or a string or list of strings if there is.
        Returning a (severity, message) tuple sets that severity (such as "warning").
        With check_empty=True, the rule is called even when the value is empty (for rules like
        "only one of the two is filled in").
        """
        if check_empty:
            func.check_empty = True  # type: ignore[attr-defined]
        self.rules[name] = func
        return self

    def rule(self, name: str, *, check_empty: bool = False):
        """Decorator version of register_rule (@schema.rule("cas"))."""

        def deco(func):
            self.register_rule(name, func, check_empty=check_empty)
            return func

        return deco

    def register_enum(self, ref: str, resolver: Callable[[str], Any]) -> Schema:
        """Add an external enum such as "vocab:xxx". resolver(ref) returns the set of allowed values."""
        self.enum_resolvers[ref] = resolver
        return self

    # -- Categories

    def category(self, name: str | None = None) -> CategorySchema:
        """Look up by sheet name (name in the schema) or ELN category name. name may be omitted if there is only one."""
        if name is None:
            if len(self.categories) == 1:
                return next(iter(self.categories.values()))
            raise ValueError(f"Specify a category ({', '.join(self.categories)})")
        if name in self.categories:
            return self.categories[name]
        for c in self.categories.values():
            if c.category == name:
                return c
        raise KeyError(f"Category not in the schema: {name} ({', '.join(self.categories)})")

    def has_category(self, name: str | None) -> bool:
        """Whether the category (schema name or ELN category name) is in the schema."""
        try:
            self.category(name)
            return True
        except (KeyError, ValueError):
            return False

    # -- Validation

    def validate(
        self,
        fields: Mapping[str, Any],
        category: str | None = None,
        *,
        resolve: Callable | None = None,
        context: dict[str, Any] | None = None,
        partial: bool = False,
        entry: str | None = None,
    ) -> ValidationResult:
        """Check the fields and return a ValidationResult.

        fields   : {field name: value} or an entry's extra_fields ({field name: {"type", "value", "unit", ...}}).
                   With definitions, the ELN type, unit and options are also checked.
        category : the name in the schema or the ELN category name (may be omitted if the schema has one category).
        resolve  : ID -> entry (dict). resolve(id) or resolve(id, kind) (kind as a parameter without a default).
                   Used to check the category of linked entries.
        context  : passed to custom rules (RuleContext.context).
        partial  : if True, fields not in fields are not checked (for checking before a partial write).
        """
        cat = self.category(category)
        out = ValidationResult()

        def issue(name, kind, sev, msg, value=None):
            out.append(Issue(name, kind, sev, msg, value, cat.category or cat.name, entry))

        defs = any(isinstance(v, dict) for v in fields.values())
        values = {k: (v.get("value") if isinstance(v, dict) else v) for k, v in fields.items()}

        for name, spec in cat.fields.items():
            if name not in fields:
                if partial or spec.automatic:
                    continue
                if spec.required:
                    issue(name, "必須", ERROR, "required field is missing")
                    continue
                if defs:
                    issue(name, "定義", WARNING, "the entry has no such field (add it with its template definition)")
                ctx = RuleContext(name, spec, values, cat, resolve, dict(context or {}))
                for rule in spec.rules:  # rules checked even when empty (pair, etc.)
                    r, _, arg = rule.partition(":")
                    func = self.rules.get(r.strip())
                    if func is not None and getattr(func, "check_empty", False):
                        self._apply(func, r.strip(), None, arg.strip(), ctx, spec, issue)
                continue
            raw = fields[name]
            v = values[name]
            if isinstance(raw, dict):
                self._check_definition(spec, raw, issue)
            ctx = RuleContext(name, spec, values, cat, resolve, dict(context or {}))
            if _empty(v):
                if spec.required and not spec.automatic:
                    issue(name, "必須", ERROR, "required field is empty")
                for rule in spec.rules:
                    r, _, arg = rule.partition(":")
                    func = self.rules.get(r.strip())
                    if func is not None and getattr(func, "check_empty", False):
                        self._apply(func, r.strip(), v, arg.strip(), ctx, spec, issue)
                continue
            why = _check_type(spec.type, v, spec)
            if why:
                issue(name, "型", ERROR, why, v)
                continue
            if spec.enum and spec.type not in LINK_TYPES:
                vs = v if isinstance(v, list) else [v]
                bad = [x for x in vs if str(x).strip() not in spec.enum]
                if bad:
                    issue(name, "列挙", spec.severity, "not an allowed value (" + " / ".join(spec.enum) + ")", v)
            if spec.enum_ref and spec.enum_ref in self.enum_resolvers:
                allowed = {str(a) for a in self.enum_resolvers[spec.enum_ref](spec.enum_ref)}
                if str(v).strip() not in allowed:
                    issue(name, "列挙", spec.severity, f"{spec.enum_ref} does not contain the value", v)
            if spec.type in ("items", "experiments") and spec.target_category and resolve is not None:
                target = _call_resolve(resolve, v, spec.type)
                if not target:
                    issue(name, "リンク先", ERROR, f"linked entry {spec.type}/{v} does not exist (or cannot be read)", v)
                elif _s(target.get("category_title")) != spec.target_category:
                    issue(name, "リンク先", ERROR,
                          f"linked entry {spec.type}/{v} has category \"{target.get('category_title')}\""
                          f" (expected \"{spec.target_category}\")", v)
            for rule in spec.rules:
                r, _, arg = rule.partition(":")
                r = r.strip()
                func = self.rules.get(r)
                if func is None:
                    issue(name, "スキーマ", WARNING, f"unregistered rule {r} (add it with register_rule)", v)
                    continue
                self._apply(func, r, v, arg.strip(), ctx, spec, issue)

        if defs and cat.strict and not partial:
            for name in fields:
                if name not in cat.fields:
                    issue(name, "スキーマに無い項目", WARNING, "field not in the schema (add it, or remove it from the ELN)")
        return out

    @staticmethod
    def _check_definition(spec: FieldSpec, raw: dict, issue) -> None:
        et = normalize_type(raw.get("type"))
        if et != spec.type:
            issue(spec.name, "定義", ERROR, f"ELN type is {raw.get('type') or 'text'} (schema: {spec.type})")
        if spec.type == "number" and spec.unit and _s(raw.get("unit")) != spec.unit:
            issue(spec.name, "定義", ERROR, f"ELN unit is \"{_s(raw.get('unit'))}\" (schema: \"{spec.unit}\")")
        if spec.type in ("select", "radio") and spec.enum and raw.get("options"):
            extra = set(map(str, raw.get("options") or [])) - set(spec.enum)
            if extra:
                issue(spec.name, "定義", WARNING, f"ELN options include values not in the schema: {sorted(extra)}")

    @staticmethod
    def _apply(func, rule_name, v, arg, ctx, spec, issue) -> None:
        if isinstance(v, str) and v.strip() in PLACEHOLDERS and rule_name not in ("no_placeholder", "pair"):
            return  # placeholders for empty values are checked by no_placeholder
        got = func(v, arg, ctx)
        if not got:
            return
        for g in got if isinstance(got, list) else [got]:
            if isinstance(g, Issue):
                issue(g.field or spec.name, g.kind, g.severity, g.message, g.value)
            elif isinstance(g, tuple):
                issue(spec.name, rule_name, severity_of(g[0]), str(g[1]), v)
            elif g:
                issue(spec.name, rule_name, spec.severity, str(g), v)

    def validate_entry(self, entry: Mapping[str, Any], category: str | None = None, **kwargs) -> ValidationResult:
        """Check an entry (dict) read from the API. If category is omitted, the entry's category_title is used.

        Passing kind="items" or similar makes the entry column of the result "items/5".
        """
        from .fields import metadata_of

        cat = category or entry.get("category_title")
        defs = metadata_of(dict(entry)).get("extra_fields") or {}
        kind = kwargs.pop("kind", None) or "entry"
        label = f"{kind}/{entry.get('id')}" if entry.get("id") is not None else None
        kwargs.setdefault("entry", label)
        return self.validate(defs, cat, **kwargs)
