"""Speech output: cleaning, sentence pacing, voice choice and a blind test harness."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Callable

from . import store, tts

HOME = Path.home()
ONES_EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
           "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
           "nineteen"]
TENS_EN = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ONES_FR = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix",
           "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf"]
TENS_FR = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante", "soixante-dix", "quatre-vingts", "quatre-vingt-dix"]
FRENCH = ("bonjour", "merci", "je ", "vous ", "nous ", "est ", "les ", "des ", "une ", "où", "é", "è", "ê", "à", "ç", "ù", "ô")
TONE_PROMPTS = {
    "casual": "Speak with short sentences, natural contractions and small acknowledgements like 'yeah' or 'mm'. Use 'I think' when unsure. Never claim feelings or experiences, and never invent facts. If asked, say you are an AI, not a person.",
    "professional": "Be clear, measured and concise. State uncertainty honestly. If asked, say you are an AI, not a person.",
    "teacher": "Explain step by step, check understanding with a short question, and admit uncertainty. If asked, say you are an AI, not a person.",
    "concise": "Answer in the fewest useful words. No filler. If asked, say you are an AI, not a person.",
    "work": "Plan before acting, state assumptions, request approval before consequential steps, and report what actually happened. If asked, say you are an AI, not a person.",
}
_current: subprocess.Popen | None = None
TONE_RATE = {"casual": 178, "professional": 172, "teacher": 165, "concise": 188, "work": 174}


def voice_stop_path() -> Path:
    return Path(os.environ.get("JARVIS_VOICE_STOP", HOME / ".openjarvis" / "voice-stop"))


def language(text: str) -> str:
    lowered = text.casefold()
    if any(word in lowered for word in FRENCH):
        return "fr"
    return "en"


def _number_en(value: int) -> str:
    if value < 20:
        return ONES_EN[value]
    if value < 100:
        tens, ones = divmod(value, 10)
        return TENS_EN[tens] + ("-" + ONES_EN[ones] if ones else "")
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        return ONES_EN[hundreds] + " hundred" + (" " + _number_en(rest) if rest else "")
    return str(value)


def _number_fr(value: int) -> str:
    if value < 20:
        return ONES_FR[value]
    if value < 100:
        tens, ones = divmod(value, 10)
        return TENS_FR[tens] + ("-" + ONES_FR[ones] if ones else "")
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        prefix = "cent" if hundreds == 1 else ONES_FR[hundreds] + " cents"
        return prefix + (" " + _number_fr(rest) if rest else "")
    return str(value)


def verbalize(text: str, lang: str) -> str:
    convert = _number_fr if lang == "fr" else _number_en

    def number(match: re.Match) -> str:
        value = int(match.group(0))
        return convert(value) if 0 <= value < 1000 else match.group(0)

    text = re.sub(r"\b\d+\b", number, text)

    def ordinal(match: re.Match) -> str:
        value = int(match.group(1))
        if lang == "fr":
            return f"{convert(value)}ième" if value < 100 else match.group(0)
        if 1 <= value <= 31:
            return _number_en(value) + ("th" if value in (4, 5, 6, 7, 10, 11, 12, 13, 20, 24, 25, 26, 27, 28, 29, 30) else "st" if value % 10 == 1 and value != 11 else "nd" if value % 10 == 2 and value != 12 else "rd" if value % 10 == 3 and value != 13 else "th")
        return match.group(0)

    text = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", ordinal, text, flags=re.I)
    return text


def clean_for_speech(text: str, lang: str | None = None) -> str:
    lang = lang or language(text)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]*`", " code ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s{0,3}[-*+]\s+", "", text, flags=re.M)
    text = re.sub(r"[*_~>]", "", text)
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", text)
    text = verbalize(text, lang)
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()][:200]


def prosody(piece: str, rate: int, index: int = 0) -> str:
    """Add natural micro-pauses and gentle rate variation using supported say commands."""
    piece = re.sub(r"\[\[[^\]]*\]\]", " ", piece).strip()
    piece = re.sub(r"(?<=[,;:])\s+", "[[slnc 110]] ", piece)
    varied = max(120, min(260, rate + (-3 if index % 2 else 2)))
    return f"[[rate {varied}]] {piece}".strip()


def voice_settings(tone: str = "casual") -> dict:
    return {
        "backends": tts.backends(),
        "backend": tts.configured(),
        "neural": tts.neural_available(),
        "rate": TONE_RATE.get(tone, 178),
    }


def available_voices() -> list[str]:
    try:
        result = subprocess.run(["/usr/bin/say", "-v", "?"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split()[0] for line in result.stdout.decode("utf-8", errors="ignore").splitlines()
            if line.strip()][:200]


def choose_voice(text: str, tone: str = "casual", preferred: str = "") -> str | None:
    if preferred and preferred in available_voices():
        return preferred
    lang = language(text)
    options = {
        ("fr", "casual"): "Amélie", ("fr", "teacher"): "Thomas",
        ("fr", "professional"): "Thomas", ("fr", "concise"): "Thomas", ("fr", "work"): "Thomas",
        ("en", "casual"): "Samantha", ("en", "teacher"): "Daniel",
        ("en", "professional"): "Daniel", ("en", "concise"): "Samantha", ("en", "work"): "Daniel",
    }
    candidate = options.get((lang, tone), "Samantha")
    return candidate if candidate in available_voices() else None


def tone_prompt(tone: str) -> str:
    return TONE_PROMPTS.get(tone, TONE_PROMPTS["casual"]) + " Never invent facts or fake feelings."


def stop() -> bool:
    global _current
    voice_stop_path().write_text("stop\n", encoding="utf-8")
    if _current is not None and _current.poll() is None:
        _current.terminate()
        try:
            _current.wait(timeout=3)
        except subprocess.SubprocessError:
            _current.kill()
    _current = None
    return True


def resume() -> bool:
    voice_stop_path().unlink(missing_ok=True)
    return True


def speak(text: str, voice: str | None, rate: int = 185, pause: float = 0.12,
          cancelled: Callable[[], bool] | None = None, tone: str = "") -> dict:
    global _current
    if cancelled is None:
        cancelled = lambda: voice_stop_path().exists()
    pieces = sentences(clean_for_speech(text))
    if not pieces:
        return {"spoken": [], "stopped": False}
    command = ["/usr/bin/say"]
    if voice:
        command += ["-v", voice]
    command += ["-r", str(TONE_RATE.get(tone, rate)), "-f", "-"]
    spoken: list[str] = []
    for index, piece in enumerate(pieces):
        if cancelled():
            return {"spoken": spoken, "stopped": True}
        try:
            _current = subprocess.Popen(command, stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _current.communicate(input=(prosody(piece, TONE_RATE.get(tone, rate), index) + "\n").encode("utf-8"), timeout=120)
        except (OSError, subprocess.SubprocessError):
            _current = None
            return {"spoken": spoken, "stopped": True, "error": "speech output unavailable"}
        spoken.append(piece)
        _current = None
        if index < len(pieces) - 1 and not cancelled():
            time.sleep(pause)
    return {"spoken": spoken, "stopped": cancelled()}


def listening_dir() -> Path:
    return store.data_path() / "listening"


def clips() -> list[dict]:
    folder = listening_dir()
    if not folder.is_dir():
        return []
    return [{"name": p.name, "size": p.stat().st_size, "source": "jarvis" if p.name.startswith("jarvis_") else "human"}
            for p in sorted(folder.iterdir()) if p.suffix.lower() in (".wav", ".aiff", ".aif", ".mp3")][:20]


def make_clips() -> dict:
    folder = listening_dir()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    lines = [
        "Yeah, I've got to finish my book by the eighteenth.",
        "I think it's about one hundred and twenty pages, but I'm not sure.",
        "Want me to check?",
        "Tomorrow at nine, I'll review the notes.",
        "That sounds good to me.",
    ]
    created = []
    for index, line in enumerate(lines, 1):
        path = folder / f"jarvis_{index}.wav"
        subprocess.run(["/usr/bin/say", "-v", "Samantha", "--data-format=LEI16@16000",
                        "-o", str(path), line], check=True, timeout=60, capture_output=True)
        created.append(path.name)
    return {"created": created}


def rate_clip(name: str, score: int, note: str = "") -> dict:
    if score < 1 or score > 5 or not name or "/" in name or ".." in name:
        return {"error": "invalid rating"}
    folder = listening_dir()
    if not (folder / name).is_file():
        return {"error": "unknown clip"}
    path = folder / "ratings.jsonl"
    entry = {"ts": str(int(time.time())), "clip": name, "score": score, "note": note[:200]}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    return report()


def report() -> dict:
    path = listening_dir() / "ratings.jsonl"
    rows = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    scores = [int(row.get("score", 0)) for row in rows]
    return {
        "count": len(scores),
        "average": round(sum(scores) / len(scores), 2) if scores else None,
        "claim": "No claim of indistinguishability. The blind test is your own rating of your own clips."
                 if len(scores) < 10 else "Ten ratings recorded. Review them before making any claim.",
    }
