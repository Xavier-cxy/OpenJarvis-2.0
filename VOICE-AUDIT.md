# Speech output audit and choice (Phase 4)

## What exists today

- CLI voice (LumaDeck): `modes/clicky.py` pipes the **whole** reply into `say -f -` with the default system voice. One blocking call: no sentence pacing, no interruption, no text cleaning.
- Native Mac app: `packaging/Jarvis.swift` uses `AVSpeechSynthesizer` with the default voice, and only stops speaking when a new message is sent or the mic starts.
- OpenJarvis has a premium TTS discovery path (`src/openjarvis/speech/_tts_discovery.py`): Kokoro, OpenAI TTS, Cartesia, ElevenLabs. No keys or local Kokoro weights exist on this Mac, so that path is inactive.
- Browser translation uses `speechSynthesis`, which reads the raw string.
- The frontend has a text cleaner (`frontend/src/lib/message-text.ts`) that strips markdown, links and bare URLs, but the CLI and native paths do not use it.

## Free local options

| Option | License | RAM / disk | Real time on 8 GB | Notes |
|---|---|---|---|---|
| macOS premium voices (Samantha en_US, Thomas fr_FR, Amélie fr_CA, Daniel en_GB) | Proprietary Apple system component; usable locally, not redistributable | Negligible extra RAM; already installed | Yes | Free with macOS, instant, correct FR accents. No download. |
| Kokoro-82M | Apache-2.0 weights (`hexgrad/Kokoro-82M`) | ~350 MB weights; roughly 0.35–4 GB RAM depending on runtime | Yes, CPU | Open-weight, commercial use allowed. Needs a model download and extra Python packages; not installed. |
| Piper | Voices MIT; engine `piper1-gpl` GPL-3.0 | ~35 MB voice; roughly 1–2 GB RAM | Yes, CPU | Faster than Kokoro on CPU, but the GPL engine has copyleft implications and each voice model card has its own license. |
| eSpeak NG | LGPL-2.1 | Tiny | Yes | Free and small, but noticeably robotic. |
| Cloud TTS (ElevenLabs, Cartesia, OpenAI) | Paid/trial, varies | None locally | Network-dependent | Requires keys, sends text off the machine, and is not guaranteed $0. |

## Decision

Use **macOS premium voices** as the primary speaker: they are already present, free, real-time, and include French voices with correct accents. Keep the default system voice as the fallback when a chosen premium voice is unavailable. Kokoro is the best open-weight alternative and is recorded here for a future optional upgrade, but it is **not installed** in this phase and no download or purchase was made.

## What Phase 4 implements

- Text is cleaned before speech: fenced code and inline code are removed, markdown links become their labels, URLs are dropped, bullets/headings/emphasis are stripped.
- Numbers 0–99 and English ordinals (1st, 18th) are spoken as words in English or French.
- Speech is produced **one sentence at a time** as replies are composed, with a short pause between sentences.
- **Stop speaking** terminates the current utterance immediately; a stop flag is checked before each sentence.
- English and French voices are chosen from the text; tone is chosen from settings and added to the chat system prompt.
- The conversational rules are in the tone prompts: contractions and short sentences in Casual, real uncertainty ("I think", "not sure, want me to check?"), clarifying questions, and an explicit instruction never to fake feelings or experiences, never to invent facts, and to say it is an AI if asked.

## Blind listening test

The Settings panel can generate five Jarvis clips and list any human WAV/AIFF/MP3 recordings you place in `ui_v2/data/listening/`. You rate each clip 1–5; ratings are logged to `ratings.jsonl` and summarised. No claim of "indistinguishable", "human" or "natural" is made by the software — only your recorded scores support any conclusion.
