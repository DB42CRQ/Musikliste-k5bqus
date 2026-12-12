#!/usr/bin/env python3
"""Lokaler Test-Webserver, der OneDrive nachbildet (Konzept 9.1 und 13).
Das Verhalten wird über die Datei mock_config.json gesteuert (bei jeder Anfrage neu gelesen):
 {"v1": "pdf|login|404|500|redirect|redirect_loop|html", "v2": ..., "v3": ...,
  "folder": null | [{"name":..., "file":..., "modified":...}], "pdf": "pfad", "files_dir": "..."}
Endpunkte:
  /s/<token>?download=1                 V1 Freigabelink
  /v1.0/shares/u!<id>/root/content      V2 privat
  /v1.0/shares/u!<id>/root/children     Ordner-Listing privat
  /_api/v2.0/shares/u!<id>/driveitem/content   V3 SharePoint
  /dl/<name>                            Download-Adresse aus dem Listing
Aufruf: python tests/mock_onedrive.py <port> <config.json>"""
import json, os, sys, base64
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit

PORT, CFG = int(sys.argv[1]), sys.argv[2]
LOGIN = b"<!DOCTYPE html><html><head><title>Anmelden</title></head><body>Sign in - login.live.com</body></html>"
HITS = []

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body=b"", ctype="text/plain", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def behave(self, mode, cfg):
        if mode == "pdf":
            return self.send(200, open(cfg["pdf"], "rb").read(), "application/pdf",
                             {"Last-Modified": "Thu, 23 Oct 2025 10:00:00 GMT"})
        if mode == "login":
            return self.send(200, LOGIN, "text/html; charset=utf-8")
        if mode == "html":
            return self.send(200, b"<html><body>Vorschau</body></html>", "text/html")
        if mode == "small":
            return self.send(200, b"%PDF-1.4 zu klein", "application/pdf")
        if mode == "redirect":   # Kette aus 3 Weiterleitungen, am Ende PDF
            return self.send(302, b"", headers={"Location": "/r/1"})
        if mode == "redirect_loop":
            return self.send(302, b"", headers={"Location": "/loop"})
        if mode == "json_error":
            return self.send(401, json.dumps({"error": {"code": "unauthenticated", "message": "Must be authenticated"}}).encode(), "application/json")
        if mode == "truncated":
            b = open(cfg["pdf"], "rb").read()
            return self.send(200, b[: len(b) // 2], "application/pdf")
        return self.send(int(mode) if str(mode).isdigit() else 500, b"Fehler", "text/plain")

    def do_GET(self):
        cfg = json.load(open(CFG))
        p = urlsplit(self.path)
        path = p.path
        HITS.append(path)
        with open(CFG + ".hits", "a") as f:
            f.write(path + ("?" + p.query if p.query else "") + "\n")
        if path.startswith("/r/"):
            n = int(path[3:])
            if n < 3:
                return self.send(302, b"", headers={"Location": f"/r/{n + 1}"})
            return self.behave("pdf", cfg)
        if path == "/loop":
            return self.send(302, b"", headers={"Location": "/loop"})
        if path.startswith("/s/"):
            return self.behave(cfg.get("v1", "404"), cfg)
        if path.endswith("/root/children") or path.endswith("/driveitem/children"):
            if not cfg.get("folder"):
                return self.send(400, json.dumps({"error": {"code": "invalidRequest", "message": "Item is not a folder"}}).encode(), "application/json")
            items = []
            for it in cfg["folder"]:
                items.append({"name": it["name"], "size": os.path.getsize(it["file"]), "id": "ID" + it["name"],
                              "lastModifiedDateTime": it["modified"], "file": {},
                              "parentReference": {"driveId": "abc123"},
                              "@content.downloadUrl": f"http://127.0.0.1:{PORT}/dl/{it['name']}"})
            return self.send(200, json.dumps({"value": items}).encode(), "application/json")
        if path.startswith("/dl/"):
            name = path[4:]
            for it in cfg.get("folder") or []:
                if it["name"] == name:
                    return self.send(200, open(it["file"], "rb").read(), "application/octet-stream")
            return self.send(404)
        if path.startswith("/v1.0/shares/") and path.endswith("/root/content"):
            return self.behave(cfg.get("v2", "404"), cfg)
        if path.startswith("/_api/v2.0/shares/") and path.endswith("/driveitem/content"):
            return self.behave(cfg.get("v3", "404"), cfg)
        return self.send(404)

ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
