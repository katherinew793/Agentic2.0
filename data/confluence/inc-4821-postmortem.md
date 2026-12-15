---
page_id: 101002
title: Postmortem — INC-4821 checkout 502s
space: OPS
author: mchen
last_updated: 2026-12-13T09:30:00Z
url: https://brightcart.atlassian.net/wiki/spaces/OPS/pages/101002
labels: postmortem, incident, payments
---
# Postmortem — INC-4821 checkout 502s

_Fake sample page._

**Date:** Dec 12, 2026 · **Duration:** 40 minutes · **Incident commander:** Maya Chen

## What happened
The checkout API returned 502 errors because the TLS certificate on the payments-gateway load balancer expired. Customers could not pay by card. Acme Corp reported it in SUP-1093.

## Root cause
Certificates were renewed by hand and the reminder was missed.

## Action items
| Item | Owner | Ticket |
|---|---|---|
| Automate certificate renewal | Maya Chen | PAY-12 |
| Retry with backoff on gateway errors | Raj Patel | PAY-14 |
| Alert 14 days before any certificate expires | Maya Chen | PAY-13 |

## Comments
- **Priya Nair** (2026-12-13): Acme Corp has been told about the fix. Closing SUP-1093 once PAY-12 ships.
- **Dana Lee** (2026-12-13): Checkout v2 will use the same gateway, so PAY-14 helps us too.
