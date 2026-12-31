"""Authenticated read-only traffic against localhost. No Stripe API calls."""

import time, json, math, statistics, getpass, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import benchmark as b

routes = ["health", "stripe-feed", "reconcile", "performance", "quality"]


def hit(i):
    start = time.perf_counter()
    try:
        result = b.call(routes[i % len(routes)])
        assert isinstance(result, list if i % len(routes) == 2 else dict)
    except Exception as e:
        return type(e).__name__ + str(getattr(e, "code", ""))
    return 1000 * (time.perf_counter() - start)


def run():
    b.call("health")
    report = {
        "url": b.BASE,
        "routes": routes,
        "scope": "isolated SQLite" if "--fixture" in sys.argv else "local app",
        "runs": [],
    }
    for n in [1, 4, 8, 16, 50]:
        with ThreadPoolExecutor(n) as pool:
            t = time.perf_counter()
            raw = list(pool.map(hit, range(2000)))
            wall = time.perf_counter() - t
        times = sorted(x for x in raw if isinstance(x, float))
        errors = [x for x in raw if isinstance(x, str)]
        row = dict(
            clients=n,
            requests=len(raw),
            errors=len(errors),
            examples=errors[:3],
            successful_rps=round(len(times) / wall, 2),
        )
        if times:
            for p in [50, 95, 99]:
                row[f"p{p}_ms"] = round(times[math.ceil(p * len(times) / 100) - 1], 2)
        print(row, flush=True)
        report["runs"].append(row)
    Path("load-results.json").write_text(json.dumps(report, indent=2))
    if any(x["errors"] for x in report["runs"]):
        raise SystemExit(1)


if __name__ == "__main__":
    if "--fixture" in sys.argv:
        import fixture, uvicorn, threading, socket

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            b.BASE = "http://127.0.0.1:" + str(sock.getsockname()[1]) + "/"
            server = uvicorn.Server(
                uvicorn.Config(fixture.app.api, log_level="error", lifespan="off")
            )
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.05)
                b.TOKEN = b.call(
                    "session", dict(role="analyst", password=fixture.codes["analyst"])
                )["token"]
                run()
            finally:
                server.should_exit = True
                thread.join(5)
    else:
        b.TOKEN = b.call(
            "session",
            dict(
                role="analyst",
                password=getpass.getpass("Analyst code (hidden): ").strip(),
            ),
        )["token"]
        run()
