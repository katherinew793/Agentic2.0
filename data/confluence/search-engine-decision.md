---
page_id: 101003
title: Decision — Search engine for product search
space: SRCH
author: sokafor
last_updated: 2026-11-28T15:00:00Z
url: https://brightcart.atlassian.net/wiki/spaces/SRCH/pages/101003
labels: decision, search
---
# Decision — Search engine for product search

_Fake sample page._

**Owner:** Sam Okafor · **Status:** Decided · **Project:** Search relevance

## Options considered
1. **Algolia** — fastest to set up, but cost grows with every search request.
2. **OpenSearch** — self-hosted, more work to run, much cheaper at our volume.

## Decision
We chose **OpenSearch**. At 40 million searches a month Algolia would cost about 5x more. Maya Chen agreed to support running the cluster.

## Comments
- **Leo Garcia** (2026-11-29): Fine by product, as long as typo tolerance is as good as today. Tracked in SRCH-7.
