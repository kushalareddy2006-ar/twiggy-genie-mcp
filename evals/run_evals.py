import json
import os
import sys
import time
import urllib.request
import urllib.error

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
INTENTS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "intents.json")
DELAY_SECONDS = int(os.environ.get("EVAL_DELAY", "6"))
MAX_RETRIES = 3


def post_json(url: str, payload: dict, token: str | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_eval_token(profile: dict) -> str:
    body = {
        "city": profile.get("city", "Bengaluru"),
        "diet": profile.get("diet", "veg"),
        "allergens": profile.get("allergens", []),
        "budget": profile.get("budget", 1000),
    }
    return post_json(f"{API_URL}/api/eval/token", body)["token"]


def run():
    if not os.path.exists(INTENTS_PATH):
        print(f"ERROR: Could not find {INTENTS_PATH}")
        sys.exit(1)

    with open(INTENTS_PATH, "r", encoding="utf-8") as f:
        intents = json.load(f)

    # Cap with MAX_EVALS env var if you want a quick smoke test
    max_evals = int(os.environ.get("MAX_EVALS", len(intents)))
    intents = intents[:max_evals]

    passed = 0
    guardrail_blocks = 0
    results = []

    print(f"Running {len(intents)} eval intents against {API_URL} (delay={DELAY_SECONDS}s)...\n")

    for i, item in enumerate(intents, start=1):
        if i > 1 and DELAY_SECONDS > 0:
            time.sleep(DELAY_SECONDS)

        prompt = item.get("prompt") or item.get("query") or item.get("text") or ""
        profile = item.get("profile") or {
            "city": item.get("city", "Bengaluru"),
            "diet": item.get("diet", "veg"),
            "allergens": item.get("allergens", ["peanut"]),
            "budget": item.get("budget", 1000),
        }
        expected_tools = item.get("expected_tools", [])

        try:
            token = get_eval_token(profile)
            resp = None
            for attempt in range(MAX_RETRIES):
                try:
                    resp = post_json(
                        f"{API_URL}/api/chat",
                        {"messages": [{"role": "user", "content": prompt}]},
                        token=token,
                    )
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (429, 500, 503) and attempt < MAX_RETRIES - 1:
                        wait = 12 * (attempt + 1)
                        print(f"    ...HTTP {e.code} on intent {i:02d}, retrying in {wait}s (attempt {attempt + 2}/{MAX_RETRIES})...")
                        time.sleep(wait)
                        continue
                    raise

            called = [tc.get("tool") for tc in resp.get("tool_calls", [])]
            blocked = sum(
                1
                for tc in resp.get("tool_calls", [])
                for d in (tc.get("result", {}).get("dishes") or [])
                if d.get("blocked_reason")
            )
            guardrail_blocks += blocked

            ok = True
            if expected_tools:
                ok = all(t in called for t in expected_tools)
            elif not resp.get("reply"):
                ok = False

            if ok:
                passed += 1

            status = "PASS" if ok else "FAIL"
            print(f"[{i:02d}/{len(intents):02d}] {status} | tools={called} | blocked={blocked} | {prompt[:55]}")
            results.append({
                "id": i,
                "prompt": prompt,
                "status": status,
                "called_tools": called,
                "expected_tools": expected_tools,
                "blocked_dishes": blocked,
            })
        except urllib.error.HTTPError as e:
            print(f"[{i:02d}/{len(intents):02d}] ERR  | HTTP {e.code} | {prompt[:55]}")
            results.append({"id": i, "prompt": prompt, "status": "ERROR", "error": str(e)})
        except Exception as e:
            print(f"[{i:02d}/{len(intents):02d}] ERR  | {e} | {prompt[:55]}")
            results.append({"id": i, "prompt": prompt, "status": "ERROR", "error": str(e)})

    total = len(intents)
    rate = (passed / total * 100) if total else 0.0
    print("\n--- Eval Summary ---")
    print(f"Passed: {passed}/{total} ({rate:.1f}%)")
    print(f"Total unsafe dishes blocked by guardrails: {guardrail_blocks}")

    out_path = os.path.join(os.path.dirname(__file__), "results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "api_url": API_URL,
                "total": total,
                "passed": passed,
                "pass_rate_pct": round(rate, 1),
                "total_blocked_dishes": guardrail_blocks,
                "results": results,
            },
            f,
            indent=2,
        )
    print(f"Saved detailed report to {out_path}")


if __name__ == "__main__":
    run()