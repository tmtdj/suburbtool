#!/usr/bin/env python3
"""Serve the dashboard locally so the Refresh button can re-pull rental listings.

Run from the repo root:

    python3 scripts/serve.py

Then open http://localhost:8000/. The dashboard still works when opened straight
off disk (file://) - it just falls back to whatever js/rentals.js last contained,
and the Refresh button tells you which command to run instead.
"""
import http.server
import ipaddress
from urllib.parse import parse_qs
import json
import os
import socketserver
import subprocess
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = int(os.environ.get("PORT", 8000))

_lock = threading.Lock()

sys.path.insert(0, os.path.join(ROOT, "scripts"))


def build_view_url(spec, base):
    """Turn a view spec into a dashboard URL. Mirrors dashboard.buildUrl() in
    js/agent_api.js - keep the two in step."""
    from urllib.parse import urlencode
    q = {}
    for key in ("city", "year", "minBeds", "select"):
        if spec.get(key):
            q[key] = spec[key]
    for key in ("layers", "compare"):
        if spec.get(key):
            q[key] = ",".join(spec[key])
    if spec.get("weights"):
        q["weights"] = ",".join(f"{k}:{v}" for k, v in spec["weights"].items())
    return base + ("?" + urlencode(q) if q else "")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_head(self):
        # The LAN launcher serves only the application, never scripts, credentials or caches.
        path = self.path.split("?")[0]
        if path not in {"/", "/index.html", "/home.css", "/js/basemap.js", "/js/poi_ev.js", "/js/poi_cycle.js",
                        "/js/rentals.js", "/js/poi_doctors.js", "/js/social_housing.js",
                        "/js/poi_family.js", "/js/home.js", "/js/local_dep.js", "/js/area_matches.js", "/js/eliminate.js", "/js/nzdep.js", "/js/agent_api.js", "/js/search.js"}:
            self.send_error(404)
            return
        return super().send_head()

    def do_GET(self):
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return super().do_GET()

        from urllib.parse import parse_qs
        q = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
        city = q.get("city", ["christchurch"])[0]
        try:
            import dashboard_data as dd
            if path == "/api/context":
                # Start here: layers, units, which direction is good, caveats.
                from agent_search import SCHEMA
                return self._json(200, dict(dd.context(),find_homes=SCHEMA))
            if path == "/api/suburbs":
                return self._json(200, {"city": city, "suburbs": dd.suburbs(city)})
            if path == "/api/ranges":
                return self._json(200, {"city": city, "ranges": dd.ranges(city)})
            if path == "/api/rentals":
                return self._json(200, dd.rentals(city, int(q.get("minBeds", [0])[0])))
            if path == "/api/pois":
                layer = q.get("layer", [""])[0]
                return self._json(200, {"city": city, "layer": layer,
                                        "pois": dd.pois(layer, city)})
        except Exception as e:
            return self._json(400, {"ok": False, "error": str(e)})
        return self._json(404, {"ok": False, "error": "no such endpoint",
                                "endpoints": ["/api/context", "/api/suburbs",
                                              "/api/ranges", "/api/rentals",
                                              "/api/pois", "/api/find_homes (POST)", "/api/refresh (POST)",
                                              "/api/show (POST)"]})

    def do_POST(self):
        path = self.path.split("?")[0]
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + self.headers.get("Host", ""):
            return self._json(403, {"error":"Use the dashboard directly"})
        if path == "/api/find_homes":
            from agent_search import find_homes
            try:
                size = int(self.headers.get("Content-Length",0))
                if not 0 < size <= 16384:
                    raise ValueError("Provide a JSON object up to 16 KiB")
                args = json.loads(self.rfile.read(size))
                if not isinstance(args,dict):
                    raise ValueError("A JSON object is required")
                return self._json(200,find_homes(**args))
            except (TypeError,ValueError) as error:
                return self._json(400,{"error":str(error)})
        if path == "/api/show":
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                return self._json(403, {"error":"Desktop only"})
            # Open the dashboard in a real browser, already configured.
            length = int(self.headers.get("Content-Length") or 0)
            try:
                spec = json.loads(self.rfile.read(length) or b"{}")
            except ValueError as e:
                return self._json(400, {"ok": False, "error": f"bad JSON: {e}"})
            url = build_view_url(spec, f"http://localhost:{PORT}/")
            webbrowser.open(url)
            return self._json(200, {"ok": True, "url": url})

        if path != "/api/refresh":
            return self._json(404, {"ok": False, "error": "not found"})

        if not _lock.acquire(blocking=False):
            return self._json(429, {"ok": False, "error": "A refresh is already running."})
        try:
            city = parse_qs(self.path.partition("?")[2]).get("city", ["christchurch"])[0]
            if city not in ("christchurch","wellington"):
                return self._json(400, {"ok":False,"error":"No agency feeds in this city"})
            p = subprocess.run([sys.executable, "scripts/fetch_agency_rentals.py", city],
                               cwd=ROOT, capture_output=True, text=True, timeout=600)
            if p.returncode != 0:
                return self._json(502, {"ok": False,
                                        "error": (p.stderr or p.stdout).strip()[-800:]})
            return self._json(200, {"ok": True, "log": p.stdout.strip()[-800:]})
        except subprocess.TimeoutExpired:
            return self._json(504, {"ok": False, "error": "Agency scrape timed out."})
        finally:
            _lock.release()

    def end_headers(self):
        # Generated data files change often; don't let the browser cache them.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        # Only log API calls. str() because log_error passes an HTTPStatus here,
        # not the request line - assuming a string crashed the request thread.
        if args and "/api/" in str(args[0]):
            super().log_message(fmt, *args)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    host = "127.0.0.1"
    if "--wifi" in sys.argv:
        host = subprocess.check_output(["ipconfig","getifaddr","en0"], text=True).strip()
        if not ipaddress.ip_address(host).is_private:
            sys.exit("Connect to a private Wi-Fi network.")
    url = f"http://{host}:{PORT}/"
    with Server((host, PORT), Handler) as httpd:
        print(f"Dashboard: {url}   (ctrl-c to stop)", flush=True)
        if "--no-open" not in sys.argv:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
