import hashlib, json, os, re, threading
import redis
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer

client = (
    redis.Redis.from_url(
        os.environ["REDIS_URL"], socket_connect_timeout=0.6, socket_timeout=0.8
    )
    if os.getenv("REDIS_URL")
    else None
)
stats = Counter()
gate = threading.BoundedSemaphore(1)


def cached_vector(text, embed):
    key = "pd:nomic:v1:" + hashlib.sha256(text.encode()).hexdigest()
    if client:
        try:
            v = client.get(key)
            if v:
                stats["hits"] += 1
                return json.loads(v)
        except (redis.RedisError, ValueError):
            stats["errors"] += 1
    stats["misses"] += 1
    v = embed(["search_query: " + text])[0]
    if client:
        try:
            client.setex(key, 1800, json.dumps(v))
        except redis.RedisError:
            stats["errors"] += 1
    return v


def rank(question, rows):
    # rows in pgvector cosine order. Fuse ranks, then reward direct topic-token overlap.
    if not rows:
        raise ValueError("No policies indexed")
    corpus = [r[1] for r in rows]
    x = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit_transform(
        corpus + [question]
    )
    scores = (x[:-1] @ x[-1].T).toarray().ravel()
    order = sorted(range(len(rows)), key=lambda i: -scores[i])
    tokens = set(re.findall(r"[a-z]+", question.lower()))

    def score(i):
        lexical = 1 / (5 + order.index(i)) if scores[i] > 0 else 0
        bonus = 0.045 if rows[i][0] in tokens else 0
        return 1 / (5 + i) + lexical + bonus

    return [rows[i] for i in sorted(order, key=lambda i: -score(i))][:2]


def flags(answer, facts, st):
    text = answer.lower()
    rules = {
        "claimed action": r"\b(?:i|we) (?:have )?(?:issued|approved|sent|refunded|reversed|cancelled)\b|refund (?:was|is|has been) (?:approved|issued)",
        "unverified cause": r"insufficient funds|expired card|bank fee|processing fee|declined by",
        "promised time": r"\b(?:within|in|by) (?:\d+|one|two|three|five|tomorrow|friday)\b",
        "duplicate assertion": r"(?:charged|billed|debited) twice|there are duplicate|definitely a duplicate",
    }
    found = [k for k, v in rules.items() if re.search(v, text)]
    if st == "succeeded" and re.search(
        r"you (?:should|must|can) (?:retry|pay again)", text
    ):
        found.append("retry after success")
    if any(v not in facts for v in re.findall(r"\$[\d,.]+", answer)):
        found.append("unknown amount")
    return found
