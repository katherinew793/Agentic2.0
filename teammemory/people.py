"""Resolve a person's handle in any source (Discord name, Jira id, GitHub user) to one name."""

import json
import re
from functools import lru_cache

from teammemory.config import PROJECT_ROOT

PEOPLE_FILE = PROJECT_ROOT / "data" / "people.json"


@lru_cache(maxsize=1)
def _aliases() -> dict[str, str]:
    if not PEOPLE_FILE.exists():
        return {}
    aliases = {}
    for person in json.loads(PEOPLE_FILE.read_text())["people"]:
        name = person["name"]
        for key in ("name", "discord", "jira", "github"):
            if person.get(key):
                aliases[person[key].lower()] = name
    return aliases


def resolve(handle: str) -> str:
    """Return the person's name, or the handle unchanged if it is unknown."""
    return _aliases().get(handle.strip().lstrip("@").lower(), handle)


def unique(names) -> list[str]:
    """Names in first-seen order, without repeats or blanks."""
    return list(dict.fromkeys(n for n in names if n))


def mentioned_in(text: str) -> list[str]:
    """Names of known people mentioned in free text, by full name, first name or handle."""
    found = []
    for person in json.loads(PEOPLE_FILE.read_text())["people"] if PEOPLE_FILE.exists() else []:
        name = person["name"]
        handles = [name, name.split()[0]] + [person[k] for k in ("discord", "jira", "github") if person.get(k)]
        if any(re.search(rf"(?<![\w@]){re.escape(h)}(?!\w)", text, re.IGNORECASE) for h in handles):
            found.append(name)
    return found
