"""Jira issues (REST API v2 search JSON) → one Document per issue, description and comments included."""

import json
from pathlib import Path

from teammemory import people
from teammemory.document import Document

DEFAULT_PATH = "data/jira"
BROWSE_URL = "https://brightcart.atlassian.net/browse/"


def _person(user: dict | None) -> str:
    if not user:
        return ""
    return people.resolve(user.get("accountId") or user.get("displayName", ""))


def _links(fields: dict) -> str:
    parts = []
    for link in fields.get("issuelinks", []):
        if "outwardIssue" in link:
            parts.append(f"{link['type'].get('outward', 'relates to')} {link['outwardIssue']['key']}")
        if "inwardIssue" in link:
            parts.append(f"{link['type'].get('inward', 'relates to')} {link['inwardIssue']['key']}")
    return "; ".join(parts)


def load(path: Path) -> list[Document]:
    docs = []
    for file in sorted(path.glob("*.json")):
        for issue in json.loads(file.read_text())["issues"]:
            key, f = issue["key"], issue["fields"]
            assignee, reporter = _person(f.get("assignee")), _person(f.get("reporter"))
            comments = f.get("comment", {}).get("comments", [])
            commenters = [people.resolve(c["author"]["displayName"]) for c in comments]

            body = [f"{key}: {f['summary']}", "", f.get("description") or ""]
            if assignee:
                body += ["", f"{assignee} is assigned to {key} ({f['summary']})."]
            if comments:
                body += ["", "Comments:"]
                body += [f"- {name} ({c['created'][:10]}): {c['body']}" for name, c in zip(commenters, comments)]

            docs.append(Document(
                source="jira",
                id=key,
                title=f"{key} {f['summary']}",
                body="\n".join(body),
                url=BROWSE_URL + key,
                people=people.unique([assignee, reporter, *commenters]),
                timestamp=f.get("updated", ""),
                metadata={
                    "Project": f"{f['project']['name']} ({f['project']['key']})",
                    "Status": f["status"]["name"],
                    "Assignee": assignee,
                    "Reporter": reporter,
                    "Labels": ", ".join(f.get("labels", [])),
                    "Links": _links(f),
                },
            ))
    return docs
