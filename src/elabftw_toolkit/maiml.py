"""General-purpose building blocks for exporting eLabFTW entries to MaiML (JIS K 0200).

The JSON metadata in eLabFTW (extra_fields) is the source of truth; MaiML (XML) is generated from it
as a format for handing data over and connecting it.
This module only has facility-independent parts; the caller decides which field maps to which
MaiML key (the mapping table).

Main parts
  - ``extra_fields(entry)``          : return an entry's extra_fields as {name: value}
  - ``FieldMap`` / ``props_from_fields`` : build properties from a mapping table (ELN field -> MaiML key, type, unit, description)
  - ``stable_uuid(base, *parts)``    : a uuid (UUIDv5) derived from an ELN entry; the same value every time it is regenerated
  - ``qname(text)``                  : convert to a form usable as a MaiML name (xs:QName)
  - ``insertions_from_uploads(...)`` : turn an entry's uploads (with SHA-256) into MaiML insertions
  - ``MaimlBuilder``                 : build document / protocol (PNML steps) / data / eventLog
  - ``dump_and_validate(root, path)``: write out and validate against the bundled MaiML-Schema and extra rules
  - ``read(source)``                 : summarize an existing MaiML file as a dict (no pymaiml needed)
  - ``check(paths)``                 : check files and the links between them (``<parent>`` uuid and hash, the same
                                       material in parent and child); command ``python -m elabftw_toolkit.maiml check``

Example::

    from elabftw_toolkit import maiml
    b = maiml.MaimlBuilder(namespaces={"ex": "https://example.org/ns#"})
    b.document("measurement_1", "Measurement 1", uuid=maiml.stable_uuid(site, "experiments", 12, "maiml"),
               owner=("ORG", "Example Org"), vendor=("FAC", "Example Facility"), instrument=("BL1", "Beamline 1"))
    b.flow("meas", places=[("sample", "Sample"), ("spec", "Spectrum")], transitions=[("measure", "Measure")],
           arcs=[("place-sample", "tr-measure"), ("tr-measure", "place-spec")])
    b.method("XAS", "X-ray absorption spectroscopy", properties=[b.uri("panet:technique", "http://purl.org/pan-science/PaNET/PaNET01196")],
             materials=[("sample", "Sample")], results=[("spec", "Spectrum")])
    b.material("mat-sample", "sample", "Ag2CO3", props=maiml.props_from_fields(fields, FMAP), uuid=...)
    b.result("res-spec", "spec", "spectrum", insertions=maiml.insertions_from_uploads(entry, "ex:data/"))
    b.event("measure", props=[...])
    root = b.build()
    result = maiml.dump_and_validate(root, "out.maiml", namespaces=b.namespaces)

Requires: ``pip install elabftw-toolkit[maiml]`` (pymaiml; the MaiML-Schema XSD is copyrighted by JAIMA and is used unmodified)
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import re
import unicodedata
import uuid as _uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

LIFECYCLE_NS = "http://www.xes-standard.org/lifecycle.xesext#"
# base for the uuids of owner / vendor / instrument / creator (stable_uuid(ENTITY_UUID_BASE, role, id))
ENTITY_UUID_BASE = "urn:elabftw-toolkit:maiml"


def _require():
    try:
        import maiml_domain as m
        import pymaiml  # noqa: F401
    except ImportError as e:  # pragma: no cover
        raise ImportError("Exporting MaiML requires pymaiml: pip install 'elabftw-toolkit[maiml]'") from e
    import maiml_domain as m
    return m


# ---------------------------------------------------------------- ELN side
# extra_fields / extra_field_units live in fields.py (imported so they can be used from here too)
from .fields import extra_field_units, extra_fields  # noqa: F401


def has_value(v) -> bool:
    """Whether a value is present (None, empty string, empty list and the string "None" count as absent)."""
    return v not in (None, "", [], "None")


# ---------------------------------------------------------------- Names, uuids and hashes
def qname(text) -> str:
    """Convert to a form usable as a MaiML name (xs:QName).

    Characters that are not allowed are replaced with _ (keep the original name in description).
    Full-width letters and digits (e.g. the "ｌ" in "CuCｌ") are not valid XSD names, so they are
    first normalized to half-width with NFKC.
    """
    s = unicodedata.normalize("NFKC", str(text or "unnamed"))
    s = re.sub(r"[^\w.\-]", "_", s, flags=re.UNICODE).strip("_") or "unnamed"
    return s if re.match(r"[^\W\d]", s) else "x_" + s


def stable_uuid(base: str, *parts) -> str:
    """A uuid (UUIDv5) derived from base (e.g. https://eln.example.org) and parts (e.g. "items", 123).

    The same entry gets the same uuid in every file and every export, so files can be linked mechanically.
    """
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, "/".join([base.rstrip("/")] + [str(p) for p in parts])))


def sha256_file(path: str | Path) -> bytes:
    """Return the SHA-256 of a file as bytes (large files are read in chunks)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.digest()


# ---------------------------------------------------------------- Mapping table -> property
@dataclass(frozen=True)
class FieldMap:
    """Map one ELN field to one MaiML property.

    field : extra_fields field name (may be empty when passing the value directly with value=)
    key   : MaiML key (with prefix, e.g. "ex:chemical_formula")
    type  : "string" / "float" / "int" / "uri" / "datetime"
    unit  : unit (defaults to the unit of the ELN field)
    description : description (any language)
    """
    field: str
    key: str
    type: str = "string"
    unit: str | None = None
    description: str | None = None


def prop(key: str, value, type: str = "string", unit: str | None = None, description: str | None = None):
    """Build a MaiML property from one value.

    Returns None if there is no value. Values that cannot be converted to float / int are stored as strings.
    """
    m = _require()
    if not has_value(value):
        return None
    cls = {"string": m.StringType, "float": m.FloatType, "int": m.IntType, "uri": m.UriType, "datetime": m.DateTimeType}[type]
    if type in ("float", "int"):
        try:
            value = float(value) if type == "float" else int(float(value))
        except (TypeError, ValueError):
            cls, type = m.StringType, "string"
    if type == "datetime" and isinstance(value, str):
        try:
            value = _dt.datetime.fromisoformat(value)
        except ValueError:
            cls, type = m.StringType, "string"
    kw = {"key": key, "value": value if type != "string" else str(value), "description": description}
    if type in ("float", "int") and unit:
        kw["units"] = unit
    return cls(**kw)


def props_from_fields(fields: dict, fmap: Sequence[FieldMap], units: dict | None = None) -> list:
    """Build a list of properties from extra_fields ({name: value}) and a mapping table.

    Fields without a value are left out.
    """
    out = []
    for f in fmap:
        p = prop(f.key, fields.get(f.field), f.type, f.unit or (units or {}).get(f.field), f.description)
        if p is not None:
            out.append(p)
    return out


def uri_quote(uri: str) -> str:
    """Percent-encode characters not allowed in xs:anyURI ([ ], spaces, etc.).

    Existing %xx sequences are kept as is.
    """
    from urllib.parse import quote
    return quote(uri, safe=":/?#@!$&'()*+,;=-._~%")


def insertions_from_uploads(entry: dict, uri_prefix: str, *, base: str | None = None, names: Iterable[str] | None = None):
    """Turn an entry's uploads into MaiML insertions (uri + SHA-256).

    uri_prefix : text put before the uri (e.g. "ex:datasets/Ag2CO3/"); [ ], spaces, etc. are percent-encoded
    base       : if given, the insertion uuid is stable_uuid(base, "uploads", id)
    names      : if given, only uploads with these names
    """
    m = _require()
    keep = set(names) if names is not None else None
    out = []
    for u in entry.get("uploads") or []:
        h = u.get("hash") or ""
        if len(h) != 64 or (keep is not None and u.get("real_name") not in keep):
            continue
        out.append(m.InsertionType(
            uri=uri_quote(f"{uri_prefix}{u['real_name']}"), hash=m.HashType(value=bytes.fromhex(h), method="SHA-256"),
            uuid=stable_uuid(base, "uploads", u["id"]) if base else None,
            format=Path(u["real_name"]).suffix.lstrip(".") or None))
    return out


# ---------------------------------------------------------------- Building
class MaimlBuilder:
    """Build the four parts of MaiML (document / protocol / data / eventLog) in order.

    An id only has to be unique within the document, so use readable names (such as "mat-raw").
    For things to link across files (samples, measurements, documents), pass stable_uuid() as uuid.
    Anything without one gets a new uuid each time.
    """

    def __init__(self, namespaces: dict[str, str] | None = None):
        from pymaiml.builders import IdFactory
        self.m = _require()
        self.ids = IdFactory()
        self.namespaces = {**(namespaces or {}), "lifecycle": LIFECYCLE_NS}
        self._doc = None
        self._pnml = self._prog = None
        self._method = None
        self._materials, self._conditions, self._results, self._events = [], [], [], []

    # Helpers
    def content(self, name, description=None, *, uuid=None, properties=None, insertions=None):
        """Build the content of an element (uuid, name, description, properties, insertions).

        If uuid is omitted, a new uuid is used; if description is omitted, name is used.
        """
        return self.m.GlobalObjectContent(uuid=uuid or self.ids.new_uuid(), name=qname(name),
                                          description=description if description is not None else str(name),
                                          properties=[p for p in (properties or []) if p is not None],
                                          insertions=list(insertions or []))

    def uri(self, key, value, description=None):
        """Build a property with a URI value."""
        return self.m.UriType(key=key, value=value, description=description)

    def parent(self, uuid: str, path_or_hash: str | Path | bytes, key: str | None = None):
        """Point to another MaiML document as the parent (uuid and SHA-256).

        If a path is given, the hash of that file is computed and used.
        """
        h = path_or_hash if isinstance(path_or_hash, bytes) else sha256_file(path_or_hash)
        return self.m.ParentType(uuid=uuid, hash=self.m.HashType(value=h, method="SHA-256"), key=key)

    # document
    def document(self, name, description, *, uuid=None, owner=("owner", "owner"), vendor=("vendor", "vendor"),
                 instrument=None, creator=("creator", "creator"), owner_props=None, parents=None):
        """Build the document (document information).

        owner / vendor / instrument / creator are passed as (id, description).
        For creator, the name of an organization or tool is recommended rather than a person.
        They are the same real things in every file, so their uuids are derived from the role and id
        (UUIDv5, the same every time) rather than new random ones.
        """
        m = self.m

        def ent(role, pair, **kw):
            return self.content(pair[0], pair[1], uuid=stable_uuid(ENTITY_UUID_BASE, role, qname(pair[0])), **kw)

        ven = m.VendorType(id=qname(vendor[0]), content=ent("vendor", vendor))
        own = m.OwnerType(id=qname(owner[0]), content=ent("owner", owner, properties=owner_props))
        insts = [m.InstrumentType(id=qname(instrument[0]), content=ent("instrument", instrument))] if instrument else None
        cre = m.CreatorType(id=qname(creator[0]), vendor_refs=[m.VendorRefType(id="vref-1", ref=ven.id)],
                            instrument_refs=[m.InstrumentRefType(id="iref-1", ref=insts[0].id)] if insts else None,
                            content=ent("creator", creator))
        self._doc = m.DocumentType(id="document-1", date=_dt.datetime.now(_dt.timezone.utc).replace(microsecond=0),
                                   creators=[cre], vendors=[ven], owners=[own], instruments=insts,
                                   parents=parents or None, content=self.content(name, description, uuid=uuid))
        return self._doc

    # protocol
    def flow(self, pid: str, *, places: Sequence[tuple[str, str]], transitions: Sequence[tuple[str, str]],
             arcs: Sequence[tuple[str, str]]):
        """Build the flow of steps (PNML) and the instruction for each step.

        places and transitions are passed as (name, description).
        ids are place-<name> and tr-<name>; instruction ids are instr-<name>.
        """
        m = self.m
        P = [m.PlaceType(id=f"place-{k}", name=qname(k), description=d) for k, d in places]
        T = [m.TransitionType(id=f"tr-{k}", name=qname(k), description=d) for k, d in transitions]
        A = [m.ArcType(id=f"arc-{i}", source=s, target=t) for i, (s, t) in enumerate(arcs, 1)]
        self._pnml = m.PnmlType(id=f"pnml-{pid}", places=P, transitions=T, arcs=A, content=self.content(f"{pid}_flow"))
        instr = [m.InstructionType(id=f"instr-{k}", transition_refs=[m.TransitionRefType(id=f"trref-{k}", ref=f"tr-{k}")],
                                   content=self.content(k, d)) for k, d in transitions]
        self._prog = m.ProgramType(id=f"program-{pid}", instructions=instr, content=self.content(f"{pid}_program"))
        self._pid = pid

    def template(self, kind: str, place: str, description: str, properties=None):
        """Build a material / condition / result template.

        kind is "material", "condition" or "result". The id is tpl-<place>.
        """
        cls = {"material": self.m.MaterialTemplateType, "condition": self.m.ConditionTemplateType,
               "result": self.m.ResultTemplateType}[kind]
        return cls(id=f"tpl-{place}", place_refs=[self.m.PlaceRefType(id=f"pref-{place}", ref=f"place-{place}")],
                   content=self.content(place, description, properties=properties))

    def method(self, name, description, *, properties=None, materials=(), conditions=(), results=()):
        """Build the method (the flow of steps plus templates). Call after flow().

        materials and the others are passed as (place, description) or (place, description, list of template properties).
        """
        t = lambda kind, xs: [self.template(kind, *x) for x in xs]
        self._method = self.m.MethodType(
            id=f"method-{self._pid}", pnmls=[self._pnml], programs=[self._prog],
            content=self.content(name, description, properties=properties),
            material_templates=t("material", materials), condition_templates=t("condition", conditions),
            result_templates=t("result", results))

    # data
    def _instance(self, cls, iid, place, name, description, props, uuid, refs, insertions=None):
        m = self.m
        irefs = [m.InstanceRefType(id=f"iref-{iid}-{i}", ref=r) for i, r in enumerate(refs or [], 1)] or None
        return cls(id=iid, ref=f"tpl-{place}", instance_refs=irefs,
                   content=self.content(name, description, uuid=uuid, properties=props, insertions=insertions))

    def material(self, iid, place, name, *, description=None, props=None, uuid=None, refs=None):
        """Add a material (a sample, etc.) to data.

        refs takes the ids of referenced materials (e.g. raw material -> pellet). Only the same kind can be referenced.
        """
        x = self._instance(self.m.MaterialType, iid, place, name, description, props, uuid, refs)
        self._materials.append(x)
        return x

    def condition(self, iid, place, name, *, description=None, props=None, uuid=None, refs=None):
        """Add a condition (measurement conditions, etc.) to data. Arguments are the same as material()."""
        x = self._instance(self.m.ConditionType, iid, place, name, description, props, uuid, refs)
        self._conditions.append(x)
        return x

    def result(self, iid, place, name, *, description=None, props=None, uuid=None, refs=None, insertions=None):
        """Add a result (measurement results, etc.) to data.

        insertions can take references to uploaded files made with insertions_from_uploads().
        """
        x = self._instance(self.m.ResultType, iid, place, name, description, props, uuid, refs, insertions)
        self._results.append(x)
        return x

    # eventLog
    def event(self, transition: str, *, props=None, with_results: bool = False):
        """Record in eventLog that the step transition has finished (lifecycle:transition="complete")."""
        from pymaiml.builders import new_complete_event
        ev = new_complete_event(f"ev-{transition}", f"instr-{transition}", id_factory=self.ids,
                                extra_properties=[p for p in (props or []) if p is not None])
        if with_results:
            ev.results_refs = [self.m.ResultsRefType(id=f"rref-{transition}", ref="results-1")]
        if ev.content is None:
            ev.content = self.m.GlobalObjectContent()
        ev.content.uuid = ev.content.uuid or self.ids.new_uuid()
        self._events.append(ev)
        return ev

    def build(self, protocol_name: str = "protocol"):
        """Build the whole MaiML (MaimlRootType) from the parts built so far.

        document(), flow() and method() must be called first.
        """
        m = self.m
        if self._doc is None or self._method is None:
            raise ValueError("Call document(), flow() and method() first")
        protocol = m.ProtocolType(id="protocol-1", methods=[self._method], content=self.content(protocol_name))
        results = m.ResultsType(id="results-1", materials=self._materials or None, conditions=self._conditions or None,
                                results=self._results or None, content=self.content("results"))
        data = m.DataType(id="data-1", results_list=[results], content=self.content("data"))
        trace = m.TraceType(id="trace-1", ref=self._prog.id, events=self._events, content=self.content("trace"))
        log = m.LogType(id="log-1", ref=self._method.id, traces=[trace], content=self.content("log"))
        elog = m.EventLogType(id="eventlog-1", logs=[log], content=self.content("eventLog"))
        return m.MaimlRootType(document=self._doc, protocol=protocol, data=data, event_log=elog)


def dump_and_validate(root, path: str | Path, *, namespaces: dict[str, str] | None = None):
    """Write MaiML to a file and validate it.

    Returns the pymaiml validation result (.ok, .errors, .warnings).
    """
    from pymaiml import serialization
    from pymaiml.validation import validate
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ns = {**(namespaces or {}), "lifecycle": LIFECYCLE_NS}
    serialization.dump(root, str(path), extra_namespaces=ns)
    return validate(str(path))


# ---------------------------------------------------------------- reading
MAIML_NS = "{http://www.maiml.org/schemas}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el, name: str) -> str:
    return (el.findtext(MAIML_NS + name) or "").strip() if el is not None else ""


def _props(el) -> list[dict]:
    """Direct <property> children as [{key, value, units?, description?, properties?}] (nested properties kept)."""
    out = []
    for p in el.findall(MAIML_NS + "property"):
        d = {"key": p.get("key") or "", "value": _text(p, "value")}
        if p.get("units"):
            d["units"] = p.get("units")
        if _text(p, "description"):
            d["description"] = _text(p, "description")
        if p.find(MAIML_NS + "property") is not None:
            d["properties"] = _props(p)
        out.append(d)
    return out


def _node(el) -> dict:
    d = {"id": el.get("id") or "", "uuid": _text(el, "uuid"), "name": _text(el, "name"),
         "description": _text(el, "description")}
    if el.get("ref"):
        d["template"] = el.get("ref")
    props = _props(el)
    if props:
        d["properties"] = props
    refs = [r.get("ref") for r in el if _local(r.tag) == "instanceRef"]
    if refs:
        d["made_from"] = refs
    return {k: v for k, v in d.items() if v not in ("", None)}


def read(source: bytes | str | Path) -> dict:
    """Summarize a MaiML file (bytes, XML text or a path) as a dict, without pymaiml.

    Returns {document, methods, materials, conditions, results, events}:
      document   – uuid, name, description, date, creator / owner / vendor / instrument names, parents [{key, uuid}]
      methods    – the protocol's methods with their properties
      materials / conditions / results – data/results entries: id, uuid, name, template, properties
                   [{key, value, units, description}], made_from (instanceRef), results also insertions [{uri, format, hash}]
      events     – eventLog events: id, ref (instruction), properties
    """
    import xml.etree.ElementTree as ET

    if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("<")):
        source = Path(source).read_bytes()
    root = ET.fromstring(source)
    doc = root.find(MAIML_NS + "document")
    out: dict = {"document": {}, "methods": [], "materials": [], "conditions": [], "results": [], "events": []}
    if doc is not None:
        d = {"uuid": _text(doc, "uuid"), "name": _text(doc, "name"), "description": _text(doc, "description"),
             "date": _text(doc, "date")}
        for role in ("creator", "owner", "vendor", "instrument"):
            names = [_text(e, "name") for e in doc.findall(MAIML_NS + role)]
            if names:
                d[role] = names if len(names) > 1 else names[0]
        d["parents"] = [{"key": p.get("key") or "", "uuid": _text(p, "uuid")} for p in doc.findall(MAIML_NS + "parent")]
        props = _props(doc)
        if props:
            d["properties"] = props
        out["document"] = {k: v for k, v in d.items() if v not in ("", None, [])}
    for method in root.iter(MAIML_NS + "method"):
        out["methods"].append(_node(method))
    data = root.find(MAIML_NS + "data")
    for results in (data.findall(MAIML_NS + "results") if data is not None else []):
        for el in results:
            kind = _local(el.tag)
            if kind == "material":
                out["materials"].append(_node(el))
            elif kind == "condition":
                out["conditions"].append(_node(el))
            elif kind == "result":
                r = _node(el)
                ins = [{k: v for k, v in {"uri": _text(i, "uri"), "format": _text(i, "format"),
                                          "hash": _text(i, "hash")}.items() if v}
                       for i in el.findall(MAIML_NS + "insertion")]
                if ins:
                    r["insertions"] = ins
                out["results"].append(r)
    for ev in root.iter(MAIML_NS + "event"):
        e = {"id": ev.get("id") or "", "ref": ev.get("ref") or ""}
        props = _props(ev)
        if props:
            e["properties"] = props
        out["events"].append(e)
    return out


