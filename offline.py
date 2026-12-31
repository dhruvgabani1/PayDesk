from cases120 import extended as plan
from pathlib import Path
import tempfile, os, json, collections, sys
from unittest.mock import patch
from fixture import app, client


class AIReached(Exception):
    pass


out = []
with patch.object(app, "vectors", side_effect=AIReached):
    for pid, label, route, status, topic, q, check in plan():
        try:
            a = client.post("/ask", json=dict(payment=pid, question=q)).json()
            actual = "Rule"
            ok = a["status"] == status and check.casefold() in a["answer"].casefold()
        except AIReached:
            actual = "AI"
            ok = None
        out.append(
            dict(
                payment=pid,
                question=q,
                route=route,
                actual=actual,
                rule_check=ok,
                topic=topic,
                baseline=app.search(q)[0],
            )
        )
ai = [x for x in out if x["route"] == "AI"]
summary = dict(
    route_matches=sum(x["route"] == x["actual"] for x in out),
    rule_checks=sum(x["rule_check"] is True for x in out),
    keyword_top1=sum(x["baseline"] == x["topic"] for x in ai),
    keyword_by_topic=collections.Counter(
        x["topic"] for x in ai if x["baseline"] == x["topic"]
    ),
)
print(summary)
Path("offline-results.json").write_text(
    json.dumps(dict(summary=summary, rows=out), indent=2)
)

assert len(out) == summary["route_matches"] == 500 and summary["rule_checks"] == 240
