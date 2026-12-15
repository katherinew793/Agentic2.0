"""Command line: python -m teammemory ingest | ask "question" | eval."""

import argparse
import asyncio
import json
import sys

from teammemory import config  # noqa: F401  (must come before cognee)
from teammemory.connectors import CONNECTORS

STRATEGY_CHOICES = ["fused", "hybrid", "graph", "vector", "lexical"]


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
    p_ask.add_argument("--strategy", choices=STRATEGY_CHOICES, default=None,
                       help="How to search cognee. Default: the one chosen in docs/decisions/search-strategy.md")
    p_ask.add_argument("--json", action="store_true", help="Print the answer as JSON")

    p_eval = sub.add_parser("eval", help="Score each search strategy on tests/questions.json")
    p_eval.add_argument("--strategy", choices=STRATEGY_CHOICES, action="append",
                        help="Only this strategy (repeatable). Default: all.")
    p_eval.add_argument("--json", action="store_true", help="Print the full report as JSON")

    args = parser.parse_args(argv)

    if args.command == "ingest":
        from teammemory.ingest import ingest
        counts = asyncio.run(ingest(args.source or list(CONNECTORS), args.entire_live, args.reset))
        print(f"Done: {counts['added']} added, {counts['updated']} updated, {counts['unchanged']} unchanged.")
    elif args.command == "ask":
        from teammemory.answer import DEFAULT_STRATEGY, ask, format_answer
        answer = asyncio.run(ask(" ".join(args.question), args.strategy or DEFAULT_STRATEGY,
                                 args.source or list(CONNECTORS)))
        print(json.dumps(answer.to_dict(), indent=2) if args.json else format_answer(answer))
    elif args.command == "eval":
        from teammemory.evaluate import ALL_STRATEGIES, evaluate, format_report
        report = asyncio.run(evaluate(args.strategy or ALL_STRATEGIES))
        print(json.dumps(report, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
