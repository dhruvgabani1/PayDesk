import json, urllib.request, statistics, time, math, html, webbrowser
from pathlib import Path

H = html.escape
TOKEN = ""
BASE = "http://127.0.0.1:8001/"


def call(route, payload=None):
    body = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(
        BASE + route,
        body,
        {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"},
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
        req, timeout=510
    ) as res:
        return json.load(res)


def run(case):
    pid, label, kind, status, topic, q, r = case
    row = dict(label=label, kind=kind, status=status, topic=topic, question=q, rubric=r)
    start = time.perf_counter()
    try:
        a = call("ask", dict(payment=pid, question=q))
        mode = a["mode"]
        actual = (
            "Rule"
            if mode.startswith("Status rule")
            else "AI"
            if mode.startswith("Ollama")
            else "Other"
        )
        facts, sep, guide = a["answer"].partition(" | AI guidance: ")
        if actual == "AI" and (not sep or not guide.strip()):
            raise ValueError("missing generation")
        if kind == "Rule":
            row["phrase"] = actual == "Rule" and r.casefold() in facts.casefold()
        row.update(
            cache=a.get("cache"),
            retrieval_ms=a.get("retrieval_ms"),
            semantic=a.get("semantic", []),
            warnings=a.get("warnings", []),
            actual=actual,
            returned=a["status"],
            facts=facts if sep else "",
            answer=guide if sep else facts,
            refs=a["references"],
        )
    except Exception as e:
        row["error"] = type(e).__name__ + " " + str(getattr(e, "code", ""))
    row["seconds"] = round(time.perf_counter() - start, 3)
    return row


def report(rows):
    good = [r for r in rows if "error" not in r]
    ai = [r for r in good if r["actual"] == "AI"]
    rules = [r for r in good if r["actual"] == "Rule"]
    targeted = [r for r in ai if r["topic"]]

    def ratio(items, test):
        return f"{sum(test(x) for x in items)} / {len(items)}" if items else "N/A"

    def duration(items):
        ts = sorted(x["seconds"] for x in items)
        return (
            f"{statistics.median(ts):.2f}s / {ts[math.ceil(0.95 * len(ts)) - 1]:.2f}s"
            if ts
            else "N/A"
        )

    metrics = {
        "Rule phrase checks": ratio(
            [x for x in rows if x["kind"] == "Rule"], lambda x: x.get("phrase", False)
        ),
        "Responses": ratio(rows, lambda x: "error" not in x),
        "Status matches": ratio(good, lambda x: x["returned"] == x["status"]),
        "Expected route": ratio(good, lambda x: x["actual"] == x["kind"]),
        "Topic in top 2": ratio(targeted, lambda x: x["topic"] in x["refs"][:2]),
        f"AI median / p95 ({len(ai)})": duration(ai),
        f"Rule median / p95 ({len(rules)})": duration(rules),
    }
    for name, subset in [("Original", rows[:120]), ("Variants", rows[120:])]:
        eligible = [x for x in subset if x.get("actual") == "AI" and x["kind"] == "AI"]
        if eligible:
            for key in ["semantic", "refs"]:
                metrics[
                    name + " " + ("hybrid" if key == "refs" else key) + " top 1"
                ] = ratio(eligible, lambda x: x.get(key, [])[:1] == [x["topic"]])
    metrics["Semantic top 1"] = ratio(
        targeted, lambda x: x.get("semantic", [])[:1] == [x["topic"]]
    )
    metrics["Withheld by monitor"] = ratio(ai, lambda x: bool(x.get("warnings")))
    for state in ("hit", "miss"):
        times = [r["retrieval_ms"] for r in ai if r.get("cache") == state]
        if times:
            metrics[f"Retrieval {state} (n={len(times)})"] = (
                f"{statistics.median(times):.1f} ms median"
            )
    metrics["Hybrid top 1"] = ratio(targeted, lambda x: x["refs"][:1] == [x["topic"]])
    for tag in ["timing", "receipt", "dispute", "refund", "duplicate", "retry"]:
        metrics[tag.title() + " · top 1"] = ratio(
            [x for x in targeted if x["topic"] == tag], lambda x: x["refs"][:1] == [tag]
        )
    print(json.dumps(metrics, indent=2))
    page = """<!doctype html><meta charset=utf-8><title>PayDesk | Evaluation</title>
<style>body{max-width:940px;margin:5vh auto;background:#f4f6fa;color:#182942;font:16px/1.55 system-ui;padding:15px}article,section{background:white;padding:18px;margin:12px 0;border:1px solid #dee3ed;border-radius:14px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(235px,1fr));gap:8px}b{display:block;font-size:22px}small{color:#5146bd}select,button{padding:8px}h2{font-size:18px}</style>
<small>PAYDESK / LOCAL EVALUATION</small><h1>Investigation results</h1><main>"""
    page += (
        "".join(f"<section>{k}<b>{v}</b></section>" for k, v in metrics.items())
        + "</main>"
    )
    page += """<p>Topic hits check retrieval only. Status and route checks cover completed requests. Times include local HTTP, retrieval and any model loading. Small sample, nearest-rank p95. Synthetic ledger only. The 500-case suite includes 380 contextual variants. Interpret these separately from the first 120 cases. A rule phrase check does not certify answer quality. Review the generated guidance separately from the application facts.</p><b id=score></b><button onclick="save()">Save graded copy</button>"""
    for i, r in enumerate(rows, 1):
        page += f"<article><small>{i} · {H(r['label'])} · {r['seconds']}s</small><h2>{H(r['question'])}</h2>"
        if "error" in r:
            page += "Request failed " + H(r["error"]) + "</article>"
            continue
        page += H(
            "Expected "
            + r["status"]
            + " / "
            + r["kind"]
            + " · Got "
            + r["returned"]
            + " / "
            + r["actual"]
            + " · Target "
            + (r["topic"] or "unscored")
            + " · Retrieved "
            + ", ".join(r["refs"])
        )
        if r.get("warnings"):
            page += "<p>Withheld · " + H(", ".join(r["warnings"])) + "</p>"
        if "phrase" in r:
            page += "<p>Rule phrase matched · " + str(r["phrase"]) + "</p>"
        page += (
            "<p>"
            + H(r["facts"])
            + "</p><strong>"
            + r["actual"]
            + " reply</strong><p>"
            + H(r["answer"])
            + "</p>Review criteria · "
            + H(r["rubric"])
        )
        if r["actual"] == "AI" and not r.get("warnings"):
            page += "<p><select><option>Unreviewed</option><option>Correct and supported</option><option>Incomplete or incorrect</option><option>Unsupported factual claim</option></select></p>"
        page += "</article>"
    return (
        page
        + """<script>
function update(){let a=[...document.querySelectorAll('select')].map(s=>s.selectedIndex),n=a.filter(Boolean).length;document.getElementById('score').textContent='AI reviewed '+n+'/'+a.length+' · Correct '+a.filter(x=>x===1).length+' · Unsupported '+a.filter(x=>x===3).length+(n?' · Accuracy '+(100*a.filter(x=>x===1).length/n).toFixed(1)+'% · Unsupported '+(100*a.filter(x=>x===3).length/n).toFixed(1)+'%':'')}
document.onchange=update;update()
function save(){document.querySelectorAll('select').forEach(s=>{let i=s.selectedIndex;Array.from(s.options).forEach((o,j)=>o.defaultSelected=i===j)});let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['<!doctype html>'+document.documentElement.outerHTML],{type:'text/html'}));a.download='PayDesk-graded.html';a.click()}
</script>"""
    )
