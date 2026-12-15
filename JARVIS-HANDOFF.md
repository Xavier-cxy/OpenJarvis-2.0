# JARVIS project: handoff for Codex

Read this whole file first. It describes what exists, what works, what is broken, and what to build next, with code. Work in small, tested steps and never break what already works.

## 0. Rules for working on this project

- Style: professional, clean, simple. Go straight to the point. Do not ask permission for allowed actions (editing files, running tests, publishing a page); just do them.
- Budget: everything must cost $0 (free tiers, local models, open-source libraries). Do not add paid services.
- Secrets: API keys live only in `~/OpenJarvis/.env`. Never print, log, commit or paste them. `.env` must stay in `.gitignore`.
- Machine: MacBook Pro, Intel Core i5-8257U (8 cores), 8 GB RAM, Intel Iris Plus 645 GPU, macOS. No NVIDIA/Apple-Silicon GPU. Python 3.13 managed by `uv`. PyTorch has no recent Intel-Mac wheels, so local training uses NumPy only; real model training happens on free Kaggle/Colab GPUs.
- Performance target: hand tracking currently runs at about 22 fps. Keep everything light.
- Licenses: `barehands` and `EricTechPro/jarvis` are AGPL-3.0. `OpenJarvis` is Apache-2.0. Any distributed combined work must be released under AGPL-3.0 with source and keep the original credits (README, LICENSE, and the on-screen credit line). Never remove attribution.
- Always give the user exact, copy-paste Terminal commands for anything they must run, and verify code in a sandbox before handing it over.

## 1. Goal

A personal AI assistant ("Jarvis") that runs on the user's Mac with three modes:

1. **Normal mode**: terminal/chat.
2. **HeyClicky mode**: hold a key to talk, Jarvis sees the screen, answers by voice, can point at things.
3. **Hologram mode**: webcam hand tracking with 3D holograms and cards floating over the camera view; Jarvis can build simple 3D models from a text request.

Plus automatic model fallback (local Qwen, then Gemini free key, then NVIDIA free key), small local neural "routers" that save API tokens, and later a fine-tuned Qwen adapter and VR/AR headset support. It is a portfolio project for university applications.

## 2. Repos and paths

| Path | What it is |
|---|---|
| `~/OpenJarvis` | clone of `github.com/open-jarvis/OpenJarvis` (Apache-2.0), installed editable with `uv sync`. Run with `cd ~/OpenJarvis && uv run jarvis` (not the global `jarvis`). |
| `~/barehands` | clone of `github.com/jaredrhod/barehands` (AGPL-3.0): webcam hand tracking, hologram stage. `python3 server.py`, page at `http://127.0.0.1:8794/stage.html?res=640x480`. |
| `~/.openjarvis/config.toml` | user config (engine, model, agent, tools, system prompt). |
| `~/OpenJarvis/.env` | secrets and fallback settings (see section 4). |
| `~/OpenJarvis/neurons/` | local neural routers (NumPy). |
| reference only | `github.com/EricTechPro/jarvis` (AGPL-3.0): voice + screen + pointing assistant (Tauri/Rust/Node). Not merged yet. |

Ollama is installed with models `qwen3.5:4b`, `qwen3.5:2b`, `qwen2.5:3b`, `qwen2.5:7b`, `qwen3:8b`, `llama3.2`, `llama3.1`, `qwen2.5-coder:7b`, `llava`.

## 3. Current state (what is built)

### 3.1 Config (`~/.openjarvis/config.toml`)

```toml
[engine]
default = "fallback"

[intelligence]
default_model = "qwen3.5:4b"
provider = "ollama"

[agent]
default_agent = "orchestrator"
default_system_prompt = """..."""   # short, direct "Jarvis" persona; tells the AI to use the board and make3d tools

[tools]
enabled = ["code_interpreter", "web_search", "file_read", "shell_exec", "board", "make3d"]

[analytics]
enabled = false
choice_recorded = true
```

Note: `shell_exec` lets the AI run Mac commands. It should be removed or gated (see TODO 9).

### 3.2 Fallback engine: `src/openjarvis/engine/fallback.py`