# ---------------------------------------------------------------- checking files and the links between them
def schema_path() -> Path:
    """The MaiML-Schema XSD (maiml.xsd) bundled in pymaiml, e.g. for an editor's XML extension."""
    import pymaiml
    return Path(pymaiml.__file__).parent / "schema" / "MaiML-Schema-1_0" / "maiml.xsd"


def _maiml_files(paths) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        out += sorted(p.rglob("*.maiml")) if p.is_dir() else [p]
    return list(dict.fromkeys(out))


def _parse(path: Path):
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    return etree.parse(str(path), parser).getroot()


def _summary(root) -> dict:
    """What the cross-file checks need from one document: uuid, parents, materials."""
    doc = root.find(MAIML_NS + "document")
    parents = []
    for p in (doc.findall(MAIML_NS + "parent") if doc is not None else []):
        h = p.find(MAIML_NS + "hash")
        parents.append({"key": p.get("key") or "", "uuid": _text(p, "uuid"), "line": p.sourceline,
                        "hash": (h.text or "").strip() if h is not None else "",
                        "method": (h.get("method") or "SHA-256") if h is not None else ""})
    materials = {}
    for m in root.iter(MAIML_NS + "material"):
        u = _text(m, "uuid")
        if u:
            materials[u] = {"id": m.get("id") or "", "name": _text(m, "name"), "line": m.sourceline,
                            "props": {p["key"]: p["value"] for p in _props(m)}}
    return {"uuid": _text(doc, "uuid"), "name": _text(doc, "name"), "parents": parents, "materials": materials}


