# Privacy

This file describes what the code in this repository actually does. It is not a claim that Jarvis is "fully local": text and images are sent to configured model providers, and some integrations contact external services.

## Processed on this Mac

- **Speech output** uses macOS `say` (`modes/clicky.py`, `packaging/vocal.py`). No audio is uploaded.
- **Speech input** is transcribed locally: `modes/vocal.py` writes a mono 16 kHz WAV, `integrations/mac_whisper.py` runs Whisper `tiny` in the Command Line Tools Python via a subprocess. Audio is not sent to a provider.
- **Hand tracking** runs in the browser in `~/barehands/stage.html`; camera frames are processed by MediaPipe in the page. The board server only receives JSON commands (`/cmd`) and heartbeat state (`/state`).
- **3D model generation** (`tools/make3d.py`) writes GLB files under `~/barehands/media/` and posts a local command to the board.
- **Preferences and memories** are stored in SQLite at `~/.openjarvis/personal/workspace.db` (directory `0700`, file `0600`). `JARVIS_PERSONAL_DB` can relocate it. Stored notes and social settings are added to the system prompt by `personal.guidance()`, so remembered text can appear in requests sent to providers.
- **Logs** are written locally: `~/.openjarvis/fallback.log` (provider errors), `~/.openjarvis/agent-activity.log` (agent task events), and `~/Library/Logs/Jarvis Command Centre` (command-centre server). Analytics is disabled in `~/.openjarvis/config.toml`.

## Data that leaves this Mac

- **Chat text** is sent through `openjarvis.engine.fallback.FallbackEngine` to providers in `FALLBACK_ORDER`: local Ollama (`http://localhost:11434`), Gemini (`generativelanguage.googleapis.com`) and NVIDIA (`integrate.api.nvidia.com`). Which providers are active depends on which API keys are configured. Local Ollama does not leave the machine.
- **Images**: `fallback.py` sends image-bearing requests only to the Gemini provider. Screen capture uses `/usr/sbin/screencapture` (`modes/clicky.py:35-43`); the CLI asks `Capture … and send it to Gemini? [y/N]` before capturing and sending (`modes/clicky.py:144`). File and camera images come from `modes/visual_input.py` and follow the same confirmation path.
- **Command centre**: `integrations/centre.py` `/v1/centre/consult` accepts base64 PNG input and forwards it to Gemini, or to the local Apple Vision helper (`jarvis-local-vision`) for text/labels.
- **Video questions**: `integrations/video_tools.py` `/watch` passes a YouTube URL and your question to a vendor Gemini script with `GEMINI_API_KEY` in the subprocess environment.
- **Slack**: `phone/slack.py` opens a Socket Mode connection with `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` and accepts commands only from the configured `JARVIS_SLACK_OWNER` DM. `phone/junk.py` can list and trash mail through the installed Gmail connector after a two-step confirmation.
- **Home Assistant**: `integrations/advanced.py` makes HTTPS requests to `JARVIS_HA_URL` with `JARVIS_HA_TOKEN`, limited to entities in `JARVIS_HA_ENTITIES`, and reads state back after each command.
- **CDN downloads**: on first use, `~/barehands/stage.html` loads three.js and MediaPipe JS/WASM from jsDelivr and a hand-landmarker model from Google storage. `modes/vr/` and `frontend/public/spatial/` vendor their own three.js files.

## Local services

The hologram server (`~/barehands/server.py`) and command centre bind to `127.0.0.1` only. The board `/cmd` endpoint has **no authentication**; do not expose it on a LAN without adding a token. The command-centre API relies on loopback and Origin checks; if no API key is configured it is otherwise unauthenticated.

## Not verified

- No independent audit of upstream OpenJarvis tool behaviour was performed.
- Live provider, Slack, Gmail, Home Assistant and camera paths were not exercised in the Demo v1 tests (they were mocked or omitted).
- SQLite storage is local but not encrypted at rest.
