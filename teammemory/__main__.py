"""Command line: python -m teammemory ingest | ask "question"."""

import argparse
import asyncio
import sys

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory.connectors import CONNECTORS


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m teammemory")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Load sources into cognee")
    p_ingest.add_argument("--source", choices=list(CONNECTORS), action="append",
                          help="Only this source (repeatable). Default: all.")
    p_ingest.add_argument("--entire-live", action="store_true",
                          help="Read this repo's real Entire checkpoints instead of data/entire/")
    p_ingest.add_argument("--reset", action="store_true",
                          help="Forget the chosen sources in cognee before loading")

    p_ask = sub.add_parser("ask", help="Ask the team memory a question")
    p_ask.add_argument("question", nargs="+")
    p_ask.add_argument("--source", choices=list(CONNECTORS), action="append",
                       help="Only search this source (repeatable). Default: all.")

    args = parser.parse_args(argv)

    if args.command == "ingest":
        from teammemory.ingest import ingest
        counts = asyncio.run(ingest(args.source or list(CONNECTORS), args.entire_live, args.reset))
        print(f"Done: {counts['added']} added, {counts['updated']} updated, {counts['unchanged']} unchanged.")
    elif args.command == "ask":
        import cognee
        question = " ".join(args.question)
        results = asyncio.run(cognee.recall(question, datasets=args.source or list(CONNECTORS)))
        for r in results:
            text = r.text
            if "Context:" in text:
                text = text.split("Context:", 1)[1].strip("`\n ")
            print(f"[{r.dataset_name}]\n{text}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
