# Third-party notices

OpenJarvis 2.0 is built on top of other open-source projects. Their licences and credits are preserved here.

| Component | Upstream | Licence | Use in this repo |
|---|---|---|---|
| OpenJarvis | https://github.com/open-jarvis/OpenJarvis | Apache-2.0 | Runtime, engine, agents, tools; custom files under `components/openjarvis/` |
| barehands | https://github.com/jaredrhod/barehands | AGPL-3.0 or later | Hologram stage under `components/barehands/` |
| EricTechPro/jarvis | https://github.com/EricTechPro/jarvis | AGPL-3.0 | Reference only (LumaDeck/voice design); no code copied |
| three.js | https://github.com/mrdoob/three.js | MIT | Vendored in `frontend/public/spatial/vendor/` and `modes/vr/vendor/` |
| MediaPipe | https://github.com/google-ai-edge/mediapipe | Apache-2.0 | Loaded by the hologram stage (see upstream barehands) |
| OpenAI Whisper | https://github.com/openai/whisper | MIT | `models/voice/tiny.pt` and local CPU transcription |

The original LICENSE files are kept alongside the vendored code. No API keys or secrets are included in this repository; see `.env.example` for the labels only.
