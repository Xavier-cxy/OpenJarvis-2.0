# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Train independent one-vs-rest intent models with NumPy only."""
import argparse
import json
from pathlib import Path
import re
import unicodedata
import zlib

import numpy as np

ROOT = Path(__file__).resolve().parent
FEATURES = 4096


def features(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(character for character in text if not unicodedata.combining(character))
    words = re.findall(r"\w+", text)
    normalized = " " + " ".join(words) + " "
    vector = np.zeros(FEATURES, dtype=np.float32)
    for token in words:
        vector[zlib.crc32(token.encode()) % FEATURES] += 2
    for length in (3, 4, 5):
        for index in range(len(normalized) - length + 1):
            token = normalized[index:index + length]
            vector[zlib.crc32(token.encode()) % FEATURES] += 1
    return vector / max(float(np.linalg.norm(vector)), 1)


def train():
    rows = [line.split("|") for line in (ROOT / "examples.txt").read_text().splitlines()
            if line and not line.startswith("#")]
    labels, x, y, held = [], [], [], []
    for index, (label, training, test) in enumerate(rows):
        labels.append(label.strip())
        for text in training.split(";"):
            x.append(features(text))
            y.append(index)
        held.extend((text.strip(), index) for text in test.split(";"))
    matrix = np.stack(x)
    targets = np.eye(len(labels), dtype=np.float32)[y]
    # Solve ridge regression in example space, then store one vector per intent.
    weights = matrix.T @ np.linalg.solve(matrix @ matrix.T + 0.25 * np.eye(len(x)), targets)
    np.savez_compressed(ROOT / "weights.npz", labels=labels, weights=weights.astype(np.float32))
    correct = {label: 0 for label in labels}
    for text, expected in held:
        actual = (features(text) @ weights).argmax()
        correct[labels[expected]] += int(actual == expected)
    report = {"trained_intent_detectors": len(labels) - 1, "background_classes": 1,
              "training_examples": len(y), "held_out_examples": len(held),
              "held_out_correct": sum(correct.values()), "correct_out_of_two": correct}
    (ROOT / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def predict(text):
    with np.load(ROOT / "weights.npz") as model:
        scores = features(text) @ model["weights"]
        index = scores.argmax()
        return str(model["labels"][index]), float(scores[index])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="*")
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args()
    if args.train:
        train()
    elif args.text:
        label, score = predict(" ".join(args.text))
        print(f"{label} (score {score:.3f})")
    else:
        parser.error("Provide a phrase or --train.")
