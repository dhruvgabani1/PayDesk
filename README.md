# PayDesk AI

**AI-powered payment investigations for support teams.** PayDesk checks payment records, retrieves policy guidance, and routes simulated refund decisions to a human reviewer.

When a customer sees two settlement entries for one purchase, a support agent has to separate what the ledger shows from what is still uncertain. PayDesk answers from recorded facts where it can, uses a local LLM where it can't, and withholds replies that fail its safety checks.

> Independent project. It uses Stripe sandbox events and synthetic data only. No real money moves.

**Stack:** Python, FastAPI, PostgreSQL, pgvector, Redis, Ollama (Qwen 2.5 3B), Docker Compose, Stripe webhooks, GitHub Actions, Prometheus, Grafana

![PayDesk dashboard with synthetic events](overview.png)

[Watch the walkthrough](PayDesk_Demo.mp4) · [Test evidence](evidence/) · [Windows quick start](START.txt)

## Key results

| Area | Result | Evidence |
|---|---|---|
| Retrieval | Correct topic in the top 2 for 240 of 260 AI-routed questions (92.3%) | [evaluation-500.json](evidence/evaluation-500.json) |
| Routing | 500 of 500 synthetic cases took the expected route | [evaluation-500.json](evidence/evaluation-500.json) |
| Response time | 2.95 s median for AI answers, 0.07 s for rule answers | [evaluation-500.json](evidence/evaluation-500.json) |
| Reconciliation | 1,000,000 synthetic ledger entries in a 3.55 s median | [ledger-results.json](evidence/ledger-results.json) |
| Webhooks | 10,000 events each processed once, 500 duplicate deliveries ignored | [webhook-results.json](evidence/webhook-results.json) |
| API load | 10,000 authenticated reads, up to 50 concurrent clients, 0 errors | [load-results.json](evidence/load-results.json) |

