# Team Memory

Ask plain questions about a team ("Who is in charge of food?", "What is blocking the invitations?") and get answers with sources, drawn from Discord chats, Confluence pages, Jira tickets and Entire coding sessions. Memory is stored in [cognee](https://docs.cognee.ai/); the project is built with [Entire](https://entire.io) checkpoints.

All sample data is fake: a six-person team planning a **holiday party on Friday, Dec 18**. Emma Clark leads; Ben Lopez has the venue, Chloe Park food, David Kim the RSVP website, Grace Hall invitations and music, Omar Reed the budget.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m teammemory ingest     # load the sample data into cognee (~3 min the first time)
.venv/bin/python -m teammemory serve      # open http://localhost:8000
```

No LLM is needed: cognee extracts entities with a local model, and answers are the best-matching passages with citations.

## What to try

- **Ask** tab: click a suggested question, then click a citation to open its source document.
- **Remember this**: teach a new fact, e.g. *"Ben Lopez has taken over food and drinks from Chloe Park."* Stop the server, start it again, open a new page and ask *"Who is in charge of food?"*. The note comes first.
- **Sample data** tab: browse everything that was loaded, and the original files.

## Command line

```bash
python -m teammemory ask "Who is building the RSVP form?"
python -m teammemory teach "..." --author "Your Name"
python -m teammemory notes | forget-note --all
python -m teammemory eval                 # score the search strategies on tests/questions.json
scripts/demo_fresh_start.sh               # ask → teach → ask again in a new process
```

## Decisions

- [Search strategy](docs/decisions/search-strategy.md): why answers use "fused" search (vector + graph), and how that choice was revised when the sample data changed.
- See `PLAN.md` for the full plan and the hackathon requirements check.
