"""Throwaway probe: run queries through Exa's free keyless MCP search and log raw text.

Usage: python3 exa_search_probe.py <cases.json> <out.jsonl>   (cases: [{"id", "q"}])
"""
import json, pathlib, sys, time, urllib.request

def call(i, q):
    body = {"jsonrpc": "2.0", "id": i, "method": "tools/call",
            "params": {"name": "web_search_exa", "arguments": {"query": q, "numResults": 10}}}
    req = urllib.request.Request("https://mcp.exa.ai/mcp", data=json.dumps(body).encode(), headers={
        "content-type": "application/json", "accept": "application/json, text/event-stream", "user-agent": "probe/1.0"})
    start = time.monotonic()
    try:
        raw = urllib.request.urlopen(req, timeout=60).read().decode()
        data = next((l[5:] for l in raw.splitlines() if l.startswith("data:")), raw)
        result = json.loads(data).get("result", {})
        text, error = "".join(c.get("text", "") for c in result.get("content", [])), result.get("isError")
    except Exception as exc:
        text, error = "", f"{type(exc).__name__}: {exc}"
    return {"text": text, "error": error, "seconds": round(time.monotonic() - start, 2)}

out = []
for n, case in enumerate(json.loads(pathlib.Path(sys.argv[1]).read_text())):
    row = {"id": case["id"], "q": case["q"], **call(n + 1, case["q"])}
    out.append(row); print(row["id"], row["seconds"], len(row["text"]), row["error"] or "")
    time.sleep(1.2)
pathlib.Path(sys.argv[2]).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
