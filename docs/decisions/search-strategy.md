# Decision: how to search cognee ("fused" search)

**Date:** 2026-12-15 · **Status:** Decided, then revised the same day (see "Revisited" at the end) · **Code:** `teammemory/answer.py` (`DEFAULT_STRATEGY = "fused"`, `FUSED_FROM = ("vector", "graph")`)

## Context
Team Memory answers questions such as "Who owns automating certificate renewal?" from Discord, Confluence, Jira and Entire data stored in cognee. No LLM is configured (Ollama `llama3.2:3b` timed out on cognee's graph extraction), so cognee builds its graph with its local GLiNER2 extractor. Answers are made of the passages cognee returns, not sentences written by an LLM.

cognee offers several ways to search. We needed to choose the default.

## What we tried
Five strategies, all calling `cognee.recall` while the app runs:

| Name | cognee call |
|---|---|
| `hybrid` | `recall(q)`: cognee's default routing (HYBRID_COMPLETION, context only) |
| `graph` | `SearchType.GRAPH_COMPLETION`, context only: knowledge-graph nodes and relationships |
| `vector` | `SearchType.CHUNKS`: embedding similarity on passages |
| `lexical` | `SearchType.CHUNKS_LEXICAL`: keyword (BM25) match on passages |
| `fused` | runs `vector`, `lexical` and `graph`, then merges their rankings (reciprocal rank fusion) |

Each was scored on 10 test questions with known answers (`tests/questions.json`), with `python -m teammemory eval`.

## Results

| Strategy | hit@1 | hit@3 | MRR | answer found (top 3) | s/question |
|---|---|---|---|---|---|
| **fused** | **100%** | **100%** | **1.00** | **100%** | 0.7 |
| graph | 90% | 100% | 0.95 | 100% | 0.5 |
| vector | 90% | 100% | 0.95 | 100% | 0.2 |
| lexical | 80% | 90% | 0.88 | 90% | 0.0 |
| hybrid (cognee default) | 70% | 90% | 0.78 | 90% | 1.1 |

Rank of the first document that answers each question (— = not found):

| Question | hybrid | graph | vector | lexical | fused |
|---|---|---|---|---|---|
| Who is working on Checkout v2? | 1 | 1 | 1 | 4 | 1 |
| What is blocking the Checkout v2 launch? | 3 | 2 | 1 | 1 | 1 |
| What caused the checkout 502 errors? | — | 1 | 1 | 1 | 1 |
| Who has been changing the payments retry code? | 1 | 1 | 2 | 1 | 1 |
| Which customer was affected by INC-4821? | 1 | 1 | 1 | 1 | 1 |
| Who owns automating certificate renewal? | 1 | 1 | 1 | 1 | 1 |
| Why did we choose OpenSearch over Algolia? | 1 | 1 | 1 | 1 | 1 |
| When does Checkout v2 launch to everyone? | 1 | 1 | 1 | 1 | 1 |
| Who was the incident commander for INC-4821? | 1 | 1 | 1 | 1 | 1 |
| How is the Checkout v2 beta doing? | 2 | 1 | 1 | 2 | 1 |

## What we learned
- **cognee's default was the weakest here.** Without an LLM it falls back to a context-only mode that ranks loosely related checkout documents first, and it missed the 502 root cause entirely.
- **Each strategy fails on different questions.** Lexical matching misses "who is working on" (no shared keywords with "Tech lead"); vector and graph each rank one question second. Merging their rankings fixes every one of those cases.
- **The graph still matters without an LLM.** GLiNER2 extracted relationships such as "Maya Chen leads Payments reliability (PAY)" and "INC-4821 part_of PAY-12", and graph search ranked the Entire checkpoints first for "who changed the payments retry code". It is one of the three inputs to `fused`.
- **Two bugs were found by the test set**, not by reading the output: our parser cut Confluence pages at their first `##` heading (fixed: only cognee's `## Relevant …` sections are cut), and words like `#checkout-v2` hid "v2" from the line ranking (fixed: hyphenated words also count as their parts).

## What changed
- `DEFAULT_STRATEGY = "fused"` for `ask` (and for the web UI in Phase 3). The other strategies stay available with `--strategy`.
- Answers are extractive: the best-matching lines from the top 3 documents, scored by word rarity, with topic words that appear in every top document counted less, and with lines naming a person preferred for "who" questions.
- Every answer line cites its source document (title, URL, people) as parsed from the text cognee returns. Nothing is read from local files at answer time.
- Cost: `fused` makes three cognee calls per question (about 0.7 s in total), which is acceptable for a chat UI.

---

## Revisited (same day): the sample data changed, and so did the winner

**What happened.** We replaced the e-commerce "Brightcart" sample data with a simpler holiday-party team (same four sources, new test questions). Re-running `eval`, the original `fused` (vector + lexical + graph) dropped to **70% hit@1**, behind plain `vector` and cognee's `hybrid` (both 80%). "When is the party?" fell to rank 5.

**What we tried.** Rather than pick a new default from 10 party questions alone, we loaded the old Brightcart data into a separate, throwaway cognee store and scored **every combination** of the four strategies on **both** data sets (reciprocal rank fusion, same 10 + 10 questions). Selected rows:

| Combination | Brightcart hit@1 / MRR | Party hit@1 / MRR | Worst rank |
|---|---|---|---|
| vector + lexical + graph (old `fused`) | 100% / 1.00 | 80% / 0.87 | 5 |
| **vector + graph (new `fused`)** | 90% / 0.95 | 90% / 0.93 | 3 |
| vector | 90% / 0.95 | 90% / 0.95 | 2 |
| graph | 90% / 0.95 | 80% / 0.88 | 4 |
| lexical | 80% / 0.88 | 70% / 0.77 | not found |
| hybrid (cognee default) | 70% / 0.78 | 90% / 0.95 | not found |

(Party numbers include one test-set fix: the Entire checkpoint "Track party spending against the $6,000 budget" does answer "What is the party budget?", so it was added to that question's expected answers.)

**What we learned.**
- The first decision was **overfit to one data set**. Keyword (lexical) search happened to suit the Brightcart questions; on the party data, a question word that is in nearly every document ("party") makes it rank the wrong tickets first, and every combination that includes it gets worse.
- **vector + graph** is the steadiest choice across both data sets, and it keeps cognee's knowledge graph in every answer. Plain `vector` is equally good on these 20 questions, but drops the graph, which ranked the Entire checkpoints first for "who changed the code" questions on the Brightcart data.
- cognee's default (`hybrid`) is good on one data set and misses an answer entirely on the other.
- Testing the answer text, not only the ranking, found a separate problem: "Who is in charge of food?" ranked the right documents but showed "Please keep food under $2,500" instead of naming Chloe.

**What changed.**
- `FUSED_FROM = ("vector", "graph")`: lexical is no longer part of the default. It stays available with `--strategy lexical`.
- "Who" answers prefer the person who appears most across the top documents (weighted by rank), and for ownership questions ("in charge of", "owns", "leads") lines like "Chloe Park is assigned to PARTY-3" get a bonus. "Who is in charge of food?" now answers "Assignee: Chloe Park".
- Answer lines drop Markdown (`**bold**`, table rows become "7:00 pm · Dinner is served · Chloe Park", header rows are skipped).
- Team notes still move to the front when they rank in the top 3 of both strategies; the teach demo was re-run and passes.
