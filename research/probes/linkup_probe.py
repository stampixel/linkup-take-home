"""Throwaway probe: send queries to Linkup /search or /fetch and log raw results.

Usage: python3 linkup_probe.py <cases.json> <out.jsonl>
Each case: {"id": "...", "q": "...", "depth": "standard", ...extra /search params}
        or {"id": "...", "fetch": "https://...", ...extra /fetch params}
Reads LINKUP_API_KEY from the project .env. Never prints it.
"""
import concurrent.futures as cf
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
KEY = next(
    line.split("=", 1)[1].strip()
    for line in (ROOT / ".env").read_text().splitlines()
    if line.startswith("LINKUP_API_KEY=")
)
PRICE = {"flash": 0.005, "fast": 0.005, "standard": 0.005, "deep": 0.05}


def post(path, body):
    request = urllib.request.Request(
        f"https://api.linkup.so/v1/{path}",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "User-Agent": "probe/1.0"},
    )
    start = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload, error = json.loads(response.read()), None
    except urllib.error.HTTPError as exc:
        payload, error = None, f"{exc.code}: {exc.read().decode()[:400]}"
    except Exception as exc:  # noqa: BLE001 - a probe should log any failure and move on
        payload, error = None, f"{type(exc).__name__}: {exc}"
    return payload, error, round(time.monotonic() - start, 2)


def run(case):
    case = dict(case)
    case_id = case.pop("id")
    if "fetch" in case:
        body = {"url": case.pop("fetch"), **case}
        payload, error, seconds = post("fetch", body)
        cost = None
    else:
        body = {"depth": "standard", "outputType": "searchResults", "maxResults": 10, **case}
        payload, error, seconds = post("search", body)
        structured = body["outputType"] != "searchResults"
        cost = PRICE[body["depth"]] + (0.005 if body["depth"] == "deep" else 0.001) * structured
    return {"id": case_id, "request": body, "seconds": seconds, "list_price": cost, "error": error, "response": payload}


if __name__ == "__main__":
    cases = json.loads(pathlib.Path(sys.argv[1]).read_text())
    with cf.ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(run, cases))
    pathlib.Path(sys.argv[2]).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    for r in rows:
        results = (r["response"] or {}).get("results", []) if isinstance(r["response"], dict) else []
        size = sum(len(x.get("content") or "") for x in results)
        print(f"{r['id']:<28} {r['seconds']:>6}s  results={len(results):<3} chars={size:<7} {r['error'] or ''}")
    print("list price $", round(sum(r["list_price"] or 0 for r in rows if not r["error"]), 3))
