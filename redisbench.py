"""Redis loopback cost for repeated synthetic embeddings, no remote calls."""

import time, statistics, tempfile, json
from pathlib import Path
import engine, redis

with tempfile.TemporaryDirectory() as d:
    r = engine.client = redis.Redis(host="127.0.0.1", port=16781)
    r.ping()

    def embed(_):
        return [[i / 768 for i in range(768)]]

    results = {}
    for name in ("cold", "warm"):
        times = []
        for i in range(500):
            t = time.perf_counter()
            assert len(engine.cached_vector(str(i), embed)) == 768
            times.append((time.perf_counter() - t) * 1000)
        results[name + "_median_ms"] = statistics.median(times)
    results.update(engine.stats)
    assert results["hits"] == results["misses"] == 500
    results["scope"] = (
        "Real local Redis. Synthetic 768-number vectors. Excludes model and HTTP latency."
    )
    print(results)
    Path("cache-results.json").write_text(json.dumps(results, indent=2))
