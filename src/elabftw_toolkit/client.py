"""Toolkit entry point: the ``elab`` object returned by ``client()`` and entry operations such as ``elab.experiments.entry(id)``."""

import json
import logging
import os
import warnings
from contextlib import contextmanager
from pathlib import Path

import elabapi_python
from elabapi_python.rest import ApiException
from urllib3.exceptions import HTTPError, InsecureRequestWarning

from . import _compat, _http, common

__all__ = [
    "client",
]

logger = logging.getLogger("elabftw_toolkit")

# Internal functions

def _check_api_connection(api_client: elabapi_python.ApiClient) -> None:
    """Check that the eLabFTW API key works."""
    print("\n=== eLabFTW API connection check ===")

    checks = [
        (
            "read_experiments(limit=1)",
            lambda: _compat.api_class("ExperimentsApi")(api_client).read_experiments(limit=1),
        ),
        (
            "read_experiments_templates()",
            lambda: _compat.api_class("ExperimentsTemplatesApi")(
                api_client
            ).read_experiments_templates(),
        ),
        (
            "read_items(limit=1)",
            lambda: _compat.api_class("ItemsApi")(api_client).read_items(limit=1),
        ),
    ]

    for label, func in checks:
        try:
            result = func()
            print(f"[OK] {label}")
            print("     count =", len(result))
        except ApiException as exc:
            print(f"[NG] {label}")
            common.print_api_exception(exc)

    print("=== check finished ===\n")

# Resolve the host and API key

ENV_HOST_URL = "ELABFTW_HOST_URL"
ENV_API_KEY = "ELABFTW_API_KEY"
ENV_KEY_FILE = "ELABFTW_KEY_FILE"
ENV_VERIFY_SSL = "ELABFTW_VERIFY_SSL"


def _normalize_host_url(host_url: str) -> str:
    """Strip the trailing / and append /api/v2 if there is no path (https://eln.example.org → …/api/v2)."""
    from urllib.parse import urlparse

    host_url = host_url.strip().rstrip("/")
    if urlparse(host_url).path in ("", "/"):
        host_url += "/api/v2"
    return host_url


def _resolve_api_key(api_key: str | None, key_file: str | os.PathLike | None) -> str:
    """Find the API key from the api_key argument → key_file argument → ELABFTW_API_KEY → ELABFTW_KEY_FILE environment variables, in that order.

    The key itself is never shown (errors show only the file location).
    """
    if api_key:
        return api_key.strip()
    if key_file is None:
        if os.environ.get(ENV_API_KEY):
            return os.environ[ENV_API_KEY].strip()
        key_file = os.environ.get(ENV_KEY_FILE)
    if key_file:
        path = Path(key_file).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"API key file not found: {path}")
        key = path.read_text(encoding="utf-8").strip()
        if not key:
            raise ValueError(f"API key file is empty: {path}")
        return key
    raise ValueError(
        f"No api_key / key_file given, and neither {ENV_API_KEY} nor {ENV_KEY_FILE} is set"
        " (renamed from the former API_KEY)."
    )


def _resolve_verify_ssl(verify_ssl: bool | str | os.PathLike | None) -> bool | str:
    """Decide how to check the server certificate: the verify_ssl argument → ELABFTW_VERIFY_SSL → True.

    Returns True (check), False (do not check), or the path of a CA certificate file to check against.
    """
    source = "verify_ssl"
    if verify_ssl is None:
        source = ENV_VERIFY_SSL
        verify_ssl = os.environ.get(ENV_VERIFY_SSL, "").strip() or True
    if isinstance(verify_ssl, (bool, int)):
        return bool(verify_ssl)
    word = str(verify_ssl).strip().lower()
    if word in ("1", "true", "yes", "on"):
        return True
    if word in ("0", "false", "no", "off"):
        return False
    path = Path(verify_ssl).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"{source} must be 1, 0, or the path of a CA certificate file; no such file: {path}")
    return str(path)


_warned_hosts: set[str] = set()


def _warn_unverified(host_url: str) -> None:
    """Say once per server that its certificate is not checked."""
    if host_url not in _warned_hosts:
        _warned_hosts.add(host_url)
        logger.warning("The certificate of %s is not checked (verify_ssl=False). Someone on the network path "
                       "could read the API key; use this only on a network you trust.", host_url)


def _explain_cert_errors(rest_client) -> None:
    """Make calls through the SDK fail with the same certificate message as the direct calls."""
    send = rest_client.request

    def request(*args, **kwargs):
        try:
            return send(*args, **kwargs)
        except (HTTPError, ApiException) as exc:
            if _http.is_cert_error(exc):
                raise _http.cert_error(exc) from exc
            raise

    rest_client.request = request


# Listing (raw JSON)

