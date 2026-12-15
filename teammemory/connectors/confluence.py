"""Confluence pages exported as Markdown with a `key: value` front-matter block → one Document per page."""

import re
from pathlib import Path

from teammemory import people
from teammemory.document import Document

DEFAULT_PATH = "data/confluence"

COMMENT_AUTHOR = re.compile(r"^- \*\*(.+?)\*\*", re.MULTILINE)


def _split_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    header, _, body = text[4:].partition("\n---\n")
    meta = {}
    for line in header.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip()
    return meta, body


def load(path: Path) -> list[Document]:
    docs = []
    for file in sorted(path.glob("*.md")):
        meta, body = _split_front_matter(file.read_text())
        author = people.resolve(meta.get("author", ""))
        commenters = [people.resolve(n) for n in COMMENT_AUTHOR.findall(body.split("## Comments", 1)[-1])] \
            if "## Comments" in body else []
        docs.append(Document(
            source="confluence",
            id=meta.get("page_id", file.stem),
            title=meta.get("title", file.stem),
            body=body,
            url=meta.get("url", ""),
            people=people.unique([author, *commenters, *people.mentioned_in(body)]),
            timestamp=meta.get("last_updated", ""),
            metadata={
                "Space": meta.get("space", ""),
                "Page author": author,
                "Labels": meta.get("labels", ""),
            },
        ))
    return docs
