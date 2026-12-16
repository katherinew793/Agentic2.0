"""Command line: python -m teammemory serve | ingest | ask "question" | teach "note" | notes | forget-note | eval."""

import argparse
import asyncio
import json
import sys

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory.connectors import CONNECTORS

STRATEGY_CHOICES = ["fused", "hybrid", "graph", "vector", "lexical"]
ASK_SOURCES = [*CONNECTORS, "notes"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m teammemory")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Start the web app at http://localhost:8000")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--host", default="127.0.0.1", help="Default: this computer only")

    p_ingest = sub.add_parser("ingest", help="Load sources into cognee")
    p_ingest.add_argument("--source", choices=list(CONNECTORS), action="append",
                          help="Only this source (repeatable). Default: all.")
    p_ingest.add_argument("--entire-live", action="store_true",
                          help="Also load this project's real Entire checkpoints (how Team Memory was built)")
    p_ingest.add_argument("--reset", action="store_true",
                          help="Forget the chosen sources in cognee before loading")

    p_ask = sub.add_parser("ask", help="Ask the team memory a question")
    p_ask.add_argument("question", nargs="+")
    p_ask.add_argument("--source", choices=ASK_SOURCES, action="append",
                       help="Only search this source (repeatable). Default: all.")
    p_ask.add_argument("--strategy", choices=STRATEGY_CHOICES, default=None,
                       help="How to search cognee. Default: the one chosen in docs/decisions/search-strategy.md")
    p_ask.add_argument("--json", action="store_true", help="Print the answer as JSON")

    p_teach = sub.add_parser("teach", help="Tell the team memory a new fact; it is saved in cognee")
    p_teach.add_argument("note", nargs="+")
    p_teach.add_argument("--author", default="A teammate", help="Who is telling it (shown in answers)")

    sub.add_parser("notes", help="List the notes taught so far")

    p_forget = sub.add_parser("forget-note", help="Remove a taught note from cognee")
    p_forget.add_argument("note_id", nargs="?", help="Note id from `notes`")
    p_forget.add_argument("--all", action="store_true", help="Remove every taught note")

    p_eval = sub.add_parser("eval", help="Score each search strategy on tests/questions.json")
    p_eval.add_argument("--strategy", choices=STRATEGY_CHOICES, action="append",
                        help="Only this strategy (repeatable). Default: all.")
    p_eval.add_argument("--json", action="store_true", help="Print the full report as JSON")

    args = parser.parse_args(argv)

    if args.command == "serve":
        from teammemory.server import run
        print(f"Team Memory is running at http://localhost:{args.port}  (Ctrl+C to stop)")
        run(args.host, args.port)
    elif args.command == "ingest":
        from teammemory.ingest import ingest
        counts = asyncio.run(ingest(args.source or list(CONNECTORS), args.entire_live, args.reset))
        print(f"Done: {counts['added']} added, {counts['updated']} updated, {counts['unchanged']} unchanged.")
    elif args.command == "ask":
        from teammemory.answer import DEFAULT_STRATEGY, ask, format_answer
        answer = asyncio.run(ask(" ".join(args.question), args.strategy or DEFAULT_STRATEGY,
                                 args.source or ASK_SOURCES))
        print(json.dumps(answer.to_dict(), indent=2) if args.json else format_answer(answer))
    elif args.command == "teach":
        from teammemory.notes import teach
        doc = asyncio.run(teach(" ".join(args.note), args.author))
        people = f" (mentions {', '.join(doc.people)})" if doc.people else ""
        print(f"Saved note {doc.id}{people}. It will be used in answers from now on, even after a restart.")
    elif args.command == "notes":
        from teammemory.notes import list_notes
        notes = list_notes()
        for n in notes:
            print(f"{n['id']}  {n.get('timestamp', '')[:16]}  {n.get('author', '')}: {n['title'].removeprefix('Team note: ')}")
        if not notes:
            print("No notes yet. Add one with: python -m teammemory teach \"...\"")
    elif args.command == "forget-note":
        from teammemory.notes import forget_note
        if not args.note_id and not args.all:
            parser.error("give a note id, or --all")
        removed = asyncio.run(forget_note(None if args.all else args.note_id))
        print(f"Removed {removed} note(s).")
    elif args.command == "eval":
        from teammemory.evaluate import ALL_STRATEGIES, evaluate, format_report
        report = asyncio.run(evaluate(args.strategy or ALL_STRATEGIES))
        print(json.dumps(report, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
