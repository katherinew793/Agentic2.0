import asyncio
import pathlib
import sys

from teammemory import config  # noqa: F401  (must come before cognee)
import cognee

DATASET = "starter"


async def load():
    for path in sorted(pathlib.Path("data/starter").glob("*")):
        text = path.read_text()
        await cognee.remember(f"Source: {path.name}\n\n{text}", dataset_name=DATASET)
        print(f"Loaded {path.name}")
    print("Done. You can quit now; memory is stored on disk.")


async def ask(question):
    results = await cognee.recall(question, datasets=[DATASET])
    for r in results:
        text = r.text
        if "Context:" in text:
            text = text.split("Context:", 1)[1].strip("`\n ")
        print(f"[{r.dataset_name}]\n{text}\n")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "load":
        asyncio.run(load())
    elif command == "ask":
        asyncio.run(ask(" ".join(sys.argv[2:])))
    else:
        print('Usage: python memory_app.py load | ask "your question"')
