"""Small SDK client for charity MIS integrations (stdlib urllib)."""
from __future__ import annotations
import json, urllib.request

class SilsilaClient:
    def __init__(self, base_url: str, api_key: str):
        self.base = base_url.rstrip("/"); self.key = api_key
    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    def add_beneficiary(self, **kw): return self._call("POST", "/beneficiaries", kw)
    def dedupe(self): return self._call("POST", "/dedupe", {})
    def review_queue(self): return self._call("GET", "/review")
    def decide(self, review_id, decision):
        return self._call("POST", f"/review/{review_id}", {"decision": decision})
    def record_distribution(self, **kw):
        return self._call("POST", "/distributions", kw)
    def stats(self): return self._call("GET", "/stats")
