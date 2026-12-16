"""Add a Discord message, Confluence page, Jira issue or Entire checkpoint by hand.

Each function writes into the sample files under data/, in the same format the
connectors read (so the new item looks exactly like the existing samples), and
returns the key of the document it creates or changes. The caller then runs
ingest for that source, which loads only new or changed documents into cognee.

People are given by name ("Chloe Park") and stored as that person's handle in
the source (chloe.cooks on Discord, cpark in Jira, chloepark on GitHub).
"""

import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from teammemory.config import PROJECT_ROOT

DATA = PROJECT_ROOT / "data"
PEOPLE_FILE = DATA / "people.json"


def _people() -> list[dict]:
    return json.loads(PEOPLE_FILE.read_text())["people"]


def _person(name: str) -> dict:
    for p in _people():
        if p["name"].lower() == name.strip().lower():
            return p
    raise ValueError(f"Unknown person: {name!r}. Pick someone from data/people.json.")


def _one_line(text: str, field: str) -> str:
    text = " ".join(text.split())
    if not text:
        raise ValueError(f"{field} is required.")
    return text


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _append(path: Path, list_key: str, item: dict) -> None:
    """Add item at the end of the file's main list as one line, leaving the rest of the
    hand-formatted file exactly as it was."""
    text = path.read_text().rstrip()
    before_count = len(json.loads(text)[list_key])
    end = text.rindex("]")  # the main list closes just before the file's final "}"
    head = text[:end].rstrip()
    joiner = "\n" if head.endswith("[") else ",\n"
    new = f"{head}{joiner}    {json.dumps(item, ensure_ascii=False)}\n  {text[end:]}\n"
    if len(json.loads(new)[list_key]) != before_count + 1:  # never write a file we broke
        raise ValueError(f"Could not add to {path.name}; it is not in the expected layout.")
    path.write_text(new)


# ---------------- Discord ----------------

def add_discord(channel: str, author: str, content: str) -> str:
    """Post a message to a channel (data/discord/<channel>.json), created if new."""
    channel = re.sub(r"[^a-z0-9-]", "", channel.strip().lstrip("#").lower().replace(" ", "-"))
    if not channel:
        raise ValueError("Channel is required (letters, numbers and dashes).")
    content = content.strip()
    if not content:
        raise ValueError("Message is required.")
    person = _person(author)
    path = DATA / "discord" / f"{channel}.json"
    existing = sorted((DATA / "discord").glob("*.json"))
    is_new_channel = not path.exists()
    if not is_new_channel:
        export = None
    else:
        guild = json.loads(existing[0].read_text())["guild"] if existing else {"id": "900000000000000001", "name": "Party Team"}
        channel_ids = [int(json.loads(f.read_text())["channel"]["id"]) for f in existing]
        export = {
            "_comment": "Fake data. Shape follows a DiscordChatExporter JSON export (one file per channel).",
            "guild": guild,
            "channel": {"id": str(max(channel_ids, default=910000000000000000) + 1), "type": "GuildTextChat",
                        "category": "Holiday Party", "name": channel},
            "messages": [],
        }
    all_ids = [int(m["id"]) for f in existing for m in json.loads(f.read_text())["messages"]]
    now = _now()
    message = {
        "id": str(max(all_ids, default=920000000000000000) + 1),
        "type": "Default",
        "timestamp": now.isoformat(),
        "author": {"id": person["discord"], "name": person["discord"], "nickname": person["name"].split()[0]},
        "content": content,
    }
    if is_new_channel:
        export["messages"].append(message)
        _write_json(path, export)
    else:
        _append(path, "messages", message)
    return f"discord:{channel}/{now.date().isoformat()}"


# ---------------- Confluence ----------------

