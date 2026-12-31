"""Local Windows launcher. No key files. Keep this process running."""

import secrets
import subprocess as sp, os, shutil, re, time, webbrowser, json, urllib.request
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
env = dict(
    os.environ,
    COMPOSE_PROJECT_NAME="paydesk",
    STRIPE_SECRET_KEY="",
    STRIPE_WEBHOOK_SECRET="",
)


def docker(*args):
    sp.run(["docker", "compose", *args], env=env, check=True)


def main():
    if not shutil.which("stripe") or not shutil.which("docker"):
        print(
            "Check that Docker Desktop and Stripe CLI are installed, then reopen this window."
        )
        return
    docker("up", "-d", "--wait", "db", "ollama", "cache")
    docker("build", "assistant")
    for model in ["nomic-embed-text", "qwen2.5:3b"]:
        if sp.run(
            ["docker", "compose", "exec", "-T", "ollama", "ollama", "show", model],
            env=env,
            stdout=sp.DEVNULL,
        ).returncode:
            docker("exec", "-T", "ollama", "ollama", "pull", model)
    docker("run", "--rm", "assistant", "python", "-c", "import app; app.local_index()")
    codes = {r: secrets.token_urlsafe(16) for r in ("analyst", "reviewer")}
    env.update(
        json.loads(
            sp.check_output(
                [
                    "docker",
                    "compose",
                    "run",
                    "--rm",
                    "-T",
                    "assistant",
                    "python",
                    "provision.py",
                ],
                env=env,
                input=json.dumps(codes),
                text=True,
            )
        )
    )
    env["JWT_SIGNING_KEY"] = secrets.token_urlsafe(48)
    docker("up", "-d", "--build", "worker")
    print(
        "Connecting to the signed-in Stripe sandbox. If authorization fails, run stripe login."
    )
    listener = sp.Popen(
        [
            "stripe",
            "listen",
            "--events",
            "payment_intent.succeeded,payment_intent.payment_failed",
            "--forward-to",
            "http://127.0.0.1:8001/webhook",
        ],
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        for line in listener.stdout:
            secret = re.search(r"whsec_[a-zA-Z0-9_]{12,}", line)
            if secret:
                env["STRIPE_WEBHOOK_SECRET"] = secret.group()
                break
        else:
            print("No signing secret received. Check stripe login and retry.")
            return
        docker("up", "-d", "--force-recreate", "--no-deps", "assistant")
        url = "http://127.0.0.1:8001"
        for _ in range(60):
            try:
                with urllib.request.urlopen(url + "/ready", timeout=2) as r:
                    if json.load(r)["ready"]:
                        break
            except (OSError, ValueError):
                pass
            time.sleep(1)
        else:
            print("Startup failed. Check docker logs paydesk-assistant-1 --tail 20")
            return
        print(
            "READY. Keep this open. In Terminal 3 run: stripe trigger payment_intent.succeeded"
        )
        print("Private sign-in codes. Keep out of screenshots.")
        for role, code in codes.items():
            print(role, code)
        webbrowser.open(url)
        if os.getenv("AUTO_TEST") == "1":
            import threading, sys

            def run_all():
                import run120, loadtest, benchmark, traceback

                try:
                    run120.main(codes["analyst"])
                    benchmark.TOKEN = benchmark.call(
                        "session", dict(role="analyst", password=codes["analyst"])
                    )["token"]
                    loadtest.run()
                    print(
                        "Tests finished. Review Report and load-results.json for errors."
                    )
                except (Exception, SystemExit):
                    traceback.print_exc()

            threading.Thread(target=run_all, daemon=True).start()
        for line in listener.stdout:
            code = re.search(r"\[(\d{3})\]", line)
            if code:
                print("Webhook HTTP", code[1])
        print("Listener disconnected. Relaunch to resume.")
    finally:
        if listener.poll() is None:
            listener.terminate()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Listener stopped.")
    except sp.CalledProcessError:
        print("Docker step failed. Check the output above.")
