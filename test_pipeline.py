"""Contract test with deterministic substitutes for pgvector and model inference."""

from fixture import app, client
from contextlib import contextmanager
from unittest.mock import patch
import os, engine, fakeredis, benchmark
from cases120 import plan

engine.client = fakeredis.FakeRedis()
orig = app.db


@contextmanager
def fake_vectors():
    with orig() as sql:
        yield (
            lambda q, args=(): (
                sql("SELECT tag,body FROM nomic_notes") if "<=>" in q else sql(q, args)
            )
        )


with orig() as sql:
    sql("CREATE TABLE nomic_notes(tag TEXT,body TEXT)")
    for k, terms, body in app.notes:
        sql("INSERT INTO nomic_notes VALUES(?,?)", (k, terms + " " + body))


def llm(path, **kw):
    if path == "embed":
        return dict(embeddings=[[1, 2]])
    return dict(
        message=dict(
            content="PASS"
            if kw.get("options", {}).get("num_predict") == 8
            else "Check the receipt."
        )
    )


def ask(route, payload):
    result = client.post("/" + route, json=payload)
    result.raise_for_status()
    return result.json()


with (
    patch.object(app, "db", fake_vectors),
    patch.object(app, "local_post", side_effect=llm),
    patch.dict(os.environ, SECOND_REVIEW="1"),
    patch.object(benchmark, "call", side_effect=ask),
):
    first = benchmark.run(plan()[0])
    second = benchmark.run(plan()[0])
    assert first["cache"] == "miss" and second["cache"] == "hit"
    assert "Retrieval hit" in benchmark.report([first, second])
    with patch.object(
        app, "local_post", return_value=dict(message=dict(content="HOLD"))
    ):
        assert benchmark.run(plan()[0])["warnings"] == ["model reviewer withheld"]
    assert app.quality()["flagged"] == 1
print("Integration contract passed with stubbed pgvector and Ollama")