def _read_entries(
    elab: "_ElabClient",
    kind: str,
    *,
    full: bool = False,
    cache_dir: str | os.PathLike | None = None,
    category_title: str | None = None,
) -> list[dict]:
    """Return the entries of kind (experiments / items) as a list of API v2 JSON dicts (descending id).

    With full=True, each entry is fetched individually to get the complete entry, including metadata, uploads, links, etc.
    With cache_dir, fetched entries are saved to <cache_dir>/eln_<hostname>_<kind>.json, and
    later calls skip re-fetching entries whose modified_at in the listing is unchanged since they were saved.
    """
    rows = common._read_all_pages(lambda **kw: elab.get(f"/{kind}", **kw))
    if category_title is not None:
        wanted = [r for r in rows if r.get("category_title") == category_title]
    else:
        wanted = rows
    if not full:
        return wanted

    cache_file = None
    cache: dict = {}
    if cache_dir is not None:
        from urllib.parse import urlparse

        host = urlparse(elab.host_url).hostname or "elab"
        cache_file = Path(cache_dir) / f"eln_{host}_{kind}.json"
        if cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text(encoding="utf-8"))
            except ValueError:
                cache = {}

    wanted_ids = {r["id"] for r in wanted}
    out, new_cache, fetched = [], {}, 0
    for r in rows:
        key = str(r["id"])
        hit = cache.get(key)
        fresh = bool(hit) and hit.get("modified_at") == r.get("modified_at")
        if r["id"] not in wanted_ids:
            if fresh:
                new_cache[key] = hit  # Not used this time, but keep the unchanged copy
            continue
        if fresh:
            entry = hit["entry"]
        else:
            entry = elab.get(f"/{kind}/{int(r['id'])}")
            fetched += 1
        new_cache[key] = {"modified_at": r.get("modified_at"), "entry": entry}
        out.append(entry)

    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_file.with_name(cache_file.name + ".tmp")
        tmp.write_text(json.dumps(new_cache, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, cache_file)
    logger.info("[%s] %d entries (%d re-fetched)", kind, len(out), fetched)
    return out


# Class definitions


class _EntryTags:
    """Namespace for tag operations on a specific entry."""

    def __init__(
        self,
        client: "_ElabClient",
        entity_id: int | str,
        entity_type: str,
    ) -> None:
        self._client = client
        self.entity_id = int(entity_id)
        self.entity_type = entity_type

    @property
    def _service(self):
        return self._client.tags

    def add(self, tags, *, dry_run: bool = False, record=None, **kwargs):
        """Add tags to the current entry.

        With dry_run=True, return a plan.Plan without adding anything. Pass record to log the change as a comment.
        """
        if dry_run or record is not None:
            entry = self._client.entry(self.entity_type, self.entity_id)
            return entry._plan_or_run(lambda plan: plan.add_tags(entry, tags, **kwargs), dry_run, record)
        if self.entity_type == "experiments":
            return self._service.add_to_experiment(self.entity_id, tags, **kwargs)
        return self._service.add_to_item(self.entity_id, tags, **kwargs)

    def clear(self, **kwargs):
        """Remove all tags from the current entry."""
        if self.entity_type == "experiments":
            return self._service.clear_experiment(self.entity_id, **kwargs)
        return self._service.clear_item(self.entity_id, **kwargs)

    def __getattr__(self, name: str):
        """Delegate entry-independent tag operations such as load_allowed."""
        return getattr(self._service, name)


class _EntrySteps:
    """Namespace for Steps operations on a specific entry."""

    def __init__(
        self,
        client: "_ElabClient",
        entity_id: int | str,
        entity_type: str,
    ) -> None:
        self._client = client
        self.entity_id = int(entity_id)
        self.entity_type = entity_type
        self._service = None

    @property
    def service(self):
        if self._service is None:
            from .steps import steps

            self._service = steps(
                self._client.api_client,
                entity_type=self.entity_type,
            )
        return self._service

    def raw(self):
        return self.service.raw(self.entity_id)

    def list(self, **kwargs):
        return self.service.list(self.entity_id, **kwargs)

    def add(self, body, **kwargs):
        return self.service.add(self.entity_id, body, **kwargs)

    def update(self, step_id: int | str, **kwargs):
        return self.service.update(self.entity_id, step_id, **kwargs)

    def set_finished(
        self,
        step_id: int | str,
        finished: bool | int = True,
    ):
        return self.service.set_finished(self.entity_id, step_id, finished)

    def toggle(self, step_id: int | str):
        return self.service.toggle(self.entity_id, step_id)

    def delete(self, step_id: int | str) -> None:
        return self.service.delete(self.entity_id, step_id)

    def replace(self, step_bodies, **kwargs):
        return self.service.replace(self.entity_id, step_bodies, **kwargs)

    def set_finished_by_body(
        self,
        body_contains: str,
        finished: bool | int = True,
        **kwargs,
    ):
        return self.service.set_finished_by_body(
            self.entity_id,
            body_contains,
            finished,
            **kwargs,
        )

    def copy_to(self, target_entity_id: int | str, **kwargs):
        return self.service.copy_to(
            self.entity_id,
            target_entity_id,
            **kwargs,
        )


class _EntryPermissions:
    """Namespace for permission operations on a specific entry."""

    def __init__(
        self,
        client: "_ElabClient",
        entity_id: int | str,
        entity_type: str,
    ) -> None:
        self._client = client
        self.entity_id = int(entity_id)
        self.entity_type = entity_type
        self._service = None

    @property
    def service(self):
        if self._service is None:
            from .permissions import experiment_permissions, item_permissions

            if self.entity_type == "experiments":
                self._service = experiment_permissions(self._client.api_client)
            else:
                self._service = item_permissions(self._client.api_client)
        return self._service

    def base_permissions(self, **kwargs):
        return self.service.base_permissions(**kwargs)

    def read(self):
        return self.service.read(self.entity_id)

    def patch(self, payload: dict):
        return self.service.patch(self.entity_id, payload)

    def set_read_permissions(self, **kwargs):
        return self.service.set_read_permissions(self.entity_id, **kwargs)

    def set_write_permissions(self, **kwargs):
        return self.service.set_write_permissions(self.entity_id, **kwargs)

    def set_read_base(self, base):
        return self.service.set_read_base(self.entity_id, base)

    def set_write_base(self, base):
        return self.service.set_write_base(self.entity_id, base)

    def restrict_read_to_usergroups(self, usergroup_names, **kwargs):
        return self.service.restrict_read_to_usergroups(
            self.entity_id,
            usergroup_names,
            **kwargs,
        )

    def restrict_write_to_usergroups(self, usergroup_names, **kwargs):
        return self.service.restrict_write_to_usergroups(
            self.entity_id,
            usergroup_names,
            **kwargs,
        )

    def restrict_read_to_teamgroups(self, teamgroup_ids, **kwargs):
        return self.service.restrict_read_to_teamgroups(
            self.entity_id,
            teamgroup_ids,
            **kwargs,
        )

    def restrict_write_to_teamgroups(self, teamgroup_ids, **kwargs):
        return self.service.restrict_write_to_teamgroups(
            self.entity_id,
            teamgroup_ids,
            **kwargs,
        )

    def restrict_read_to_teamgroup_name(self, teamgroup_name: str, **kwargs):
        return self.service.restrict_read_to_teamgroup_name(
            self.entity_id,
            teamgroup_name,
            **kwargs,
        )

    def restrict_write_to_teamgroup_name(self, teamgroup_name: str, **kwargs):
        return self.service.restrict_write_to_teamgroup_name(
            self.entity_id,
            teamgroup_name,
            **kwargs,
        )

    def usergroups(self, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.usergroups(**kwargs)

    def users(self, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.users(**kwargs)

    def usergroup_id(self, name: str, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.usergroup_id(name, **kwargs)

    def usergroup_ids(self, names, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.usergroup_ids(names, **kwargs)

    def user_id(self, value: str, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.user_id(value, **kwargs)

    def user_ids(self, names, **kwargs):
        kwargs.setdefault("entity_id", self.entity_id)
        return self.service.user_ids(names, **kwargs)

    teamgroups = usergroups
    teamgroup_id = usergroup_id

    def copy_template_target_permissions(self, *, template_id, **kwargs):
        return self.service.copy_template_target_permissions(
            template_id=template_id,
            entity_id=self.entity_id,
            **kwargs,
        )

    def __getattr__(self, name: str):
        """Delegate advanced operations such as template_target_permissions_payload."""
        return getattr(self.service, name)


class _EntryLinks:
    """Wrapper around the entry's link service (adds dry_run and record to add_item / add_experiment)."""

    def __init__(self, entry, service) -> None:
        self._entry = entry
        self._service = service

    def add_item(self, target_item_id, *, dry_run: bool = False, record=None, **kwargs):
        if dry_run or record is not None:
            return self._entry._plan_or_run(
                lambda plan: plan.add_link(self._entry, "items", target_item_id, **kwargs), dry_run, record)
        return self._service.add_item(target_item_id, **kwargs)

    def add_experiment(self, target_experiment_id, *, dry_run: bool = False, record=None, **kwargs):
        if dry_run or record is not None:
            return self._entry._plan_or_run(
                lambda plan: plan.add_link(self._entry, "experiments", target_experiment_id, **kwargs),
                dry_run, record)
        return self._service.add_experiment(target_experiment_id, **kwargs)

    def __getattr__(self, name: str):
        return getattr(self._service, name)

    def __repr__(self) -> str:
        return f"<links of {self._entry!r}>"


class _EntryFiles:
    """Wrapper around the entry's file attachment service (adds dry_run and record to upload)."""

    def __init__(self, entry, service) -> None:
        self._entry = entry
        self._service = service

    def upload(self, upload_files, *, dry_run: bool = False, record=None, **kwargs):
        if dry_run or record is not None:
            return self._entry._plan_or_run(
                lambda plan: plan.upload(self._entry, upload_files, **kwargs), dry_run, record)
        return self._service.upload(upload_files, **kwargs)

    def __getattr__(self, name: str):
        return getattr(self._service, name)

    def __repr__(self) -> str:
        return f"<files of {self._entry!r}>"


class _EntryComments:
    """Comments on an entry (eLabFTW comments)."""

    def __init__(self, entry) -> None:
        self._entry = entry

    def list(self) -> list[dict]:
        from .record import list_comments

        return list_comments(self._entry._client.api_client, self._entry.kind, self._entry.id)

    def add(self, text: str):
        from .record import add_comment

        return add_comment(self._entry._client.api_client, self._entry.kind, self._entry.id, text)


class _EntryCommon:
    """Operations shared by Experiment and item entries (those that depend only on kind and id)."""

    kind: str  # "experiments" or "items"

    @property
    def id(self) -> int:
        """The entry ID (same as experiment_id / item_id)."""
        return self._entity_id

    def __repr__(self) -> str:
        return f"<{self.kind} #{self.id}>"

    def raw(self) -> dict:
        """Get the entry as raw API v2 JSON (dict).

        Includes metadata (a JSON string), uploads, items_links, experiments_links, tags, locked, etc.
        """
        return _http.api_get(self._client.api_client, f"/{self.kind}/{self.id}")

    def patch(self, *, dry_run: bool = False, record=None, **fields) -> dict | None:
        """Update entry attributes directly with an API PATCH (e.g. patch(body=html, title="...")).

        A metadata dict is sent as a JSON string (this replaces the whole metadata;
        to change only part of it, use metadata.update() / fields.update()).
        With dry_run=True, return a plan.Plan (old value → new value) without writing.
        Pass record to log the change as a comment (record.py).
        """
        if dry_run or record is not None:
            return self._plan_or_run(lambda plan: plan.patch(self, **fields), dry_run, record)
        if not fields:
            raise ValueError("patch() needs at least one attribute to update.")
        return _http.api_patch(self._client.api_client, f"/{self.kind}/{self.id}", fields)

    def append_log(self, markdown: str, **kwargs):
        """Append an AI conversation log (Markdown with tables and plots) to the end of the body.

        See logbook.append_log for the arguments (title, attachments, base_dir, dry_run, record, ...).
        """
        from .logbook import append_log

        return append_log(self, markdown, **kwargs)

    def list_logs(self) -> list[dict]:
        """The AI logs append_log added to the body, oldest first (at, title, author, text, files, corrections)."""
        from .logbook import list_logs

        return list_logs(self)

    @property
    def fields(self):
        """Read and write extra_fields as {field name: value} (ExtraFields).

        Each access returns a new copy (metadata is fetched once, on first read).
        """
        from .fields import ExtraFields

        return ExtraFields(self.metadata, self)

    # -- Shared helpers for dry runs and change records

    def _plan_or_run(self, build, dry_run: bool, record):
        """Build a plan with build(plan); return it if dry_run, otherwise execute it and return the first result."""
        from .plan import Plan

        plan = Plan(self._client)
        build(plan)
        if dry_run:
            return plan
        results = plan.execute(record=record)
        return results[0] if results else None

    @property
    def links(self):
        """Link operations (add_item / add_experiment gain dry_run and record; everything else is unchanged)."""
        return _EntryLinks(self, self._links_service)

    @property
    def files(self):
        """File attachment operations (upload gains dry_run and record; everything else is unchanged)."""
        return _EntryFiles(self, self._files_service)

    @property
    def comments(self):
        """Read and write comments (list() / add(text))."""
        return _EntryComments(self)

    def lock(self, *, force: bool = True, dry_run: bool = False, record=None):
        """Lock the entry. With dry_run=True, return a plan.Plan."""
        if dry_run or record is not None:
            return self._plan_or_run(lambda plan: plan.lock(self, force=force), dry_run, record)
        return self._lock_raw(force=force)

    def unlock(self, *, force: bool = True, dry_run: bool = False, record=None):
        """Unlock the entry. With dry_run=True, return a plan.Plan."""
        if dry_run or record is not None:
            return self._plan_or_run(lambda plan: plan.unlock(self, force=force), dry_run, record)
        return self._unlock_raw(force=force)

    def validate(self, schema=None, **kwargs):
        """Validate the entry's fields against a schema (same as fields.validate)."""
        return self.fields.validate(schema, **kwargs)

    @contextmanager
    def unlocked(self, *, relock: bool | None = None):
        """Unlock for editing and restore the lock when the with block exits.

        with elab.items.entry(5).unlocked() as entry:
            entry.fields["purity"] = "99.9%"

        - If the entry is not locked, nothing is unlocked.
        - On leaving the with block (even on an exception), relock=None (default) restores the original state.
          relock=True always locks, whatever the original state (for workflows that finalize after every edit).
          relock=False does not lock.
        - Uses forcelock / forceunlock (idempotent).
        """
        was_locked = self.is_locked()
        if was_locked:
            self.unlock()
        try:
            yield self
        finally:
            if was_locked if relock is None else relock:
                self.lock()


class _ExperimentEntry(_EntryCommon):
    """Namespace for operations on a specific Experiment."""

    kind = "experiments"

    def __init__(self, client: "_ElabClient", experiment_id: int | str) -> None:
        self._client = client
        self.experiment_id = self._entity_id = int(experiment_id)
        self._metadata = None
        self._links = None
        self._files = None
        self._tables = None
        self._images = None
        self._tags = None
        self._steps = None
        self._permissions = None

    @property
    def metadata(self):
        """Return the Experiment metadata service."""
        if self._metadata is None:
            from .metadata_utils import experiment_metadata

            self._metadata = experiment_metadata(
                self._client.api_client,
                self.experiment_id,
            )
        return self._metadata

    @property
    def _links_service(self):
        """Return the Experiment link service."""
        if self._links is None:
            from .links import experiment_links

            self._links = experiment_links(
                self._client.api_client,
                self.experiment_id,
            )
        return self._links

    @property
    def _files_service(self):
        """Return the Experiment file service."""
        if self._files is None:
            from .files import experiment_files

            self._files = experiment_files(
                self._client.api_client,
                self.experiment_id,
            )
        return self._files

    @property
    def tables(self):
        """Return the Experiment HTML table service."""
        if self._tables is None:
            from .html_tables import experiment_tables

            self._tables = experiment_tables(
                api_client=self._client.api_client,
                experiment_id=self.experiment_id,
            )
        return self._tables

    @property
    def images(self):
        """Return the Experiment image service."""
        if self._images is None:
            from .images import experiment_images

            self._images = experiment_images(
                api_client=self._client.api_client,
                experiment_id=self.experiment_id,
            )
        return self._images

    @property
    def tags(self):
        """Return the Experiment tag namespace."""
        if self._tags is None:
            self._tags = _EntryTags(
                self._client,
                self.experiment_id,
                "experiments",
            )
        return self._tags

    @property
    def steps(self):
        """Return the Experiment Steps namespace."""
        if self._steps is None:
            self._steps = _EntrySteps(
                self._client,
                self.experiment_id,
                "experiments",
            )
        return self._steps

    @property
    def permissions(self):
        """Return the Experiment permission namespace."""
        if self._permissions is None:
            self._permissions = _EntryPermissions(
                self._client,
                self.experiment_id,
                "experiments",
            )
        return self._permissions


    def category(self):
        """Get the category ID and title of the current Experiment."""
        return self._client.experiments._get_service().category(self.experiment_id)

    def category_id(self):
        """Get the category ID of the current Experiment."""
        return self._client.experiments._get_service().category_id(self.experiment_id)

    def category_title(self):
        """Get the category title of the current Experiment."""
        return self._client.experiments._get_service().category_title(self.experiment_id)

    def set_category(
        self,
        category_id: int | str | None = None,
        *,
        category_title: str | None = None,
        debug: bool = False,
    ):
        """Update the category of the current Experiment by ID or title."""
        if category_id is not None and category_title is not None:
            raise ValueError("Specify category_id or category_title, not both.")

        if category_id is None:
            if category_title is None:
                raise ValueError("Specify category_id or category_title.")
            category_id = self._client.experiments.categories.id(
                category_title,
                debug=debug,
            )

        return self._client.experiments._get_service().set_category(
            self.experiment_id,
            category_id,
        )

    def status(self):
        """Get the status ID and title of the current Experiment."""
        return self._client.experiments._get_service().status(self.experiment_id)

    def status_id(self):
        """Get the status ID of the current Experiment."""
        return self._client.experiments._get_service().status_id(self.experiment_id)

    def status_title(self):
        """Get the status title of the current Experiment."""
        return self._client.experiments._get_service().status_title(self.experiment_id)

    def set_status(
        self,
        status_id: int | str | None = None,
        *,
        status_title: str | None = None,
        debug: bool = False,
    ):
        """Update the status of the current Experiment by ID or title."""
        if status_id is not None and status_title is not None:
            raise ValueError("Specify status_id or status_title, not both.")

        if status_id is None:
            if status_title is None:
                raise ValueError("Specify status_id or status_title.")
            status_id = self._client.experiments.statuses.id(
                status_title,
                debug=debug,
            )

        return self._client.experiments._get_service().set_status(
            self.experiment_id,
            status_id,
        )

    def download(
        self,
        experiment_title: str,
        file_path,
        formats: tuple[str, ...] = ("pdf", "eln", "json"),
    ):
        """Export the current Experiment in the given format."""
        return self._client.experiments._get_service().download(
            experiment_id=self.experiment_id,
            experiment_title=experiment_title,
            file_path=file_path,
            formats=formats,
        )

    def set_item_field(
        self,
        field_name: str,
        item_title: str,
        **kwargs,
    ):
        """Set an items-type field in the current Experiment's metadata."""
        return self._client.experiments._get_service().set_item_field(
            experiment_id=self.experiment_id,
            field_name=field_name,
            item_title=item_title,
            **kwargs,
        )

    def set_item_field_and_link(
        self,
        field_name: str,
        item_title: str,
        **kwargs,
    ):
        """Update the metadata and also create a link between the Experiment and the item."""
        return self._client.experiments._get_service().set_item_field_and_link(
            experiment_id=self.experiment_id,
            field_name=field_name,
            item_title=item_title,
            **kwargs,
        )

    def set_experiment_field(
        self,
        field_name: str,
        experiment_title: str,
        **kwargs,
    ):
        """Set an experiments-type field in the current Experiment's metadata."""
        return self._client.experiments._get_service().set_experiment_field(
            experiment_id=self.experiment_id,
            field_name=field_name,
            experiment_title=experiment_title,
            **kwargs,
        )

    def set_experiment_field_and_link(
        self,
        field_name: str,
        experiment_title: str,
        **kwargs,
    ):
        """Update the metadata and also create a link between the Experiments."""
        return self._client.experiments._get_service().set_experiment_field_and_link(
            experiment_id=self.experiment_id,
            field_name=field_name,
            experiment_title=experiment_title,
            **kwargs,
        )

    def timestamp(self):
        """Run the timestamp action on the current Experiment."""
        return self._client.experiments._get_service().timestamp(self.experiment_id)

    def is_locked(self) -> bool:
        """Whether the current Experiment is locked."""
        return self._client.experiments._get_service().is_locked(self.experiment_id)

    def _lock_raw(self, *, force: bool = True):
        """Lock the current Experiment."""
        return self._client.experiments._get_service().lock(
            self.experiment_id,
            force=force,
        )

    def _unlock_raw(self, *, force: bool = True):
        """Unlock the current Experiment."""
        return self._client.experiments._get_service().unlock(
            self.experiment_id,
            force=force,
        )


class _ItemEntry(_EntryCommon):
    """Namespace for operations on a specific Resource / Database item."""

    kind = "items"

    def __init__(self, client: "_ElabClient", item_id: int | str) -> None:
        self._client = client
        self.item_id = self._entity_id = int(item_id)
        self._metadata = None
        self._links = None
        self._files = None
        self._tables = None
        self._images = None
        self._tags = None
        self._steps = None
        self._permissions = None

    @property
    def metadata(self):
        """Return the Item metadata service."""
        if self._metadata is None:
            from .metadata_utils import item_metadata

            self._metadata = item_metadata(
                self._client.api_client,
                self.item_id,
            )
        return self._metadata

    @property
    def _links_service(self):
        """Return the Item link service."""
        if self._links is None:
            from .links import item_links

            self._links = item_links(
                self._client.api_client,
                self.item_id,
            )
        return self._links

    @property
    def _files_service(self):
        """Return the Item file service."""
        if self._files is None:
            from .files import item_files

            self._files = item_files(
                self._client.api_client,
                self.item_id,
            )
        return self._files

    @property
    def tables(self):
        """Return the Item HTML table service."""
        if self._tables is None:
            from .html_tables import item_tables

            self._tables = item_tables(
                api_client=self._client.api_client,
                item_id=self.item_id,
            )
        return self._tables

    @property
    def images(self):
        """Return the Item image service."""
        if self._images is None:
            from .images import item_images

            self._images = item_images(
                api_client=self._client.api_client,
                item_id=self.item_id,
            )
        return self._images

    @property
    def tags(self):
        """Return the Item tag namespace."""
        if self._tags is None:
            self._tags = _EntryTags(
                self._client,
                self.item_id,
                "items",
            )
        return self._tags

    @property
    def steps(self):
        """Return the Item Steps namespace."""
        if self._steps is None:
            self._steps = _EntrySteps(
                self._client,
                self.item_id,
                "items",
            )
        return self._steps

    @property
    def permissions(self):
        """Return the Item permission namespace."""
        if self._permissions is None:
            self._permissions = _EntryPermissions(
                self._client,
                self.item_id,
                "items",
            )
        return self._permissions


    def category(self):
        """Get the category ID and title of the current Item."""
        return self._client.items._get_service().category(self.item_id)

    def category_id(self):
        """Get the category ID of the current Item."""
        return self._client.items._get_service().category_id(self.item_id)

    def category_title(self):
        """Get the category title of the current Item."""
        return self._client.items._get_service().category_title(self.item_id)

    def set_category(
        self,
        category_id: int | str | None = None,
        *,
        category_title: str | None = None,
        debug: bool = False,
    ):
        """Update the category of the current Item by ID or title."""
        if category_id is not None and category_title is not None:
            raise ValueError("Specify category_id or category_title, not both.")

        if category_id is None:
            if category_title is None:
                raise ValueError("Specify category_id or category_title.")
            category_id = self._client.items.categories.id(
                category_title,
                debug=debug,
            )

        return self._client.items._get_service().set_category(
            self.item_id,
            category_id,
        )

    def status(self):
        """Get the status ID and title of the current Item."""
        return self._client.items._get_service().status(self.item_id)

    def status_id(self):
        """Get the status ID of the current Item."""
        return self._client.items._get_service().status_id(self.item_id)

    def status_title(self):
        """Get the status title of the current Item."""
        return self._client.items._get_service().status_title(self.item_id)

    def set_status(
        self,
        status_id: int | str | None = None,
        *,
        status_title: str | None = None,
        debug: bool = False,
    ):
        """Update the status of the current Item by ID or title."""
        if status_id is not None and status_title is not None:
            raise ValueError("Specify status_id or status_title, not both.")

        if status_id is None:
            if status_title is None:
                raise ValueError("Specify status_id or status_title.")
            status_id = self._client.items.statuses.id(
                status_title,
                debug=debug,
            )

        return self._client.items._get_service().set_status(
            self.item_id,
            status_id,
        )

    def download(
        self,
        item_title: str,
        file_path,
        formats: tuple[str, ...] = ("pdf", "eln", "json"),
    ):
        """Export the current Resource / Database item in the given format."""
        return self._client.items._get_service().download(
            item_id=self.item_id,
            item_title=item_title,
            file_path=file_path,
            formats=formats,
        )

    def set_item_field(
        self,
        field_name: str,
        item_title: str,
        **kwargs,
    ):
        """Set an items-type field in the current item's metadata."""
        return self._client.items._get_service().set_item_field(
            item_id=self.item_id,
            field_name=field_name,
            item_title=item_title,
            **kwargs,
        )

    def set_item_field_and_link(
        self,
        field_name: str,
        item_title: str,
        **kwargs,
    ):
        """Update the metadata and also create a link between the items."""
        return self._client.items._get_service().set_item_field_and_link(
            item_id=self.item_id,
            field_name=field_name,
            item_title=item_title,
            **kwargs,
        )

    def set_experiment_field(
        self,
        field_name: str,
        experiment_title: str,
        **kwargs,
    ):
        """Set an experiments-type field in the current item's metadata."""
        return self._client.items._get_service().set_experiment_field(
            item_id=self.item_id,
            field_name=field_name,
            experiment_title=experiment_title,
            **kwargs,
        )

    def set_experiment_field_and_link(
        self,
        field_name: str,
        experiment_title: str,
        **kwargs,
    ):
        """Update the metadata and also create a link between the item and the Experiment."""
        return self._client.items._get_service().set_experiment_field_and_link(
            item_id=self.item_id,
            field_name=field_name,
            experiment_title=experiment_title,
            **kwargs,
        )

    def timestamp(self):
        """Run the timestamp action on the current item."""
        return self._client.items._get_service().timestamp(self.item_id)

    def is_locked(self) -> bool:
        """Whether the current item is locked."""
        return self._client.items._get_service().is_locked(self.item_id)

    def _lock_raw(self, *, force: bool = True):
        """Lock the current item."""
        return self._client.items._get_service().lock(
            self.item_id,
            force=force,
        )

    def _unlock_raw(self, *, force: bool = True):
        """Unlock the current item."""
        return self._client.items._get_service().unlock(
            self.item_id,
            force=force,
        )


def _planned_init(namespace, kwargs: dict, *, dry_run: bool, record, schema):
    """Turn init() into a plan, then validate, dry-run, and record it."""
    from .plan import Plan

    kwargs = dict(kwargs)
    md = dict(kwargs.pop("metadata_update", None) or {})
    extra = md.pop("extra_fields", None) or {}
    fields = {k: (v or {}).get("value") for k, v in extra.items() if "value" in (v or {})}
    defs = {k: {kk: vv for kk, vv in (v or {}).items() if kk != "value"} for k, v in extra.items()}
    if any(defs.values()):
        md["extra_fields"] = {k: v for k, v in defs.items() if v}
    category_title = kwargs.pop("category_title", None)
    plan = Plan(namespace._client)
    plan.create(namespace.kind, fields=fields, metadata_update=md or None, category_title=category_title, **kwargs)
    op = plan.operations[-1]
    op.check_partial = True  # Fields may be filled in after init, so check only the fields given
    if op.category is None and kwargs.get("category_id") is not None:
        try:
            df = namespace.categories.list()
            row = df[df["id"] == int(kwargs["category_id"])]
            op.category = str(row.iloc[0]["title"]) if len(row) else None
        except Exception:  # Skip validation if the category name is unknown
            op.category = None
    if schema is not None:
        result = plan.check(schema)
        if dry_run:
            return plan
        result.raise_for_errors()
    if dry_run:
        return plan
    results = plan.execute(record=record, schema=False)
    return results[0] if results else None


class _ExperimentNamespace:
    """Namespace that exposes the Experiment-related services."""

    kind = "experiments"

    def __init__(self, client: "_ElabClient") -> None:
        self._client = client
        self._service = None
        self._query = None
        self._categories = None
        self._statuses = None
        self._templates = None

    def _get_service(self):
        if self._service is None:
            from .experiments import experiments

            self._service = experiments(self._client.api_client)
        return self._service

    def __getattr__(self, name: str):
        """Delegate list/init/find etc. to the base service."""
        return getattr(self._get_service(), name)

    def all(
        self,
        *,
        full: bool = False,
        cache_dir: str | os.PathLike | None = None,
        category_title: str | None = None,
    ) -> list[dict]:
        """Return all Experiments as a list of API v2 JSON dicts (descending id).

        full=False : the listing API response as is (fast).
        full=True  : complete entries fetched one by one (including metadata, uploads, links, etc.).
        cache_dir  : with full=True, save fetched entries here and re-fetch only entries whose
                     modified_at changed (file name: eln_<hostname>_experiments.json).
        category_title : return only entries in this category.

        For a table view, use list() (DataFrame).
        """
        return _read_entries(
            self._client,
            "experiments",
            full=full,
            cache_dir=cache_dir,
            category_title=category_title,
        )

    def entry(self, experiment_id: int | str) -> _ExperimentEntry:
        """Return the operations namespace for a specific Experiment."""
        return _ExperimentEntry(self._client, experiment_id)

    # -- Create (with dry run and record), duplicate check, upsert, and ID lookup for links

    def init(self, *, dry_run: bool = False, record=None, validate=None, **kwargs):
        """Create an entry (same arguments as the base service's init). Returns the new ID.

        With dry_run=True, return a plan.Plan without creating anything. Pass record to log the
        change as a comment on the new entry. Pass a schema as validate (or use elab.use_schema(..., on_write=True)) to
        validate the extra_fields values in metadata_update and stop without creating if there are errors.
        """
        schema = self._client._write_schema(validate)
        if not dry_run and record is None and schema is None:
            return self._get_service().init(**kwargs)
        return _planned_init(self, kwargs, dry_run=dry_run, record=record, schema=schema)

    def find_existing(self, **kwargs) -> list[dict]:
        """Find existing entries by a combination of fields, title, and category (find.find_existing)."""
        from .find import find_existing

        return find_existing(self, **kwargs)

    def resolve_id(self, **kwargs) -> int:
        """Return the ID of the single matching entry; stop if there are 0 or 2+ matches (find.resolve_id)."""
        from .find import resolve_id

        return resolve_id(self, **kwargs)

    def upsert(self, **kwargs):
        """Stop or update if the entry exists; create it if not (find.upsert)."""
        from .find import upsert

        return upsert(self, **kwargs)

    @property
    def query(self):
        """Return the Experiment search service for the current team_id."""
        if self._query is None:
            self._query = self.query_for(self._client.team_id)
        return self._query

    def query_for(self, team_id: int | str):
        """Return the Experiment search service for the given team_id."""
        from .search import experiment_search

        return experiment_search(
            self._client.api_client,
            team_id=int(team_id),
        )

    @property
    def categories(self):
        """Return the Experiment category service for the current team_id."""
        if self._categories is None:
            self._categories = self.categories_for(self._client.team_id)
        return self._categories

    def categories_for(self, team_id: int | str):
        """Return the Experiment category service for the given team_id."""
        from .categories import experiment_categories

        return experiment_categories(
            self._client.api_client,
            int(team_id),
        )

    @property
    def statuses(self):
        """Return the Experiment status service for the current team_id."""
        if self._statuses is None:
            self._statuses = self.statuses_for(self._client.team_id)
        return self._statuses

    def statuses_for(self, team_id: int | str):
        """Return the Experiment status service for the given team_id."""
        from .statuses import experiment_statuses

        return experiment_statuses(
            self._client.api_client,
            int(team_id),
        )

    @property
    def templates(self):
        """Return the Experiment template service."""
        if self._templates is None:
            from .templates import experiment_templates

            self._templates = experiment_templates(self._client.api_client)
        return self._templates

    def templates_for(self, team_id: int | str):
        """Return the Experiment template service (same call style as items.templates_for).

        Returns the Experiment templates visible to the API key's user; they are not filtered by team.
        team_id is accepted only to match the items call style, and is not used.
        """
        from .templates import experiment_templates

        return experiment_templates(self._client.api_client)



class _ItemNamespace:
    """Namespace that exposes the Resource / Database item services."""

    kind = "items"

    def __init__(self, client: "_ElabClient") -> None:
        self._client = client
        self._service = None
        self._query = None
        self._categories = None
        self._statuses = None
        self._templates = None

    def _get_service(self):
        if self._service is None:
            from .items import items

            self._service = items(
                self._client.api_client,
                self._client.team_id,
            )
        return self._service

    def __getattr__(self, name: str):
        """Delegate list/init/find etc. to the base service."""
        return getattr(self._get_service(), name)

    def all(
        self,
        *,
        full: bool = False,
        cache_dir: str | os.PathLike | None = None,
        category_title: str | None = None,
    ) -> list[dict]:
        """Return all Resource / Database items as a list of API v2 JSON dicts (descending id).

        full=False : the listing API response as is (fast).
        full=True  : complete entries fetched one by one (including metadata, uploads, links, etc.).
        cache_dir  : with full=True, save fetched entries here and re-fetch only entries whose
                     modified_at changed (file name: eln_<hostname>_items.json).
        category_title : return only entries in this category.

        For a table view, use list() (DataFrame).
        """
        return _read_entries(
            self._client,
            "items",
            full=full,
            cache_dir=cache_dir,
            category_title=category_title,
        )

    def entry(self, item_id: int | str) -> _ItemEntry:
        """Return the operations namespace for a specific Resource / Database item."""
        return _ItemEntry(self._client, item_id)

    # -- Create (with dry run and record), duplicate check, upsert, and ID lookup for links

    def init(self, *, dry_run: bool = False, record=None, validate=None, **kwargs):
        """Create an entry (same arguments as the base service's init). Returns the new ID.

        With dry_run=True, return a plan.Plan without creating anything. Pass record to log the
        change as a comment on the new entry. Pass a schema as validate (or use elab.use_schema(..., on_write=True)) to
        validate the extra_fields values in metadata_update and stop without creating if there are errors.
        """
        schema = self._client._write_schema(validate)
        if not dry_run and record is None and schema is None:
            return self._get_service().init(**kwargs)
        return _planned_init(self, kwargs, dry_run=dry_run, record=record, schema=schema)

    def find_existing(self, **kwargs) -> list[dict]:
        """Find existing entries by a combination of fields, title, and category (find.find_existing)."""
        from .find import find_existing

        return find_existing(self, **kwargs)

    def resolve_id(self, **kwargs) -> int:
        """Return the ID of the single matching entry; stop if there are 0 or 2+ matches (find.resolve_id)."""
        from .find import resolve_id

        return resolve_id(self, **kwargs)

    def upsert(self, **kwargs):
        """Stop or update if the entry exists; create it if not (find.upsert)."""
        from .find import upsert

        return upsert(self, **kwargs)

    @property
    def query(self):
        """Return the item search service for the current team_id."""
        if self._query is None:
            self._query = self.query_for(self._client.team_id)
        return self._query

    def query_for(self, team_id: int | str):
        """Return the item search service for the given team_id."""
        from .search import item_search

        return item_search(
            self._client.api_client,
            team_id=int(team_id),
        )

    @property
    def categories(self):
        """Return the item category service for the current team_id."""
        if self._categories is None:
            self._categories = self.categories_for(self._client.team_id)
        return self._categories

    def categories_for(self, team_id: int | str):
        """Return the item category service for the given team_id."""
        from .categories import item_categories

        return item_categories(
            self._client.api_client,
            int(team_id),
        )

    @property
    def statuses(self):
        """Return the item status service for the current team_id."""
        if self._statuses is None:
            self._statuses = self.statuses_for(self._client.team_id)
        return self._statuses

    def statuses_for(self, team_id: int | str):
        """Return the item status service for the given team_id."""
        from .statuses import item_statuses

        return item_statuses(
            self._client.api_client,
            int(team_id),
        )

    @property
    def templates(self):
        """Return the item template / category service for the current team_id."""
        if self._templates is None:
            self._templates = self.templates_for(self._client.team_id)
        return self._templates

    def templates_for(self, team_id: int | str):
        """Return the item template / category service for the given team_id."""
        from .templates import item_templates

        return item_templates(
            self._client.api_client,
            int(team_id),
        )



class _ElabClient:
    """Internal client that is the entry point for all of elabftw_toolkit."""

    def __init__(
        self,
        team_name: str,
        host_url: str | None = None,
        api_key: str | None = None,
        *,
        key_file: str | os.PathLike | None = None,
        verify_ssl: bool | str | os.PathLike | None = None,
        debug: bool = False,
    ) -> None:
        if not team_name:
            raise ValueError("team_name must be specified.")

        resolved_host_url = host_url or os.environ.get(ENV_HOST_URL)
        if not resolved_host_url:
            raise ValueError(
                f"No host_url given, and {ENV_HOST_URL} is not set"
                " (renamed from the former HOST_URL)."
            )
        resolved_api_key = _resolve_api_key(api_key, key_file)

        self.host_url = _normalize_host_url(resolved_host_url)
        self.api_key = resolved_api_key.strip()
        self.team_name = team_name.strip()
        self.verify_ssl = _resolve_verify_ssl(verify_ssl)
        self.debug = debug

        self._api_client: elabapi_python.ApiClient | None = None
        self._team_id: int | None = None
        self._experiments_namespace = _ExperimentNamespace(self)
        self._items_namespace = _ItemNamespace(self)
        self._teams_service = None
        self._tags_service = None
        self.schema = None               # Set by use_schema() (schema.Schema)
        self.validate_on_write = False   # If True, validate against the schema before writing

    @property
    def api_client(self) -> elabapi_python.ApiClient:
        """Return the internal eLabFTW ApiClient, creating it if needed."""
        if self._api_client is None:
            self._api_client = self._create_api_client()

        return self._api_client

    @property
    def team_id(self) -> int:
        """Check the configured team_name against the current team and return the team_id."""
        if self._team_id is None:
            self._team_id = self.teams.current_id(debug=self.debug)

        return self._team_id

    def _create_api_client(self) -> elabapi_python.ApiClient:
        """Create the eLabFTW ApiClient."""
        if not self.verify_ssl:
            _warn_unverified(self.host_url)
            # One line per server is enough, so hide urllib3's InsecureRequestWarning (shown on every call).
            # Warning filters apply to the whole process, so the filter is limited to this
            # category and source (urllib3). Other libraries and other warning types are unaffected.
            warnings.filterwarnings(
                "ignore",
                category=InsecureRequestWarning,
                module=r"urllib3(\.|$)",
            )

        if self.debug:
            print("host =", self.host_url)
            print("api_key is set =", bool(self.api_key))
            print("api_key length =", len(self.api_key))
            print("verify_ssl =", self.verify_ssl)

        configuration = elabapi_python.Configuration()
        configuration.host = self.host_url
        configuration.api_key["api_key"] = self.api_key
        configuration.debug = self.debug
        # The direct calls that bypass the SDK (_http) read the same two settings from this api_client
        configuration.verify_ssl = bool(self.verify_ssl)
        configuration.ssl_ca_cert = self.verify_ssl if isinstance(self.verify_ssl, str) else None

        api_client = elabapi_python.ApiClient(configuration)
        _explain_cert_errors(api_client.rest_client)

        api_client.set_default_header(
            header_name="Authorization",
            header_value=self.api_key,
        )

        return api_client

    def check_connection(self) -> None:
        """Check the API connection."""
        _check_api_connection(self.api_client)

    def get(self, path: str, **params):
        """GET from API v2 and return the JSON (e.g. elab.get("/users/me"), elab.get("/items", limit=10)).

        For reading things the toolkit has no dedicated function for. Transient failures are retried.
        """
        return _http.api_get(self.api_client, path, **params)

    def patch(self, path: str, body: dict):
        """PATCH API v2 and return the response JSON (e.g. elab.patch("/items_types/3", {"title": "..."})).

        To update an entry, use elab.items.entry(id).patch(...) or similar.
        """
        return _http.api_patch(self.api_client, path, body)

    # -- Schema, plans, and SDK check

    def use_schema(self, schema, *, on_write: bool = True):
        """Set the schema (a schema.Schema or the path to its file).

        With on_write=True (default), fields.update(), set_link(), init(), and plan.execute()
        validate the fields before writing (errors stop the write; warnings are logged and the write proceeds).
        use_schema(None) removes it.
        """
        if schema is not None and not hasattr(schema, "validate"):
            from .schema import Schema

            schema = Schema.load(schema)
        self.schema = schema
        self.validate_on_write = bool(on_write) and schema is not None
        return schema

    def _write_schema(self, validate):
        if validate is False:
            return None
        if validate is not None and validate is not True:
            return validate
        if validate is True or self.validate_on_write:
            if self.schema is None and validate is True:
                raise ValueError("validate=True, but no schema is set with elab.use_schema(schema)")
            return self.schema
        return None

    def plan(self):
        """Create a write plan (plan.Plan)."""
        from .plan import Plan

        return Plan(self)

    @staticmethod
    def check_sdk() -> list[str]:
        """List the API classes and methods the toolkit uses that are missing from the installed elabapi_python."""
        from . import _compat

        return _compat.check_sdk()

    @property
    def permission_base(self):
        """Return the namespace of base permission constants.

        Examples
        --------
        elab.permission_base.team
        elab.permission_base.owner_admin
        elab.permission_base.owner_only
        """
        from .permissions import PERMISSION_BASE

        return PERMISSION_BASE

    @property
    def teams(self):
        """Return the team service."""
        if self._teams_service is None:
            from .teams import teams

            self._teams_service = teams(
                self.api_client,
                default_team_name=self.team_name,
            )

        return self._teams_service

    @property
    def tags(self):
        """Return the tag service."""
        if self._tags_service is None:
            from .tags import tags

            self._tags_service = tags(self.api_client)

        return self._tags_service

    def entry(self, kind: str, entity_id: int | str):
        """Return the entry for kind ("experiments" / "items"; singular also accepted) and ID.

        elab.entry("items", 5) is the same as elab.items.entry(5). Useful in scripts that hold kind in a variable.
        """
        kind = common._normalize_entity_type(kind)
        namespace = self.experiments if kind == "experiments" else self.items
        return namespace.entry(entity_id)

    @property
    def experiments(self):
        """Return the namespace for Experiment operations."""
        return self._experiments_namespace

    @property
    def items(self):
        """Return the namespace for Resource / Database item operations."""
        return self._items_namespace

# Factory function

def client(
    team_name: str,
    host_url: str | None = None,
    api_key: str | None = None,
    *,
    key_file: str | os.PathLike | None = None,
    verify_ssl: bool | str | os.PathLike | None = None,
    debug: bool = False,
    check: bool = False,
) -> _ElabClient:
    """Return the shared elabftw_toolkit client.

    The host and key are read from environment variables unless given as arguments (.env files are not
    loaded; call load_dotenv() or similar yourself if needed).

    host_url : argument → ELABFTW_HOST_URL environment variable. /api/v2 is appended if there is no path.
    api_key  : api_key argument → key_file argument (a text file containing only the key)
               → ELABFTW_API_KEY environment variable → ELABFTW_KEY_FILE environment variable.
    verify_ssl : verify_ssl argument → ELABFTW_VERIFY_SSL environment variable → True.
        True checks the server certificate, False does not (only on a network you trust), and the path of a
        CA certificate file (.pem) checks against that CA.
    check : bool, optional
        If True, check the API connection and team_name.
    """
    client = _ElabClient(
        team_name=team_name,
        host_url=host_url,
        api_key=api_key,
        key_file=key_file,
        verify_ssl=verify_ssl,
        debug=debug,
    )

    if check:
        # Check the connection
        client.check_connection()
        # Check the team
        _ = client.team_id

    return client
