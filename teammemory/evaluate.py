"""Score each search strategy on tests/questions.json.

- hit@1: the top document is one that answers the question
- hit@3: one of the top 3 documents answers it
- MRR:   1 / rank of the first answering document, averaged
- found: every expected term appears in the top 3 documents
"""

import json
import time

from teammemory.answer import DATA_SOURCES, STRATEGIES, retrieve
from teammemory.config import PROJECT_ROOT

QUESTIONS_FILE = PROJECT_ROOT / "tests" / "questions.json"
ALL_STRATEGIES = [*STRATEGIES, "fused"]


async def evaluate(strategies=ALL_STRATEGIES) -> dict:
    questions = json.loads(QUESTIONS_FILE.read_text())["questions"]
    report = {}
    for name in strategies:
        rows, start = [], time.time()
        for item in questions:
            docs = await retrieve(item["q"], name, DATA_SOURCES)  # notes are left out: they change over time
            keys = [d.key for d in docs]
            rank = next((i + 1 for i, k in enumerate(keys) if k in item["expect"]), None)
            top3 = "\n".join(d.text for d in docs[:3]).lower()
            rows.append({
                "q": item["q"],
                "rank": rank,
                "top": keys[0] if keys else None,
                "found": all(t.lower() in top3 for t in item["terms"]),
            })
        n = len(rows)
        report[name] = {
            "hit@1": sum(r["rank"] == 1 for r in rows) / n,
            "hit@3": sum(bool(r["rank"]) and r["rank"] <= 3 for r in rows) / n,
            "mrr": sum(1 / r["rank"] for r in rows if r["rank"]) / n,
            "found": sum(r["found"] for r in rows) / n,
            "seconds_per_q": (time.time() - start) / n,
            "rows": rows,
        }
    return report


def format_report(report: dict) -> str:
    out = ["| Strategy | hit@1 | hit@3 | MRR | answer found (top 3) | s/question |", "|---|---|---|---|---|---|"]
    for name, r in sorted(report.items(), key=lambda kv: (-kv[1]["mrr"], -kv[1]["found"])):
        out.append(f"| {name} | {r['hit@1']:.0%} | {r['hit@3']:.0%} | {r['mrr']:.2f} | {r['found']:.0%} | {r['seconds_per_q']:.1f} |")
    questions = [row["q"] for row in next(iter(report.values()))["rows"]]
    out += ["", "Rank of the first answering document (— = not found):", "",
            "| Question | " + " | ".join(report) + " |", "|---|" + "---|" * len(report)]
    for i, q in enumerate(questions):
        cells = [str(report[n]["rows"][i]["rank"] or "—") for n in report]
        out.append(f"| {q} | " + " | ".join(cells) + " |")
    return "\n".join(out)
