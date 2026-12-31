"""Isolated stress suite. Always creates a fresh SQLite database."""

import tempfile, os, json, hmac, time, statistics, random, collections, sys
from pathlib import Path
from fastapi.testclient import TestClient

temp = tempfile.TemporaryDirectory()
for k in ["STRIPE_SECRET_KEY", "DATABASE_URL", "PAYDESK_AI"]:
    os.environ.pop(k, None)
assert "app" not in sys.modules
os.environ.update(
    PAYDESK_DB=temp.name + "/tests.db", STRIPE_WEBHOOK_SECRET="local_fixture"
)
import app

rng = random.Random(318)
summary = {
    "scope": "Synthetic fixtures, SQLite and FastAPI TestClient, no hosted calls or LLM",
    "seed": 318,
}
import sqlite3

os.environ["EXTERNAL_WORKER"] = "1"
with app.db() as sql:
    sql("PRAGMA journal_mode=WAL")
client = TestClient(app.api)
client.__enter__()


def send(i, bad=False, live=False):
    t = int(time.time())
    typ = "succeeded" if i % 2 else "payment_failed"
    obj = dict(
        id="pi_" + str(i),
        status="succeeded" if i % 2 else "requires_payment_method",
        amount=i + 100,
        currency="usd",
    )
    body = json.dumps(
        dict(
            object="event",
            id="evt_" + str(i),
            type="payment_intent." + typ,
            created=t,
            livemode=live,
            data=dict(object=obj),
        )
    )
    sig = hmac.new(
        b"invalid" if bad else b"local_fixture", f"{t}.{body}".encode(), "sha256"
    ).hexdigest()
    return client.post(
        "/webhook", content=body, headers={"stripe-signature": f"t={t},v1={sig}"}
    )


ids = list(range(10000)) + rng.sample(range(10000), 500)
rng.shuffle(ids)
seen = set()
for i in ids:
    r = send(i)
    assert r.status_code == 200 and r.json()["queued"] == (i not in seen)
    seen.add(i)
for i in range(100):
    assert send(i + 20000, bad=True).status_code == 400
    assert send(i + 30000, live=True).status_code == 400
for i in range(10000):
    assert app.drain()
assert not app.drain() and app.health()["queue"] == {"done": 10000}
feed = app.stripe_feed()
with app.db() as sql:
    ids_seen = {
        x[0] for x in sql("SELECT payment FROM events WHERE stamp>0").fetchall()
    }
assert feed["count"] == 10000 and ids_seen == {"pi_" + str(i) for i in range(10000)}
summary.update(
    signed_unique=10000,
    duplicate_deliveries_ignored=500,
    invalid_signatures_rejected=100,
    live_flag_fixtures_rejected=100,
    processed_once=10000,
)
client.__exit__(None, None, None)
Path("webhook-results.json").write_text(json.dumps(summary, indent=2))
print(summary)
