"""Opt-in HTTPS preview remote. No command can arm a physical output."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
from itertools import islice
import json
import secrets
import ssl
from threading import Lock, Thread
import time

ROLES = {
    "Viewer": frozenset(),
    "Operator": frozenset({"cue", "master", "intensity"}),
    "Operator + blackout": frozenset({"cue", "master", "intensity", "blackout"}),
}
PAGE = """<!doctype html><html lang="en"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pulse Lighting Pro Remote</title>
<style>
body{background:#090f17;color:#f1f6ff;font:1rem system-ui;max-width:38rem;margin:auto;padding:1.25rem}
button,input,select{box-sizing:border-box;font:inherit;padding:.65rem;margin:.2rem;max-width:100%}
fieldset{margin:1rem 0;min-inline-size:0} form{display:flex;gap:.25rem;align-items:center;flex-wrap:wrap}
form[hidden]{display:none} label{min-width:0} #pair input{width:min(17rem,70vw)}
@media(max-width:400px){body{padding:.75rem} fieldset{padding:.5rem} form{margin:.5rem 0}}
button{background:#294f51;color:white;border:1px solid #75dac9;border-radius:.3rem}
#blackout{background:#a22940}
</style>
<h1>Pulse Lighting Pro Remote</h1><p id="status" role="status">Enter the pairing code from the console.</p>
<form id="pair"><label>Pairing code <input name="code" autocomplete="off" required></label><button>Pair</button></form>
<fieldset id="controls" hidden><legend>Preview controls</legend>
<form id="cue"><label>Bank <input name="bank" type="number" min="1" max="9999" value="1" required></label>
<label>Executor <input name="slot" type="number" min="1" max="10" value="1" required></label><button>GO</button></form>
<form id="master"><label>Master <input name="value" type="number" min="0" max="100" value="100" required></label><button>Set</button></form>
<form id="intensity"><label>Fixture <input name="fixture" list="fixtures" maxlength="160" required></label>
<datalist id="fixtures"></datalist>
<label>Intensity <input name="value" type="number" min="0" max="255" value="128" required></label><button>Set</button></form>
<button id="blackout">Blackout</button></fieldset><script src="/remote.js" defer></script></html>"""
SCRIPT = """const store='pulse-preview-pairing';
let token=sessionStorage.getItem(store)||'';
const el=id=>document.getElementById(id), status=el('status');
function resetPairing(message){
 token='';sessionStorage.removeItem(store);el('pair').hidden=false;el('controls').hidden=true;
 status.textContent=message;
}
function showControls(actions){
 el('pair').hidden=true;el('controls').hidden=false;
 for(const action of ['cue','master','intensity','blackout'])el(action).hidden=!actions.includes(action);
}
async function request(path, body){
 const options={headers:{}};
 if(token) options.headers.Authorization='Bearer '+token;
 if(body){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(body)}
 const response=await fetch(path,options), data=await response.json();
 if(response.status===401&&token)resetPairing(data.error);
 if(!response.ok) throw Error(data.error);
 return data;
}
function form(id, callback){
 el(id).onsubmit=async event=>{event.preventDefault();try{await callback(Object.fromEntries(new FormData(event.target)))}catch(error){status.textContent=error.message}};
}
async function refresh(){
 if(!token)return;
 try{
  const data=await request('/api/status');
  showControls(data.actions);
  status.textContent=(data.blackout?'Preview blackout':'Preview active')+' · '+data.fixture_count+' fixtures';
  el('fixtures').replaceChildren(...data.fixtures.map(name=>{const item=document.createElement('option');item.value=name;return item}));
 }catch(error){status.textContent=error.message}
}
form('pair',async data=>{
 const result=await request('/api/pair',data);token=result.token;
 sessionStorage.setItem(store,token);el('pair').reset();showControls(result.actions);
 await refresh();
});
for(const action of ['cue','master','intensity'])form(action,async data=>{
 for(const key of ['bank','slot','value'])if(key in data)data[key]=Number(data[key]);
 if('slot' in data)data.slot--;
 await request('/api/action',{action,args:data});await refresh();
});
el('blackout').onclick=async()=>{try{await request('/api/action',{action:'blackout',args:{}});await refresh()}catch(error){status.textContent=error.message}};
setInterval(refresh,2000);
refresh();
"""


class RemoteState:
    def __init__(self, queue, clock=time.monotonic):
        self.queue = queue
        self.clock = clock
        self.lock = Lock()
        self._invite = None
        self._sessions = {}
        self._state = {"blackout": True, "fixtures": [], "fixture_count": 0}

    def invite(self, role):
        actions = ROLES[role]
        secret = secrets.token_urlsafe(16)
        with self.lock:
            self._invite = (secret, self.clock() + 120, actions)
        return secret

    def pair(self, code):
        if not isinstance(code, str) or not code.isascii() or len(code) > 64:
            return None
        with self.lock:
            if self._invite is None:
                return None
            secret, expiry, actions = self._invite
            now = self.clock()
            if now >= expiry or not secrets.compare_digest(secret, code):
                return None
            self._invite = None
            self._sessions = {token: value for token, value in self._sessions.items() if value[0] > now}
            if len(self._sessions) >= 16:
                del self._sessions[next(iter(self._sessions))]
            token = secrets.token_urlsafe(32)
            self._sessions[token] = (now + 3600, actions)
            return token, sorted(actions)

    def permissions(self, header):
        with self.lock:
            return self._permissions(header)

    def _permissions(self, header):
        session = self._sessions.get(header.removeprefix("Bearer ")) if header.startswith("Bearer ") else None
        return session[1] if session and session[0] > self.clock() else None

    def submit(self, header, action, args):
        with self.lock:
            allowed = self._permissions(header)
            if allowed is None:
                raise PermissionError("Pair with the console.")
            if not isinstance(action, str) or action not in allowed:
                raise PermissionError("This role cannot perform that action.")
            return self.queue.submit(action, **args)

    def active_count(self):
        with self.lock:
            now=self.clock()
            return sum(expiry>now for expiry,_ in self._sessions.values())

    def update(self, blackout, fixtures):
        with self.lock:
            self._state = {"blackout": blackout, "fixtures": list(islice(fixtures,128)),
                           "fixture_count": len(fixtures)}

    def snapshot(self):
        with self.lock:
            return self._state

    def revoke(self):
        with self.lock:
            self._sessions.clear()
            self._invite = None


class _TlsServer(HTTPServer):
    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(1.5)
        try:
            return self.context.wrap_socket(conn, server_side=True), address
        except OSError:
            conn.close()
            raise


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _respond(self, status, payload, content_type="application/json"):
        data = json.dumps(payload).encode() if content_type == "application/json" else payload.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        state = self.server.state
        if self.path == "/":
            self._respond(200, PAGE, "text/html")
        elif self.path == "/remote.js":
            self._respond(200, SCRIPT, "text/javascript")
        elif self.path == "/api/status":
            permissions=state.permissions(self.headers.get("Authorization", ""))
            if permissions is None:
                self._respond(401, {"error": "Pair with the console."})
            else:
                self._respond(200, {**state.snapshot(), "actions": sorted(permissions)})
        else:
            self._respond(404, {"error": "Unknown endpoint."})

    def do_POST(self):
        if self.path not in ("/api/pair", "/api/action"):
            self._respond(404, {"error": "Unknown endpoint."})
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 1024:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError
        except (OSError, ValueError):
            self._respond(400, {"error": "Invalid request."})
            return
        state = self.server.state
        if self.path == "/api/pair":
            paired = state.pair(body.get("code"))
            if not paired:
                self._respond(401, {"error": "Invalid or expired pairing code."})
            else:
                self._respond(200, {"token": paired[0], "actions": paired[1]})
            return
        allowed = state.permissions(self.headers.get("Authorization", ""))
        action = body.get("action")
        if allowed is None:
            self._respond(401, {"error": "Pair with the console."})
            return
        try:
            if not state.submit(self.headers.get("Authorization", ""), action, body.get("args", {})):
                self._respond(503, {"error": "Preview command queue is busy."})
                return
        except PermissionError as exc:
            self._respond(403, {"error": str(exc)})
            return
        except (ValueError, TypeError):
            self._respond(400, {"error": "Invalid control value."})
            return
        self._respond(202, {"queued": True})


class PreviewRemote:
    def __init__(self, queue):
        self.state = RemoteState(queue)
        self.server = self.worker = None
        from preview_websocket import PreviewWebSocket
        self.websocket = PreviewWebSocket(self.state)

    def start_websocket(self, port):
        if self.server is None:
            raise RuntimeError("Start HTTPS preview first")
        return self.websocket.start(port,self.server.context)

    def start(self, host, port, certificate, key):
        if self.server is not None:
            raise RuntimeError("Stop the remote before changing its listener")
        ip = ipaddress.IPv4Address(host)
        private = any(ip in ipaddress.IPv4Network(network) for network in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
        if not (ip.is_loopback or private):
            raise ValueError("Choose a loopback or private LAN address")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate, key)
        server = _TlsServer((str(ip), port), _Handler)
        server.context, server.state = context, self.state
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
        try:
            worker.start()
        except Exception:
            server.server_close()
            raise
        self.server, self.worker = server, worker
        return server.server_address

    def stop(self):
        self.state.revoke()
        self.websocket.stop()
        server, self.server = self.server, None
        if server is not None:
            server.shutdown()
            server.server_close()
            self.worker.join()
            self.worker = None
