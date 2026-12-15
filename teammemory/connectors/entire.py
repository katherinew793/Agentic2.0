"""AI coding sessions recorded by Entire → one Document per checkpoint.

Two modes:
- sample (default): reads data/entire/*.json, in the shape of Entire's JSON output.
- live: runs the `entire` CLI in this repo (`checkpoint list --json`,
  `checkpoint explain <id> --json` and `session intents --json`).
"""

import json
import subprocess
from pathlib import Path

from teammemory import people
from teammemory.config import PROJECT_ROOT
from teammemory.document import Document

DEFAULT_PATH = "data/entire"


def _to_document(cp: dict, repo: str) -> Document:
    author = people.resolve(cp.get("author", ""))
    files = cp.get("files_touched", [])
    body = [
        f"{author or 'Someone'} made checkpoint {cp['checkpoint_id']} with {cp.get('agent', 'an AI agent')}.",
        f"Commit: {cp.get('message', '')}",
    ]
    if cp.get("intent"):
        body.append(f"Goal of the session: {cp['intent']}")
    if files:
        body.append(f"Files changed by {author or 'the author'}: {', '.join(files)}")
    return Document(
        source="entire",
        id=cp["checkpoint_id"],
        title=cp.get("message", cp["checkpoint_id"]),
        body="\n".join(body),
        people=people.unique([author]),
        timestamp=cp.get("date", ""),
        metadata={
            "Repo": repo,
            "Branch": cp.get("branch", ""),
            "Agent": cp.get("agent", ""),
            "Author": author,
        },
    )


def load(path: Path) -> list[Document]:
    docs = []
    for file in sorted(path.glob("*.json")):
        data = json.loads(file.read_text())
        docs += [_to_document(cp, data.get("repo", "")) for cp in data["checkpoints"]]
    return docs


def _entire_json(*args: str):
    out = subprocess.run(["entire", *args, "--json"], cwd=PROJECT_ROOT,
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def load_live() -> list[Document]:
    """Checkpoints on this repo's current branch, read through the entire CLI."""
    intents = {s["session_id"]: s for s in _entire_json("session", "intents").get("session_intents", [])}
    docs = []
    for cp in _entire_json("checkpoint", "list"):
        detail = _entire_json("checkpoint", "explain", cp["checkpoint_id"])
        session = intents.get(cp.get("session_id"), {})
        cp = {
            **cp,
            "branch": detail.get("branch", ""),
            "files_touched": detail.get("files_touched", []),
            "intent": session.get("intent", ""),
            "author": session.get("owner", {}).get("display_name", ""),
        }
        docs.append(_to_document(cp, repo="this repo"))
    return docs
