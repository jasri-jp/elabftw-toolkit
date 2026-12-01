"""
test_sdk_compat.py

Check that the APIs the toolkit uses work with the installed elabapi_python against a real eLabFTW (6.0.x).
Read only (no writes). It also builds dry_run plans but does not run them.

    python tests/live/test_sdk_compat.py

The host and key come from .env / .env.test or environment variables (ELABFTW_HOST_URL, ELABFTW_API_KEY, ELABFTW_KEY_FILE).
Also reads ELABFTW_TEAM_NAME (default: benten) and ELABFTW_ITEM_ID (default: the first item in the list).
"""

import os
import sys
import traceback

from dotenv import load_dotenv

import elabftw_toolkit
from elabftw_toolkit import _compat


def check(label, func):
    try:
        out = func()
        n = len(out) if hasattr(out, "__len__") else ""
        print(f"[OK] {label} {n}")
        return out, True
    except Exception as exc:
        print(f"[NG] {label}: {type(exc).__name__}: {str(exc)[:200]}")
        if os.getenv("ELABFTW_DEBUG"):
            traceback.print_exc()
        return None, False


def main() -> int:
    load_dotenv()
    load_dotenv(".env.test", override=True)
    team = os.getenv("ELABFTW_TEAM_NAME", "benten")
    elab = elabftw_toolkit.client(team)

    print("elabapi_python =", _compat.sdk_version())
    missing = _compat.check_sdk()
    print("check_sdk() =", missing or "all present")
    ok = not missing

    info, _ = check("GET /info", lambda: elab.get("/info"))
    if isinstance(info, dict):
        print("     eLabFTW =", info.get("elabftw_version"))

    api = elab.api_client
    results = [
        check("TeamsApi.read_teams", lambda: _compat.api("TeamsApi", api).read_teams()),
        check("team_id", lambda: [elab.team_id]),
        check("ExperimentCategoriesApi (experiments.categories.list)", lambda: elab.experiments.categories.list()),
        check("ResourceCategoriesApi (items.categories.list)", lambda: elab.items.categories.list()),
        check("ExperimentStatusApi (experiments.statuses.list)", lambda: elab.experiments.statuses.list()),
        check("ResourceStatusApi (items.statuses.list)", lambda: elab.items.statuses.list()),
        check("ExperimentsApi.read_experiments", lambda: _compat.api("ExperimentsApi", api).read_experiments(limit=1)),
        check("ItemsApi.read_items", lambda: _compat.api("ItemsApi", api).read_items(limit=1)),
        check("ExperimentsTemplatesApi.read_experiments_templates",
              lambda: _compat.api("ExperimentsTemplatesApi", api).read_experiments_templates()),
    ]
    ok &= all(r[1] for r in results)

    item_id = os.getenv("ELABFTW_ITEM_ID")
    if not item_id:
        rows = elab.get("/items", limit=1)
        item_id = rows[0]["id"] if rows else None
    if item_id:
        item_id = int(item_id)
        entry = elab.items.entry(item_id)
        print(f"\n--- items/{item_id} (read only) ---")
        more = [
            check("ItemsApi.get_item", lambda: [_compat.api("ItemsApi", api).get_item(item_id)]),
            check("UploadsApi.read_uploads (files.list)", lambda: entry.files.list()),
            check("LinksToItemsApi.read_entity_items_links", lambda: entry.links.item_list()),
            check("LinksToExperimentsApi.read_entity_experiments_links", lambda: entry.links.experiment_list()),
            check("StepsApi.read_steps (steps.list)", lambda: entry.steps.list()),
            check("comments.list", lambda: entry.comments.list()),
            check("fields (metadata)", lambda: dict(entry.fields)),
        ]
        ok &= all(r[1] for r in more)
        fields = dict(entry.fields)
        if fields:
            name = next(iter(fields))
            plan, good = check("fields.update(dry_run=True)",
                               lambda: entry.fields.update({name: fields[name]}, dry_run=True))
            ok &= good
            if plan is not None:
                print(plan)
        plan, good = check("lock(dry_run=True)", lambda: entry.lock(dry_run=True))
        ok &= good
    print("\nResult:", "all OK" if ok else "some NG")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
