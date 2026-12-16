"""Run connectors and write their documents into cognee, one dataset per source.

Re-running is safe: a document whose text has not changed is skipped. A changed
document has its old copy removed from cognee before the new one is added.
"""

import json
from uuid import UUID
from pathlib import Path

from teammemory.config import PROJECT_ROOT, STORE
from teammemory.connectors import CONNECTORS, entire
from teammemory.document import Document

import cognee  # after teammemory.config, which sets cognee's storage folders

STATE_FILE = STORE / "ingest_state.json"


def _load_state() -> dict:
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True))


def _data_id(result) -> str | None:
    """Best effort: the id cognee gave the stored item, so it can be forgotten later."""
    try:
        info = result.to_dict()
    except Exception:
        return None
    for key in ("data_id", "id"):
        if info.get(key):
            return str(info[key])
    items = info.get("items") or info.get("data") or []
    if items and isinstance(items[0], dict):
        return str(items[0].get("data_id") or items[0].get("id") or "") or None
    return None


def collect(sources: list[str], entire_live: bool = False) -> list[Document]:
    docs = []
    for name in sources:
        connector = CONNECTORS[name]
        docs += connector.load(PROJECT_ROOT / connector.DEFAULT_PATH)
        if name == "entire":
            # This project's real checkpoints: read fresh with entire_live, else the last copy.
            docs += entire.load_live() if entire_live else entire.load_live_cached()
    return docs


async def ingest(sources: list[str], entire_live: bool = False, reset: bool = False) -> dict:
    state = _load_state()

    if reset:
        for name in sources:
            try:
                await cognee.forget(dataset=name)
            except Exception as exc:  # dataset may not exist yet
                print(f"  (nothing to reset for {name}: {exc.__class__.__name__})")
            state = {k: v for k, v in state.items() if not k.startswith(f"{name}:")}
        _save_state(state)

    counts = {"added": 0, "updated": 0, "unchanged": 0}
    for doc in collect(sources, entire_live):
        digest = doc.content_hash()
        previous = state.get(doc.key)
        if previous and previous["hash"] == digest:
            counts["unchanged"] += 1
            continue

        if previous and previous.get("data_id"):
            await cognee.forget(data_id=UUID(previous["data_id"]), dataset=doc.source)

        result = await cognee.remember(doc.to_text(), dataset_name=doc.source)
        state[doc.key] = {"hash": digest, "data_id": _data_id(result), "title": doc.title}
        _save_state(state)  # after each document, so an interrupted run keeps its progress
        counts["updated" if previous else "added"] += 1
        print(f"  {'updated' if previous else 'added'} {doc.key}  {doc.title}")

    return counts