def _file_hash(path: Path, method: str) -> str | None:
    import base64
    algo = method.replace("-", "").lower()
    if algo not in ("sha256", "sha384", "sha512", "sha1", "md5"):
        return None
    return base64.b64encode(hashlib.new(algo, path.read_bytes()).digest()).decode()


def check(paths, *, schema: bool = True, context=None) -> list[dict]:
    """Check MaiML files: each file on its own and the links between them.

    paths   : files or folders (folders are searched for *.maiml)
    schema  : also run pymaiml's check (XSD and references inside one file), when pymaiml is installed
    context : files or folders to look up parents in (default: the given folders and the folders of the given files)

    Returns [{file, line, level ("error" / "warning" / "info"), code, message}]. Codes of the cross-file checks:
      parent-missing   <parent> uuid is not the uuid of any document found (warning; it may live elsewhere)
      parent-hash      the parent's file has changed since the child was made (hash differs)
      material-differs a material with the same uuid as one in the parent has a different name or property values
    """
    targets = _maiml_files(paths)
    ctx = list(context) if context is not None else \
        list(dict.fromkeys([p if Path(p).is_dir() else Path(p).parent for p in map(Path, paths)]))
    files = list(dict.fromkeys(targets + _maiml_files(ctx)))
    problems: list[dict] = []

    def add(f, line, level, code, msg):
        problems.append({"file": str(f), "line": line or 1, "level": level, "code": code, "message": msg})

    info: dict[Path, dict] = {}
    by_uuid: dict[str, Path] = {}
    for f in files:
        try:
            info[f] = s = _summary(_parse(f))
        except Exception as ex:  # noqa: BLE001  broken XML: report it for targets, skip it as a parent
            if f in targets:
                add(f, getattr(ex, "lineno", None), "error", "xml", f"XML として読めない: {ex}")
            continue
        if s["uuid"]:
            by_uuid.setdefault(s["uuid"], f)

    validate = None
    if schema:
        try:
            from pymaiml.validation import validate
        except ImportError:
            add(targets[0] if targets else "", 1, "info", "schema", "pymaiml が無いので XSD では確かめていない")
    hashes: dict[tuple[Path, str], str | None] = {}
    for f in targets:
        if f not in info:
            continue
        if validate:
            for x in validate(str(f)).findings:
                add(f, x.line, x.level, x.code, x.message)
        for p in info[f]["parents"]:
            pf = by_uuid.get(p["uuid"])
            if pf is None:
                add(f, p["line"], "warning", "parent-missing",
                    f"親（{p['key'] or 'parent'}）の uuid {p['uuid']} の文書が見つからない")
                continue
            if p["hash"]:
                key = (pf, p["method"])
                if key not in hashes:
                    hashes[key] = _file_hash(pf, p["method"])
                if hashes[key] is not None and hashes[key] != p["hash"]:
                    add(f, p["line"], "error", "parent-hash",
                        f"親 {pf.name} のハッシュが合わない（子を作ったあとに親が変わった）")
            parent = info[pf]
            for u, m in info[f]["materials"].items():
                pm = parent["materials"].get(u)
                if pm is None:
                    continue
                diff = [k for k in sorted(set(m["props"]) | set(pm["props"]))
                        if k in m["props"] and k in pm["props"] and m["props"][k] != pm["props"][k]]
                if m["name"] != pm["name"]:
                    diff.insert(0, "name")
                if diff:
                    add(f, m["line"], "warning", "material-differs",
                        f"material {m['id']} が親 {pf.name} の同じ uuid の material と違う: {', '.join(diff)}")
    return problems


