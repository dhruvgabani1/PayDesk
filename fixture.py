import os, tempfile, secrets
from provision import hashes

tmp = tempfile.TemporaryDirectory()
for key in ("DATABASE_URL", "STRIPE_SECRET_KEY", "REDIS_URL", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(key, None)
codes = {role: secrets.token_urlsafe(20) for role in ["analyst", "reviewer"]}
os.environ.update(
    PAYDESK_DB=tmp.name + "/check.db",
    PAYDESK_AI="ollama",
    JWT_SIGNING_KEY=secrets.token_urlsafe(48),
    **hashes(codes),
)
import app
from fastapi.testclient import TestClient

client = TestClient(app.api)


def auth(role):
    token = client.post("/session", json=dict(role=role, password=codes[role])).json()[
        "token"
    ]
    return {"Authorization": "Bearer " + token}


client.headers.update(auth("analyst"))