def add_confluence(title: str, author: str, body: str, labels: str = "") -> str:
    """Write a new page (data/confluence/<slug>.md) with front matter like the samples."""
    title = _one_line(title, "Title")
    body = body.strip()
    if not body:
        raise ValueError("Page text is required.")
    person = _person(author)
    folder = DATA / "confluence"
    ids = []
    for f in folder.glob("*.md"):
        m = re.search(r"^page_id:\s*(\d+)", f.read_text(), re.M)
        if m:
            ids.append(int(m.group(1)))
    page_id = max(ids, default=201000) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "page"
    path = folder / f"{slug}.md"
    if path.exists():
        path = folder / f"{slug}-{page_id}.md"
    labels = ", ".join(_one_line(l, "Label") for l in labels.split(",") if l.strip())
    path.write_text(
        "---\n"
        f"page_id: {page_id}\n"
        f"title: {title}\n"
        "space: PARTY\n"
        f"author: {person['jira']}\n"
        f"last_updated: {_now().isoformat().replace('+00:00', 'Z')}\n"
        f"url: https://wiki.example.com/spaces/PARTY/pages/{page_id}\n"
        f"labels: {labels}\n"
        "---\n"
        f"# {title}\n\n{body}\n"
    )
    return f"confluence:{page_id}"


# ---------------- Jira ----------------

JIRA_STATUSES = ["To Do", "In Progress", "Blocked", "Done"]


def add_jira(summary: str, assignee: str, reporter: str, status: str = "To Do",
             description: str = "", labels: str = "") -> str:
    """Add an issue (PARTY-n) to data/jira/issues.json."""
    summary = _one_line(summary, "Summary")
    if status not in JIRA_STATUSES:
        raise ValueError(f"Status must be one of {', '.join(JIRA_STATUSES)}.")
    who, by = _person(assignee), _person(reporter)
    path = DATA / "jira" / "issues.json"
    data = json.loads(path.read_text())  # read only, for the next key
    numbers = [int(i["key"].split("-")[1]) for i in data["issues"] if i["key"].startswith("PARTY-")]
    key = f"PARTY-{max(numbers, default=0) + 1}"
    now = _now().strftime("%Y-%m-%dT%H:%M:%S.000+0000")
    _append(path, "issues", {
        "key": key,
        "fields": {
            "project": {"key": "PARTY", "name": "Holiday Party"},
            "summary": summary,
            "status": {"name": status},
            "assignee": {"accountId": who["jira"], "displayName": who["name"]},
            "reporter": {"accountId": by["jira"], "displayName": by["name"]},
            "labels": [_one_line(l, "Label").replace(" ", "-") for l in labels.split(",") if l.strip()],
            "created": now,
            "updated": now,
            "description": description.strip(),
            "issuelinks": [],
            "comment": {"comments": []},
        },
    })
    return f"jira:{key}"


# ---------------- Entire ----------------

ENTIRE_AGENTS = ["Claude Code", "Cursor", "Codex", "Gemini CLI"]
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _checkpoint_id() -> str:
    """A 26-character id in the same alphabet as Entire's checkpoint ids."""
    return "01M9" + "".join(secrets.choice(_CROCKFORD) for _ in range(22))


def add_entire(author: str, message: str, intent: str = "", files: str = "",
               agent: str = "Claude Code", branch: str = "main") -> str:
    """Add an AI coding checkpoint to data/entire/checkpoints.json."""
    message = _one_line(message, "Commit message")
    if agent not in ENTIRE_AGENTS:
        raise ValueError(f"Agent must be one of {', '.join(ENTIRE_AGENTS)}.")
    person = _person(author)
    path = DATA / "entire" / "checkpoints.json"
    cp_id = _checkpoint_id()
    _append(path, "checkpoints", {
        "checkpoint_id": cp_id,
        "agent": agent,
        "date": _now().isoformat(),
        "message": message,
        "author": person["github"],
        "branch": re.sub(r"[^A-Za-z0-9._/-]", "-", branch.strip()) or "main",
        "intent": " ".join(intent.split()),
        "files_touched": [f.strip() for f in re.split(r"[,\n]", files) if f.strip()],
    })
    return f"entire:{cp_id}"


ADDERS = {"discord": add_discord, "confluence": add_confluence, "jira": add_jira, "entire": add_entire}
