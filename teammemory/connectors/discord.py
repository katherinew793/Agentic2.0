"""Discord channel exports (DiscordChatExporter JSON) → one Document per channel per day."""

import json
import re
from collections import defaultdict
from pathlib import Path

from teammemory import people
from teammemory.document import Document

DEFAULT_PATH = "data/discord"


def _mentions_to_names(text: str) -> str:
    return re.sub(r"@([\w.]+)", lambda m: people.resolve(m.group(1)), text)


def load(path: Path) -> list[Document]:
    docs = []
    for file in sorted(path.glob("*.json")):
        export = json.loads(file.read_text())
        guild, channel = export["guild"], export["channel"]
        by_day = defaultdict(list)
        for msg in export["messages"]:
            by_day[msg["timestamp"][:10]].append(msg)

        for day, messages in sorted(by_day.items()):
            lines, speakers = [], []
            for msg in messages:
                name = people.resolve(msg["author"]["name"])
                speakers.append(name)
                time = msg["timestamp"][11:16]
                reply = " (reply)" if msg.get("reference") else ""
                lines.append(f"[{time}] {name}{reply}: {_mentions_to_names(msg['content'])}")
            first = messages[0]["id"]
            docs.append(Document(
                source="discord",
                id=f"{channel['name']}/{day}",
                title=f"#{channel['name']} chat on {day}",
                body="\n".join(lines),
                url=f"https://discord.com/channels/{guild['id']}/{channel['id']}/{first}",
                people=people.unique(speakers),
                timestamp=messages[-1]["timestamp"],
                metadata={"Server": guild["name"], "Channel": f"#{channel['name']}"},
            ))
    return docs
