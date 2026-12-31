"""Optional aggregate-only PostgreSQL exporter inside the Compose network."""

import os, time, psycopg
from prometheus_client import Gauge, start_http_server

queries = {
    "tickets_open": "SELECT count(*) FROM tickets WHERE state='open'",
    "queue_waiting": "SELECT count(*) FROM inbox WHERE state='waiting'",
    "queue_failed": "SELECT count(*) FROM inbox WHERE state='failed'",
    "flagged": "SELECT count(*) FROM quality WHERE flagged=1",
    "investigations": "SELECT count(*) FROM timings",
}
metrics = {k: Gauge("paydesk_" + k, k.replace("_", " ")) for k in queries}
up = Gauge("paydesk_database_up", "Latest poll succeeded")
start_http_server(9102)
while True:
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=4) as c:
            for k, q in queries.items():
                metrics[k].set(c.execute(q).fetchone()[0])
        up.set(1)
    except psycopg.Error:
        up.set(0)
    time.sleep(10)
