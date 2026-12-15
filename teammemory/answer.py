"""Answer a question from cognee's memory, with citations.

Everything in an answer comes from what `cognee.recall` returns at the time
of the question: the passages, the people, the links. No local files are
read here, so without cognee there is no answer.

No LLM is configured, so answers are extractive: the lines from the top
documents that best match the question, each cited to its source document.
"""

import math
import re
from dataclasses import dataclass, field

from teammemory import config  # noqa: F401  (must come before cognee)

import cognee
from cognee import SearchType

from teammemory import llm

DATA_SOURCES = ["discord", "confluence", "jira", "entire"]  # imported by `ingest`
NOTES = "notes"  # taught directly; see notes.py
SOURCES = [*DATA_SOURCES, NOTES]

# How each strategy asks cognee. Chunk searches return one result per
# passage; the completion types return one block of context (only_context,
# because no LLM is configured to write a reply).
STRATEGIES = {
    "hybrid": dict(query_type=None),  # cognee's default routing
    "graph": dict(query_type=SearchType.GRAPH_COMPLETION, only_context=True),
    "vector": dict(query_type=SearchType.CHUNKS),
    "lexical": dict(query_type=SearchType.CHUNKS_LEXICAL),
}
# Lexical (keyword) search was dropped from the fusion after the second
# comparison: it ranks badly when a question word appears in almost every
# document ("party"). See docs/decisions/search-strategy.md, "Revisited".
FUSED_FROM = ("vector", "graph")
DEFAULT_STRATEGY = "fused"  # see docs/decisions/search-strategy.md

HEADER = re.compile(r"^Source: (\w+) (\S+)$", re.MULTILINE)
STOPWORDS = set("""a an the is are was were be been of to in on for by with and or at as it its this that
what who whom which why when where how does did do has have had our we us i you they he she them his her
from about into over than then there their there's any all can could should would will""".split())


@dataclass
class Citation:
    key: str  # "<source>:<id>"
    source: str
    id: str
    title: str = ""
    url: str = ""
    date: str = ""
    people: list[str] = field(default_factory=list)
    text: str = ""  # the document text as cognee returned it

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "text"}


@dataclass
class Answer:
    question: str
    strategy: str
    lines: list[tuple[str, str]]  # (line, citation key): key lines picked from the documents
    citations: list[Citation]  # ranked; numbered [1]..[n] in the written answer
    written: str | None = None  # answer written by the local LLM from the citations, citing [n]
    model: str | None = None  # the LLM that wrote it

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "strategy": self.strategy,
            "written": self.written,
            "model": self.model,
            "answer": [{"text": t, "cite": k} for t, k in self.lines],
            "sources": [c.to_dict() for c in self.citations],
        }


