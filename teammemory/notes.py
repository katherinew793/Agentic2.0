"""Team notes: facts people tell Team Memory directly ("Ben has taken over food from Chloe").

Notes are saved into cognee's `notes` dataset with `cognee.remember`, so they
live on disk and survive a restart. They are newer than the imported sources,
so answers put a relevant note first (see answer.py).
"""

from datetime import datetime, timezone
from uuid import UUID

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory import people
from teammemory.document import Document
from teammemory.ingest import _data_id, _load_state, _save_state

import cognee

DATASET = "notes"


def _note_document(text: str, author: str, when: datetime) -> Document:
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    short = text if len(text) <= 60 else text[:57] + "..."
    return Document(
        source=DATASET,
        id=f"note-{stamp}",
        title=f"Team note: {short}",
        body=f"{author} told Team Memory on {when:%b %d, %Y}: {text}",
        people=people.unique([*people.mentioned_in(text)]),
        timestamp=when.isoformat(timespec="seconds"),
        metadata={"Author": author, "Kind": "Team note (newer than the imported sources)"},
    )


async def teach(text: str, author: str = "A teammate") -> Document:
    """Save a note into cognee. Returns the stored document."""
    doc = _note_document(text.strip(), author, datetime.now(timezone.utc))
    result = await cognee.remember(doc.to_text(), dataset_name=DATASET)
    state = _load_state()
    state[doc.key] = {"hash": doc.content_hash(), "data_id": _data_id(result),
                      "title": doc.title, "author": author, "timestamp": doc.timestamp}
    _save_state(state)
    return doc


def list_notes() -> list[dict]:
    """Notes taught so far, oldest first (from the local record kept next to cognee's data)."""
    notes = [{"id": key.split(":", 1)[1], **value} for key, value in _load_state().items()
             if key.startswith(f"{DATASET}:")]
    return sorted(notes, key=lambda n: n.get("timestamp", ""))


async def forget_note(note_id: str | None = None) -> int:
    """Remove one note from cognee, or all notes when note_id is None. Returns how many were removed."""
    state = _load_state()
    keys = [k for k in state if k.startswith(f"{DATASET}:") and (note_id is None or k == f"{DATASET}:{note_id}")]
    if note_id is None and keys:
        await cognee.forget(dataset=DATASET)
    for key in keys:
        if note_id is not None and state[key].get("data_id"):
            await cognee.forget(data_id=UUID(state[key]["data_id"]), dataset=DATASET)
        del state[key]
    _save_state(state)
    return len(keys)
