# Independent project | PayDesk

## Resume

**PayDesk — Payment Support & Reconciliation** | Python, FastAPI, SQL, Stripe Sandbox, Docker, Redis, pgvector

- Built a payment support dashboard with Stripe sandbox webhooks, asynchronous processing, role-based refund reviews and an audit trail.
- Reconciled 1 million synthetic ledger entries plus 500 orphan IDs in a median 3.55 seconds across five SQLite runs, identifying 60,500 exceptions.
- Developed a 500-case evaluation suite for a local retrieval-augmented assistant, separating routing checks, retrieval metrics and human review of unsupported claims.

## LinkedIn project

I built PayDesk to explore a question support teams face when payment records disagree. If two settlement entries appear for one purchase, what can an agent safely tell the customer?

The app compares ledger and settlement records, flags discrepancies and lets a reviewer decide what happens next. I used Stripe sandbox events for integration testing and synthetic data for scale tests. I also built an evaluation suite to measure which questions should use a model and which can be answered directly from recorded facts.

The attached walkthrough uses synthetic records. All refund decisions are simulated.

Additional backend bullet

- Load-tested five authenticated API endpoints with 10,000 local HTTP reads at up to 50 concurrent clients and zero request errors. Verified replay handling with 10,000 unique synthetic webhook events and 500 duplicate deliveries.
