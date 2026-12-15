# Team Memory — Plan

A tool that brings together what a team knows from chat conversations, Confluence pages and Jira tickets, so anyone can ask a plain question like:

- "Who is in charge of food?"
- "Why did we pick the Lakeview Room?"
- "What is blocking the invitations?"

and get an answer that names the people involved and links back to its sources.

_Status: draft, 2026-12-15. Open questions are listed at the end._

---

## Hackathon requirements check

| # | Requirement | How the plan meets it | Status |
|---|---|---|---|
| 1 | Two small sources in Cognee | Small fake Discord, Confluence, Jira and Entire samples, each in its own dataset (more than the two required). | Planned |
| 2 | Runtime recall | Each chat question calls `cognee.recall` live through `POST /ask`. Nothing is pre-computed. | Planned |
| 3 | Memory across a fresh start | `teach` saves a fact into cognee's `notes` dataset on disk. **Demo** (`scripts/demo_fresh_start.sh`): ask "Who is in charge of food?" → Chloe; teach "Ben Lopez has taken over food and drinks from Chloe Park"; ask again from a **new process** → the note comes first. Phase 3 repeats it with a server restart and a new chat. | Done (CLI and web) |
| 4 | Built with Entire + one decision checkpoint | Entire is enabled; checkpoints are attached to each commit and uploaded to `origin` (`main` is pushed to GitHub, then `entire checkpoint push`). Decision checkpoints: **search strategy** (Phase 2 commit; see `docs/decisions/search-strategy.md`) and **running cognee without an LLM** (`01M9XT82PWDPGASYJP0NXGJ8RE`). Originally planned as **graph search vs. plain chunk/vector search for "who" questions** (Phase 2). Try both on the test set, record the results in that session, then commit the chosen default with the reason. | On track |
| 5 | Load-bearing integration | Every answer comes from `cognee.recall`. There is no LLM fallback that answers without cognee, so with cognee removed the app has nothing to say. The teach → restart → recall demo depends on cognee's persistent memory. | Planned |

**Notes on #4**
- Commit order is fine. `31d5b17 Cognee memory app` came before `d9a4198 Enable Entire`, but that commit is **starter code** (the allowed "existing commit"), not a coding-agent change.
- From now on, every code change goes through Claude Code with Entire active. Commit often and `git push` so checkpoints sync to `origin`.
- Demo step: `entire checkpoint explain <id>` on the search-strategy decision. It shows what we tried (both search types), what we learned (scores on the test questions) and what changed (the default search type and the prompt header format).

**Scope cut for the hackathon:** Phases 4–5 (live APIs, team sharing) are out of scope. They are listed only as future work.

---

## Decisions so far

| Topic | Decision |
|---|---|
| Conversation sources | **Discord** chat (sample export), plus the comment threads on **Confluence pages and Jira tickets**, plus **AI coding sessions recorded by Entire** |
| Data for v1 | **Generated fake data** for a made-up team, with overlapping people, projects, tickets, pages and chats; live API connectors come later |
| Interface | **Plain HTML/JS chat page** served by a local FastAPI server (no build step) |
| Audience (v1) | **Just me, running locally**; sharing with a team comes later |

---

## How cognee and Entire fit in

### Cognee: the memory engine (inside the product)
Cognee stores and searches the team's knowledge.

- **Ingest:** `cognee.remember(text, dataset_name=...)` turns each Slack thread, Confluence page or Jira ticket into graph entities (people, projects, tickets, incidents) and the relationships between them. It also stores embeddings for search.
- **Answer:** `cognee.recall(question)` returns answers grounded in that graph. A question like "who is working on X" is a graph question (person → works on → project), and that is where cognee does better than plain vector search.
- **Keep the memory up to date:** `forget` removes stale data. `list_conflicts` / `resolve_conflict` flag facts that contradict each other (for example, an owner who changed). `get_memory_provenance_graph` traces an answer back to the source it came from.
- **Datasets:** one dataset per source (`discord`, `confluence`, `jira`, `entire`) so each can be reloaded or wiped on its own.

### Entire: a data source and a record of how the tool is built
Entire is already turned on for this repo. It records each AI coding session as a checkpoint tied to a commit: transcript, author, files touched, intent. It has two jobs here:

1. **Data source (the 4th connector).** Engineering teams also "talk" in AI coding sessions. `connectors/entire.py` reads `entire checkpoint list --json` / `entire checkpoint explain <id> --json` (and `entire session intents`) and turns each checkpoint into a `Document`: author, intent, files touched, commit, short summary. The memory can then answer "who has been changing the payments code?" or "why was auto-renewal added?" by linking code work to Jira tickets and incidents. In v1 we use a **sample JSON in the same shape** as Entire's output, plus this repo's real checkpoints as a live smoke test.
2. **Build history.** Every session spent building this tool is recorded as well, so `entire why <file>` and `entire search` explain the design choices later on.

