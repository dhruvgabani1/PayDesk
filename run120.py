from pathlib import Path
import os, json, webbrowser, time
from cases120 import plan, extended
import benchmark as b

os.chdir(Path(__file__).resolve().parent)


def save(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main(code=None):
    try:
        import getpass

        b.TOKEN = b.call(
            "session",
            dict(
                role="analyst",
                password=code or getpass.getpass("Analyst code (hidden): ").strip(),
            ),
        )["token"]
        assert "Ollama" in b.call("health")["mode"]
        b.call("performance")
    except Exception:
        raise SystemExit(
            "Check the code and start PayDesk Pro on port 8001 first. Leave Connect.cmd running."
        )
    cases = extended() if os.getenv("FULL_SUITE") == "1" else plan()
    dest = Path(f"progress-{len(cases)}.json")
    rows = json.loads(dest.read_text()) if dest.exists() else []
    if [x["question"] for x in rows] != [x[5] for x in cases[: len(rows)]]:
        raise SystemExit("Unexpected checkpoint. Extract into a fresh folder.")
    for case in cases[len(rows) :]:
        print(len(rows) + 1, f"/{len(cases)}", case[2], case[5], flush=True)
        row = b.run(case)
        rows.append(row)
        save(dest, json.dumps(rows, indent=2))
        if len(rows) >= 3 and all("error" in x for x in rows[-3:]):
            print("Three consecutive errors. Check PayDesk before resuming.")
            break
    path = Path("Report-" + time.strftime("%Y%m%d-%H%M%S") + ".html")
    save(path, b.report(rows))
    if len(rows) == len(cases):
        dest.replace(path.with_suffix(".json"))
    webbrowser.open(path.resolve().as_uri())


if __name__ == "__main__":
    main()