The first three rows come from one local run of the full stack with the live model. The last three use isolated synthetic fixtures, described under [Reproduce the isolated tests](#reproduce-the-isolated-tests).

**What these numbers don't show**

- 380 of the 500 cases are wording variants of 38 prompts, so they are not 500 independent questions.
- Semantic search alone found the right topic in the top 2 for 251 of 260 questions (96.5%), better than the current hybrid re-ranking. Revisiting the re-ranker is the next retrieval improvement.
- Retrieval and routing scores do not measure answer quality. The generated answers have not been graded by a person yet.

## How it works

```mermaid
flowchart LR
    S[Stripe sandbox] -->|signed webhook| A[FastAPI]
    A -->|insert once by event ID| P[(PostgreSQL inbox)]
    P --> W[Worker: retries with backoff]
    W --> P
    U[Support analyst] -->|question| A
    A --> R{Can recorded facts answer it?}
    R -->|yes| F[Rule-based answer]
    R -->|no| V[pgvector search + TF-IDF re-rank]
    C[(Redis embedding cache)] --- V
    V --> L[Local Qwen 2.5 3B]
    L --> G{Safety checks}
    G -->|pass| O[Answer with facts]
    G -->|flagged| H[Withheld for review]
    U -->|simulated refund request| M[Second-role reviewer]
```

- **Facts before AI:** status and ledger rules answer first. The model only handles what remains.
- **Human in the loop:** analysts submit refund requests and only reviewers can approve or decline them.
- **Safe to replay:** Stripe can deliver an event more than once, so inserts are keyed by event ID.
- **Guardrails:** replies that claim an action, promise a date or mention an unknown amount are withheld.

## First run

Use Windows with Docker Desktop running, Python 3.12 with the py launcher, and Stripe CLI already logged into a sandbox. Clone this repository, or download and extract it, into a new folder. Stop older Connect or LaunchAndTest windows with Ctrl+C. Keep the previous files as a backup. Launchers reuse the paydesk Docker volumes and rebuild the policy index.

Double-click **LaunchAndTest**. The first build and model download can take time. Leave the terminal open. A private code is required for the browser dashboard only. The local test runner signs in automatically, runs the 120-case suite, then issues 10,000 authenticated reads. Avoid testing manually during that run. A login prompt in the browser does not block the tests. Output files appear beside the launcher. Check the report for errors even when the script exits normally.

| Launcher | Purpose |
|---|---|
| LaunchAndTest | Start the app and run the standard evaluation and load test |
| ExtendedTest | Alternative launcher for 500 cases followed by the load test |
| Connect | Start the app without testing |
| Start120, Start500, StartLoad | Rerun one test against an existing instance using the graphical password box |
| Monitor | Optional local Grafana and Prometheus services, start after the app |
| Stop | After interrupting the launcher, stop the stack without removing volumes |

Use one startup launcher at a time. The terminal displays private analyst and reviewer codes, which rotate at launch. The operator can see both codes, so the role split simulates two users. Sign in at http://127.0.0.1:8001. In another terminal try `stripe trigger payment_intent.succeeded` and `stripe trigger payment_intent.payment_failed`. Verify two new snapshots. The webhook indicator only reports configuration. The launcher needs no Stripe API key. Keep secrets out of screenshots and repositories. The default database password localdemo is for compatibility on a private local Docker network. Never share the Docker host or expose the database.

## Walkthrough

1. In Investigations select demo_5. Two settlement entries total $20 against $10 expected. A second customer charge is unconfirmed.
2. In Cases & CSV, preview sample.csv. The parser checks IDs, integer cents and consistent expected amounts. One expected amount per ID repeats across settlement rows. Empty fields indicate absent records. Up to 5,000 synthetic rows or 300 KB. Previewing leaves the ledger unchanged.
3. Open a settlement ticket for demo_5 and submit a simulated refund review. Sign out and log in as reviewer to decide the review and close the case. Review decisions are final per demo payment. The activity log records actions by role. The walkthrough video uses six browser captures from an isolated fixture.
4. Check Performance for queue and monitor counters. View current aggregate data at the authenticated GET /telemetry endpoint.

## Measuring model behavior

The standard suite has 60 model-targeted questions and 60 deterministic cases. ExtendedTest includes those and 380 context variations of 38 prompts, for 260 model routes and 240 rules overall. The report separates original and variant retrieval scores. Variants test sensitivity to wording and do not represent independent user samples.

Open Report-*.html. Check actual versus expected routes, retrieval top-one and top-two hits, withheld count and errors. Compare semantic and hybrid retrieval on paired successful responses. Use each rubric to grade generated guidance and save a graded copy. Accuracy and unsupported percentages use manually graded, non-withheld answers only. State the denominator and report abstentions separately. Report-*.json contains elapsed times and cache state. The progress files resume interrupted runs, including past error rows. Move the relevant progress file aside for a clean run. Three consecutive errors halt that evaluation. Timeouts and CPU-only inference can make the extended suite slow.

For a cache comparison, repeat the same prompts within 30 minutes and inspect retrieval_ms separately from total response seconds. Redis caches embeddings. Repeated questions still generate new answers. Two model slots and ten-minute embedding keepalive reduce repeated loading when memory permits. Set MODEL_SLOTS=1 before launching to reduce memory pressure. No inference speedup is assumed. Set SECOND_REVIEW=1 for an optional second Qwen pass that checks the draft against facts and retrieved notes. This uses the same model twice and can increase latency. Independent human scoring remains necessary.

## Optional services

Monitor starts a private metrics exporter, Prometheus and Grafana. Open http://127.0.0.1:3030 as admin using the password printed by Monitor. Look for PayDesk operations. The dashboard has database, queue, ticket, generation-flag and investigation counters. The monitoring containers are disposable. Only Grafana is bound to the host, on loopback. Monitor recreates the three optional services.

Slack alerts default to off. Only enable on a trusted sandbox with permission to send. Supply SLACK_WEBHOOK_URL in the launcher environment. The worker sends aggregate failed-job and open-ticket counts after one minute and then hourly if outstanding. It omits IDs and messages. No Slack credentials are included.

## Architecture

- FastAPI validates sandbox signatures and inserts a compact snapshot into a PostgreSQL inbox keyed by event ID. One separate worker polls the inbox, retries failures up to five attempts with exponential backoff and records terminal failures. Inserts are idempotent. Keep one worker replica. Concurrent claiming and automated recovery of terminal failures are outside this demo.
- The assistant applies status and reconciliation rules first. Remaining questions use Nomic embeddings and pgvector cosine ranking over six guidance topics. TF-IDF unigrams and bigrams, reciprocal ranks and direct topic overlap rerank the candidates. Two notes accompany recorded facts to local Qwen 2.5 3B. Redis caches query embeddings for 30 minutes. A cache outage falls back to recomputation. No final answers are cached.
- The monitor withholds flagged model replies and stores reason labels. Performance displays the latest 500 generation checks and process-local cache counters. One generation slot limits memory pressure. An investigation waiting over 20 seconds for that slot returns 429.
- POST /session accepts role and password. Argon2 verifies the code. Send the four-hour token as an Authorization Bearer header. Both roles read and investigate. Only analysts submit and only reviewers approve or decline. Sign-out clears the browser session by reloading. An issued token remains valid until expiry or key rotation. See /docs for schemas and /ready for process liveness.


## Reproduce the isolated tests

Use Python 3.12 in a fresh virtual environment.

```sh
python -m pip install -r integrations.txt fakeredis
python checks.py
python test_pipeline.py
python offline.py
python ledger.py
python webhooks.py
python loadtest.py --fixture
```

The following results are one Linux workspace run against isolated fixtures, with overlapping workloads. Timing varies. See evidence/ for JSON files. Earlier smaller benchmarks are labeled previous. No production traffic, real customer data or live model generation was used for these figures.

| Test | Observation |
|---|---|
| Reconciliation | 1,000,000 synthetic ledger entries and 500 orphan IDs. Median 3.5472 s over five SQLite queries including materialization. Seeding and validation excluded. 940,000 matched, 20,500 unmatched, 20,000 possible duplicates and 20,000 mismatches. Each result checked against its fixture. |
| Webhooks | 10,000 unique accepted and processed, 500 replay deliveries ignored, 100 invalid signatures and 100 live-flag fixtures rejected. SQLite WAL on a memory filesystem. The test drains the queue directly. |
| Routing | 500/500 expected branches and 240/240 rule phrase checks. Model calls intercepted before retrieval. The keyword-only baseline ranked 193/260 target topics first. |
| Redis | 500 cold misses followed by 500 hits on Redis 6.2.14. Median cold 0.749 ms and warm 0.360 ms with synthetic 768-number vectors. To reproduce, start a fresh isolated Redis on loopback port 16781 then run python redisbench.py. |
| Reliability | Role boundaries, ticket finality, CSV checks, queue recovery and fifth-attempt failure passed. Slack delivery was mocked. The pipeline contract used stubbed pgvector and Ollama. |
| API | 10,000 authenticated HTTP reads across five routes, 2,000 per level. Fresh connection per request, nearest-rank latency, shared host and small SQLite fixture. No model calls. |

| Clients | Successful reads/s | Errors | p50 ms | p95 ms | p99 ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 117.34 | 0 | 6.55 | 18.01 | 32.77 |
| 4 | 130.84 | 0 | 26.16 | 60.19 | 93.13 |
| 8 | 97.54 | 0 | 71.82 | 170.67 | 250.1 |
| 16 | 82.8 | 0 | 168.41 | 372.85 | 693.56 |
| 50 | 114.27 | 0 | 343.17 | 775.62 | 1005.42 |



## Private cloud demonstration

The included GitHub workflow tests pushes and pull requests. Deployment is opt-in and requires infrastructure. No paid resources are provisioned.

1. Put the extracted contents at the root of a trusted private repository including .github/workflows. Use a dedicated Linux VM with Docker Compose v2, Python 3, OpenSSL, curl, persistent storage, sufficient model memory and a restricted self-hosted Actions runner labeled paydesk. Allow SSH only from trusted clients. Keep application and database ports private. Never attach the runner to untrusted workflows.
2. Protect main and the private-demo environment. Configure environment secrets DB_PASSWORD (retain a stable 64-character random hex value for the volume), ANALYST_CODE and REVIEWER_CODE (distinct random strings of at least 24 characters). Leave STRIPE_WEBHOOK_SECRET unset for a synthetic-only demo. Sandbox forwarding requires a separate trusted tunnel and corresponding listener secret.
3. Run PayDesk on main via Actions → Run workflow. After verification, deploy.sh builds the services, downloads models, indexes policies, starts the private stack and checks a real assistant request. Use an SSH tunnel such as `ssh -N -L 8001:127.0.0.1:8001 user@host` with your own host and a free local port. Open the local address above.
4. For rollback, redeploy a previously tested revision through main. Back up database volumes before schema changes. There is no automatic rollback. To stop the remote stack run `docker compose -p paydesk-private stop` from the deployed source folder. VM billing is separate.

This sandbox uses shared role codes and internal Docker networking. Public deployment would need individual identities, TLS termination, managed secrets, audit retention and operational review.