def main(argv=None) -> int:
    """python -m elabftw_toolkit.maiml check <files or folders> [--no-schema] [--info] [--json out.json] / xsd"""
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser(prog="python -m elabftw_toolkit.maiml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="ファイルと、ファイルの間のつながりを確かめる")
    c.add_argument("paths", nargs="+")
    c.add_argument("--no-schema", action="store_true", help="pymaiml（XSD）での確かめをしない")
    c.add_argument("--context", nargs="*", help="親を探すフォルダ（既定は指定したフォルダ・ファイルのあるフォルダ）")
    c.add_argument("--json", help="結果を JSON に書く")
    c.add_argument("--info", action="store_true", help="info（推奨の知らせ）も出す。既定は error と warning だけ")
    sub.add_parser("xsd", help="pymaiml に入っている maiml.xsd の場所を出す（エディタの XML 拡張に指定する）")
    a = ap.parse_args(argv)
    if a.cmd == "xsd":
        print(schema_path().as_posix())
        return 0
    probs = check(a.paths, schema=not a.no_schema, context=a.context)
    for p in (probs if a.info else [p for p in probs if p["level"] != "info"]):                       # file:line:col: level: message [code]  (VS Code の problemMatcher で読める形)
        print(f"{Path(p['file']).resolve()}:{p['line']}:1: {p['level']}: {p['message']} [{p['code']}]")
    if a.json:
        Path(a.json).write_text(json.dumps(probs, ensure_ascii=False, indent=1), encoding="utf-8")
    n = {lv: sum(p["level"] == lv for p in probs) for lv in ("error", "warning", "info")}
    print(f"{len(_maiml_files(a.paths))} files: {n['error']} errors, {n['warning']} warnings, {n['info']} info",
          file=sys.stderr)
    return 1 if n["error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