---

## Architecture

```
 data/discord/*.json ──┐
 data/confluence/*.md  │
 data/jira/*.json      ├─► connectors/ ─► Document ─► cognee.remember(dataset=source)
 entire CLI --json     ┘   (one per source) (common shape)       │
 (or data/entire/*.json)                                         │
                                                                          ▼
                                                              cognee graph + vector store
                                                                          │
 Browser chat UI ◄──── FastAPI server (/ask, /ingest, /sources) ◄── cognee.recall
```

**Common `Document` shape** (every connector outputs this):

```
source:     discord | confluence | jira | entire
id:         stable id (channel+message id, page id, issue key, checkpoint id)
title:      thread topic / page title / issue summary / session intent
url:        link back to the original
author(s):  people involved
timestamp:  created / last updated
body:       cleaned text (Discord thread joined, Confluence page + comments, Jira description + comments, Entire session summary)
metadata:   e.g. Jira status, assignee, project, labels, linked issues
```

Writing a header like `Source: jira SUP-1093 | Assignee: Dana | Status: In Progress` at the top of each text sent to `remember` gives cognee clear facts to pull people and ownership from. The current `memory_app.py` already does a simpler version of this.

---

## Phases

### Phase 0: Clean up the foundations
- [x] Add `requirements.txt` (cognee, fastapi, uvicorn).
- [x] Move cognee's storage out of `.venv/site-packages/` into a project folder, e.g. `.cognee_data/` (gitignored). Today it lives inside the virtual environment, so recreating `.venv` would wipe the memory.
- [x] Turn off cognee's multi-user access control for single-user local use (`teammemory/config.py`).
- [x] Run cognee **without an LLM**: Ollama `llama3.2:3b` timed out (600s) on graph extraction; with no LLM set, cognee extracts entities with a local model (GLiNER2) in seconds. Answers are retrieved passages and entities, not written sentences.

### Phase 1: Ingest from files (sample data)
- [x] Generate fake data for a made-up team (about 6 people, 3 projects) whose sources cross-reference each other: a Discord export (channels → messages JSON, as produced by common Discord export tools), Confluence pages with comments (Markdown + front-matter), Jira issues with comments (REST API JSON shape), and Entire checkpoints (`checkpoint explain --json` shape).
- [x] `connectors/discord.py`, `connectors/confluence.py`, `connectors/jira.py`, `connectors/entire.py` → `Document`.
- [x] `ingest.py`: run the connectors, then `remember` into the dataset for each source. Re-running skips unchanged documents (content hash in `.cognee_data/ingest_state.json`); a changed one is forgotten, then re-added.
- [x] `data/people.json`: maps Discord / Jira / GitHub handles to one name, so every source names people the same way.
- [x] Entire connector also has a live mode (`--entire-live`) that reads this repo's real checkpoints through the `entire` CLI.
- [x] CLI: `python -m teammemory ingest [--source jira] [--entire-live] [--reset]` and `python -m teammemory ask "..."`.

