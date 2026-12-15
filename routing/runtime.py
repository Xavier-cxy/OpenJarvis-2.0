# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Local advisory routing and narrowly scoped offline board commands."""
from functools import lru_cache
from pathlib import Path
import runpy
import re

import numpy as np

from .train import ROOT, features

HINTS = {
    "board_show": "For a requested panel use board present.",
    "board_card": "For a requested note use board add_card.",
    "board_clear": "Use board clear only if the user requested clearing the board.",
    "board_reset": "Use board reset for recentering.",
    "model_build": "For new geometry use make3d with distinct parts.",
    "model_explode": "Use board explode for separating an existing model.",
    "model_assemble": "Use board assemble for reassembly.",
    "screen_help": "Jarvis LumaDeck supports screen and region capture with user consent.",
    "voice_on": "The voice launcher is python3 jarvis_mac.py voice.",
    "voice_off": "Text chat is available with python3 jarvis_mac.py normal.",
    "mode_holo": "The hologram launcher is python3 jarvis_mac.py holo.",
    "mode_normal": "The terminal launcher is python3 jarvis_mac.py normal.",
    "web_lookup": "Use web_search if current information is requested.",
    "file_read": "Use file_read for the file the user identifies.",
    "summarize": "Give a summary grounded in the supplied material.",
    "translate": "Preserve meaning and follow the requested target language.",
    "answer_short": "Keep the reply brief.",
    "answer_detailed": "Explain the steps and give concrete details.",
    "clarify": "Ask a focused clarification if needed.",
}


@lru_cache(maxsize=1)
def weights():
    with np.load(ROOT / "weights.npz") as model:
        return model["labels"], model["weights"]


@lru_cache(maxsize=1)
def board_classifier():
    module = runpy.run_path(str(Path.home() / "OpenJarvis/neurons/board_router.py"))
    return module["classify"], module["Net"].load()


def route(text):
    if re.search(r"\b(?:not|never|don['’]t|do not|ne|pas|jamais|without)\b", text, re.IGNORECASE):
        return "", None
    labels, matrix = weights()
    scores = features(text) @ matrix
    second, first = scores.argsort()[-2:]
    if scores[first] < 0.4 or scores[first] - scores[second] < 0.15:
        return "", None
    label = str(labels[first])
    command = {"model_explode": "explode", "model_assemble": "assemble", "board_reset": "reset"}.get(label)
    if command:
        classify, net = board_classifier()
        board_label, confidence = classify(net, text)[0]
        direct = {"explode": {"explode", "explode the model"}, "assemble": {"assemble", "assemble the model"},
                  "reset": {"reset the ring"}}[command]
        if board_label == command and confidence >= 0.9 and text.casefold().strip(" .!") in direct:
            return "", command
    return HINTS.get(label, ""), None
