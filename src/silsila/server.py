"""HTTP API + Arabic RTL operations console (stdlib only, self-hosted).

Endpoints (Bearer API key, role-checked):
  GET  /health                 GET  /stats            GET /console
  POST /beneficiaries          GET  /beneficiaries
  POST /dedupe                 GET  /review           POST /review/{id}
  POST /distributions          GET  /ledger/verify
  POST /privacy/encode         POST /privacy/match    (CLK, no raw names)
  GET  /metrics                (Prometheus text)
"""
from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .linkage import Record
from .privacy import dice, encode, from_b64, to_b64
from .store import Store

CONSOLE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>سلسلة — وحدة مراجعة المستفيدين</title>
<style>body{font-family:system-ui;background:#faf7f0;color:#222;margin:2rem}
.card{background:#fff;border:1px solid #e3d9c6;border-radius:12px;padding:1rem 1.2rem;margin:1rem 0}
.badge{background:#8a6d2f;color:#fff;border-radius:8px;padding:.1rem .6rem}
.warn{background:#fdecec;border-color:#e5b4b4}.ok{background:#ecf7ec}
button{background:#8a6d2f;color:#fff;border:0;border-radius:8px;padding:.4rem 1rem;cursor:pointer}
input{padding:.4rem;border:1px solid #ccc;border-radius:8px;width:26rem;max-width:90%}
small{color:#666}</style></head><body>
<h1>سلسلة <small>Silsila Aid — منع تكرار المستفيدين دون كشف الأسماء</small></h1>
<p>لا يُحرم أي مستفيد تلقائيًا: كل تطابق محتمل يمر بمراجعة بشرية موثقة.</p>
<input id="key" placeholder="مفتاح API" type="password">
<button onclick="load()">تحميل قائمة المراجعة</button>
<div id="stats" class="card">—</div><div id="queue"></div>
<script>
async function api(p,m='GET',b){const r=await fetch(p,{method:m,
 headers:{'Authorization':'Bearer '+document.getElementById('key').value,
 'Content-Type':'application/json'},body:b?JSON.stringify(b):undefined});
 return r.json()}
async function load(){const s=await api('/stats');
 document.getElementById('stats').textContent=JSON.stringify(s);
 const q=await api('/review');
 document.getElementById('queue').innerHTML=q.map(r=>
  `<div class="card ${r.sibling?'warn':''}"><span class="badge">${(r.probability*100).toFixed(1)}%</span>
   ${r.left_name} ↔ ${r.right_name} ${r.sibling?'<b>نمط إخوة محتمل — لا تدمج</b>':''}
   <br><small>${r.evidence}</small><br>
   <button onclick="decide(${r.id},'confirmed_duplicate')">تكرار مؤكد</button>
   <button onclick="decide(${r.id},'confirmed_distinct')">شخصان مختلفان</button>
   <button onclick="decide(${r.id},'needs_visit')">زيارة ميدانية</button></div>`).join('')||'<div class="card ok">القائمة فارغة</div>'}
async function decide(id,d){await api('/review/'+id,'POST',{decision:d});load()}
</script></body></html>"""

def _amount(value):
    if isinstance(value, bool):
        raise ValueError("amount must be a positive finite number")
    return float(value)


ROLES = {"admin": 4, "reviewer": 3, "registrar": 2, "readonly": 1}


def make_handler(store: Store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep console clean; audit table logs
            pass

        def _send(self, code: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (
                json.dumps(body, ensure_ascii=False).encode()
                if ctype == "application/json" else str(body).encode())
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers(); self.wfile.write(data)

        def _auth(self, min_role: str) -> dict | None:
            key = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
            who = store.authenticate(key.strip())
            if not who or ROLES[who["role"]] < ROLES[min_role]:
                self._send(401, {"error": "unauthorised or insufficient role"})
                return None
            return who

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/health":
                return self._send(200, {"status": "ok", "time": time.time()})
            if path == "/console":
                return self._send(200, CONSOLE, "text/html")
            if path == "/metrics":
                s = store.stats()
                text = "".join(f"silsila_{k} {int(v)}\n" for k, v in s.items()
                               if isinstance(v, (int, bool)))
                return self._send(200, text, "text/plain")
            if not self._auth("readonly"):
                return
            if path == "/stats":
                return self._send(200, store.stats())
            if path == "/beneficiaries":
                return self._send(200, store.beneficiaries())
            if path == "/review":
                return self._send(200, store.review_queue())
            if path == "/ledger/verify":
                return self._send(200, {"valid": store.verify_ledger()})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._body()
            except (ValueError, UnicodeDecodeError):
                return self._send(400, {"error": "body must be valid JSON"})
            if not isinstance(body, dict):
                return self._send(400, {"error": "body must be a JSON object"})
            try:
                return self._post(path, body)
            except KeyError as exc:
                return self._send(400, {"error": f"missing field {exc}"})
            except (ValueError, TypeError) as exc:
                return self._send(400, {"error": str(exc)})

        def _post(self, path, body):
            if path == "/beneficiaries":
                who = self._auth("registrar")
                if not who: return
                bid = store.add_beneficiary(
                    who["org_id"], body["external_id"], body["name"],
                    body.get("birth_year"), body.get("sex"),
                    body.get("district"), body.get("phone_hash"),
                    body.get("household_id"))
                return self._send(201, {"id": bid})
            if path == "/dedupe":
                if not self._auth("reviewer"): return
                job = store.enqueue("dedupe", {})
                return self._send(202, {"job": job,
                                        "result": store.run_next_job()})
            if path.startswith("/review/"):
                who = self._auth("reviewer")
                if not who: return
                store.decide_review(int(path.split("/")[-1]),
                                    body["decision"], f"org{who['org_id']}")
                return self._send(200, {"ok": True})
            if path == "/distributions":
                who = self._auth("registrar")
                if not who: return
                return self._send(201, store.record_distribution(
                    body["beneficiary_id"], who["org_id"], body["aid_type"],
                    _amount(body["amount"]), body.get("currency", "YER"),
                    body["period"], body.get("review_id")))
            if path == "/privacy/encode":
                if not self._auth("registrar"): return
                secret = body["shared_secret"].encode()
                rec = Record(body["name"], body.get("birth_year"))
                return self._send(200, {"clk": to_b64(encode(rec, secret))})
            if path == "/privacy/match":
                if not self._auth("reviewer"): return
                score = dice(from_b64(body["left_clk"]),
                             from_b64(body["right_clk"]))
                return self._send(200, {"dice": round(score, 4),
                                        "note": "flag for human review; "
                                                "never auto-deny"})
            return self._send(404, {"error": "not found"})

    return Handler


def serve(db_path: str = "silsila.db", host: str = "127.0.0.1",
          port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(Store(db_path)))
    print(f"Silsila Aid on http://{host}:{port}/console")
    server.serve_forever()
