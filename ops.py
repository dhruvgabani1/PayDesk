"""Sandbox operations. Imports are read-only previews, never settlement updates."""

import csv, io, os, re, time, uuid
from fastapi import Request, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from typing import Literal
import httpx


class Batch(BaseModel):
    csv_text: str = Field(max_length=300000)


class Ticket(BaseModel):
    payment: str = Field(pattern=r"^(demo_[1-7]|pi_[A-Za-z0-9]{1,90})$")
    topic: Literal["settlement", "refund", "dispute", "other"]


def preview(text):
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    if next(reader, None) != ["payment", "expected_cents", "received_cents"]:
        raise ValueError("Use the sample headers")
    out = {}
    for i, row in enumerate(reader, 2):
        if i > 5001 or len(row) != 3 or not re.fullmatch("[A-Za-z0-9_-]{1,80}", row[0]):
            raise ValueError(f"Invalid row {i} or file too large")
        key, a, b = row
        if not (a or b) or any(
            x and not re.fullmatch("[0-9]{1,10}", x) for x in (a, b)
        ):
            raise ValueError(f"Check cents on row {i}")
        expected = int(a) if a else None
        record = out.setdefault(key, [expected, 0, 0])
        if record[0] != expected:
            raise ValueError(f"Conflicting expectation on row {i}")
        if b:
            record[1] += int(b)
            record[2] += 1
    if not out:
        raise ValueError("No rows")
    return [
        [
            k,
            a,
            b if n else None,
            n,
            "unmatched"
            if a is None or not n
            else "possible duplicate"
            if n > 1
            else "matched"
            if a == b
            else "amount mismatch",
        ]
        for k, (a, b, n) in out.items()
    ]


def install(api, db):
    with db() as sql:
        sql(
            "CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY,payment TEXT,topic TEXT,state TEXT,stamp BIGINT)"
        )
        sql(
            "CREATE TABLE IF NOT EXISTS audit_ops(stamp BIGINT,role TEXT,action TEXT,ref TEXT)"
        )

    def audit(sql, r, action, key):
        sql(
            "INSERT INTO audit_ops VALUES(?,?,?,?)",
            (time.time_ns(), r.state.role, action, key),
        )

    @api.post("/preview")
    def upload(data: Batch, r: Request):
        try:
            rows = preview(data.csv_text)
        except (ValueError, csv.Error) as exc:
            raise HTTPException(422, str(exc))
        with db() as sql:
            audit(sql, r, "preview", str(len(rows)))
        return rows

    @api.get("/tickets")
    def tickets():
        with db() as sql:
            return dict(
                rows=sql(
                    "SELECT id,payment,topic,state FROM tickets ORDER BY stamp DESC LIMIT 100"
                ).fetchall(),
                audit=sql(
                    "SELECT stamp,role,action,ref FROM audit_ops ORDER BY stamp DESC LIMIT 100"
                ).fetchall(),
            )

    @api.post("/tickets")
    def create(t: Ticket, r: Request):
        if r.state.role != "analyst":
            raise HTTPException(403, "Analyst required")
        key = uuid.uuid4().hex
        with db() as sql:
            if not sql("SELECT 1 FROM events WHERE payment=?", (t.payment,)).fetchone():
                raise HTTPException(404, "Select a recorded payment")
            sql(
                "INSERT INTO tickets VALUES(?,?,?,?,?)",
                (key, t.payment, t.topic, "open", time.time_ns()),
            )
            audit(sql, r, "opened", key)
        return {"id": key}

    @api.post("/tickets/{key}/close")
    def close(key: str, r: Request):
        if r.state.role != "reviewer":
            raise HTTPException(403, "Reviewer required")
        with db() as sql:
            if not sql(
                "UPDATE tickets SET state='closed' WHERE id=? AND state='open'", (key,)
            ).rowcount:
                raise HTTPException(409, "Ticket unavailable")
            audit(sql, r, "closed", key)
        return {"closed": True}

    @api.get("/telemetry", response_class=PlainTextResponse)
    def telemetry():
        with db() as sql:
            queries = {
                "tickets_open": "SELECT count(*) FROM tickets WHERE state='open'",
                "queue_waiting": "SELECT count(*) FROM inbox WHERE state='waiting'",
                "queue_failed": "SELECT count(*) FROM inbox WHERE state='failed'",
                "flagged": "SELECT count(*) FROM quality WHERE flagged=1",
                "investigations": "SELECT count(*) FROM timings",
            }
            return "".join(
                f"paydesk_{name} {sql(query).fetchone()[0]}\n"
                for name, query in queries.items()
            )


def alert(db):
    url = os.getenv("SLACK_WEBHOOK_URL", "")
    if not url.startswith("https://hooks.slack.com/services/"):
        return
    with db() as sql:
        count = sql("SELECT count(*) FROM inbox WHERE state='failed'").fetchone()[0]
        tickets = sql("SELECT count(*) FROM tickets WHERE state='open'").fetchone()[0]
    if count or tickets:
        httpx.post(
            url,
            json={
                "text": f"PayDesk sandbox: {count} failed jobs and {tickets} open cases."
            },
            timeout=4,
            trust_env=False,
        ).raise_for_status()
