"""Write an answer from the documents cognee found, using a local Ollama model.

cognee finds the documents (answer.retrieve); this module only turns them
into a short written answer. Ollama is called directly by the app, never by
cognee, so cognee keeps running without an LLM.

Settings (environment variables, separate from cognee's LLM_* settings so
cognee does not start using Ollama for graph building):
  ANSWER_MODEL        Ollama model to use (default: llama3.2:3b); "off" disables
  ANSWER_OLLAMA_URL   Ollama server (default: http://localhost:11434)
"""

import os
import re

import httpx

MODEL = os.getenv("ANSWER_MODEL", "llama3.2:3b")
OLLAMA_URL = os.getenv("ANSWER_OLLAMA_URL", "http://localhost:11434").rstrip("/")
MAX_CHARS_PER_DOC = 1500  # keeps the prompt well inside the model's 4,096-token window
TIMEOUT_SECONDS = 60

SYSTEM_PROMPT = """You answer questions about a team, using only the numbered sources you are given.
Rules:
- Answer in one to three short sentences. Answer the question directly first.
- If the sources mention a change to the thing asked about (canceled, replaced, moved, delayed or blocked), include it in the same answer: what it was, what happened, what it is now.
- Only include facts about what was asked. Write one short paragraph, at most three sentences, then stop.
- After each fact, cite its source number in square brackets, like [1] or [2].
- Use only the sources. If they don't contain the answer, say "I couldn't find that in the team's memory."
- If a LATEST UPDATE changes who does something, the answer is what the update says. Do not hedge."""


def enabled() -> bool:
    return MODEL.lower() not in ("", "off", "none")


def _doc_block(i: int, doc) -> str:
    text = doc.text if len(doc.text) <= MAX_CHARS_PER_DOC else doc.text[:MAX_CHARS_PER_DOC] + "\n[...]"
    return f"[{i}] ({doc.source}) {doc.title}\n{text}"


def _prompt(question: str, docs) -> str:
    """Team notes go in their own section above the other sources: small models tend to
    ignore one newer source mixed in among several older ones. Numbers stay [1]..[n] in
    the order of `docs`, so they match the source list shown to the user."""
    notes = [_doc_block(i, d) for i, d in enumerate(docs, 1) if d.source == "notes"]
    others = [_doc_block(i, d) for i, d in enumerate(docs, 1) if d.source != "notes"]
    parts = []
    if notes:
        parts.append("LATEST UPDATES from the team (these replace anything older below):\n\n" + "\n\n".join(notes))
    if others:
        parts.append(("OLDER SOURCES:" if notes else "SOURCES:") + "\n\n" + "\n\n".join(others))
    return "\n\n".join(parts) + f"\n\nQuestion: {question}"


async def write_answer(question: str, docs) -> str | None:
    """A short answer citing docs as [1], [2], ...; None if Ollama is off or unavailable."""
    if not enabled() or not docs:
        return None
    payload = {
        "model": MODEL,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 4096},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _prompt(question, docs)},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
            response.raise_for_status()
            text = response.json()["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, ValueError):
        return None  # Ollama not running, model missing, or a bad reply: fall back to key lines
    text = _fix_citations(text, len(docs))
    if docs[0].source == "notes":
        # A team note is the newest word: its first sentence answers the question. A small
        # model tends to keep going and blend in older sources, sometimes wrongly.
        text = _first_sentence(text)
    return text or None


def _first_sentence(text: str) -> str:
    """The first sentence, with any citations right after it ("... this week. [1]")."""
    match = re.match(r"\s*(.*?[.!?](?:\s*\[\d+\])*)(?=\s|$)", text, re.S)
    return match.group(1).strip() if match else text


def _fix_citations(text: str, n_docs: int) -> str:
    """Keep only citations to real sources [1]..[n_docs]. Small models sometimes merge
    numbers ("[15]" for [1] and [5]) or list them ("[1, 5]"); split those, drop the rest."""
    def fix(match):
        inside = match.group(1)
        parts = re.findall(r"\d+", inside)
        if len(parts) == 1 and not 1 <= int(parts[0]) <= n_docs:
            parts = list(parts[0])  # "15" -> "1", "5"
        nums = list(dict.fromkeys(int(x) for x in parts if 1 <= int(x) <= n_docs))
        return "".join(f"[{x}]" for x in nums)
    text = re.sub(r"\[(\d+(?:\s*[,;-]\s*\d+)*)\]", fix, text)
    return re.sub(r"[ \t]+([.,;])", r"\1", text).strip()
