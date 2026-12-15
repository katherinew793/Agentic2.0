# Team Memory

Ask plain questions about a team ("Who owns automating certificate renewal?", "What is blocking the Checkout v2 launch?") and get answers with sources, drawn from Discord chats, Confluence pages, Jira tickets and Entire coding sessions. Memory is stored in [cognee](https://docs.cognee.ai/); the project is built with [Entire](https://entire.io) checkpoints.

All sample data is fake (a made-up company, "Brightcart").

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m teammemory ingest     # load the sample data into cognee (~3 min the first time)
.venv/bin/python -m teammemory serve      # open http://localhost:8000
```

No LLM is needed: cognee extracts entities with a local model, and answers are the best-matching passages with citations.

## What to try

- **Ask** tab: click a suggested question, then click a citation to open its source document.
- **Remember this**: teach a new fact, e.g. *"Raj Patel has taken over as tech lead for Checkout v2."* Stop the server, start it again, open a new page and ask *"Who is the tech lead for Checkout v2?"*. The note comes first.
- **Sample data** tab: browse everything that was loaded, and the original files.

## Command line

```bash
python -m teammemory ask "Who has been changing the payments retry code?"
python -m teammemory teach "..." --author "Your Name"
python -m teammemory notes | forget-note --all
python -m teammemory eval                 # score the search strategies on tests/questions.json
scripts/demo_fresh_start.sh               # ask → teach → ask again in a new process
```

## Decisions

- [Search strategy](docs/decisions/search-strategy.md): why answers use "fused" search (100% top-1 on the test set; cognee's default: 70%).
- See `PLAN.md` for the full plan and the hackathon requirements check.
