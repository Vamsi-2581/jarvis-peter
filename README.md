# JARVIS Core — Peter Ecosystem

[हिन्दी](README.hi.md)

An open-source, JARVIS-style personal AI assistant for the Apple ecosystem: a **desktop core** on your PC/Mac, a **mobile client** on your phone, and a **Swift iOS bridge** that brings real iPhone + Apple Watch data (battery, heart rate via HealthKit) into one device mesh.

```
DESKTOP CORE  <--  PHONE (hub)  <--  APPLE WATCH (relayed by phone)
```

## Features
- **Universal config**: one versioned config on the core; every device shows "update available" and applies it.
- **Device mesh**: desktop / phone / watch nodes, with the watch relayed through the phone.
- **Low-battery alerts** broadcast to every device.
- **Command router**: `local.*` runs on the desktop, `remote.*` is forwarded to a target device.
- **Chat brain**: a local LLM through [Ollama](https://ollama.com) (or an OpenAI-compatible gateway).
- **iOS bridge** (`jarvis-bridge-ios/`): a SwiftUI + HealthKit app, built as an IPA through GitHub Actions.
- **Vision Guardian** (`vision_guardian/`): an optional screen-watch helper.

## Repo layout
| Path | What it is |
|---|---|
| `core.py` | Desktop core server (HTTP + WebSocket), port 8770 |
| `client.html` | Mobile web client (deployable to Netlify) |
| `display.html`, `ultra_cockpit.html`, `anime_demo.html` | Desktop dashboards / UI demos |
| `jarvis-bridge-ios/` | Swift iOS bridge app |
| `vision_guardian/` | Optional vision helper (Windows) |
| `config.example.json` | Sample config. Copy it to `config.json` |

## Quick start
```bash
pip install psutil pillow
cp config.example.json config.json    # optional
python core.py
```
On startup the core prints a fresh **pair token** and saves it to `pair_token.txt` (git-ignored). A new token is made on every run.

To reach the core from your phone, expose port 8770 through a tunnel (Cloudflare Tunnel, ngrok, etc.). Set its URL as `JARVIS_PUBLIC_URL`, and enter it in the mobile client or the iOS app.

### Environment variables
| Variable | Default | Purpose |
|---|---|---|
| `JARVIS_PORT` | `8770` | Core port |
| `JARVIS_PUBLIC_URL` | `http://<hostname>:8770` | URL handed to paired devices |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama server |
| `OLLAMA_MODEL` | `llama3` | Model used for chat |

## Security notes
- Never commit `pair_token.txt`, `config.json`, `.env` or logs. `.gitignore` already covers them.
- The core is built for your own devices on a trusted network or a private tunnel. Don't expose it publicly without adding authentication.

## Status
Early-stage, actively developed. Issues and PRs are welcome.

## License
[MIT](LICENSE)