def _documents_in(text: str) -> list[Citation]:
    """Split recalled text into the documents it contains, in order of appearance."""
    found = []
    matches = list(HEADER.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[m.start():end]
        block = block.split("__node_content_end__")[0].split("\n---\n")[0].split("\n## Relevant ")[0].strip("`\n ")
        fields = dict(re.findall(r"^(Title|URL|Date|People): (.*)$", block, re.MULTILINE))
        found.append(Citation(
            key=f"{m.group(1)}:{m.group(2)}", source=m.group(1), id=m.group(2),
            title=fields.get("Title", ""), url=fields.get("URL", ""), date=fields.get("Date", ""),
            people=[p.strip() for p in fields.get("People", "").split(",") if p.strip()],
            text=block,
        ))
    return found


def _rank(docs: list[Citation], sources: list[str]) -> list[Citation]:
    """Keep the first copy of each document, from the chosen sources only."""
    seen, ranked = set(), []
    for d in docs:
        if d.key not in seen and d.source in sources:
            seen.add(d.key)
            ranked.append(d)
    return ranked


async def _existing(sources) -> list[str]:
    """The chosen sources that exist as cognee datasets; recall fails on a missing one
    (e.g. `notes` before anything has been taught). Checked on every call, because
    `teach` can create the `notes` dataset while the app is running."""
    names = {d.name for d in await cognee.datasets.list_datasets()}
    return [s for s in sources if s in names]


async def retrieve(question: str, strategy: str, sources=SOURCES, top_k: int = 10) -> list[Citation]:
    """Ranked documents for a question, using one strategy."""
    if strategy == "fused":
        return await _fused(question, sources, top_k)
    datasets = await _existing(sources)
    if not datasets:
        return []
    results = await cognee.recall(question, datasets=datasets, top_k=top_k, **STRATEGIES[strategy])
    docs = []
    for r in results:
        docs += _documents_in(r.text)
    return _rank(docs, sources)


async def _fused(question: str, sources, top_k: int, k: int = 60) -> list[Citation]:
    """Reciprocal rank fusion of several strategies: documents that rank well in more of them come first.

    Team notes are newer than the imported sources, so a note that is clearly
    about the question (top 3 in at least two strategies) is moved to the front.
    """
    scores, by_key, top3_votes = {}, {}, {}
    for name in FUSED_FROM:
        for rank, doc in enumerate(await retrieve(question, name, sources, top_k)):
            scores[doc.key] = scores.get(doc.key, 0.0) + 1.0 / (k + rank + 1)
            by_key.setdefault(doc.key, doc)
            if rank < 3:
                top3_votes[doc.key] = top3_votes.get(doc.key, 0) + 1
    ranked = sorted(scores, key=scores.get, reverse=True)
    notes = [key for key in ranked if by_key[key].source == NOTES and top3_votes.get(key, 0) >= 2]
    notes.sort(key=lambda key: by_key[key].date, reverse=True)  # newest note first
    ranked = notes + [key for key in ranked if key not in notes]
    return [by_key[key] for key in ranked]


def _stem(word: str) -> str:
    """Very light stemming so "blocking", "blocked" and "blocks" all match "block"."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


TICKET = re.compile(r"^[a-z]+-\d+$")  # pay-15, inc-4821: keep whole


def _terms(text: str) -> set[str]:
    words = []
    for w in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower()):
        words.append(w)
        if "-" in w and not TICKET.match(w):
            words += w.split("-")  # "party-planning" also counts as "party" and "planning"
    return {_stem(w) for w in words if w not in STOPWORDS and len(w) > 1}


# Header lines that state a fact worth showing as an answer line.
FACT_LINE = re.compile(r"^(Assignee|Reporter|Status|Links|Author|Page author|Project|Channel): ")

# "Who is in charge of food?" asks for an owner, but the line that answers it
# ("Chloe Park is assigned to PARTY-3 (Book a caterer)") may not repeat the topic word.
OWNERSHIP_WORDS = {"charge", "own", "owner", "lead", "responsible", "handl", "runn", "assign"}
OWNERSHIP_LINE = re.compile(r"is assigned to|^Assignee: |\bowner\b|\bleads?\b|\bleading\b|in charge|\bowns?\b",
                            re.IGNORECASE)


def _clean(line: str) -> str:
    """Plain text for an answer line: no Markdown bold/italics, and table rows as "a · b"."""
    line = line.strip()
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            return ""  # the |---|---| separator row
        line = " · ".join(c for c in cells if c)
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line).replace("**", "")
    line = re.sub(r"(^|\W)_(.+?)_(?=\W|$)", r"\1\2", line)
    return line.strip(" -*#")


def _best_lines(question: str, docs: list[Citation], max_lines: int = 3) -> list[tuple[str, str]]:
    """The lines from the top documents that best match the question.

    Each question word counts by how rare it is among the candidate lines
    (IDF), so a word like "blocking" outweighs "party", which appears
    almost everywhere. Lines from higher-ranked documents get a small bonus.
    """
    q = _terms(question)
    lines = []
    for rank, doc in enumerate(docs):
        header, _, body = doc.text.partition("\n\n")
        facts = [line for line in header.splitlines() if FACT_LINE.match(line)]
        body_lines = body.splitlines()
        # Drop Markdown table header rows (the row just above a |---| separator).
        body_lines = [l for i, l in enumerate(body_lines)
                      if not (i + 1 < len(body_lines) and re.match(r"^\|?\s*:?-{3}", body_lines[i + 1]))]
        for line in facts + body_lines:
            line = _clean(line)
            if len(line) >= 12 and line != doc.title:
                lines.append((rank, line, doc.key, _terms(line)))
    if not lines:
        return []

    n = len(lines)
    idf = {t: math.log(1 + n / (1 + sum(t in terms for *_, terms in lines))) for t in q}
    # Words found in every top document name the topic, not what is being
    # asked about it: "party" in "What is blocking the party invitations?".
    doc_terms = [_terms(d.text) for d in docs]
    for t in q:
        if len(docs) > 1 and all(t in terms for terms in doc_terms):
            idf[t] *= 0.25
    # How central each person is to the top documents: a higher-ranked
    # document counts more. For "who" questions, lines naming the most
    # central person are preferred.
    centrality = {}
    for rank, d in enumerate(docs):
        for name in d.people:
            centrality[name] = centrality.get(name, 0.0) + 1.0 / (rank + 1)
    top_centrality = max(centrality.values(), default=1.0)
    people = set(centrality)
    asks_who = question.strip().lower().startswith(("who", "whose"))
    asks_owner = asks_who and bool(q & OWNERSHIP_WORDS)
    owner_bonus = max(idf.values(), default=0.0)

    scored = []
    for rank, line, key, terms in lines:
        score = sum(idf[t] for t in q & terms)
        named = [name for name in people if name in line]
        if asks_owner and named and OWNERSHIP_LINE.search(line):
            score += owner_bonus
        if score and asks_who and named:
            score *= 1 + max(centrality[n] for n in named) / top_centrality
        if score:
            scored.append((score * (1 - 0.1 * rank), line, key))
    scored.sort(key=lambda c: c[0], reverse=True)

    picked, seen = [], set()
    for _, line, key in scored:
        if line not in seen:
            seen.add(line)
            picked.append((line, key))
        if len(picked) == max_lines:
            break
    return picked


async def ask(question: str, strategy: str = DEFAULT_STRATEGY, sources=SOURCES, top_docs: int = 3) -> Answer:
    docs = await retrieve(question, strategy, sources)
    top = docs[:top_docs]
    lines = _best_lines(question, top)
    if top and top[0].source == NOTES:
        # A note ranked first is the newest word on this: show what it says first.
        note_line = top[0].text.partition("\n\n")[2].strip()
        lines = [(note_line, top[0].key)] + [(t, k) for t, k in lines if k != top[0].key][:2]
    citations = docs[:5]
    # cognee found the documents; a local LLM (Ollama, called by the app, not by
    # cognee) writes the answer from them. Without Ollama, the key lines remain.
    written = await llm.write_answer(question, citations)
    return Answer(question, strategy, lines, citations, written, llm.MODEL if written else None)


def format_answer(answer: Answer) -> str:
    if not answer.citations:
        return "I couldn't find anything about that in the team's memory."
    numbers = {c.key: i + 1 for i, c in enumerate(answer.citations)}
    out = [f"Q: {answer.question}", ""]
    if answer.written:
        out += [f"  {answer.written}", "", f"  (written by {answer.model} from the sources below)"]
    else:
        out += [f"  • {line} [{numbers[key]}]" for line, key in answer.lines] or ["  (no matching lines; see sources)"]
    out += ["", "Sources:"]
    for i, c in enumerate(answer.citations, 1):
        who = f" — {', '.join(c.people)}" if c.people else ""
        when = f" ({c.date[:10]})" if c.source == NOTES and c.date else ""
        out.append(f"  [{i}] {c.source} · {c.title}{who}{when}")
        if c.url:
            out.append(f"      {c.url}")
    return "\n".join(out)
