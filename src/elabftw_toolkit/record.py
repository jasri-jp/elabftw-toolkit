"""Record who changed an entry and why (off by default).

    from elabftw_toolkit import ChangeRecord

    rec = ChangeRecord(by="Yamada", reason="Fix a typo in the purity")
    elab.items.entry(5).fields.update({"purity": "99.9%"}, record=rec)

After the write, one eLabFTW comment is added to the entry:

    [変更の記録] 担当者: Yamada
    理由: Fix a typo in the purity
    - field purity: 99% → 99.9%
    （elabftw-toolkit）

Why a comment:
  - An eLabFTW comment does not change the entry's body or metadata. Appending to the body
    would break HTML tables and the template layout, and would leak into search and exports
    (MaiML, etc.).
  - eLabFTW stamps each comment with its date and author (the API key owner) and shows it
    on the entry page. Tools that share one API key (such as /assist/) can still show who
    actually made the change by putting the person in the "担当者" field.
  - eLabFTW's own history (changelog, revisions) records what changed and when, but not
    the reason or, with a shared key, the actual person. The comment fills that gap.
  - In eLabFTW, adding a comment only needs read permission, so it should also work on a
    locked entry (lock blocks editing the body etc.; not yet tested on a real server).

``record`` accepts a ChangeRecord, a dict such as {"by": ..., "reason": ...}, or a string
(the reason only).
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import _http

__all__ = ["ChangeRecord", "as_record", "add_comment", "list_comments"]

TAG = "[変更の記録]"
FOOTER = "（elabftw-toolkit）"


@dataclass
class ChangeRecord:
    """The reason for a change and the person who made it."""

    by: str = ""                 # Person who made the change (may differ from the API key owner)
    reason: str = ""             # Reason for the change
    extra: dict[str, Any] = field(default_factory=dict)  # Anything else to record, such as a request number
    include_changes: bool = True  # Include "old value → new value" lines in the comment
    max_value_length: int = 200

    def format(self, changes: Iterable[Any] = ()) -> str:
        """Build the comment text (plain text). ``changes`` is a sequence of plan.Change."""
        head = TAG + (f" 担当者: {self.by}" if self.by else "")
        lines = [head]
        if self.reason:
            lines.append(f"理由: {self.reason}")
        for k, v in self.extra.items():
            lines.append(f"{k}: {v}")
        if self.include_changes:
            for c in changes:
                if getattr(c, "noop", False):
                    continue
                lines.append("- " + c.describe(self.max_value_length))
        lines.append(FOOTER)
        return "\n".join(lines)


def as_record(record: Any) -> ChangeRecord | None:
    """Convert a ChangeRecord, dict, string (the reason), or None to a ChangeRecord (or None)."""
    if record is None or record is False:
        return None
    if isinstance(record, ChangeRecord):
        return record
    if isinstance(record, str):
        return ChangeRecord(reason=record)
    if isinstance(record, dict):
        known = {"by", "reason", "extra", "include_changes", "max_value_length"}
        rec = ChangeRecord(**{k: v for k, v in record.items() if k in known})
        rec.extra.update({k: v for k, v in record.items() if k not in known})
        return rec
    raise TypeError(f"record must be a ChangeRecord, dict, or string (got {type(record).__name__})")


def add_comment(api_client, kind: str, entity_id: int | str, text: str) -> Any:
    """Add a comment to an entry (kind = items / experiments) via POST /{kind}/{id}/comments."""
    return _http.api_post(api_client, f"/{kind}/{int(entity_id)}/comments", {"comment": text})


def list_comments(api_client, kind: str, entity_id: int | str) -> list[dict]:
    """List an entry's comments (GET /{kind}/{id}/comments)."""
    return _http.api_get(api_client, f"/{kind}/{int(entity_id)}/comments") or []