### Phase 2: Ask questions
- [x] `teammemory/answer.py`: `ask(question)` calls `cognee.recall` and returns answer lines plus citations (source, id, title, URL, people), all parsed from the text cognee returns. Nothing is read from local files at answer time.
- [x] Answers are extractive (no LLM): the best-matching lines from the top 3 documents, weighted by word rarity, with "who" questions preferring lines that name a person.
- [x] `tests/questions.json`: 10 questions with known answers ("who owns X", "what caused Y", "what's blocking Z").
- [x] `python -m teammemory eval` scores each strategy (hit@1, hit@3, MRR, answer found).
- [x] **Decision checkpoint (hackathon #4):** compared `hybrid` (cognee default), `graph`, `vector`, `lexical` and `fused`. **`fused` won with 100% hit@1** (cognee default: 70%). Default is now `fused`. **Revised** after the switch to holiday-party data: scored every combination on both data sets; `fused` is now vector + graph (90% hit@1 on both), lexical dropped. Full record: [`docs/decisions/search-strategy.md`](docs/decisions/search-strategy.md).
- [x] Fixed the Phase 1 ranking problems: the blocker and 502 questions now rank the right document first.
- [x] Citations come from each document's `Source:` header line, since cognee reports `dataset_name` None when searching several datasets. Filtering by source is done on that line too.
- [x] Removed `data/starter/` and forgot the `starter` dataset in cognee (its content is covered by the Brightcart sample data).

### Phase 2b: Teach the memory (for the fresh-start requirement)
- [x] `teammemory/notes.py`: `teach(text, author)` → `cognee.remember(note, dataset_name="notes")`, saved with the author, a timestamp and the people it mentions. CLI: `teach "..." --author`, `notes`, `forget-note <id> | --all`.
- [x] Newer notes win: in `fused` search, a note that is top 3 in at least two strategies moves to the front (newest first), and its text is the first answer line, dated. Unrelated questions are not affected.
- [x] `eval` leaves notes out, so taught notes don't change the scorecard (still 100% hit@1 for `fused`).
- [x] `ask` only searches datasets that exist (cognee raises `DatasetNotFoundError` for `notes` before anything is taught).
- [x] cognee's usage telemetry is turned off (`TELEMETRY_DISABLED=1` in `teammemory/config.py`); it was posting to an outside server.
- [x] `scripts/demo_fresh_start.sh`: ask → teach → ask again in a new process. Before: Chloe Park is in charge of food. After: the note "Ben Lopez has taken over food and drinks" comes first, with the older sources below it.
- [ ] Phase 3: `POST /teach` and a "Remember this" option in the chat page; demo restarts the server instead of the CLI.
- [ ] Not done: cognee's `list_conflicts` (it needs an LLM to detect contradictions); ranking by date is used instead.

### Phase 3: Local web chat UI
- [x] FastAPI app (`teammemory/server.py`): `POST /api/ask`, `POST /api/teach`, `GET/DELETE /api/notes`, `GET /api/sources`, `GET /api/file`, `POST /api/ingest`.
- [x] One plain HTML/JS page (`teammemory/static/index.html`), no build step:
  - **Ask** tab: question box, suggested questions, answer lines with numbered citations, source list (badge, people, date, link), source filter and strategy picker.
  - **Remember this** mode in the same box saves a team note through `/api/teach`.
  - **Sample data** tab: browse every Discord chat, Confluence page, Jira ticket, Entire checkpoint and team note, plus the people list. Shows which documents are in cognee's memory, the original file for each, and buttons to load changes and forget notes.
  - Clicking a citation opens that document in the Sample data tab.
  - Links: `#ask=<question>`, `#doc=jira:CHK-31`, `#data`, `#people`.
- [x] Run it with `python -m teammemory serve` at `http://localhost:8000`.
- [x] Restart demo tested: teach through the API → stop the server → start it again → ask → the note answers first.
- [x] Fixed: forgetting one note (and re-ingesting a changed document) failed because cognee's `forget` needs a UUID, not a string.

### Sample data: holiday party (replaces Brightcart)
- [x] Replaced the e-commerce "Brightcart" sample data with a simpler story: a six-person team planning a holiday party on Friday, Dec 18 (Emma Clark lead; Ben Lopez venue; Chloe Park food; David Kim RSVP website; Grace Hall invitations and music; Omar Reed budget). Same four sources and file formats: Discord `#party-planning` and `#food`, three Confluence pages, Jira PARTY-1…8, five Entire checkpoints.
- [x] New test questions (`tests/questions.json`), page wording, demo script and README.
- [x] Confluence pages also list everyone named in their text as people (e.g. the day-of schedule table).

### Phase 4: Live connectors (later)
- [ ] Discord bot (read message history in chosen channels).
- [ ] Entire: run the CLI live (`--all-repos` / `--project`) instead of sample JSON.
- [ ] Atlassian Cloud REST API for Jira and Confluence (site URL + API token in `.env`).
- [ ] Incremental sync: only fetch what has changed since the last sync time.

### Phase 5: Team sharing (later)
- [ ] Shared storage (Postgres + pgvector / a graph database), user login, per-source permissions so people only see answers from content they are allowed to read.

---

## Risks and things to watch
- **Stale ownership.** "Who is working on X" changes over time. Prefer the newest source and show dates in answers, and use cognee's conflict tools.
- **Same person, different names.** One person might appear as `dana#1234` in Discord, the GitHub user `dlee` in Entire, "Dana Lee" in Confluence and `dlee` as a Jira assignee. Plan a small alias map.
- **Privacy.** Chat and session transcripts can be sensitive. Keep it local in v1, and keep `.env` and the stored data out of git.
- **LLM cost and latency on ingest.** Building the graph calls the LLM for every document. Batch the calls and skip documents that haven't changed.

---

## Open questions
1. **Your team's real questions.** What are 5–10 questions you'd actually ask? They become the Phase 2 test set. (If you don't have any, I'll write them to match the fake data.)
2. **Fake team theme.** Any preference for the made-up company and its projects (e.g. an e-commerce checkout team, as in the current `data/` samples)?
3. **Answer style.** A short direct answer with citations, or a longer summary (e.g. "Dana owns checkout; Raj is helping on the payments retry work, as of Dec 10")?

## Resolved
- Chat source: Discord (sample data); Confluence and Jira comment threads also count as conversations.
- Entire: also a data source, and records how the tool is built.
- Data: generated fake data.
- UI: plain HTML page.
