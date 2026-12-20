"""Throwaway probe: one streamed Exa Agent run and one Exa search, to see the real response and event shapes.

Usage: python3 exa_api_probe.py <out_dir>    Reads EXA_API_KEY from the project .env. Never prints it.
"""
import json
import pathlib
import sys
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[2]
KEY = next(l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text().splitlines() if l.startswith("EXA_API_KEY="))
H = {"x-api-key": KEY, "content-type": "application/json"}
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

# 1. Agent run, streamed
body = {"query": "Who is the CTO of Stripe?", "effort": "minimal",
        "outputSchema": {"type": "object", "properties": {"name": {"type": ["string", "null"]}}, "required": ["name"]}}
events, start = [], time.monotonic()
with httpx.stream("POST", "https://api.exa.ai/agent/runs", headers={**H, "accept": "text/event-stream"}, json=body, timeout=300) as r:
    print("agent HTTP", r.status_code)
    current = {}
    for line in r.iter_lines():
        if line.startswith("event:"):
            current["event"] = line[6:].strip()
        elif line.startswith("data:"):
            current["data"] = json.loads(line[5:])
            current["t"] = round(time.monotonic() - start, 2)
            events.append(current)
            current = {}
print("agent seconds", round(time.monotonic() - start, 2), "events", len(events))
for e in events:
    d = e.get("data", {})
    print(f"  {e['t']:>6}s {e.get('event')}: {json.dumps(d)[:260]}")
(out / "agent_stream.json").write_text(json.dumps(events, indent=1))
run_id = next((e["data"].get("id") for e in events if isinstance(e.get("data"), dict) and e["data"].get("id")), None)

# 2. Stored events for the same run
if run_id:
    stored = httpx.get(f"https://api.exa.ai/agent/runs/{run_id}/events", headers=H, params={"limit": 100}, timeout=60).json()
    (out / "agent_events_stored.json").write_text(json.dumps(stored, indent=1))
    print("stored events:", [e.get("event") for e in stored.get("data", [])])

# 3. Search, lite with highlights
start = time.monotonic()
s = httpx.post("https://api.exa.ai/search", headers=H, timeout=60,
               json={"query": "Who is the CTO of Stripe", "type": "lite", "numResults": 10, "contents": {"highlights": True}})
print("search HTTP", s.status_code, "seconds", round(time.monotonic() - start, 2))
sj = s.json()
(out / "search_lite.json").write_text(json.dumps(sj, indent=1))
print("search keys", list(sj), "| cost", sj.get("costDollars"))
for res in sj.get("results", [])[:3]:
    print("  ", res.get("publishedDate"), res.get("url", "")[:70], "| highlights", len(res.get("highlights") or []), "| keys", list(res)[:10])
