import fakeredis
from fixture import app, client, auth
import engine

assert (
    client.get("/quality", headers={"Authorization": "Bearer bad"}).status_code == 401
)
assert (
    client.post("/session", json=dict(role="analyst", password="invalid")).status_code
    == 401
)
reviewer = auth("reviewer")


def act(action, headers=None):
    return client.post(
        "/reviews",
        headers=headers,
        json=dict(payment="demo_5", reason="test", action=action),
    ).status_code


assert act("submit", reviewer) == 403 and act("submit") == 200
assert (
    act("approve") == 403
    and act("approve", reviewer) == 200
    and act("decline", reviewer) == 409
)
engine.client = fakeredis.FakeRedis()
assert engine.cached_vector("x", lambda _: [[1]]) == [1]
assert engine.cached_vector("x", None) == [1]
assert engine.client.ttl(engine.client.keys()[0]) > 0
assert (
    engine.rank(
        "refund request", [("retry", "retry payment"), ("refund", "refund request")]
    )[0][0]
    == "refund"
)
for text in [
    "I issued a refund",
    "insufficient funds",
    "within 2 days",
    "charged twice",
    "You should retry",
    "$400",
]:
    assert engine.flags(text, "", "succeeded"), text
assert not engine.flags("Check the receipt.", "", "succeeded")
print(
    "Auth, role separation, finality, simulated cache, ranking and six flag checks passed"
)
from pathlib import Path
from unittest.mock import patch
import ops

preview = client.post(
    "/preview", json={"csv_text": Path("sample.csv").read_text()}
).json()
assert [x[-1] for x in preview] == [
    "matched",
    "possible duplicate",
    "amount mismatch",
    "unmatched",
    "unmatched",
]
assert client.post("/preview", json={"csv_text": "bad"}).status_code == 422
ticket = client.post(
    "/tickets", json={"payment": "demo_5", "topic": "settlement"}
).json()["id"]
assert "paydesk_tickets_open 1" in client.get("/telemetry").text
with (
    patch.dict(
        "os.environ", SLACK_WEBHOOK_URL="https://hooks.slack.com/services/fixture"
    ),
    patch.object(ops.httpx, "post") as post,
):
    ops.alert(app.db)
    post.assert_called_once()
url = f"/tickets/{ticket}/close"
assert client.post(url).status_code == 403
assert client.post(url, headers=reviewer).status_code == 200
assert client.post(url, headers=reviewer).status_code == 409
assert len(client.get("/tickets").json()["audit"]) == 5


def queue(i):
    app.enqueue(
        dict(
            id=str(i),
            livemode=False,
            type="payment_intent.succeeded",
            created=i,
            data=dict(object=dict(id="pi_x", status="succeeded")),
        )
    )


queue(1)
with patch.object(app, "record", side_effect=RuntimeError):
    for i in range(5):
        assert app.drain()
        with app.db() as sql:
            sql("UPDATE inbox SET due=0")
assert app.health()["queue"] == {"failed": 1}
queue(2)
with patch.object(app, "record", side_effect=RuntimeError):
    assert app.drain()
with app.db() as sql:
    sql("UPDATE inbox SET due=0")
assert app.drain() and app.health()["queue"] == {"failed": 1, "done": 1}
print(
    "CSV, tickets, audit, telemetry, simulated Slack, retry recovery and terminal failure passed"
)
