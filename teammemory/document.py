"""The common shape every connector produces, and how it is written into cognee."""

import hashlib
from dataclasses import dataclass, field


@dataclass
class Document:
    source: str  # discord | confluence | jira | entire
    id: str  # stable id within the source
    title: str
    body: str
    url: str = ""
    people: list[str] = field(default_factory=list)  # canonical names, see people.py
    timestamp: str = ""  # ISO 8601, last updated
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"

    def to_text(self) -> str:
        """Plain-text form sent to cognee.

        Facts go in a header of `Label: value` lines. With no LLM configured,
        cognee's local entity extractor and its passage search only see this
        text, so ownership ("Assignee: Chloe Park") must be spelled out.
        """
        lines = [f"Source: {self.source} {self.id}", f"Title: {self.title}"]
        if self.url:
            lines.append(f"URL: {self.url}")
        if self.timestamp:
            lines.append(f"Date: {self.timestamp}")
        if self.people:
            lines.append(f"People: {', '.join(self.people)}")
        lines += [f"{label}: {value}" for label, value in self.metadata.items() if value]
        return "\n".join(lines) + "\n\n" + self.body.strip() + "\n"

    def content_hash(self) -> str:
        return hashlib.sha256(self.to_text().encode()).hexdigest()
