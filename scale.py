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
labels = {}
with app.db() as sql:
    assert not app.pg
    sql("DELETE FROM ledger")
    sql("DELETE FROM payouts")
    for i in range(1000000):
        pid = "inv" + str(i)
        a = rng.randint(100, 500000)
        sql("INSERT INTO ledger VALUES(?,?)", (pid, a))
        tag = i % 100
        if tag < 2:
            amounts = []
            label = "unmatched"
        elif tag < 4:
            amounts = [a, a]
            label = "possible duplicate"
        elif tag < 6:
            amounts = [a + rng.choice([-50, -1, 1, 50])]
            label = "amount mismatch"
        else:
            amounts = [a]
            label = "matched"
        for b in amounts:
            sql("INSERT INTO payouts VALUES(?,?)", (pid, b))
        labels[pid] = (label, a, sum(amounts) if amounts else None, len(amounts))
    for i in range(500):
        pid = "orphan" + str(i)
        sql("INSERT INTO payouts VALUES(?,?)", (pid, 501))
        labels[pid] = ("unmatched", None, 501, 1)
times = []
for _ in range(5):
    t = time.perf_counter()
    rows = app.reconcile()
    times.append(round(time.perf_counter() - t, 4))
    actual = {
        x["payment"]: (
            x["finding"],
            x["expected_cents"],
            x["received_cents"],
            x["rows"],
        )
        for x in rows
    }
    assert len(rows) == len(labels) and actual == labels
    del rows, actual
summary.update(
    ledger=1000000,
    orphan_payouts=500,
    findings=collections.Counter(x[0] for x in labels.values()),
    times_s=times,
    median_s=statistics.median(times),
)
print(summary, flush=True)
client = TestClient(app.api)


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
Path("scale-results.json").write_text(json.dumps(summary, indent=2))
print(summary)
