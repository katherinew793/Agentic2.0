Incident INC-4821 (Dec 12): Checkout API returned 502s for 40 minutes.
Root cause: an expired TLS certificate on the payments-gateway load balancer.
Fixed by rotating the cert; auto-renewal added. Related ticket: SUP-1093.
