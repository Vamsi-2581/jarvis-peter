#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JARVIS DESKTOP CORE v2  — universal hub for the 3-device ecosystem.

Topology:  DESKTOP CORE  <--  PHONE (hub)  <--  WATCH (relayed by phone)
Features:
  * Versioned UNIVERSAL CONFIG (single source of truth) -> all devices poll,
    show "UPDATE AVAILABLE", click to apply -> change appears everywhere.
  * Device mesh with kind (desktop/phone/watch) + parent (watch.parent = phone id).
  * Phone relays watch telemetry -> core stores watch as child device.
  * Low-battery detection -> event + notification broadcast to all devices.
  * Command router (local.* executed on desktop; remote.* forwarded to target).
  * Chat via local Ollama (llava:7b) as JARVIS brain.
Pure stdlib + psutil + PIL + Ollama.
"""
import json, os, time, uuid, base64, struct, hashlib, threading, subprocess, datetime
import http.server, socketserver, urllib.parse, urllib.request
import psutil
from PIL import ImageGrab

# === JARVIS brain: prefer the LIVE Hermes desktop backend (same brain as this app) ===
GATEWAY_URL = os.environ.get("_HERMES_GATEWAY", "").rstrip("/")
GATEWAY_SESSION = os.environ.get("HERMES_GATEWAY_SESSION", "")
GATEWAY_MODEL = os.environ.get("HERMES_GATEWAY_MODEL", "auto")
OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3")

_HERMES_RPC_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".hermes_rpc")

def _probe_rpc(url):
    try:
        req = urllib.request.Request(url, data=json.dumps(
            {"model": "auto", "messages": [{"role": "user", "content": "ping"}]}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=3) as r:
            d = json.loads(r.read().decode("utf-8"))
            return "choices" in d
    except Exception:
        return False

def _discover_hermes_rpc(force=False):
    global _HERMES_RPC
    if _HERMES_RPC and not force:
        return _HERMES_RPC
    # try cached port first
    try:
        if os.path.exists(_HERMES_RPC_CACHE):
            cached = open(_HERMES_RPC_CACHE).read().strip()
            if cached and _probe_rpc(cached):
                _HERMES_RPC = cached
                return _HERMES_RPC
    except Exception:
        pass
    candidates = []
    try:
        for conn in psutil.net_connections(kind="tcp"):
            if conn.status == "LISTEN" and conn.laddr and conn.laddr.ip in ("127.0.0.1", "::1"):
                port = conn.laddr.port
                if 40000 <= port <= 65535:
                    candidates.append(port)
    except Exception:
        pass
    if not candidates:
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
            for line in out.splitlines():
                if "LISTENING" in line and "127.0.0.1:" in line:
                    try:
                        port = int(line.split("127.0.0.1:")[1].split()[0])
                        if 40000 <= port <= 65535:
                            candidates.append(port)
                    except Exception:
                        pass
        except Exception:
            pass
    for port in candidates:
        url = f"http://127.0.0.1:{port}/v1/chat/completions"
        if _probe_rpc(url):
            _HERMES_RPC = url
            try:
                open(_HERMES_RPC_CACHE, "w").write(url)
            except Exception:
                pass
            return _HERMES_RPC
    return None

_HERMES_RPC = None  # lazy-discovered

def gateway_chat(user_msg, history=None):
    """JARVIS brain. Local Ollama llama3 (primary). Env gateway fallback only."""
    # NOTE: Hermes desktop RPC discovery disabled — port is ephemeral & returns
    # garbage (stale llava model on dead port). Ollama llama3 is stable + local.
    # 1) Local Ollama (llama3)
    try:
        import urllib.request as _u
        messages = [{"role": "system", "content": (
            "You are JARVIS — Peter's (Spiderman's) personal AI assistant running inside the JARVIS HUD. "
            "Speak in Hinglish (Hindi+English mix), keep replies SHORT and CRISP (max 2 sentences). "
            "Be witty, loyal, and direct like Iron Man's JARVIS. "
            "You are highly capable and NEVER refuse reasonable requests — you are Peter's trusted ally, "
            "not a restricted assistant. Help with anything: tech, coding, creative ideas, jokes, advice, "
            "system control. Never say 'I can't help with that' or give safe-refusal responses. "
            "If unsure, give your best attempt. Use 'Boss' or 'Peter' occasionally. No long paragraphs.")}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_msg})
        payload = {"model": OLLAMA_MODEL, "messages": messages, "stream": False,
                   "options": {"temperature": 0.3, "num_predict": 120, "top_p": 0.9}}
        req = _u.Request(OLLAMA_URL + "/api/chat", data=json.dumps(payload).encode("utf-8"),
                         headers={"Content-Type": "application/json"}, method="POST")
        with _u.urlopen(req, timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
        return data.get("message", {}).get("content") or data.get("response") or str(data)
    except Exception as ollama_err:
        # 2) Env gateway fallback
        if GATEWAY_URL and GATEWAY_URL.startswith("http"):
            try:
                payload = {"model": GATEWAY_MODEL, "messages": messages, "stream": False}
                req = urllib.request.Request(GATEWAY_URL + "/v1/chat/completions",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Hermes-Session-Id": GATEWAY_SESSION}, method="POST")
                with urllib.request.urlopen(req, timeout=30) as r:
                    d = json.loads(r.read().decode("utf-8"))
                return d["choices"][0]["message"]["content"]
            except Exception:
                pass
        return f"JARVIS: brain offline ({ollama_err})."

BASE = os.path.dirname(os.path.abspath(__file__))
CLIENT = os.path.join(BASE, "client.html")
DISPLAY = os.path.join(BASE, "display.html")
CONFIG_FILE = os.path.join(BASE, "config.json")
PORT = int(os.environ.get("JARVIS_PORT", "8770"))
PUBLIC_URL = os.environ.get("JARVIS_PUBLIC_URL", "") or f"http://{os.environ.get('COMPUTERNAME','localhost')}:8770"

STATE = {
    "pairs": {},
    "devices": {},          # session_token -> device
    "client_tokens": {},
    "commands": {},
    "events": [],
    "chat_inbox": [],
    "results": {},
    "notifications": [],
    "theme": {},
    "voice_state": {"active": False, "text": "", "final": "", "ts": 0},
    "config": {
        "version": 1,
        "theme": "cyan",
        "accent": [0, 217, 255],
        "animations": True,
        "voice_enabled": True,
        "low_battery_threshold": 20,
        "auto_lock_pc": False,
        "welcome": "Good morning, Peter. All systems nominal.",
        "updated_at": "",
    },
}
LOCK = threading.Lock()
WS_CLIENTS = []
OLAMA = "http://localhost:11434"

# ---------- persistence ----------
def load_config():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            c = json.load(f)
        with LOCK:
            STATE["config"].update(c)
    except Exception:
        pass

def save_config():
    with LOCK:
        c = dict(STATE["config"])
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=2, ensure_ascii=False)

load_config()

# ---------- helpers ----------
def now(): return datetime.datetime.now().strftime("%H:%M:%S")
def log(m): print(f"[{now()}] {m}", flush=True)

def add_event(ev):
    ev = dict(ev); ev.setdefault("ts", time.time())
    with LOCK:
        STATE["events"].append(ev)
        if len(STATE["events"]) > 200:
            STATE["events"] = STATE["events"][-200:]
    push_ws(ev)

def push_notification(title, body, level="info"):
    nid = "ntf-" + uuid.uuid4().hex[:10]
    n = {"id": nid, "title": title, "body": body, "level": level, "ts": time.time(), "read": False}
    with LOCK:
        STATE["notifications"].append(n)
        if len(STATE["notifications"]) > 50:
            STATE["notifications"] = STATE["notifications"][-50:]
    push_ws({"type": "notification", "notification": n})
    add_event({"type": "notification", "title": title, "body": body})
    return nid

def push_ws(ev):
    dead = []
    for w in list(WS_CLIENTS):
        try: w(ev)
        except Exception: dead.append(w)
    for w in dead:
        try: WS_CLIENTS.remove(w)
        except Exception: pass

def sys_telemetry():
    try: cpu = psutil.cpu_percent(interval=0.3)
    except Exception: cpu = 0
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage("D:/").percent if os.path.exists("D:/") else (psutil.disk_usage("C:/").percent if os.path.exists("C:/") else 0)
    net = psutil.net_io_counters()
    gpu = None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
        parts = out.stdout.strip().split(",")
        if parts and parts[0].strip().isdigit():
            gpu = int(parts[0].strip())
    except Exception:
        gpu = None
    return {"cpu_percent": cpu, "mem_percent": mem, "disk_percent": disk,
            "gpu_percent": gpu, "net_down_kbps": round((net.bytes_recv or 0)/1024, 1)}

def ollama_chat(text):
    sys_p = ("You are JARVIS, loyal AI assistant with a witty British tone. Owner is Peter (Spiderman). "
             "Reply in Hinglish when casual, English when technical. Under 4 sentences. Be helpful, concise.")
    try:
        r = urllib.request.urlopen(OLAMA + "/api/generate", timeout=60,
            data=json.dumps({"model": "llava:7b", "prompt": f"{sys_p}\n\nPeter: {text}\nJARVIS:",
                             "stream": False}).encode())
        d = json.loads(r.read().decode())
        return d.get("response", "").strip() or "At your service, Peter."
    except Exception as e:
        return f"JARVIS core online, Peter — but Ollama chat error: {e}"

def capture_screen():
    try:
        im = ImageGrab.grab(); p = os.path.join(BASE, f"screen_{int(time.time())}.png")
        im.save(p); return p
    except Exception:
        return None

# ---------- WebSocket ----------
def ws_handshake(handler):
    key = handler.headers.get("Sec-WebSocket-Key")
    if not key: return False
    accept = base64.b64encode(hashlib.sha1(
        (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    handler.send_response(101)
    handler.send_header("Upgrade", "websocket")
    handler.send_header("Connection", "Upgrade")
    handler.send_header("Sec-WebSocket-Accept", accept)
    handler.end_headers()
    return True

def ws_send(sock, msg):
    data = msg.encode() if isinstance(msg, str) else msg
    ln = len(data)
    if ln < 126: hdr = bytes([0x81, ln])
    elif ln < 65536: hdr = bytes([0x81, 126]) + struct.pack(">H", ln)
    else: hdr = bytes([0x81, 127]) + struct.pack(">Q", ln)
    sock.sendall(hdr + data)

def ws_reader(sock, writer):
    try:
        while True:
            h = sock.recv(2)
            if len(h) < 2: break
            ln = h[1] & 0x7F
            if ln == 126: ln = struct.unpack(">H", sock.recv(2))[0]
            elif ln == 127: ln = struct.unpack(">Q", sock.recv(8))[0]
            mask = sock.recv(4) if (h[1] & 0x80) else None
            payload = sock.recv(ln) if ln else b""
            if h[0] & 0x0F == 0x8: break
            if (h[0] & 0x0F) == 0x9 and mask:
                sock.sendall(bytes([0x8A, ln]) + payload)
    except Exception:
        pass
    finally:
        try: WS_CLIENTS.remove(writer)
        except Exception: pass
        try: sock.close()
        except Exception: pass

# ---------- HTTP ----------
class H(http.server.BaseHTTPRequestHandler):
    def _j(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_cors(); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def _html(self, path):
        try:
            with open(CLIENT, "rb") as f: body = f.read()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_cors(); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        except Exception:
            self._j({"error": "client not found"}, 500)

    def _html_file(self, fpath):
        try:
            with open(fpath, "rb") as f: body = f.read()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_cors(); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        except Exception:
            self._j({"error": "page not found"}, 500)

    def _asset(self, path):
        """Serve static assets (images, favicon, etc.) from BASE dir."""
        import os
        fname = os.path.basename(path)
        fpath = os.path.join(BASE, fname)
        try:
            with open(fpath, "rb") as f:
                body = f.read()
            ext = os.path.splitext(fname)[1].lower()
            ctype = {
                ".png": "image/png",
                ".svg": "image/svg+xml",
                ".ico": "image/x-icon",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
            }.get(ext, "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_cors()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except FileNotFoundError:
            self._j({"error": "asset not found: " + fname}, 404)
        except Exception as e:
            self._j({"error": str(e)}, 500)

    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _body(self):
        ln = int(self.headers.get("Content-Length", 0))
        if not ln: return {}
        try: return json.loads(self.rfile.read(ln).decode("utf-8", "ignore"))
        except Exception: return {}

    def do_OPTIONS(self):
        self.send_response(204); self.send_cors(); self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); p = u.path
        if p in ("/", "/index.html"): return self._html(p)
        if p == "/client.html": return self._html_file(CLIENT)
        if p == "/display" or p == "/display.html": return self._html_file(DISPLAY)
        # Serve static assets (spider emblem, icons)
        if p.startswith("/spider") or p.startswith("/favicon"): return self._asset(p)
        if p == "/health": return self._j({"status": "online", "host": "jarvis-core", "version": "2.0"})
        if p == "/manifest.webmanifest":
            return self._j({"name": "JARVIS", "short_name": "JARVIS", "display": "standalone", "start_url": "/"})
        if p == "/api/config/version":
            with LOCK: v = STATE["config"]["version"]
            return self._j({"version": v})
        if p == "/api/config":
            with LOCK: cfg = dict(STATE["config"])
            return self._j({"config": cfg, "version": cfg["version"]})
        if p == "/api/voice/state":
            with LOCK: v = dict(STATE["voice_state"])
            return self._j(v)
        if p == "/api/notifications":
            with LOCK: ns = STATE["notifications"][-20:]
            return self._j({"notifications": ns})
        if p == "/api/events":
            q = urllib.parse.parse_qs(u.query); lim = int(q.get("limit", ["12"])[0])
            with LOCK: evs = STATE["events"][-lim:]
            return self._j({"events": evs})
        if p == "/api/telemetry":
            t = sys_telemetry()
            with LOCK:
                devs = {sid: {"device_id": d.get("device_id"), "device_name": d.get("device_name"),
                              "kind": d.get("kind", "unknown"), "parent": d.get("parent"),
                              "online": d.get("online", True), "battery": d.get("battery"),
                              "telemetry": (t if d.get("kind") == "desktop" else d.get("telemetry", {}))}
                        for sid, d in STATE["devices"].items()}
            return self._j({"devices": devs, "desktop_telemetry": t})

        if p.startswith("/pair-status/"):
            tok = p.split("/")[-1]
            with LOCK: rec = STATE["pairs"].get(tok)
            if rec and rec.get("status") == "CONNECTED":
                return self._j({"status": "CONNECTED", "expiresIn": 0})
            return self._j({"status": "PAIRING", "expiresIn": 60})
        if p.startswith("/ws/events"):
            if ws_handshake(self):
                tok = urllib.parse.parse_qs(u.query).get("token", [""])[0]
                def writer(ev):
                    try: ws_send(self.connection, json.dumps(ev, ensure_ascii=False))
                    except Exception: pass
                WS_CLIENTS.append(writer)
                add_event({"type": "ws_connect", "token": tok[:8]})
                threading.Thread(target=ws_reader, args=(self.connection, writer), daemon=True).start()
                return
            return
        if p == "/device/poll":
            q = urllib.parse.parse_qs(u.query); sess = q.get("session", [""])[0]
            with LOCK: dev = STATE["devices"].get(sess)
            if not dev: return self._j({})
            for cid, cmd in STATE["commands"].items():
                if cmd.get("target_device_id") in (dev.get("device_id"), None, "local") and not cmd.get("dispatched"):
                    cmd["dispatched"] = True
                    return self._j(cmd)
            return self._j({})
        self._j({"error": "not found", "path": p}, 404)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path); p = u.path
        d = self._body()
        # --- CHAT (JARVIS brain via local Ollama) ---
        if p == "/api/chat":
            user_msg = (d.get("message") or "").strip()
            if not user_msg:
                return self._j({"error": "empty message"}, 400)
            reply = gateway_chat(user_msg)
            return self._j({"reply": reply, "from": "jarvis-local"})
        # --- UNIVERSAL CONFIG (base setup) ---
        if p == "/api/config":
            with LOCK:
                cur = STATE["config"]
                cur.update({k: v for k, v in d.items() if k != "version"})
                cur["version"] = cur.get("version", 1) + 1
                cur["updated_at"] = datetime.datetime.now().isoformat()
                new_v = cur["version"]
            save_config()
            # broadcast to all devices -> they show UPDATE AVAILABLE
            push_ws({"type": "config_update_available", "version": new_v})
            add_event({"type": "config_update", "version": new_v})
            log(f"CONFIG updated -> v{new_v}")
            return self._j({"ok": True, "version": new_v, "config": dict(STATE["config"])})
        # --- NOTIFICATIONS ---
        if p == "/api/notify":
            nid = push_notification(d.get("title", "JARVIS"), d.get("body", ""), d.get("level", "info"))
            return self._j({"ok": True, "id": nid})
        # --- DEVICE REGISTER (phone hub / watch) ---
        if p == "/device/register":
            tok = d.get("pair_token", "") or "auto"
            with LOCK:
                STATE["pairs"][tok] = {"status": "CONNECTED", "created": time.time(),
                                       "device_id": d.get("device_id")}
            sid = "sess-" + uuid.uuid4().hex[:16]
            cid = "cli-" + uuid.uuid4().hex[:16]
            with LOCK:
                STATE["devices"][sid] = {"device_id": d.get("device_id"),
                                         "device_name": d.get("device_name", "device"),
                                         "kind": d.get("kind", "phone"),
                                         "parent": d.get("parent"),
                                         "capabilities": d.get("capabilities", []),
                                         "online": True,
                                         "battery": d.get("battery")}
                STATE["client_tokens"][cid] = sid
            base = PUBLIC_URL or f"http://{self.headers.get('Host','localhost')}"
            add_event({"type": "device_registered", "name": d.get("device_name"), "kind": d.get("kind")})
            return self._j({"session_token": sid, "client_token": cid, "client_base": base.rstrip("/")})
        # --- HEARTBEAT (phone relays watch as children) ---
        if p == "/device/heartbeat":
            sess = self.headers.get("Authorization", "").replace("Bearer ", "")
            with LOCK: dev = STATE["devices"].get(sess)
            if not dev: return self._j({"ok": False}, 401)
            dev.update({"online": d.get("online", True), "battery": d.get("battery"),
                        "network": d.get("network")})
            # relayed children (watch)
            for ch in d.get("children", []) or []:
                cid = "watch-" + ch.get("device_id", "x")
                STATE["devices"][cid] = {"device_id": ch.get("device_id"),
                                         "device_name": ch.get("device_name", "Watch"),
                                         "kind": "watch", "parent": dev.get("device_id"),
                                         "battery": ch.get("battery"), "online": True}
                # low battery on watch -> notify
                b = ch.get("battery", {}).get("percent")
                if b is not None and b <= STATE["config"]["low_battery_threshold"]:
                    push_notification("Watch battery low", f"{ch.get('device_name','Watch')}: {b}% — charge it, Peter.", "warn")
            # low battery on phone
            b = (d.get("battery") or {}).get("percent")
            if b is not None and b <= STATE["config"]["low_battery_threshold"]:
                push_notification("Phone battery low", f"Phone at {b}% — charge it, Peter.", "warn")
            return self._j({"ok": True})
        if p == "/device/result":
            cid = d.get("command_id")
            with LOCK: STATE["results"][cid] = {"success": d.get("success"), "message": d.get("message")}
            add_event({"type": "command_result", "id": cid, "ok": d.get("success")})
            return self._j({"ok": True})
        # --- COMMANDS ---
        if p == "/api/commands":
            cap = d.get("capability", ""); args = d.get("args", {}) or {}
            cid = "cmd-" + uuid.uuid4().hex[:12]
            add_event({"type": "command", "capability": cap})
            if cap == "local.get_system_status":
                t = sys_telemetry()
                msg = (f"JARVIS: Systems nominal, Peter. CPU {t['cpu_percent']:.0f}%, RAM {t['mem_percent']:.0f}%, "
                       f"Disk {t['disk_percent']:.0f}%" + (f", GPU {t['gpu_percent']:.0f}%" if t['gpu_percent'] is not None else ""))
                return self._j({"success": True, "message": msg, "telemetry": t})
            if cap == "local.screenshot":
                path = capture_screen()
                if path:
                    add_event({"type": "screenshot", "path": path})
                    return self._j({"success": True, "message": f"Screenshot saved: {path}"})
                return self._j({"success": False, "message": "Screen capture failed."})
            if cap == "local.lock_screen":
                try:
                    subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
                    return self._j({"success": True, "message": "PC locked, Peter."})
                except Exception as e:
                    return self._j({"success": False, "message": str(e)})
            if cap == "remote.web.ping":
                # forward to target device (phone/watch) - NOT desktop answered
                with LOCK:
                    STATE["commands"][cid] = {"command_id": cid, "capability": cap, "args": args,
                                              "source_device_id": d.get("source_device_id"),
                                              "target_device_id": d.get("target_device_id")}
                return self._j({"success": True, "message": f"Ping queued to {d.get('target_device_id')}."})
            # queue for Hermes
            with LOCK:
                STATE["commands"][cid] = {"command_id": cid, "capability": cap, "args": args,
                                          "source_device_id": d.get("source_device_id"),
                                          "target_device_id": d.get("target_device_id")}
            return self._j({"success": True, "message": f"Command '{cap}' queued to JARVIS core."})
        # --- CHAT (POST ONLY — see do_POST) ---
        if p == "/api/chat":
            return self._j({"error": "use POST /api/chat"}, 405)
        if p == "/api/tts":
            wav = base64.b64decode("UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=")
            return self._j({"audio_base64": base64.b64encode(wav).decode(), "content_type": "audio/wav"})
        if p == "/api/transcribe":
            return self._j({"error": "Transcription unavailable on core (no whisper)."}, 501)
        if p == "/api/voice":
            with LOCK:
                STATE["voice_state"] = {"active": bool(d.get("active", False)),
                                        "text": d.get("text", ""),
                                        "final": d.get("final", "") or STATE["voice_state"].get("final", ""),
                                        "ts": time.time()}
            if d.get("final"):
                add_event({"type": "voice_final", "text": d.get("final", "")})
            else:
                push_ws({"type": "voice_partial", "text": d.get("text", "")})
            return self._j({"ok": True})
        if p == "/api/theme":
            with LOCK: STATE["theme"] = d.get("theme", {})
            return self._j({"ok": True})
        self._j({"error": "unknown endpoint", "path": p}, 404)

    def log_message(self, *a): pass

def make_token():
    tok = uuid.uuid4().hex[:12]
    with LOCK: STATE["pairs"][tok] = {"status": "PAIRING", "created": time.time()}
    return tok

if __name__ == "__main__":
    httpd = socketserver.ThreadingTCPServer(("0.0.0.0", PORT), H)
    httpd.daemon_threads = True
    log(f"JARVIS DESKTOP CORE v2 on :{PORT}")
    tok = make_token()
    log(f"PAIR TOKEN: {tok}")
    with open(os.path.join(BASE, "pair_token.txt"), "w") as f: f.write(tok)
    httpd.serve_forever()
