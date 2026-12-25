#!/usr/bin/env python3
"""MCP server exposing the suburb dashboard to any MCP-capable agent.

Register it with Claude Code from the repo root:

    claude mcp add suburbtool -- python3 scripts/mcp_server.py

Speaks MCP over stdio as plain JSON-RPC, so it needs no third-party packages.
Data comes from scripts/dashboard_data.py, which reads index.html directly -
there is no separate copy to fall out of date.

show_on_map opens a real browser at a URL that configures the dashboard, so an
agent can answer a question *and* show its work.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dashboard_data as dd  # noqa: E402

from agent_search import SCHEMA, find_homes

ROOT = dd.ROOT
PROTOCOL = "2024-11-05"
CITY = {"type": "string", "enum": list(dd.CITY_CONSTS), "default": "christchurch"}


def _server_url():
    """The local dashboard server, if it is running."""
    for port in (8000, 8080):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/", timeout=1.5)
            return f"http://localhost:{port}/"
        except (urllib.error.URLError, OSError):
            continue
    return None


def _rank(city, layer, n):
    rows = dd.suburbs(city)
    if layer == "livability":
        raise ValueError("livability depends on the UI weight sliders; rank a "
                         "specific metric, or use show_on_map to see it")
    meta = dd.LAYERS.get(layer)
    if not meta:
        raise ValueError(f"unknown layer {layer!r}; expected one of {list(dd.LAYERS)}")
    f = meta["field"]
    ordered = sorted((r for r in rows if isinstance(r.get(f), (int, float))),
                     key=lambda r: r[f])
    fmt = lambda r: {"name": r["name"], "value": r[f]}  # noqa: E731
    best = ordered[:n] if meta["lower_is_better"] else ordered[::-1][:n]
    worst = ordered[::-1][:n] if meta["lower_is_better"] else ordered[:n]
    return {"layer": layer, "label": meta["label"], "unit": meta["unit"],
            "lower_is_better": meta["lower_is_better"],
            "best": [fmt(r) for r in best], "worst": [fmt(r) for r in worst]}


def _query(city, filters, sort, limit):
    rows = dd.suburbs(city)
    for key, cond in (filters or {}).items():
        meta = dd.LAYERS.get(key)
        if not meta:
            raise ValueError(f"unknown filter {key!r}; expected one of {list(dd.LAYERS)}")
        f = meta["field"]
        if cond.get("min") is not None:
            rows = [r for r in rows if r.get(f) is not None and r[f] >= cond["min"]]
        if cond.get("max") is not None:
            rows = [r for r in rows if r.get(f) is not None and r[f] <= cond["max"]]
    if sort:
        meta = dd.LAYERS.get(sort)
        if not meta:
            raise ValueError(f"unknown sort {sort!r}")
        rows = sorted(rows, key=lambda r: r[meta["field"]],
                      reverse=not meta["lower_is_better"])
    return {"city": city, "matched": len(rows), "suburbs": rows[:limit]}


def _show(spec):
    base = _server_url()
    started = False
    if not base:
        # No server yet - start one so URL state and the rentals layer work.
        subprocess.Popen([sys.executable, "scripts/serve.py"], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import time
        for _ in range(20):
            time.sleep(0.5)
            base = _server_url()
            if base:
                started = True
                break
        if not base:
            return {"ok": False, "error": "could not start scripts/serve.py"}

    from urllib.parse import urlencode
    q = {}
    for key in ("city", "year", "select"):
        if spec.get(key):
            q[key] = spec[key]
    if spec.get("min_beds"):
        q["minBeds"] = spec["min_beds"]
    for src, dst in (("layers", "layers"), ("compare", "compare")):
        if spec.get(src):
            q[dst] = ",".join(spec[src])
    if spec.get("weights"):
        if not spec.get("layers"):
            q["layers"] = ",".join(spec["weights"])
        q["weights"] = ",".join(f"{k}:{v}" for k, v in spec["weights"].items())
    url = base + ("?" + urlencode(q) if q else "")
    webbrowser.open(url)
    return {"ok": True, "url": url, "started_server": started,
            "note": "Opened in the default browser with these layers applied."}


TOOLS = [
    {"name": "get_context",
     "description": "Read this first. Layer names, units, which direction counts "
                    "as good, data sources, and the caveats that change how the "
                    "numbers should be read.",
     "inputSchema": {"type": "object", "properties": {}}},

    {"name":"find_homes",
     "description":"Combine weighted suburb criteria with a shortlist, beds, baths, weekly budget, catalogue and family place proximity. Returns ranked suburbs, full counts, sample listings and map links. Reads local data. Call get_context first.",
     "inputSchema":SCHEMA},
    {"name": "list_suburbs",
     "description": "Every suburb record for a city, with all metrics. Geometry excluded.",
     "inputSchema": {"type": "object", "properties": {"city": CITY}}},

    {"name": "get_suburb",
     "description": "One suburb's full metrics by name.",
     "inputSchema": {"type": "object",
                     "properties": {"city": CITY, "name": {"type": "string"}},
                     "required": ["name"]}},

    {"name": "rank_suburbs",
     "description": "Best and worst suburbs on one metric. Direction is handled "
                    "for you, so 'best' on deprivation means least deprived.",
     "inputSchema": {"type": "object",
                     "properties": {"city": CITY,
                                    "layer": {"type": "string", "enum": list(dd.LAYERS)},
                                    "n": {"type": "integer", "default": 10}},
                     "required": ["layer"]}},

    {"name": "query_suburbs",
     "description": "Filter suburbs by metric thresholds and sort. Example: "
                    "filters {'school': {'min': 8}, 'price': {'max': 6000}}.",
     "inputSchema": {"type": "object", "properties": {
         "city": CITY,
         "filters": {"type": "object",
                     "description": "layer name -> {min, max}",
                     "additionalProperties": {"type": "object", "properties": {
                         "min": {"type": "number"}, "max": {"type": "number"}}}},
         "sort": {"type": "string", "enum": list(dd.LAYERS)},
         "limit": {"type": "integer", "default": 25}}}},

    {"name": "get_rentals",
     "description": "Current rental listings scraped from letting agencies: rent "
                    "per week, bedrooms, coordinates, photo and a link to the agency.",
     "inputSchema": {"type": "object", "properties": {
         "city": CITY, "min_beds": {"type": "integer", "default": 0}}}},

    {"name": "get_pois",
     "description": "Points of interest for a layer (montessori, hospitals, "
                    "supermarkets, gyms, churches, mosques).",
     "inputSchema": {"type": "object", "properties": {
         "city": CITY,
         "layer": {"type": "string", "enum": list(dd.POI_LAYERS)}},
         "required": ["layer"]}},

    {"name": "show_on_map",
     "description": "Open the dashboard in a browser already configured with "
                    "these layers, filters and selection. Starts the local server "
                    "if it is not running. Use this to show a human the answer.",
     "inputSchema": {"type": "object", "properties": {
         "city": CITY,
         "layers": {"type": "array", "items": {"type": "string"},
                    "description": "Choropleth and POI layers, e.g. "
                                   "['school','rentals','montessori']"},
         "select": {"type": "string", "description": "Suburb to open the detail panel on"},
         "compare": {"type": "array", "items": {"type": "string"},
                     "description": "Up to 5 suburbs for the radar chart"},
         "min_beds": {"type": "integer", "description": "Rental bedroom minimum"},
         "year": {"type": "integer", "enum": dd.YEAR_STOPS},
         "weights": {"type": "object",
                     "description": "Livability weights 0-10, e.g. {'school': 10}",
                     "additionalProperties": {"type": "number"}}}}},
]

HANDLERS = {
    "find_homes": lambda a: find_homes(**a),
    "get_context": lambda a: dict(dd.context(),find_homes=SCHEMA),
    "list_suburbs": lambda a: {"city": a.get("city", "christchurch"),
                               "suburbs": dd.suburbs(a.get("city", "christchurch"))},
    "get_suburb": lambda a: next(
        (r for r in dd.suburbs(a.get("city", "christchurch"))
         if r["name"].lower() == a["name"].lower()),
        {"error": f"no suburb named {a.get('name')!r}"}),
    "rank_suburbs": lambda a: _rank(a.get("city", "christchurch"), a["layer"],
                                    a.get("n", 10)),
    "query_suburbs": lambda a: _query(a.get("city", "christchurch"),
                                      a.get("filters"), a.get("sort"),
                                      a.get("limit", 25)),
    "get_rentals": lambda a: dd.rentals(a.get("city", "christchurch"),
                                        a.get("min_beds", 0)),
    "get_pois": lambda a: {"layer": a["layer"],
                           "pois": dd.pois(a["layer"], a.get("city", "christchurch"))},
    "show_on_map": _show,
}


def respond(msg_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method, msg_id = msg.get("method"), msg.get("id")

        if method == "initialize":
            respond(msg_id, {"protocolVersion": PROTOCOL,
                             "capabilities": {"tools": {}},
                             "serverInfo": {"name": "suburbtool", "version": "1.1.0"}})
        elif method == "tools/list":
            respond(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            fn = HANDLERS.get(name)
            if not fn:
                respond(msg_id, error={"code": -32601, "message": f"no tool {name!r}"})
                continue
            try:
                result = fn(args)
                respond(msg_id, {"content": [{"type": "text",
                                              "text": json.dumps(result, indent=1)}]})
            except Exception as e:
                respond(msg_id, {"content": [{"type": "text",
                                              "text": f"error: {e}"}],
                                 "isError": True})
        elif msg_id is not None:
            respond(msg_id, error={"code": -32601, "message": f"unknown method {method!r}"})
        # notifications (no id) need no reply


if __name__ == "__main__":
    main()
