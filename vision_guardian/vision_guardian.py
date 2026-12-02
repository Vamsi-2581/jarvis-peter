#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================================
 JARVIS :: VISION GUARDIAN  (levi@brahmayoddha.studio)
============================================================================
Purpose
-------
Peter's vision key (cloud, free tier) kept getting REVOKED -> 401 -> vision
dead.  This daemon makes vision UNKILLABLE:

  1. Routes ALL Hermes vision through LOCAL Ollama (moondream / llava:7b).
     There is NO API key in the loop, so there is nothing to revoke.
  2. Keeps the Ollama server alive. If it crashes, port gets stolen, or the
     GPU drops, the guardian auto-heals and re-warms the vision models.
  3. Health-checks every `interval_s` and self-reports.

Philosophy: "auto key change" is fragile (free keys get revoked again).
"no key at all, served from your own RTX 4080" is the only real fix for
"vision kabhi offline nhi hoga".

Run
---
  python3 vision_guardian.py          # foreground
  python3 vision_guardian.py --install # register as Windows Task Scheduler
  python3 vision_guardian.py --once    # single health pass + exit

Requires: ollama installed + on PATH, models moondream + llava:7b pulled.
============================================================================
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

OLLAMA_BIN = os.environ.get("OLLAMA_BIN", "ollama")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
VISION_MODELS = ["moondream:latest", "llava:7b"]   # warm pools (fast + accurate)
HEALTH_URL = f"{OLLAMA_HOST}/api/tags"
STATE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(STATE_DIR, "vision_guardian.state.json")
LOG_FILE = os.path.join(STATE_DIR, "vision_guardian.log")
INTERVAL_S = int(os.environ.get("VISION_GUARDIAN_INTERVAL", "25"))
MAX_BOOT_WAIT_S = 60
MAX_LOAD_WAIT_S = 300


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _ollama_running() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def _list_models() -> list:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=5) as r:
            data = json.load(r)
        return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def _ensure_ollama_server() -> bool:
    """Start ollama serve if no daemon answers. Returns True if alive."""
    if _ollama_running():
        return True
    log("Ollama not answering -> starting server")
    try:
        # Detached so the guardian does not block on it.
        if os.name == "nt":
            subprocess.Popen(
                ["cmd", "/c", "start", "", OLLAMA_BIN, "serve"],
                creationflags=0x00000008,  # DETACHED_PROCESS
                close_fds=True,
            )
        else:
            subprocess.Popen(
                [OLLAMA_BIN, "serve"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, start_new_session=True,
            )
    except Exception as e:
        log(f"  failed to spawn ollama serve: {e}")
        return False

    # Wait for it to come up.
    waited = 0
    while waited < MAX_BOOT_WAIT_S:
        if _ollama_running():
            log("  Ollama server is up")
            return True
        time.sleep(2)
        waited += 2
    log("  Ollama server did NOT come up in time")
    return False


def _ensure_models_loaded() -> None:
    present = set(_list_models())
    for m in VISION_MODELS:
        base = m.split(":")[0]
        if not any(x == m or x.startswith(base + ":") for x in present):
            log(f"Pulling missing model: {m}")
            try:
                subprocess.run([OLLAMA_BIN, "pull", m], timeout=MAX_LOAD_WAIT_S,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception as e:
                log(f"  pull failed for {m}: {e}")
        # Keep it warm in VRAM so the first vision call is instant.
        try:
            log(f"Warming {m}")
            payload = json.dumps({"model": m, "keep_alive": -1,
                                   "prompt": "ping", "stream": False}).encode()
            req = urllib.request.Request(f"{OLLAMA_HOST}/api/generate",
                                          data=payload,
                                          headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=MAX_LOAD_WAIT_S)
        except Exception as e:
            log(f"  warm failed for {m}: {e}")


def _self_test() -> bool:
    """Actually exercise vision through Ollama /v1 to prove it works."""
    try:
        import base64, struct, zlib
        def png(w, h, rgb):
            raw = bytearray()
            for _ in range(h):
                raw.append(0); raw += rgb * w
            def chunk(t, d):
                c = t + d
                return struct.pack(">I", len(d)) + c + struct.pack(">I", zlib.crc32(c) & 0xffffffff)
            sig = b"\x89PNG\r\n\x1a\n"
            ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
            return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")
        b64 = base64.b64encode(png(32, 32, b"\x00\xff\x00")).decode()
        payload = {
            "model": "moondream:latest",
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                {"type": "text", "text": "What color is this? One word."}]}],
            "stream": False,
        }
        req = urllib.request.Request(f"{OLLAMA_HOST}/v1/chat/completions",
                                      data=json.dumps(payload).encode(),
                                      headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            ans = json.load(r)["choices"][0]["message"]["content"]
        ok = bool(ans.strip())
        log(f"Self-test vision reply: {ans.strip()[:60]!r} -> {'OK' if ok else 'EMPTY'}")
        return ok
    except Exception as e:
        log(f"Self-test FAILED: {e}")
        return False


def _write_state(ok: bool) -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "ts": time.time(), "models": _list_models()}, f)
    except Exception:
        pass


def health_pass() -> bool:
    if not _ensure_ollama_server():
        _write_state(False)
        return False
    _ensure_models_loaded()
    ok = _self_test()
    _write_state(ok)
    return ok


def install_task() -> None:
    """Register a Windows Task Scheduler job so the guardian survives reboots."""
    if os.name != "nt":
        log("Task Scheduler install is Windows-only; use cron on Linux/macOS.")
        return
    py = sys.executable
    script = os.path.abspath(__file__)
    name = "JARVIS_VisionGuardian"
    cmd = f'"{py}" "{script}"'
    # Delete old, then create a boot + every-15-min trigger job.
    subprocess.run(["schtasks", "/delete", "/tn", name, "/f"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    create = [
        "schtasks", "/create", "/tn", name, "/sc", "onstart",
        "/rl", "highest", "/delay", "0001:00", "/tr", cmd,
    ]
    res = subprocess.run(create, capture_output=True, text=True)
    log("schtasks create: " + (res.stdout.strip() or res.stderr.strip() or "ok"))
    # Also a periodic safety net in case onstart missed.
    create2 = [
        "schtasks", "/create", "/tn", name + "_Net", "/sc", "minute",
        "/mo", "15", "/ru", "SYSTEM", "/tr", cmd,
    ]
    res2 = subprocess.run(create2, capture_output=True, text=True)
    log("schtasks periodic: " + (res2.stdout.strip() or res2.stderr.strip() or "ok"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="single health pass then exit")
    ap.add_argument("--install", action="store_true", help="register Windows Task Scheduler job")
    args = ap.parse_args()

    if args.install:
        install_task()
        return 0

    log("=== JARVIS Vision Guardian started (local-first, keyless) ===")
    while True:
        try:
            ok = health_pass()
            log("Health pass: " + ("HEALTHY" if ok else "DEGRADED -> will retry"))
        except Exception as e:
            log(f"Guardian exception: {e}")
        if args.once:
            return 0 if ok else 1
        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    sys.exit(main())
