"""AI coding sessions recorded by Entire → one Document per checkpoint.

Two modes:
- sample (default): reads data/entire/*.json, in the shape of Entire's JSON output.
- live: also runs the `entire` CLI in this repo (`checkpoint list --json`,
  `checkpoint explain <id> --json` and `session intents --json`) and adds this
  project's own checkpoints, with their full commit messages, next to the samples.
"""

import json
import re
import subprocess
from dataclasses import asdict
from pathlib import Path

from teammemory import people
from teammemory.config import PROJECT_ROOT, STORE
from teammemory.document import Document

DEFAULT_PATH = "data/entire"
LIVE_REPO = "Team Memory (this project)"
LIVE_CACHE = STORE / "entire_live.json"  # gitignored, with the rest of .cognee_data
MAX_FILES = 8


def _to_document(cp: dict, repo: str) -> Document:
    author = people.resolve(cp.get("author", ""))
    files = cp.get("files_touched", [])
    body = [
        f"{author or 'Someone'} made checkpoint {cp['checkpoint_id']} with {cp.get('agent', 'an AI agent')}.",
        f"Commit: {cp.get('message', '')}",
    ]
    if cp.get("intent"):
        body.append(f"Goal of the session: {cp['intent']}")
    if cp.get("full_message"):
        body.append(f"Full commit message:\n{cp['full_message']}\n")
    if files:
        shown = ", ".join(files[:MAX_FILES]) + (f" and {len(files) - MAX_FILES} more" if len(files) > MAX_FILES else "")
        body.append(f"Files changed by {author or 'the author'}: {shown}")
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


def _commit_messages() -> dict[str, str]:
    """Full commit message for each checkpoint id, from the Entire-Checkpoint trailer
    that Entire adds to every commit. The message body holds the decision story
    (what was tried, learned and changed); `entire checkpoint list` gives only the subject."""
    log = subprocess.run(
        ["git", "log", "--format=%(trailers:key=Entire-Checkpoint,valueonly,separator=%x2C)%x1f%B%x1e"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, check=True).stdout
    messages = {}
    for record in log.split("\x1e"):
        ids, _, message = record.strip().partition("\x1f")
        message = re.sub(r"\n*Entire-Checkpoint:.*$", "", message.strip(), flags=re.M).strip()
        for cp_id in filter(None, (i.strip() for i in ids.split(","))):
            messages[cp_id] = message
    return messages


def load_live() -> list[Document]:
    """This repo's real checkpoints (how Team Memory itself was built), read through the
    entire CLI, each with its full commit message. Saved to LIVE_CACHE so the web app's
    data browser can show them without calling the CLI."""
    intents = {s["session_id"]: s for s in _entire_json("session", "intents").get("session_intents", [])}
    messages = _commit_messages()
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
            "full_message": messages.get(cp["checkpoint_id"], ""),
        }
        docs.append(_to_document(cp, repo=LIVE_REPO))
    LIVE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    LIVE_CACHE.write_text(json.dumps([asdict(d) for d in docs], indent=2))
    return docs


def load_live_cached() -> list[Document]:
    """The real checkpoints from the last `ingest --entire-live`, or none."""
    if not LIVE_CACHE.exists():
        return []
    return [Document(**d) for d in json.loads(LIVE_CACHE.read_text())]