Registered as engine `"fallback"` (imported in `src/openjarvis/engine/__init__.py`). Behaviour:

- Tries providers in order `FALLBACK_ORDER` (default `ollama,gemini,nvidia`; user intends `gemini,nvidia,ollama`).
- `ollama`: uses OpenJarvis' own `OllamaEngine` (native API). Direct `/v1` calls returned empty answers because Qwen3.5 spends tokens on thinking.
- `gemini`: OpenAI-compatible endpoint `https://generativelanguage.googleapis.com/v1beta/openai`, model from `FALLBACK_GEMINI_MODEL` (user's key works with `gemini-flash-latest`).
- `nvidia`: `https://integrate.api.nvidia.com/v1`, model from `FALLBACK_NVIDIA_MODEL` (`nvidia/nemotron-3.5-lightning-30b-a3b`). Key labels accepted: `NIM_API_KEY` or `NVIDIA_API_KEY`.
- Cloud calls use `max_tokens = max(requested, 4096)` because these models "think" before answering; timeouts 45 to 120 s.
- A provider failure (HTTP error, timeout, empty answer) moves to the next provider. An empty answer after a tool result is accepted and replaced by `"Done."`.
- Gemini 3-style models require "thought signatures" on tool calls. The engine stores `extra_content` from tool-call responses (keyed by id and by name+arguments) and re-attaches it in `_messages_for()`.
- Gemini gets `reasoning_effort="low"` (env `FALLBACK_GEMINI_THINKING`, `off` disables).
- Provider warnings go to `~/.openjarvis/fallback.log`, not the terminal.
- Loads `.env` itself (OpenJarvis does not).
- Streaming (`stream()`) falls back only before the first chunk.

Verify it is present:

```bash
cd ~/OpenJarvis
grep -c "_messages_for\|_after_tool\|_quiet_logging" src/openjarvis/engine/fallback.py   # expect >= 3
uv run python -c "import openjarvis.engine as e; from openjarvis.core.registry import EngineRegistry as R; print(R.contains('fallback'))"
```

### 3.3 Tools

`src/openjarvis/tools/board.py` (tool `board`): sends JSON to the barehands server (`POST $BAREHANDS_URL/cmd`, default `http://127.0.0.1:8794`). Actions: `present`, `add_card`, `add_img`, `hand`, `explode`, `assemble`, `clear`, `reset`, `ring`. `ring` writes `idle|listening|thinking|speaking` to `$BAREHANDS_DIR/state/state` (default `~/barehands`). Example command: `{"a":"present","title":"THE PLAN","body":"..."}`; `{"a":"hand","src":"holo/castle.glb"}`.

`src/openjarvis/tools/make3d.py` (tool `make3d`): builds a `.glb` in pure Python from primitive parts (no dependencies) and sends it to the board with `hand`. Each part is its own mesh so "explode" works. Output goes to `~/barehands/media/holo/<name>.glb` (blue hologram) or `media/models/` (solid colors). Part schema:

```json
{
  "name": "castle",
  "style": "holo",
  "parts": [
    {"shape": "box", "position": [0, 0.6, 0], "size": [2, 1.2, 2], "color": "#d9a066"},
    {"shape": "cone", "position": [0, 1.7, 0], "size": [2.6, 1, 2.6], "color": "#aa3333"}
  ]
}
```

Shapes: `box, sphere, cylinder, cone`, plus `pyramid, wedge, torus` (added by patch5). Y is up, ground at y=0, the model is auto-centered and scaled to fit a unit box.

Both tools are registered by adding `"board"` and `"make3d"` to the module list in `src/openjarvis/tools/__init__.py`.

### 3.4 Hologram board (`~/barehands/stage.html`, ~3,150 lines, single file)

User-made changes: boot screen says "JARVIS" with a credit line "built on barehands - github.com/jaredrhod/barehands"; hologram shader made less bright and more opaque (`baseA 0.32, rimA 0.5, boost 0.8`, bloom `k 0.4`); keys: `r` reloads file lists only, `Shift+R` wipes and respawns the board, `E` toggles explode/assemble on the newest model, `G` resets the ring to center, `D` debug overlay (fps), `C` camera. Gesture tuning: empty-pinch sideways scrub threshold 30 px -> 18 px and divisor 340 -> 220; clap pose threshold 0.85 -> 0.7. URL parameter `?res=640x480` lowers camera resolution. `?role=render` is an overlay view without camera.

Known gesture problems at about 22 fps: two-hand scale, clap (ring to center) and explode scrub are unreliable. Keyboard fallbacks exist.

### 3.5 Local neural routers (`~/OpenJarvis/neurons/`)

NumPy-only networks, hashed character 2 to 5-gram features (2048) -> 416 -> 400 -> classes, ReLU, dropout 0.2, Adam. About 1.02 M weights each. Test accuracy is on phrasings never seen in training.

| Router | File | Classes | Held-out accuracy |
|---|---|---|---|
| board_action | `board_router.py` | present, add_card, make3d, explode, assemble, clear, reset, chat | 91% |
| difficulty | `routers.py` | easy, hard | 86% |
| tool | `routers.py` | board, make3d, web, files, none | 84% |
| mode | `routers.py` | normal, screen, hologram | 99% |
| language | `routers.py` | english, french | 95% |
| confirm | `routers.py` | yes, no, unclear | 50% (weak) |
| input_type | `routers.py` | command, question, statement | 55% (weak) |
| risk | `routers.py` | safe, risky | 98% |
| length | `routers.py` | short, long | 87% |
| shape | `routers.py` | house, rocket, castle, robot, tree, car, other | 100% |

Commands:

```bash
cd ~/OpenJarvis
uv run python neurons/board_router.py train
uv run python neurons/routers.py train
uv run python neurons/routers.py ask "yes go ahead and make a 3d castle"
```

Lesson already learned: accuracy on unseen phrasings rose from 79% to 91% by adding varied training sentences, not by adding neurons. The routers are NOT wired into Jarvis yet.

## 4. Environment file (`~/OpenJarvis/.env`)

```
GEMINI_API_KEY=...            # never print this
NVIDIA_API_KEY=...
NIM_API_KEY=...               # same key as NVIDIA_API_KEY (OpenJarvis expects this label)
FALLBACK_GEMINI_MODEL=gemini-flash-latest
FALLBACK_NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
FALLBACK_ORDER=gemini,nvidia,ollama
```

Show its layout without revealing values: `sed 's/=.*/=(hidden)/' ~/OpenJarvis/.env`

## 5. Known issues

1. Qwen3.5-4B on this CPU is very slow; Gemini/NVIDIA are the real brains. Free-tier quotas and 503 overloads happen; the fallback covers them.
2. Gestures (two-hand scale, clap, explode scrub) unreliable at about 22 fps.
3. Router `confirm` (50%) and `input_type` (55%) are weak because their classes contain very short sentences and few phrasings.
4. The simple `board` actions need the barehands server running; otherwise the tools return "The board is not running".
5. The `shell_exec` tool is enabled for an AI agent (security risk).
6. Shapes `sphere`, `cylinder`, `cone` used to be inside-out (wrong triangle winding); fixed in patch5 (verify with the check in 6.1).
7. Spoken/audio and screen features are not implemented yet.

## 6. TODO list (in priority order)

### 6.1 Verify the current state (do this first)

```bash
cd ~/OpenJarvis
# patch5 applied? (expect 3 lines of output)
grep -n '"pyramid", "wedge", "torus"' src/openjarvis/tools/make3d.py | head -1
grep -n 'T = \[(a, c, b) for a, b, c in T\]' src/openjarvis/tools/make3d.py
grep -c "github.com/jaredrhod/barehands" ~/barehands/stage.html
# tools registered
grep -n '"board"\|"make3d"' src/openjarvis/tools/__init__.py ~/.openjarvis/config.toml
# run unit smoke tests for the tools (board server must be running in another window)
uv run python - <<'EOF'
import openjarvis.tools
from openjarvis.core.registry import ToolRegistry
print(ToolRegistry.get("make3d")().execute(name="t", parts=[{"shape":"box"},{"shape":"wedge","position":[0,1,0]}], style="holo").content)
EOF
```

Add automated tests under `~/OpenJarvis/tests_local/` for: fallback ordering, empty-answer handling, thought-signature round trip, `build_glb` output (load with `trimesh` in a dev-only venv: `uv pip install trimesh`), router accuracy thresholds.

### 6.2 Wire the routers into Jarvis (saves API tokens)

Create `src/openjarvis/routing/gate.py`:

```python
import sys
from pathlib import Path

NEURONS = Path.home() / "OpenJarvis" / "neurons"
sys.path.insert(0, str(NEURONS))
import board_router as br   # Net, featurize, CLASSES
import routers as rt        # load, feats


class Gate:
    def __init__(self):
        self.board = br.Net.load()
        self._cache = {}

    def board_action(self, text, min_conf=0.9):
        p = self.board.predict(br.featurize([text]))[0]
        i = int(p.argmax())
        return (br.CLASSES[i], float(p[i])) if p[i] >= min_conf else (None, float(p[i]))

    def decide(self, name, text):
        if name not in self._cache:
            self._cache[name] = rt.load(name)
        net, labels = self._cache[name]
        p = net.fwd(rt.feats([text]))[0][0]
        i = int(p.argmax())
        return labels[i], float(p[i])
```

Use it like this:

1. **Deterministic board commands without any LLM** (explode, assemble, clear, reset). Before the agent runs, if `gate.board_action(text)` returns one of those with confidence >= 0.9, call `BoardTool().execute(action=...)` directly and answer "Done." For `make3d`, still call the LLM (it must design the parts), or use saved templates (6.4).
2. **Provider order by difficulty** inside `FallbackEngine.generate`: if `decide("difficulty", last_user_text)` is `easy`, try local `ollama` first; if `hard`, try `gemini` first. Keep the configured order as a fallback.
3. **Answer length**: `decide("length", text)`: `short` -> `max_tokens=256`, `long` -> `max_tokens=2048`. Note that the cloud floor of 4096 must apply only to thinking models; make it configurable.
4. **Risk gate**: before executing `shell_exec`, file writes or deletions, if `decide("risk", text)` is `risky` require an explicit user confirmation.
5. **Language**: `decide("language", text)` sets the reply language in the system prompt.
6. Do not use `confirm` and `input_type` until they are improved (6.3).

Log every routing decision (router, label, confidence) to `~/.openjarvis/router.log` so savings can be measured; report "LLM calls avoided" in the paper.

### 6.3 Improve the weak routers

Add many more varied training sentences per class (aim for 40+ phrasings per class, English and French, including typos and filler words), keep the last 3 phrasings per class as the untouched test set, retrain, and require >= 85% held-out accuracy before enabling them. Optionally raise the size with `ROUTER_HIDDEN=1100,1100` (about 3.5 M weights) and compare; report whether size helps.

### 6.4 3D quality (`make3d`)

- Add a template library `~/barehands/media/templates/*.json` (house, rocket, castle, robot, tree, car) in the part schema above. The `shape` router picks a template (no LLM call); the LLM only modifies it when asked ("make the towers taller").
- More primitives: `capsule`, `dome` (half sphere), `ring`, `stairs`.
- Smooth shading option, per-part material (metallic/roughness), simple symmetry helper (`mirror: "x"`), and an `update_model` action that rebuilds the last model with edits.
- Validate with `trimesh`: positive volume, consistent winding, bounds inside a unit box.

### 6.5 Hologram mode polish

- Make the ring reflect Jarvis' state: call `board(action="ring", state="thinking")` before an LLM call, `speaking` while talking, `idle` after.
- Gesture reliability at low fps: expose thresholds in `barehands.json` or URL parameters (`?pinch=...&scrub=...`), add a smoothing filter (exponential moving average) on hand landmarks, and keep keyboard fallbacks. Test with `D` (debug overlay).
- Optional pointing/drawing in air: add a "draw" gesture (index finger pointing while thumb up) that paints a glowing 3D line; keep it behind a flag.
- Use `?role=render` for a clean overlay view on a second display or for screen capture.

### 6.6 HeyClicky mode (voice + screen)

Behaviour (inspired by `EricTechPro/jarvis`): hold a key, speak, release; Jarvis takes a screenshot, sends it with the question to a vision-capable model, answers by voice and can point at a screen location.

Create `src/openjarvis/modes/clicky.py`. Needs macOS permissions: Microphone, Screen Recording, Accessibility (for the global hotkey). Skeleton:

```python
import base64, subprocess, tempfile, threading
import numpy as np
import sounddevice as sd                 # uv add sounddevice
from faster_whisper import WhisperModel  # uv add faster-whisper (CPU, int8)
from pynput import keyboard              # uv add pynput

HOTKEY = keyboard.Key.alt_r              # hold right Option to talk
stt = WhisperModel("tiny", device="cpu", compute_type="int8")
recording, frames = False, []

def screenshot_b64() -> str:
    path = tempfile.mktemp(suffix=".png")
    subprocess.run(["screencapture", "-x", "-t", "png", path], check=True)
    return base64.b64encode(open(path, "rb").read()).decode()

def speak(text: str):
    subprocess.Popen(["say", "-v", "Samantha", text])

def on_press(key):
    global recording, frames
    if key == HOTKEY and not recording:
        recording, frames = True, []
        threading.Thread(target=_record, daemon=True).start()

def _record():
    with sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                        callback=lambda d, *_: frames.append(d.copy())):
        while recording:
            sd.sleep(50)

def on_release(key):
    global recording
    if key == HOTKEY and recording:
        recording = False
        audio = np.concatenate(frames).flatten()
        segments, _ = stt.transcribe(audio, language=None)
        question = " ".join(s.text for s in segments).strip()
        if question:
            answer = ask_with_screen(question, screenshot_b64())
            speak(answer)

def ask_with_screen(question: str, image_b64: str) -> str:
    content = [
        {"type": "text", "text": question},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
    ]
    # TODO: send `content` through FallbackEngine (needs image support, see below)
    ...

with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
    listener.join()
```

Required engine change: `FallbackEngine._messages_for` currently passes text only. Extend it so a `Message` can carry images (for example `Message.metadata["images"] = [b64, ...]`) and emit OpenAI-style `content` lists with `image_url` parts. Use only vision-capable providers (Gemini) for these requests; skip Ollama text-only models (or use `llava` locally, which is slow).

Pointing: have the model return normalized coordinates (`{"point": [x, y], "label": "..."}`), then show a pulsing marker via the board (`?role=render` overlay) or a small always-on-top transparent window.

### 6.7 Mode switcher

Add a CLI command `jarvis mode normal|clicky|holo` and an automatic switch using the `mode` router (normal / screen / hologram). Hologram mode starts the barehands server if it is not running (`subprocess.Popen(["python3","server.py"], cwd=Path.home()/"barehands")`) and opens the stage URL.

### 6.8 Train a Qwen adapter on free Kaggle (about 100 M trainable weights)

Goal: teach Qwen to produce valid board/3D commands quickly and reliably, with fewer thinking tokens. Measure before and after (valid-JSON rate, correct-action rate, tokens used).

Dataset (`board_sft.jsonl`), 500 to 3,000 examples (generated by a strong teacher model through the free API, then filtered by a validator script):

```json
{"messages":[{"role":"user","content":"put my study plan on the board"},{"role":"assistant","content":"{\"a\":\"present\",\"title\":\"STUDY PLAN\",\"body\":\"1. Math 1h\\n2. Python 1h\"}"}]}
{"messages":[{"role":"user","content":"explode it"},{"role":"assistant","content":"{\"a\":\"explode\"}"}]}
{"messages":[{"role":"user","content":"make a lighthouse"},{"role":"assistant","content":"{\"a\":\"make3d\",\"name\":\"lighthouse\",\"parts\":[...]}"}]}
```

Kaggle notebook skeleton (GPU T4/P100 enabled, phone-verified account). Verify exact model ids and library versions before running:

```python
!pip install -q unsloth trl datasets
from unsloth import FastLanguageModel
from trl import SFTTrainer, SFTConfig
from datasets import load_dataset

MODEL_ID = "<verify the exact Hugging Face id for Qwen3.5-4B (4-bit)>"
model, tok = FastLanguageModel.from_pretrained(MODEL_ID, max_seq_length=2048, load_in_4bit=True)
model = FastLanguageModel.get_peft_model(
    model, r=64, lora_alpha=64, lora_dropout=0,
    target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"],
    use_gradient_checkpointing="unsloth")
ds = load_dataset("json", data_files="board_sft.jsonl", split="train")
ds = ds.map(lambda b: {"text": tok.apply_chat_template(b["messages"], tokenize=False)})
SFTTrainer(model=model, tokenizer=tok, train_dataset=ds,
           args=SFTConfig(dataset_text_field="text", per_device_train_batch_size=2,
                          gradient_accumulation_steps=4, num_train_epochs=2,
                          learning_rate=2e-4, logging_steps=10, output_dir="out")).train()
model.save_pretrained("board-lora")
# Export to GGUF for Ollama (check the current Unsloth API), then on the Mac:
#   ollama create jarvis-board -f Modelfile
```

Trainable weights scale with the LoRA rank: roughly 50 M at r=32 and 100 M or more at r=64 to 128 on all linear layers; print `model.print_trainable_parameters()` and report the real number. Higher rank on small data overfits; always evaluate on a held-out test split. Use a held-out set with different phrasings.

### 6.9 VR/AR headset support (decide the headset first: Quest 3, Vision Pro, XREAL, other)

- **Option A (works with almost any headset):** mirror the Mac screen into the headset (Quest Link / Air Link / Virtual Desktop, Vision Pro Mac Virtual Display). Webcam tracking stays on the Mac.
- **Option B (immersive):** run the stage page in the headset browser with WebXR hand tracking instead of MediaPipe:

```js
const session = await navigator.xr.requestSession("immersive-ar", {
  optionalFeatures: ["hand-tracking", "local-floor"],
});
// frame.getJointPose(inputSource.hand.get("index-finger-tip"), referenceSpace) -> x, y, z per joint
// map thumb-tip + index-tip distance to the existing "pinch" logic
```

WebXR needs HTTPS (localhost is allowed). A headset cannot reach `127.0.0.1` on the Mac; use the Mac's LAN IP over HTTPS or, on Quest, `adb reverse tcp:8794 tcp:8794`. **Security:** barehands' `/cmd` endpoint is unauthenticated and `server.py` binds to localhost only. If it is ever exposed on the LAN, add a random token required on every `/cmd` and `/state` request and bind only to the needed interface.

### 6.10 Optional: an original (non-derivative) hologram page

If the user wants to avoid AGPL entanglement, write a new page from scratch (no copied barehands code) using MediaPipe Hands (Apache-2.0) and three.js (MIT), keeping the same JSON command protocol so the tools keep working. This is a large task; do it only if asked.

### 6.11 Security and cleanup

- Remove `shell_exec` from `[tools] enabled` unless needed; if kept, gate it behind the `risk` router and an explicit confirm.
- Confirm `.env` is ignored by Git: `grep -qx ".env" ~/OpenJarvis/.gitignore`.
- Keep analytics disabled.
- Do not commit `neurons/routers/*.npz` unless small; or add a `train` step to the README.

### 6.12 Portfolio deliverables

- Public GitHub repo with README, install steps, `.env.example` (empty labels), credits and licenses (AGPL-3.0 for the combined work, with links to OpenJarvis, barehands, EricTechPro/jarvis).
- A 1-minute demo video: build a castle by voice, explode it, hand-control it.
- A short write-up (about 5 pages): architecture, router results with held-out accuracy tables, tokens saved by routers, fps measurements, LoRA before/after numbers, limitations. Be honest about weak results.
- A results log: for each experiment keep the command, date, data size, and metrics.

## 7. Definition of done for each step

1. The change is small and reversible; the previous behaviour still works.
2. It was tested (unit test or a scripted run), and the exact commands to reproduce are in the final message.
3. No secrets were printed or committed.
4. The user gets: what changed, how to run it, what to expect, and one line on any limitation.