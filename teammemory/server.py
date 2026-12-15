"""Local web app: chat with the team memory and browse the sample data.

Run with: python -m teammemory serve   →   http://localhost:8000

- Chat answers come only from cognee (`answer.ask` calls `cognee.recall`).
- The data browser reads the sample files directly, so you can see what was
  loaded and check answers against it. It is not used to answer questions.
"""

import json
from pathlib import Path

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory.answer import DEFAULT_STRATEGY, SOURCES, ask
from teammemory.config import PROJECT_ROOT
from teammemory.connectors import CONNECTORS
from teammemory.ingest import _load_state, collect, ingest
from teammemory.notes import forget_note, list_notes, teach

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

STATIC = Path(__file__).parent / "static"
DATA = PROJECT_ROOT / "data"

app = FastAPI(title="Team Memory")


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    sources: list[str] | None = None
    strategy: str = DEFAULT_STRATEGY


class TeachRequest(BaseModel):
    note: str = Field(min_length=3)
    author: str = "A teammate"


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/ask")
async def api_ask(req: AskRequest):
    sources = [s for s in (req.sources or SOURCES) if s in SOURCES]
    answer = await ask(req.question.strip(), req.strategy, sources)
    return answer.to_dict()


@app.post("/api/teach")
async def api_teach(req: TeachRequest):
    doc = await teach(req.note, req.author.strip() or "A teammate")
    return {"id": doc.id, "key": doc.key, "people": doc.people, "timestamp": doc.timestamp}


@app.get("/api/notes")
async def api_notes():
    return list_notes()


@app.delete("/api/notes/{note_id}")
async def api_forget_note(note_id: str):
    removed = await forget_note(note_id)
    if not removed:
        raise HTTPException(404, "No such note")
    return {"removed": removed}


@app.delete("/api/notes")
async def api_forget_all_notes():
    return {"removed": await forget_note(None)}


@app.get("/api/sources")
async def api_sources():
    """Every sample document as the connectors read it, and whether it is in cognee."""
    state = _load_state()
    docs = []
    for doc in collect(list(CONNECTORS)):
        saved = state.get(doc.key)
        docs.append({
            "key": doc.key, "source": doc.source, "id": doc.id, "title": doc.title,
            "url": doc.url, "people": doc.people, "timestamp": doc.timestamp,
            "metadata": doc.metadata, "body": doc.body,
            "in_memory": bool(saved and saved["hash"] == doc.content_hash()),
            "file": _file_for(doc),
        })
    for note in list_notes():
        docs.append({
            "key": f"notes:{note['id']}", "source": "notes", "id": note["id"],
            "title": note["title"], "url": "", "people": [], "timestamp": note.get("timestamp", ""),
            "metadata": {"Author": note.get("author", "")}, "body": "", "in_memory": True, "file": None,
        })
    people = json.loads((DATA / "people.json").read_text())["people"]
    return {"documents": docs, "people": people}


def _file_for(doc) -> str | None:
    """The sample file a document came from, relative to data/."""
    folder = DATA / CONNECTORS[doc.source].DEFAULT_PATH.split("/", 1)[1]
    for file in sorted(folder.glob("*")):
        text = file.read_text()
        needle = {"discord": doc.id.split("/")[0], "confluence": f"page_id: {doc.id}"}.get(doc.source, doc.id)
        if needle in text:
            return str(file.relative_to(DATA))
    return None


@app.get("/api/file")
async def api_file(path: str):
    """The raw text of one sample file under data/."""
    target = (DATA / path).resolve()
    if DATA.resolve() not in target.parents or not target.is_file():
        raise HTTPException(404, "No such file")
    return {"path": path, "text": target.read_text()}


@app.post("/api/ingest")
async def api_ingest():
    return await ingest(list(CONNECTORS))


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="warning")
