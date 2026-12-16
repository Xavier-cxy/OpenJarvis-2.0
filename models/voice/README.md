# Bundled voice model

`tiny.pt` (72 MB) is the Whisper tiny model used for local speech-to-text. It is committed here so a fresh clone can transcribe voice without a separate download.

- Used by `integrations/mac_whisper.py` (and the OpenJarvis snapshot under `components/openjarvis/`).
- Override with `JARVIS_VOICE_MODEL=/path/to/model.pt`; otherwise the repo copy is preferred over `~/.cache/whisper/tiny.pt`.
- SHA-256: `65147644a518d12f04e32d6f3b26facc3f8dd46e5390956a9424a650c0ce22b9`
- Upstream: https://github.com/openai/whisper (MIT licence).

Speech output uses macOS `say`; no cloud speech service is required.
