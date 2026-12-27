"""Call one tool on the MCP for Unity HTTP server (initialize, initialized, tools/call) and print its text result."""
import argparse
import json
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8080/mcp"


def post(body, sid, timeout):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        headers["Mcp-Session-Id"] = sid
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        new_sid = r.headers.get("Mcp-Session-Id") or sid
        ctype = r.headers.get("Content-Type", "")
        raw = r.read().decode("utf-8", "replace")
    if not raw.strip():
        return new_sid, None
    if "text/event-stream" in ctype:
        msgs = [json.loads(line[5:].strip()) for line in raw.splitlines() if line.startswith("data:") and line[5:].strip()]
        msgs = [m for m in msgs if "id" in m]
        return new_sid, msgs[-1] if msgs else None
    return new_sid, json.loads(raw)


def run(a):
    sid, init = post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "vf-research", "version": "1"}}}, None, a.timeout)
    if init is not None and "error" in init:
        return "ERROR initialize " + json.dumps(init["error"])
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid, a.timeout)
    if a.tool == "list":
        _, res = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid, a.timeout)
        if res is None or "result" not in res:
            return "ERROR tools/list " + json.dumps(res)
        print("\n".join(t["name"] for t in res["result"]["tools"]))
        return 0
    args = json.loads(a.args)
    if a.code_file:
        with open(a.code_file, encoding="utf-8") as fh:
            args = {"action": "execute", "code": fh.read(), **args}
    _, res = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": a.tool, "arguments": args}}, sid, a.timeout)
    if res is None:
        return "no response"
    if "error" in res:
        return "ERROR " + json.dumps(res["error"])
    failed = bool(res["result"].get("isError"))
    for item in res["result"].get("content", []):
        if item.get("type") != "text":
            continue
        text = item["text"]
        try:
            obj = json.loads(text)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            if obj.get("success") is False:
                failed = True
            data = obj.get("data") or {}
            if isinstance(data, dict) and "result" in data:
                print(data["result"] if isinstance(data["result"], str) else json.dumps(data["result"], indent=1))
                if obj.get("success") is False:
                    print("success=false " + str(obj.get("message")))
                continue
        print(text)
    return 1 if failed else 0


def main():
    global URL
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tool", help="tool name, or 'list' for tools/list")
    ap.add_argument("--args", default="{}", help="JSON arguments")
    ap.add_argument("--code-file", default="", help="execute_code: read the C# body from this file")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--url", default=URL, help="MCP endpoint (default %(default)s)")
    a = ap.parse_args()
    URL = a.url
    try:
        return run(a)
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        return f"MCP for Unity not reachable at {URL}: {getattr(e, 'reason', e)}. Is Unity open with the MCP for Unity server running?"


if __name__ == "__main__":
    sys.exit(main())
