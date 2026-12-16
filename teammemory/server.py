"""Local web app: chat with the team memory and browse the sample data.

Run with: python -m teammemory serve   →   http://localhost:8000

- Chat answers come only from cognee (`answer.ask` calls `cognee.recall`).
- The data browser reads the sample files directly, so you can see what was
  loaded and check answers against it. It is not used to answer questions.
"""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory.answer import DEFAULT_STRATEGY, SOURCES, ask
from teammemory.authoring import ADDERS, ENTIRE_AGENTS, JIRA_STATUSES
from teammemory.config import PROJECT_ROOT, STORE
from teammemory.connectors import CONNECTORS
from teammemory.ingest import _load_state, collect, ingest
from teammemory.notes import forget_note, list_notes, teach

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

STATIC = Path(__file__).parent / "static"
DATA = PROJECT_ROOT / "data"
GRAPH_FILE = STORE / "graph.html"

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


@app.post("/api/new/{source}")
async def api_new(source: str, fields: dict[str, str]):
    """Add a Discord message, Confluence page, Jira issue or Entire checkpoint to the
    sample files, then load it into cognee (unchanged documents are skipped)."""
    if source not in ADDERS:
        raise HTTPException(404, f"Unknown source: {source}")
    try:
        key = ADDERS[source](**fields)
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc))
    counts = await ingest([source])
    return {"key": key, **counts}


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
    return {"documents": docs, "people": people,
            "choices": {"jira_statuses": JIRA_STATUSES, "entire_agents": ENTIRE_AGENTS}}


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


# cognee's graph drawing takes about 2 minutes (its semantic layout embeds every node),
# so it is drawn on request in the background, saved, and the saved page is reused.
_graph_job: dict = {"task": None, "started": None, "error": None}

NO_DRAWING_YET = """<!DOCTYPE html><meta charset="utf-8"><body style="font:15px system-ui;color:#5d6778;
padding:40px;text-align:center">No drawing yet. Click <b>Redraw</b> above to draw cognee's graph
(it takes 1–2 minutes, and you can keep asking questions meanwhile).</body>"""


async def _draw_graph() -> None:
    import cognee
    partial = GRAPH_FILE.with_suffix(".drawing.html")
    try:
        await cognee.visualize_graph(destination_file_path=str(partial), dataset=None, full=True)
        partial.replace(GRAPH_FILE)  # swap in only a finished drawing
        _graph_job["error"] = None
    except Exception as exc:  # report it on the page; keep the previous drawing
        _graph_job["error"] = f"{exc.__class__.__name__}: {exc}"[:300]
        partial.unlink(missing_ok=True)


def _graph_status() -> dict:
    task = _graph_job["task"]
    drawn = GRAPH_FILE.stat().st_mtime if GRAPH_FILE.exists() else None
    return {
        "drawing": bool(task and not task.done()),
        "started": _graph_job["started"],
        "drawn_at": datetime.fromtimestamp(drawn, timezone.utc).isoformat() if drawn else None,
        "error": _graph_job["error"],
    }


@app.get("/api/graph")
async def api_graph():
    """The last saved drawing of cognee's knowledge graph, drawn by cognee's own visualizer."""
    if not GRAPH_FILE.exists():
        return HTMLResponse(NO_DRAWING_YET)
    return FileResponse(GRAPH_FILE, media_type="text/html")


@app.get("/api/graph/status")
async def api_graph_status():
    return _graph_status()


@app.post("/api/graph/redraw")
async def api_graph_redraw():
    """Start drawing the graph again in the background (one drawing at a time)."""
    if not _graph_status()["drawing"]:
        GRAPH_FILE.parent.mkdir(parents=True, exist_ok=True)
        _graph_job.update(task=asyncio.create_task(_draw_graph()),
                          started=datetime.now(timezone.utc).isoformat(), error=None)
    return _graph_status()


@app.post("/api/ingest")
async def api_ingest():
    return await ingest(list(CONNECTORS))


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="warning")
